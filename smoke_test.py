"""Offline smoke test — no tokens, no network.

Run:  .venv/bin/python smoke_test.py
Checks: config loads, DB init + goal/price-queue round-trip, pricing,
forecast, charts (PNG bytes), mock Digikala client (all reads + price
change + discount code), Basalam reorder suggestion, notifier with no
tokens (returns False, does not crash), menu keyboards build, and
bot.build_application() raises SystemExit without a Telegram token
(then builds handlers when a dummy token is set, without polling).
"""
import asyncio
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))


async def main() -> None:
    # This VM's egress proxy breaks httpx client construction inside
    # python-telegram-bot; the smoke test is offline, so clear proxies.
    for var in ("HTTP_PROXY", "HTTPS_PROXY", "http_proxy", "https_proxy", "ALL_PROXY", "all_proxy",
              "NO_PROXY", "no_proxy"):
        os.environ.pop(var, None)
    os.environ["TELEGRAM_BOT_TOKEN"] = ""
    os.environ["DIGIKALA_MOCK_MODE"] = "true"
    from config import settings
    from charts import forecast_chart, sales_chart
    from db import (
        add_status_history,
        get_goal,
        get_order,
        init_db,
        insert_manual_order,
        list_orders,
        list_price_changes,
        list_status_history,
        monthly_sales_total,
        queue_price_change,
        set_goal,
        upsert_order,
    )
    from digikala_client import DigikalaClient
    from basalam_client import BasalamClient
    from forecast import forecast
    from handlers.menu import main_menu_keyboard, more_menu_keyboard
    from notifier import DualNotifier
    from pricing import profit_after_commission, smart_price_suggestion
    from utils import fa_num, parse_price

    assert fa_num(1234567) == "۱,۲۳۴,۵۶۷", fa_num(1234567)
    assert parse_price("۴۵۰٬۰۰۰ تومان") == 450000
    assert parse_price("abc") is None
    assert profit_after_commission(1_000_000, 500_000, 0.25) == 250_000
    s = smart_price_suggestion(500_000, 460_000, 0.2)
    assert s.suggested_price > 0 and s.reason
    f = forecast([100.0, 200.0, 300.0])
    assert f["total_7d"] > 0 and f["total_30d"] > f["total_7d"]
    assert sales_chart(["d1", "d2"], [1.0, 2.0])[:8] == b"\x89PNG\r\n\x1a\n"
    assert forecast_chart([1.0, 2.0, 3.0], [3.0, 3.0])[:8] == b"\x89PNG\r\n\x1a\n"

    with tempfile.TemporaryDirectory() as tmp:
        db_path = os.path.join(tmp, "test.db")
        await init_db(db_path)
        await set_goal(db_path, 1, "2026-12", 50_000_000)
        assert (await get_goal(db_path, 1, "2026-12"))["target_amount"] == 50_000_000
        cid = await queue_price_change(db_path, 1, "DKP-1", "تست", 100_000, 120_000)
        assert len(await list_price_changes(db_path)) == 1
        assert await monthly_sales_total(db_path, "2026-12") == 0

        # Orders: upsert / status history / manual local registration.
        is_new, prev = await upsert_order(db_path, {
            "order_id": "393606467", "order_item_id": "1207037246",
            "product_title": "انگشتر زمرد مدل C3", "quantity": 1,
            "unit_price": 5_012_400, "amount": 5_012_400,
            "ship_deadline": "2026-12-09", "order_created_at": "2026-12-05T07:11:24",
            "status": "awaiting_shipment", "shipping_type": "digikala", "source": "digikala",
        })
        assert is_new and prev is None
        is_new2, prev2 = await upsert_order(db_path, {
            "order_id": "393606467", "product_title": "انگشتر زمرد مدل C3",
            "quantity": 1, "unit_price": 5_012_400, "amount": 5_012_400,
            "status": "processed", "source": "digikala",
        })
        assert not is_new2 and prev2 == "awaiting_shipment"
        await add_status_history(db_path, "393606467", "awaiting_shipment", "processed")
        hist = await list_status_history(db_path, "393606467")
        assert len(hist) == 1 and hist[0]["new_status"] == "processed"
        manual_id = await insert_manual_order(db_path, 1, {
            "product_title": "دستبند تست", "quantity": 2, "unit_price": 100_000,
            "amount": 200_000, "ship_deadline": "2026-12-10",
            "customer_name": None, "notes": None,
        })
        assert manual_id.startswith("LOCAL-")
        manual = await get_order(db_path, manual_id)
        assert manual["status"] == "registered_locally" and manual["source"] == "manual"
        assert len(await list_orders(db_path)) == 2

    client = DigikalaClient(mock_mode=True)
    assert len(await client.get_products()) == 4
    assert len(await client.get_buyer_questions()) == 2
    mock_orders = await client.get_orders()
    assert len(mock_orders) == 2
    assert mock_orders[0]["order_item_id"] and mock_orders[0]["quantity"] == 1
    assert mock_orders[0]["status"] == "awaiting_shipment"
    assert len(await client.get_order_history()) == 2
    assert len(await client.get_packages()) == 1
    assert await client.get_sbs_orders() == []
    assert (await client.get_order_statistics())["all_shipped_by_dk"] == 1
    assert len(await client.get_returns()) == 1
    assert (await client.get_seller_level())["level"]
    assert len(await client.get_settlements()) == 1
    assert len(await client.get_sales_history(7)) == 7
    assert len(await client.get_search_ads()) == 1
    assert (await client.change_price("DKP-23242884", 470_000))["status"] == "applied"
    assert (await client.create_discount_code("SANG10", 10))["status"] == "created"

    basalam = BasalamClient(mock_mode=True)
    sugg = await basalam.suggest_reorder([
        {"product_id": "DKP-23242884", "title": "تست", "sales_per_day": 1.0, "stock": 2},
    ])
    assert sugg and sugg[0]["suggested_qty"] > 0

    notifier = DualNotifier("", "")
    assert await notifier.notify_all(1, 1, "test") == {"telegram": False, "bale": False}

    # DB-first refresh (mock): one round fills the cache, a second
    # identical round creates no duplicate rows; handlers reply from DB
    # without a live call (the mock client is never awaited by them).
    from cache import refresh_all
    from db import (
        get_cache_meta,
        list_cache_meta,
        list_products_cache,
        list_questions_cache,
    )
    with tempfile.TemporaryDirectory() as tmp2:
        db2 = os.path.join(tmp2, "cache.db")
        await init_db(db2)
        import config as config_module2
        config_module2.settings.database_path = db2
        counts1 = await refresh_all(client, notifier, db_path=db2, notify=False)
        assert counts1["products"] == 4 and counts1["questions"] == 2, counts1
        assert counts1["orders"] == len(await list_orders(db2)), counts1
        assert (await get_cache_meta(db2, "orders"))["row_count"] == counts1["orders"]
        assert (await get_cache_meta(db2, "products"))["row_count"] == 4
        assert len(await list_cache_meta(db2)) >= 10
        counts2 = await refresh_all(client, notifier, db_path=db2, notify=False)
        assert counts2 == counts1, (counts1, counts2)
        assert len(await list_orders(db2)) == counts1["orders"]
        assert len(await list_products_cache(db2)) == 4
        assert len(await list_questions_cache(db2)) == 2

        # Handlers reply from the DB (fake update/context, no network).
        from types import SimpleNamespace
        from handlers import analytics, orders as orders_h, buyer_questions, returns as returns_h, text_menu, version as version_h

        class FakeMsg:
            def __init__(self):
                self.texts = []
                self.photos = []
            async def reply_text(self, text, **kwargs):
                self.texts.append(text)
                return None
            async def reply_photo(self, photo, caption=None, **kwargs):
                self.photos.append(caption or "")
                return None

        async def call_handler(fn, text=""):
            msg = FakeMsg()
            msg.text = text
            upd = SimpleNamespace(message=msg, effective_user=SimpleNamespace(id=1),
                                  effective_chat=SimpleNamespace(id=1))
            ctx = SimpleNamespace(bot_data={"digikala": client, "notifier": notifier}, args=[])
            await fn(upd, ctx)
            return msg

        msg = await call_handler(orders_h.orders_command)
        assert msg.texts and "آخرین به‌روزرسانی" in msg.texts[0], msg.texts
        msg = await call_handler(buyer_questions.questions_command)
        assert msg.texts and "آخرین به‌روزرسانی" in msg.texts[0]
        msg = await call_handler(returns_h.returns_command)
        assert msg.texts and "آخرین به‌روزرسانی" in msg.texts[0]
        msg = await call_handler(analytics.analytics_command)
        assert msg.texts or msg.photos
        msg = await call_handler(text_menu.text_menu_handler, "📦 سفارش‌ها")
        assert msg.texts and "آخرین به‌روزرسانی" in msg.texts[0]
        msg = await call_handler(version_h.version_command)
        assert msg.texts and "1.0.0" in msg.texts[0], msg.texts
        print(f"SMOKE OK (db-first): refresh counts={counts1} handlers reply from DB")

    assert main_menu_keyboard().keyboard  # reply keyboard (v1.0 UI)
    for page in (1, 2, 3):
        assert more_menu_keyboard(page).inline_keyboard

    import bot as bot_module
    try:
        bot_module.build_application()
        raise AssertionError("expected SystemExit without token")
    except SystemExit as exc:
        assert "TELEGRAM_BOT_TOKEN" in str(exc)

    os.environ["TELEGRAM_BOT_TOKEN"] = "123456:TEST-TOKEN-DOES-NOT-CONTACT-TELEGRAM"
    # Rebuild settings (bot.py did `from config import settings`, so patch
    # the name in the bot module, not just config.settings).
    import config as config_module
    fresh = config_module.Settings()
    config_module.settings = fresh
    bot_module.settings = fresh
    app = bot_module.build_application()
    handler_count = len(app.handlers.get(0, []))
    assert handler_count >= 15, handler_count
    print(f"SMOKE OK: handlers={handler_count} mock_mode={settings.mock_mode}")


if __name__ == "__main__":
    asyncio.run(main())
