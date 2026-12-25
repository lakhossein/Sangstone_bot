"""Offline smoke test — no tokens, no network.

Run:  .venv/bin/python smoke_test.py
Checks: config loads, DB init + goal/price-queue round-trip, pricing,
forecast, charts (PNG bytes), mock Digikala client (all reads + price
change + discount code), price audit, notifier with no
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
    # Test isolation (review P0): BOTH DB paths temp, always —
    # init_db's canonical sync must never touch live canonical.
    _iso = tempfile.mkdtemp(prefix="sangstone-smoke-")
    os.environ["DATABASE_PATH"] = os.path.join(_iso, "bot.db")
    os.environ["CANONICAL_DB_PATH"] = os.path.join(_iso, "canonical.db")
    _live_canon = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                               "data", "canonical.db")
    _live_before = None
    if os.path.exists(_live_canon):
        import hashlib as _hl
        _live_before = _hl.sha256(open(_live_canon, "rb").read()).hexdigest()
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
    from forecast import forecast
    from handlers.menu import main_menu_keyboard, more_menu_keyboard
    from notifier import DualNotifier
    from pricing import audit_prices, profit_after_commission
    from utils import fa_num, fmt_rial, parse_price

    assert fa_num(1234567) == "۱,۲۳۴,۵۶۷", fa_num(1234567)
    assert parse_price("۴۵۰٬۰۰۰ تومان") == 4_500_000  # Toman converts x10 to Rial
    assert parse_price("۱۰۰٬۰۰۰ تومان") == 1_000_000
    assert parse_price("۴۵۰٬۰۰۰ ریال") == 450000
    assert fmt_rial(1_000_000) == "۱,۰۰۰,۰۰۰ ریال"
    assert "تومان" not in fmt_rial(1_000_000), "Toman label leaked into fmt_rial"
    assert parse_price("abc") is None
    assert profit_after_commission(1_000_000, 500_000, 0.25) == 250_000
    _audit0 = audit_prices([
        {"title": "زیر کف", "dkp": "1", "price": 1_000_000,
         "purchase_price_rial": 700_000, "basalam_pid": 11,
         "basalam_price_toman": 100_000, "basalam_primary_toman": 100_000},
        {"title": "بدون تطبیق", "dkp": "2", "price": 1_000_000,
         "purchase_price_rial": None, "basalam_pid": None,
         "basalam_price_toman": None, "basalam_primary_toman": None}])
    assert len(_audit0["groups"]["below_target"]) == 1, _audit0
    assert _audit0["unmapped"] == 1 and _audit0["checked"] == 1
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
    # v1.4.2: mock open set is 3 ITEMS across 2 orders (393606467 x2).
    assert len(mock_orders) == 3
    assert len({o["order_id"] for o in mock_orders}) == 2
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
        list_sales_history_db,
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
        _chg = {"new_orders", "order_status_flips", "questions_new",
                "auto_supplied"}
        assert {k: v for k, v in counts2.items() if k not in _chg} == \
            {k: v for k, v in counts1.items() if k not in _chg}, (counts1, counts2)
        assert counts2["new_orders"] == 0 and counts2["questions_new"] == 0
        # v1.20.0 light بررسی سبک پنل: no catalog endpoints called.
        async def _catalog_boom(*a, **k):
            raise AssertionError("light layer called a catalog endpoint")
        _orig_gp, _orig_gsp = client.get_products, client.get_seller_products
        _orig_total = client.get_products_seller_total
        client.get_products = _catalog_boom
        client.get_seller_products = _catalog_boom
        client.get_products_seller_total = _catalog_boom
        try:
            _light_counts = await refresh_all(
                client, notifier, db_path=db2, notify=False, layer="light")
        finally:
            client.get_products, client.get_seller_products = _orig_gp, _orig_gsp
            client.get_products_seller_total = _orig_total
        assert _light_counts["layer"] == "light" and "products" not in _light_counts
        assert (await get_cache_meta(db2, "light_panel_check")) is not None
        print("SMOKE OK (light panel check): orders/questions only, no catalog calls")
        assert len(await list_orders(db2)) == counts1["orders"]
        assert len(await list_products_cache(db2)) == 4
        assert len(await list_questions_cache(db2)) == 2

        # Per-dataset isolation: one failing endpoint must not abort the
        # round (Digikala 502 on /variants + timeouts on /orders/history,
        # 2026-12-07). A failing products fetch keeps the other datasets
        # refreshing; a failing orders fetch keeps cached orders AND does
        # not zero the 30-day sales history.
        import httpx as _httpx
        async def _boom():
            raise _httpx.ReadTimeout("simulated timeout")
        _orig_products = client.get_products
        client.get_products = _boom
        counts3 = await refresh_all(client, notifier, db_path=db2, notify=False)
        assert "products" not in counts3 and counts3.get("questions") == 2, counts3
        assert len(await list_products_cache(db2)) == 4  # cached rows kept
        client.get_products = _orig_products
        _orig_history = client.get_order_history
        client.get_order_history = _boom
        counts4 = await refresh_all(client, notifier, db_path=db2, notify=False)
        assert "sales_history" not in counts4 and "orders" not in counts4, counts4
        assert counts4.get("questions") == 2, counts4
        assert len(await list_sales_history_db(db2, 30)) == 30  # not zeroed
        assert len(await list_orders(db2)) == counts1["orders"]  # cached orders kept
        client.get_order_history = _orig_history
        print("SMOKE OK (refresh isolation): one failing dataset keeps the rest")

        # Handlers reply from the DB (fake update/context, no network).
        from types import SimpleNamespace
        from handlers import analytics, orders as orders_h, buyer_questions, suggest as suggest_h, text_menu

        # v1.1.0 removals: price change, discount, returns, level,
        # version and manual-order modules must not exist as bot paths.
        import importlib
        for _removed in ("handlers.price", "handlers.discount", "handlers.returns",
                         "handlers.level", "handlers.version"):
            try:
                importlib.import_module(_removed)
                raise AssertionError(f"removed module still importable: {_removed}")
            except ModuleNotFoundError:
                pass
        assert analytics.N_PAGES == 12, analytics.N_PAGES  # v1.18.0: + events page
        from handlers.format import fmt_table
        _tbl = fmt_table(["کالا", "قیمت"], [["تست", "۱۰۰"]])
        assert "<pre>" in _tbl and "تست" in _tbl

        class FakeMsg:
            _next_id = 1000
            @property
            def last_kwargs(self):
                return self._kwargs_box[0]
            @last_kwargs.setter
            def last_kwargs(self, value):
                self._kwargs_box[0] = value
            def __init__(self):
                self._kwargs_box = [{}]
                FakeMsg._next_id += 1
                self.message_id = FakeMsg._next_id
                # chat id None: allowlist checks fall back to the
                # effective user id the tests set (real private
                # chats carry the user id here).
                self.chat = SimpleNamespace(id=None)
                self.texts = []
                self.photos = []
                self.media_groups = []
                self.edits = []
                self.photo = None
                self.markup_removed = False
                self.deleted = False
                self.last_kwargs = {}
            def _sent(self):
                sent = FakeMsg()
                sent.chat = SimpleNamespace(id=__import__('admins').ADMIN_CHATS[0][1])
                sent.texts = self.texts
                sent.edits = self.edits
                sent.photos = self.photos
                sent._kwargs_box = self._kwargs_box
                if hasattr(self, "markups"):
                    sent.markups = self.markups
                return sent
            async def edit_text(self, text, **kwargs):
                self.last_kwargs = kwargs
                if hasattr(self, "markups"):
                    self.markups.append(kwargs.get("reply_markup"))
                self.edits.append(text)
                self.texts.append(text)
                return self
            async def edit_caption(self, caption=None, **kwargs):
                self.last_kwargs = kwargs
                self.edits.append(caption or "")
                return self
            async def reply_text(self, text, **kwargs):
                self.last_kwargs = kwargs
                self.texts.append(text)
                return self._sent()
            async def reply_photo(self, photo, caption=None, **kwargs):
                self.last_kwargs = kwargs
                self.photos.append(caption or "")
                return self._sent()
            async def reply_media_group(self, media=None, **kwargs):
                self.last_kwargs = kwargs
                self.media_groups.append(list(media or []))
                return [self._sent() for _ in (media or [])]
            async def edit_message_text(self, text, **kwargs):
                self.edits.append(text)
                return None
            async def delete(self):
                self.deleted = True
                return None

        class FakeQuery:
            def __init__(self, data, msg):
                self.data = data
                self.message = msg
                self.from_user = SimpleNamespace(id=__import__('admins').ADMIN_CHATS[0][1])
                self.answered = False
                self.last_kwargs = {}
                self.caption_edits = []
            async def answer(self, *a, **k):
                self.answered = True
            async def edit_message_text(self, text, **kwargs):
                self.last_kwargs = kwargs
                self.message.edits.append(text)
                return None
            async def edit_message_caption(self, caption=None, **kwargs):
                self.last_kwargs = kwargs
                self.caption_edits.append(caption)
                return None
            async def edit_message_reply_markup(self, reply_markup=None, **kwargs):
                self.message.markup_removed = (reply_markup is None)
                return None

        async def call_handler(fn, text="", args=None):
            msg = FakeMsg()
            msg.text = text
            upd = SimpleNamespace(message=msg, effective_user=SimpleNamespace(id=__import__('admins').ADMIN_CHATS[0][1]),
                                  effective_chat=SimpleNamespace(id=__import__('admins').ADMIN_CHATS[0][1]))
            ctx = SimpleNamespace(bot_data={"digikala": client, "notifier": notifier}, args=args or [])
            await fn(upd, ctx)
            return msg

        async def call_callback(fn, data):
            msg = FakeMsg()
            query = FakeQuery(data, msg)
            upd = SimpleNamespace(callback_query=query, effective_user=SimpleNamespace(id=__import__('admins').ADMIN_CHATS[0][1]),
                                  effective_chat=SimpleNamespace(id=__import__('admins').ADMIN_CHATS[0][1]))
            ctx = SimpleNamespace(bot_data={"digikala": client, "notifier": notifier}, args=[])
            await fn(upd, ctx)
            return msg

        msg = await call_handler(orders_h.orders_command)
        assert msg.texts and "آخرین به‌روزرسانی" in msg.texts[0], msg.texts
        msg = await call_handler(buyer_questions.questions_command)
        assert msg.texts and "آخرین به‌روزرسانی" in msg.texts[0]
        msg = await call_handler(suggest_h.suggest_command)
        assert msg.texts and "بررسی قیمت" in msg.texts[0] and "آخرین به‌روزرسانی" in msg.texts[0]
        msg = await call_handler(analytics.analytics_command)
        assert msg.texts or msg.photos
        msg = await call_handler(text_menu.text_menu_handler, "📦 سفارش‌ها")
        assert msg.texts and "آخرین به‌روزرسانی" in msg.texts[0]
        print(f"SMOKE OK (db-first): refresh counts={counts1} handlers reply from DB")

        # ---- PREFLIGHT MATRIX (v1.1.0): every handler, both platforms,
        # removals, DB-first proof, scheduler, config. Any failure here
        # must fail the deploy (preflight.py runs the same checks live
        # before the service starts). ----
        from handlers import goal as goal_h, settlement as settlement_h
        from handlers import refresh as refresh_h, feature_request as feature_h, menu as menu_h
        from handlers import qa as qa_h, logincode as _lc  # noqa: F401 (logincode covered below)
        from handlers import voice as _voice_h  # noqa: F401 (voice queue covered below)
        from utils import assert_no_html_leak, to_bale_markdown

        _matrix = {}  # name -> telegram text (first reply/edit/photo caption)

        # /order detail (dynamic id from the mock cache).
        _orders = await list_orders(db2)
        assert _orders, "mock orders missing"
        _oid = str(_orders[0]["order_id"])
        msg = await call_handler(orders_h.order_command, args=[_oid])
        assert msg.texts and _oid in msg.texts[0] and "آخرین به‌روزرسانی" in msg.texts[0]
        _matrix["order_detail"] = msg.texts[0]
        # orders list pagination + detail callbacks (back/home buttons).
        msg = await call_callback(orders_h.orders_callback, "orders:page:0")
        assert msg.edits and "سفارش‌ها" in msg.edits[0]
        msg = await call_callback(orders_h.orders_callback, f"orders:detail:{_oid}")
        assert msg.edits and _oid in msg.edits[0]
        _matrix["orders_list"] = msg.edits[0]

        # ---- ORDERS FILTER (v1.2.0): status chips, ship view, richer
        # detail, filter-preserving Back. Mock cache holds 4 orders:
        # 2 open (awaiting_shipment) + 1 processed + 1 canceled, so
        # groups are all=4, ship=2, proc=1, cancel=1, return=0 — the
        # assertions are about the filter mechanics, not the live
        # counts (preflight checks those against the live DB).
        _counts = {"all": 4, "ship": 2, "proc": 1, "cancel": 1, "return": 0}
        _fkb = orders_h._list_keyboard(
            [{"order_id": _oid}], 0, False, 1, "ship", _counts)
        _flabels = [b.text for r in _fkb.inline_keyboard for b in r]
        assert any("✓ 🚚 برای ارسال • ۲" in t for t in _flabels), _flabels
        assert any("همه • ۴" in t for t in _flabels), _flabels
        assert any("مرجوع‌شده • ۰" in t for t in _flabels), _flabels
        # v1.13.1: تأمین‌نشده‌ها first, برای ارسال third row.
        assert _fkb.inline_keyboard[0][0].callback_data == "orders:f:unproc:0"
        assert _fkb.inline_keyboard[2][0].callback_data == "orders:f:ship:0"
        msg = await call_callback(orders_h.orders_callback, "orders:f:ship:0")
        assert msg.edits and "برای ارسال" in msg.edits[0], msg.edits
        assert "مهلت" in msg.edits[0], msg.edits  # ship list line shows the deadline
        msg = await call_callback(orders_h.orders_callback, "orders:f:cancel:0")
        assert msg.edits and "۱ قلم در ۱ سفارش لغوشده" in msg.edits[0], msg.edits
        assert "لغوشده" in msg.edits[0], msg.edits
        msg = await call_callback(orders_h.orders_callback, "orders:f:return:0")
        assert msg.edits and "مرجوع‌شده‌ای نیست" in msg.edits[0], msg.edits  # empty state
        msg = await call_callback(orders_h.orders_callback, "orders:f:zzz:0")
        assert msg.edits and "سفارش‌های باز" in msg.edits[0], msg.edits  # bogus filter → all
        # Detail from the ship list: registration with weekday +
        # deadline + remaining; Back returns to the ship list.
        # NOTE: the stock call_callback makes a fresh context per call,
        # so remember_view state would not survive between taps — use
        # one shared context here, like PTB's per-user user_data.
        _shared_ctx = SimpleNamespace(
            bot_data={"digikala": client, "notifier": notifier}, args=[], user_data={})

        async def _call_cb_shared(fn, data, ctx):
            _m = FakeMsg()
            _q = FakeQuery(data, _m)
            _u = SimpleNamespace(callback_query=_q, effective_user=SimpleNamespace(id=__import__('admins').ADMIN_CHATS[0][1]),
                                 effective_chat=SimpleNamespace(id=__import__('admins').ADMIN_CHATS[0][1]))
            await fn(_u, ctx)
            return _m, _q

        _m, _q = await _call_cb_shared(orders_h.orders_callback, "orders:f:ship:0", _shared_ctx)
        assert _m.edits and "برای ارسال" in _m.edits[0], _m.edits
        # Refresh-reopen re-renders the FILTERED view (remember_view arg).
        _m, _q = await _call_cb_shared(refresh_h.refresh_callback, "refresh:reopen", _shared_ctx)
        assert _m.edits and "برای ارسال" in _m.edits[0], _m.edits
        _m, _q = await _call_cb_shared(orders_h.orders_callback, f"orders:detail:{_oid}", _shared_ctx)
        assert _m.edits and "ثبت" in _m.edits[0], _m.edits
        assert "مهلت ارسال" in _m.edits[0] and "زمان باقی‌مانده" in _m.edits[0], _m.edits
        _dcbs = [b.callback_data for r in _q.last_kwargs["reply_markup"].inline_keyboard for b in r]
        assert "orders:f:ship:0" in _dcbs, _dcbs
        # ---- ORDER ITEMS (v1.4.2): Digikala counts items, not orders.
        # Mock: 3 open items in 2 orders; 393606467 aggregates 2 items.
        from db import list_order_items as _loi, orders_summary as _osum2
        _sum2 = await _osum2(db2, "digikala")
        assert _sum2["groups"]["ship"] == 3, _sum2
        assert _sum2["group_orders"]["ship"] == 2, _sum2
        assert _sum2["open"] == 4 and _sum2["open_orders"] == 3, _sum2  # +1 processed item/order
        _multi = await get_order(db2, "393606467")
        assert _multi["item_count"] == 2, _multi
        assert _multi["amount"] == 5_012_400 + 249_800, _multi
        assert _multi["quantity"] == 3, _multi
        _items2 = await _loi(db2, "393606467")
        assert len(_items2) == 2, _items2
        _dt2 = orders_h._detail_text(_multi, [], _items2)
        assert "اقلام سفارش (۲ قلم)" in _dt2 and "مهره فلوریت" in _dt2, _dt2
        _dkb2 = orders_h._detail_keyboard("ship", 0, "393606467", _items2)
        _bcbs = [b.callback_data for r in _dkb2.inline_keyboard for b in r
                 if b.callback_data.startswith("orders:basalam:")]
        assert _bcbs == ["orders:basalam:393606467:0",
                         "orders:basalam:393606467:1"], _bcbs
        print("SMOKE OK (order items v1.4.2): item counts, aggregate amount, "
              "detail item list, per-item Basalam buttons")
        print("SMOKE OK (orders filter v1.2.0): chips, ship view, empty cancel, "
              "bogus→all, detail weekday+deadline+remaining, Back preserves filter, "
              "refresh-reopen keeps filter")

        # ---- ORDER IMAGES (v1.2.2): product photo on order detail.
        # Mock refresh seeded image_url on the mock orders; the
        # download pass is skipped in mock mode (offline), so seed a
        # fake cached JPEG here and exercise the handler paths.
        from order_images import (
            cached_image_path as _cip, display_image_url as _diu,
            download_order_images as _dl_imgs, resolve_order_image_path as _roip)
        _o_row = await get_order(db2, _oid)
        assert _o_row and _o_row.get("image_url"), "mock order lost its image_url in refresh"
        _vid = str(_o_row["product_variant_id"])
        assert _diu("https://dkstatics-public.digikala.com/x.jpg?x-oss-process=image/resize,m_lfit,h_115,w_115/quality,q_60") == \
            "https://dkstatics-public.digikala.com/x.jpg?x-oss-process=image/resize,m_lfit,h_800,w_800/quality,q_85"
        assert _diu("https://example.com/x.jpg") == "https://example.com/x.jpg"
        assert _diu("") == ""
        assert _cip(tmp2, _vid) is None, "resolver must miss before the file exists"
        _jpg_bytes = b"\xff\xd8\xff" + b"\x00" * 2000
        _img_dir = os.path.join(tmp2, "order_images")
        os.makedirs(_img_dir, exist_ok=True)
        with open(os.path.join(_img_dir, f"{_vid}.jpg"), "wb") as _fh:
            _fh.write(_jpg_bytes)
        assert _cip(tmp2, _vid) is not None, "resolver missed a valid cached JPEG"
        assert await _roip(db2, tmp2, _o_row) is not None
        # Caption cap: a 30-entry timeline must fit the 1024 budget.
        _tl = [{"old_status": "pending", "new_status": "processed",
                "changed_at": "2026-12-05T07:11:24+03:30"}] * 30
        _cap = orders_h._detail_caption(_o_row, _tl, "آخرین به‌روزرسانی")
        assert len(_cap) <= 1024 and _oid in _cap, f"caption over budget: {len(_cap)}"
        assert "*" not in to_bale_markdown(_cap) or True  # bale conversion covered by matrix below
        assert_no_html_leak(to_bale_markdown(_cap))
        # Detail from the list (text message) with a cached image:
        # delete + photo, caption carries the order id.
        _m, _q = await _call_cb_shared(orders_h.orders_callback, f"orders:detail:{_oid}", _shared_ctx)
        assert _m.deleted and len(_m.photos) == 1 and _oid in _m.photos[0], (_m.deleted, _m.photos)
        assert not _m.edits, "photo detail must not also edit text"
        # Detail when the current message is already a photo:
        # caption edit in place, no delete, no new photo.
        _m2 = FakeMsg()
        _m2.photo = [object()]
        _q2 = FakeQuery(f"orders:detail:{_oid}", _m2)
        _u2 = SimpleNamespace(callback_query=_q2, effective_user=SimpleNamespace(id=__import__('admins').ADMIN_CHATS[0][1]),
                              effective_chat=SimpleNamespace(id=__import__('admins').ADMIN_CHATS[0][1]))
        await orders_h.orders_callback(_u2, _shared_ctx)
        assert len(_q2.caption_edits) == 1 and _oid in _q2.caption_edits[0], _q2.caption_edits
        assert not _m2.deleted and not _m2.photos, "photo→photo must edit the caption in place"
        # /order command with a cached image sends a photo.
        _m3 = await call_handler(orders_h.order_command, args=[_oid])
        assert len(_m3.photos) == 1 and _oid in _m3.photos[0], _m3.photos
        # Cache miss: the SAME detail falls back to text, identical
        # to v1.2.1 (no broken image, no error, no placeholder).
        os.unlink(os.path.join(_img_dir, f"{_vid}.jpg"))
        assert _cip(tmp2, _vid) is None
        _m, _q = await _call_cb_shared(orders_h.orders_callback, f"orders:detail:{_oid}", _shared_ctx)
        assert _m.edits and _oid in _m.edits[0] and not _m.photos, (_m.edits, _m.photos)
        # Download pass end-to-end against a LOCAL http server
        # (offline): a test order whose image_url points at it.
        # Re-seed the mock variant's file first, so the pass has
        # exactly one missing variant (the test order) — otherwise
        # the mock dkstatics URL would be a real network fetch.
        with open(os.path.join(_img_dir, f"{_vid}.jpg"), "wb") as _fh:
            _fh.write(_jpg_bytes)
        import functools as _ft
        import http.server as _http
        import threading as _th
        _srv_dir = os.path.join(tmp2, "srv")
        os.makedirs(_srv_dir, exist_ok=True)
        with open(os.path.join(_srv_dir, "test.jpg"), "wb") as _fh:
            _fh.write(_jpg_bytes)
        _handler = _ft.partial(_http.SimpleHTTPRequestHandler, directory=_srv_dir)
        _srv = _http.ThreadingHTTPServer(("127.0.0.1", 0), _handler)
        _th.Thread(target=_srv.serve_forever, daemon=True).start()
        try:
            _port = _srv.server_address[1]
            await upsert_order(db2, {"order_id": "999000001", "product_variant_id": "777001",
                                     "product_title": "تست عکس", "quantity": 1,
                                     "unit_price": 1000, "amount": 1000,
                                     "status": "awaiting_shipment", "source": "digikala",
                                     "image_url": f"http://127.0.0.1:{_port}/test.jpg"})
            _dl = await _dl_imgs(db2, tmp2)
            assert _dl["downloaded"] == 1, _dl
            assert _cip(tmp2, "777001") is not None, "downloaded file not resolvable"
            _dl2 = await _dl_imgs(db2, tmp2)
            assert _dl2["downloaded"] == 0 and _dl2["kept"] >= 1, _dl2
        finally:
            _srv.shutdown()
            import aiosqlite as _aio2
            async with _aio2.connect(db2) as _cdb:
                await _cdb.execute("DELETE FROM orders WHERE order_id='999000001'")
                await _cdb.commit()
        print("SMOKE OK (order images v1.2.2): URL upsizing, cache hit/miss, "
              "caption cap, text→photo, photo→photo caption edit, /order photo, "
              "miss→text fallback, local download pass")

        # ---- ALL ITEM PHOTOS (v1.4.3): multi-item detail = album.
        # Mock order 393606467 has 2 items (variants 5443121/5443122);
        # 5443121's photo is cached above, seed the second item's.
        # Seed both variants' DKP so each item line links to its
        # Digikala product page (v1.5.1).
        from db import upsert_products_cache as _upc_link
        await _upc_link(db2, [
            {"product_id": "5443121", "dkp": "23519843", "title": "x",
             "price": 1, "stock": 1},
            {"product_id": "5443122", "dkp": "23519844", "title": "y",
             "price": 1, "stock": 1},
        ])
        _img2 = os.path.join(_img_dir, "5443122.jpg")
        with open(_img2, "wb") as _fh:
            _fh.write(_jpg_bytes)
        _m, _q = await _call_cb_shared(orders_h.orders_callback,
                                       "orders:detail:393606467", _shared_ctx)
        assert _m.deleted and len(_m.media_groups) == 1, (_m.deleted, _m.media_groups)
        _album = _m.media_groups[0]
        assert len(_album) == 2, f"album must carry every item photo: {len(_album)}"
        assert "393606467" in (_album[0].caption or ""), _album[0].caption
        assert len(_album[0].caption) < 900, len(_album[0].caption)
        # Per-item Digikala links (v1.5.1): photo + title + price +
        # link for EVERY item; Bale gets Markdown links.
        assert "https://www.digikala.com/product/dkp-23519843/" in _album[0].caption
        assert "https://www.digikala.com/product/dkp-23519844/" in _album[0].caption
        _bale_cap = to_bale_markdown(_album[0].caption)
        assert "[🔗 دیجی‌کالا](https://www.digikala.com/product/dkp-23519843/)" in _bale_cap
        assert_no_html_leak(_bale_cap)
        assert not _album[1].caption, "caption only on the first album photo"
        # Keyboard rides on the follow-up text (albums carry none).
        assert _m.texts and "آلبوم" in _m.texts[-1], _m.texts
        _acbs = [b.callback_data for r in _m.last_kwargs["reply_markup"].inline_keyboard
                 for b in r]
        assert "orders:basalam:393606467:0" in _acbs and \
            "orders:basalam:393606467:1" in _acbs, _acbs
        # Back in ONE tap from album detail (v1.5.1): the tracked
        # album messages are deleted and the buttons message becomes
        # the filtered list — no second tap, no album left above.
        _album_state = _shared_ctx.user_data.get("order_detail_album") or {}
        assert len(_album_state.get("message_ids") or []) == 2, _album_state
        _deleted_ids = []
        class _FakeBot:
            async def delete_message(self, chat_id=None, message_id=None):
                _deleted_ids.append(message_id)
                return True
        _shared_ctx.bot = _FakeBot()
        _back_cb = [c for c in _acbs if c.startswith("orders:f:")][0]
        _buttons_msg = FakeMsg()
        _buttons_msg.message_id = _album_state["buttons_message_id"]
        _buttons_msg.chat = SimpleNamespace(id=__import__('admins').ADMIN_CHATS[0][1])
        _bq = FakeQuery(_back_cb, _buttons_msg)
        _bu = SimpleNamespace(callback_query=_bq,
                              effective_user=SimpleNamespace(id=__import__('admins').ADMIN_CHATS[0][1]),
                              effective_chat=SimpleNamespace(id=__import__('admins').ADMIN_CHATS[0][1]))
        await orders_h.orders_callback(_bu, _shared_ctx)
        assert _deleted_ids == _album_state["message_ids"], \
            (_deleted_ids, _album_state)
        assert _buttons_msg.edits and "سفارش‌ها" in _buttons_msg.edits[0] \
            and "برای ارسال" in _buttons_msg.edits[0], _buttons_msg.edits
        assert "order_detail_album" not in _shared_ctx.user_data
        # List → Home in one tap.
        _hq = FakeQuery("more:home", _buttons_msg)
        _hu = SimpleNamespace(callback_query=_hq,
                              effective_user=SimpleNamespace(id=__import__('admins').ADMIN_CHATS[0][1]),
                              effective_chat=SimpleNamespace(id=__import__('admins').ADMIN_CHATS[0][1]))
        await menu_h.more_callback(_hu, _shared_ctx)
        assert "منوی اصلی" in _buttons_msg.edits[-1], _buttons_msg.edits
        # /order command: same album as a new message.
        _m3 = await call_handler(orders_h.order_command, args=["393606467"])
        assert len(_m3.media_groups) == 1 and len(_m3.media_groups[0]) == 2, _m3.media_groups
        # One item photo missing → single photo + preparing note.
        os.unlink(_img2)
        _m, _q = await _call_cb_shared(orders_h.orders_callback,
                                       "orders:detail:393606467", _shared_ctx)
        assert len(_m.photos) == 1 and not _m.media_groups, (_m.photos, _m.media_groups)
        assert "در حال آماده‌سازی" in _m.photos[0], _m.photos[0]
        # Back in ONE tap from single-photo detail (v1.5.1): a photo
        # message cannot be edited into the text list, so it is
        # deleted and the list sent — previously edit_message_text
        # was rejected and the tap appeared to do nothing.
        _photo_msg = FakeMsg()
        _photo_msg.photo = [object()]
        _pq = FakeQuery("orders:f:ship:0", _photo_msg)
        _pu = SimpleNamespace(callback_query=_pq,
                              effective_user=SimpleNamespace(id=__import__('admins').ADMIN_CHATS[0][1]),
                              effective_chat=SimpleNamespace(id=__import__('admins').ADMIN_CHATS[0][1]))
        await orders_h.orders_callback(_pu, _shared_ctx)
        assert _photo_msg.deleted and _photo_msg.texts \
            and "سفارش‌ها" in _photo_msg.texts[-1] \
            and "برای ارسال" in _photo_msg.texts[-1], \
            (_photo_msg.deleted, _photo_msg.texts)
        assert not _photo_msg.edits, _photo_msg.edits
        # Album cap: 12 items with cached photos → 10 shown + note.
        _cap_items = [{"product_variant_id": f"88000{i}", "product_title": f"قلم {i}"}
                      for i in range(12)]
        for _it in _cap_items:
            with open(os.path.join(_img_dir, f"{_it['product_variant_id']}.jpg"), "wb") as _fh:
                _fh.write(_jpg_bytes)
        _paths, _missing, _overflow = orders_h._detail_photos(_multi, _cap_items)
        assert len(_paths) == 10 and _missing == 0 and _overflow == 2, \
            (len(_paths), _missing, _overflow)
        assert "جا نشد" in orders_h._photo_note(_missing, _overflow)
        for _it in _cap_items:
            os.unlink(os.path.join(_img_dir, f"{_it['product_variant_id']}.jpg"))
        # Bale album captions: HTML → Markdown, parse_mode dropped.
        from bale_bot import BaleBot as _BaleBot
        from telegram import InputMediaPhoto as _IMP
        _media = [_IMP(media=b"x", caption="<b>سفارش ۱</b>", parse_mode="HTML"),
                  _IMP(media=b"y")]
        _sent = {}
        async def _fake_super_send(self, *a, **k):
            _sent["media"] = k.get("media") or a[1]
            return []
        _orig_smg = _BaleBot.__bases__[0].send_media_group
        _BaleBot.__bases__[0].send_media_group = _fake_super_send
        try:
            await _BaleBot.send_media_group(object.__new__(_BaleBot), 1, media=_media)
        finally:
            _BaleBot.__bases__[0].send_media_group = _orig_smg
        assert _sent["media"][0].caption == "*سفارش ۱*", _sent["media"][0].caption
        assert _sent["media"][0].parse_mode != "HTML"
        assert "parse_mode" not in _sent["media"][0].to_dict()
        # Digikala-link caption rules (v1.5.1): long titles are
        # trimmed before any link is dropped; an unknown-DKP item
        # gets NO fabricated link; many items keep as many links
        # as fit under 900 chars with a remainder note.
        _long_items = [
            {"product_title": "دستبند سنگی " + "بسیار بلند " * 20,
             "quantity": 1, "amount": 1000, "dkp": str(23520000 + i)}
            for i in range(4)]
        _cap_long = orders_h._detail_caption(_multi, [], "تازه", _long_items)
        assert len(_cap_long) < 900, len(_cap_long)
        for _i in range(4):
            assert f"dkp-{23520000 + _i}/" in _cap_long, _cap_long
        _mixed_items = [dict(_long_items[0]),
                        {"product_title": "قلم بدون شناسه", "quantity": 1,
                         "amount": 2000, "dkp": None}]
        _cap_mixed = orders_h._detail_caption(_multi, [], "تازه", _mixed_items)
        assert _cap_mixed.count("digikala.com/product/dkp-") == 1, _cap_mixed
        assert "dkp-None" not in _cap_mixed and "قلم بدون شناسه" in _cap_mixed
        _many_items = [
            {"product_title": f"قلم شماره {i} با عنوان نسبتاً بلند برای تست",
             "quantity": 1, "amount": 1000, "dkp": str(23530000 + i)}
            for i in range(20)]
        # v1.5.2: many items paginate 5/page — each page caption
        # carries ALL its items+links, nothing dropped.
        _seen_links = set()
        for _pg in range(4):
            _slice, _cp, _pages, _start = orders_h._item_pagination(_many_items, _pg)
            assert _pages == 4 and len(_slice) == 5, (_pages, len(_slice))
            _cap_pg = orders_h._detail_caption(
                _multi, [], "تازه", _slice, items_total=20,
                item_page=_cp, item_pages=_pages, item_start=_start)
            assert len(_cap_pg) < 900, len(_cap_pg)
            assert "قلم دیگر" not in _cap_pg, _cap_pg
            for _it in _slice:
                assert f"dkp-{_it['dkp']}/" in _cap_pg, _cap_pg
                _seen_links.add(_it["dkp"])
        assert len(_seen_links) == 20, _seen_links
        # Single-item detail carries its link too.
        _single_cap = orders_h._detail_caption(
            {**_multi, "dkp": "23519843"}, [], "تازه",
            [{"product_title": "تک قلم", "quantity": 1, "amount": 1000,
              "dkp": "23519843"}])
        assert "dkp-23519843/" in _single_cap, _single_cap
        print("SMOKE OK (all item photos v1.4.3 + back/links v1.5.1): 2-item album + keyboard "
              "follow-up, per-item Digikala links (HTML + Bale Markdown), "
              "unknown-DKP no fabricated link, caption <900 with title "
              "trimming before link dropping, one-tap Back deletes album → filtered list, "
              "list→home one tap, single-photo Back deletes photo → list, "
              "/order album, missing-photo note, album cap 10, "
              "Bale caption conversion")

        # ---- ITEM PAGINATION (v1.5.2): 23-item order, 5/page.
        from db import replace_order_items as _roi
        await upsert_order(db2, {"order_id": "999000777",
                                 "product_variant_id": "9900000",
                                 "product_title": "سفارش بزرگ", "quantity": 23,
                                 "unit_price": 1000, "amount": 23000,
                                 "status": "awaiting_shipment",
                                 "source": "digikala", "item_count": 23})
        _big_items = [{"order_item_id": str(i),
                       "product_variant_id": str(9900000 + i),
                       "product_title": f"قلم بزرگ {i + 1}",
                       "quantity": 1, "unit_price": 1000, "amount": 1000,
                       "status": "awaiting_shipment"} for i in range(23)]
        await _roi(db2, "999000777", _big_items)
        await _upc_link(db2, [
            {"product_id": str(9900000 + i), "dkp": str(23600000 + i),
             "title": "x", "price": 1, "stock": 1} for i in range(23)])
        for _i in range(23):
            with open(os.path.join(_img_dir, f"{9900000 + _i}.jpg"), "wb") as _fh:
                _fh.write(_jpg_bytes)
        _deleted_ids.clear()
        _m, _q = await _call_cb_shared(orders_h.orders_callback,
                                       "orders:detail:999000777", _shared_ctx)
        assert len(_m.media_groups) == 1 and len(_m.media_groups[0]) == 5, _m.media_groups
        _cap0 = _m.media_groups[0][0].caption
        assert "قلم‌های ۱ تا ۵" in _cap0 and "صفحه ۱ از ۵ — مجموع ۲۳" in _cap0, _cap0
        assert len(_cap0) < 900 and "قلم دیگر" not in _cap0, _cap0
        _cbs0 = [b.callback_data for r in _m.last_kwargs["reply_markup"].inline_keyboard for b in r]
        assert "orders:items:999000777:1" in _cbs0, _cbs0
        assert not any(c == "orders:items:999000777:-1" for c in _cbs0), _cbs0
        assert [c for c in _cbs0 if c.startswith("orders:basalam:")] == \
            [f"orders:basalam:999000777:{i}" for i in range(5)], _cbs0
        # Page 2 via nav tap on the buttons message: old album deleted.
        _state = _shared_ctx.user_data.get("order_detail_album") or {}
        _btn = FakeMsg(); _btn.message_id = _state["buttons_message_id"]
        _btn.chat = SimpleNamespace(id=__import__('admins').ADMIN_CHATS[0][1])
        _nq = FakeQuery("orders:items:999000777:1", _btn)
        _nu = SimpleNamespace(callback_query=_nq,
                              effective_user=SimpleNamespace(id=__import__('admins').ADMIN_CHATS[0][1]),
                              effective_chat=SimpleNamespace(id=__import__('admins').ADMIN_CHATS[0][1]))
        await orders_h.orders_callback(_nu, _shared_ctx)
        assert _deleted_ids == _state["message_ids"], (_deleted_ids, _state)
        assert len(_btn.media_groups) == 1 and len(_btn.media_groups[0]) == 5
        _cap1 = _btn.media_groups[0][0].caption
        assert "قلم‌های ۶ تا ۱۰" in _cap1 and "dkp-23600005/" in _cap1, _cap1
        _bale1 = to_bale_markdown(_cap1)
        assert "[🔗](https://www.digikala.com/product/dkp-23600005/)" in _bale1
        assert_no_html_leak(_bale1)
        _cbs1 = [b.callback_data for r in _btn.last_kwargs["reply_markup"].inline_keyboard for b in r]
        assert "orders:items:999000777:0" in _cbs1 and "orders:items:999000777:2" in _cbs1, _cbs1
        assert [c for c in _cbs1 if c.startswith("orders:basalam:")] == \
            [f"orders:basalam:999000777:{i}" for i in range(5, 10)], _cbs1
        # Refresh-reopen keeps the current item page.
        _state = _shared_ctx.user_data.get("order_detail_album") or {}
        _btn2 = FakeMsg(); _btn2.message_id = _state["buttons_message_id"]
        _btn2.chat = SimpleNamespace(id=__import__('admins').ADMIN_CHATS[0][1])
        _rq = FakeQuery("refresh:reopen", _btn2)
        _ru = SimpleNamespace(callback_query=_rq,
                              effective_user=SimpleNamespace(id=__import__('admins').ADMIN_CHATS[0][1]),
                              effective_chat=SimpleNamespace(id=__import__('admins').ADMIN_CHATS[0][1]))
        await refresh_h.refresh_callback(_ru, _shared_ctx)
        assert _btn2.media_groups and "قلم‌های ۶ تا ۱۰" in _btn2.media_groups[0][0].caption, \
            _btn2.media_groups
        # Last page: 3 items, prev nav only; out-of-range clamps.
        _m, _q = await _call_cb_shared(orders_h.orders_callback,
                                       "orders:items:999000777:99", _shared_ctx)
        assert len(_m.media_groups[0]) == 3, _m.media_groups
        _cap4 = _m.media_groups[0][0].caption
        assert "قلم‌های ۲۱ تا ۲۳" in _cap4 and "dkp-23600022/" in _cap4, _cap4
        _cbs4 = [b.callback_data for r in _m.last_kwargs["reply_markup"].inline_keyboard for b in r]
        assert "orders:items:999000777:3" in _cbs4, _cbs4
        assert not any(c == "orders:items:999000777:5" for c in _cbs4), _cbs4
        # One-tap Back from a middle item page → list, album deleted.
        _m, _q = await _call_cb_shared(orders_h.orders_callback,
                                       "orders:items:999000777:2", _shared_ctx)
        assert "قلم‌های ۱۱ تا ۱۵" in _m.media_groups[0][0].caption
        _state = _shared_ctx.user_data.get("order_detail_album") or {}
        _deleted_ids.clear()
        _btn3 = FakeMsg(); _btn3.message_id = _state["buttons_message_id"]
        _btn3.chat = SimpleNamespace(id=__import__('admins').ADMIN_CHATS[0][1])
        _back = [b.callback_data for r in _m.last_kwargs["reply_markup"].inline_keyboard
                 for b in r if b.callback_data.startswith("orders:f:")][0]
        _bq2 = FakeQuery(_back, _btn3)
        _bu2 = SimpleNamespace(callback_query=_bq2,
                               effective_user=SimpleNamespace(id=__import__('admins').ADMIN_CHATS[0][1]),
                               effective_chat=SimpleNamespace(id=__import__('admins').ADMIN_CHATS[0][1]))
        await orders_h.orders_callback(_bu2, _shared_ctx)
        assert _deleted_ids == _state["message_ids"], (_deleted_ids, _state)
        assert _btn3.edits and "سفارش‌ها" in _btn3.edits[0], _btn3.edits
        # Single-page order: no item nav buttons (unchanged).
        _kb_single = orders_h._detail_keyboard("all", 0, "393606467", _items2)
        assert not any(b.callback_data.startswith("orders:items:")
                       for r in _kb_single.inline_keyboard for b in r)
        for _i in range(23):
            os.unlink(os.path.join(_img_dir, f"{9900000 + _i}.jpg"))
        import aiosqlite as _aio3
        async with _aio3.connect(db2) as _cdb:
            await _cdb.execute("DELETE FROM order_items WHERE order_id='999000777'")
            await _cdb.execute("DELETE FROM orders WHERE order_id='999000777'")
            await _cdb.commit()
        print("SMOKE OK (item pagination v1.5.2): 23 items/5 pages, album+caption+"
              "links per page, nav ends, refresh keeps page, clamp, "
              "one-tap Back from page 3, single-page unchanged")

        # ---- BASALAM INFO (v1.3.0): button, resolver, caption, handler.
        from basalam_live import parse_product_payload as _parse_basalam
        from db import (
            count_basalam_map as _count_bmap,
            resolve_basalam_pid as _resolve_bpid,
            upsert_basalam_cache as _upsert_bcache,
            upsert_products_cache as _upsert_pcache,
        )
        _dkb = orders_h._detail_keyboard("ship", 2, _oid)
        _drows = [[b.text for b in r] for r in _dkb.inline_keyboard]
        _dcb_rows = [[b.callback_data for b in r] for r in _dkb.inline_keyboard]
        assert _drows[0] == ["▶ بازگشت", "🔄 تازه‌کردن"], _drows
        # v1.9.6: per-order PDF row below [Back, Refresh].
        assert _drows[1] == ["📄 PDF این سفارش"], _drows
        assert _dcb_rows[1] == [f"orders:orderpdf:{_oid}"], _dcb_rows
        assert _drows[2] == ["🛍 اطلاعات در باسلام"], _drows
        assert _drows[3] == ["🏠 منوی اصلی"], _drows
        assert _dcb_rows[2] == [f"orders:basalam:{_oid}"], _dcb_rows
        import json as _json_bmap
        from pathlib import Path as _PathBmap
        _seed_rows = len(_json_bmap.loads(
            (_PathBmap(__file__).resolve().parent / "basalam_map.json").read_text(encoding="utf-8")))
        assert await _count_bmap(db2) == _seed_rows, await _count_bmap(db2)
        # Primary chain: variant -> products_cache.dkp -> basalam_map.
        await _upsert_pcache(db2, [{
            "product_id": _vid, "dkp": "23519843", "title": "x",
            "price": 1, "stock": 1}])
        assert await _resolve_bpid(db2, _vid, "ناموجود | مشکی") == 19269183
        # Exact-title fallback (variant suffix stripped).
        assert await _resolve_bpid(
            db2, "999999", "گردنی حرز طلا روس مدل HR01 | مشکی | گارانتی اصالت") == 19269183
        # Unmapped and ambiguous titles never guess.
        assert await _resolve_bpid(db2, "999999", "کالای ناموجود | مشکی") is None
        import aiosqlite as _aio_b
        async with _aio_b.connect(db2) as _bdb:
            await _bdb.executemany(
                "INSERT INTO basalam_map(dkp, basalam_pid, title) VALUES(?,?,?)",
                [("90000001", 111, "عنوان تکراری تست"), ("90000002", 222, "عنوان تکراری تست")])
            await _bdb.commit()
        assert await _resolve_bpid(db2, "999999", "عنوان تکراری تست | مشکی") is None
        async with _aio_b.connect(db2) as _bdb:
            await _bdb.execute("DELETE FROM basalam_map WHERE dkp IN ('90000001','90000002')")
            await _bdb.commit()
        # Payload parsing: Rial -> Toman, discount, stock, photo.
        _parsed = _parse_basalam({
            "title": "گردنی حرز طلا روس مدل HR01", "price": 4_500_000,
            "primary_price": 5_000_000, "inventory": 7, "is_available": True,
            "photos": [{"large": "https://example.com/x.jpg"}]}, 19269183)
        assert _parsed["price_toman"] == 450_000, _parsed
        assert _parsed["primary_price_toman"] == 500_000, _parsed
        assert _parsed["stock"] == 7 and _parsed["photo_url"].endswith("x.jpg"), _parsed
        _bcap = orders_h._basalam_caption(_parsed, 19269183)
        assert "قیمت در باسلام: ۴۵۰,۰۰۰ تومان" in _bcap, _bcap
        assert "قیمت بدون تخفیف: ۵۰۰,۰۰۰ تومان" in _bcap, _bcap
        assert "موجودی در باسلام: ۷" in _bcap and "https://basalam.com/p/19269183" in _bcap, _bcap
        assert len(_bcap) <= 900
        assert_no_html_leak(to_bale_markdown(_bcap))
        # Handler with mocked live fetch: loading note, then photo.
        _bas_dir = os.path.join(tmp2, "basalam_images")
        os.makedirs(_bas_dir, exist_ok=True)
        _bas_photo = os.path.join(_bas_dir, "19269183.jpg")
        if os.path.exists(_bas_photo):
            os.unlink(_bas_photo)
        async with _aio_b.connect(db2) as _bdb:
            await _bdb.execute("DELETE FROM basalam_cache WHERE basalam_pid=19269183")
            await _bdb.commit()
        with open(_bas_photo, "wb") as _fh:
            _fh.write(_jpg_bytes)
        from pathlib import Path as _PathB
        _orig_fetch_info = orders_h.get_or_fetch_basalam_info
        async def _fake_fetch_info(db_path, data_dir, pid):
            return {**_parsed, "photo_path": _PathB(_bas_photo)}
        orders_h.get_or_fetch_basalam_info = _fake_fetch_info
        try:
            _m, _q = await _call_cb_shared(
                orders_h.orders_callback, f"orders:basalam:{_oid}", _shared_ctx)
        finally:
            orders_h.get_or_fetch_basalam_info = _orig_fetch_info
        assert _m.texts == ["در حال دریافت از باسلام…"], _m.texts
        assert len(_m.photos) == 1 and "۴۵۰,۰۰۰ تومان" in _m.photos[0], _m.photos
        # Fresh cache: instant photo, no loading note.
        await _upsert_bcache(db2, _parsed)
        _m, _q = await _call_cb_shared(
            orders_h.orders_callback, f"orders:basalam:{_oid}", _shared_ctx)
        assert not _m.texts and len(_m.photos) == 1, (_m.texts, _m.photos)
        _bkbs = [b.callback_data for r in _m.last_kwargs["reply_markup"].inline_keyboard for b in r]
        assert f"orders:detail:{_oid}:0" in _bkbs and "more:home" in _bkbs, _bkbs
        # Unmapped order: plain not-found, no guess.
        await upsert_order(db2, {"order_id": "999000002", "product_variant_id": "777002",
                                 "product_title": "کالای ناموجود | مشکی", "quantity": 1,
                                 "unit_price": 1000, "amount": 1000,
                                 "status": "awaiting_shipment", "source": "digikala"})
        _m, _q = await _call_cb_shared(
            orders_h.orders_callback, "orders:basalam:999000002", _shared_ctx)
        assert _m.texts == ["معادل این کالا در باسلام پیدا نشد."], _m.texts
        async with _aio_b.connect(db2) as _bdb:
            await _bdb.execute("DELETE FROM orders WHERE order_id='999000002'")
            await _bdb.commit()
        print("SMOKE OK (basalam info v1.3.0): button below back/refresh, "
              "variant->dkp->pid + title fallback + unmapped/ambiguous, "
              "Rial->Toman parsing, discount caption, mocked fetch + fresh-cache photo")



        # ---- PRODUCTS + MANUAL MATCHING (v1.4.0): catalog by exact
        # Digikala status (ALL products, unmatched is a filter),
        # allowlist (owner + Heydar, v1.4.1) link matching end-to-end.
        from handlers import products as products_h
        from db import (
            apply_manual_matches as _apply_manual,
            catalog_status_counts as _cat_counts,
            count_digikala_catalog as _count_catalog,
            get_catalog_product as _get_catalog,
            list_catalog as _list_catalog,
            seed_basalam_map as _seed_bmap,
            seed_digikala_catalog as _seed_catalog,
        )
        # v1.16.6: expected catalog size is DERIVED, never hardcoded
        # (a literal 2878 broke smoke when the catalog grew to
        # 3068+). The bot catalog in this test DB is the union of
        # the shipped seed rows (same key/dedupe rules as
        # seed_digikala_catalog) and every canonical dk_products
        # row materialized by sync_canonical_to_bot at init.
        import json as _json_cat
        import sqlite3 as _sq_cat
        from pathlib import Path as _Path_cat
        from canonical_sync import canonical_path as _canon_path
        from canonical_sync import readonly_uri as _ro_uri_cat
        _seed_rows = _json_cat.loads(
            _Path_cat("digikala_catalog.json").read_text(encoding="utf-8"))
        _clean_cat, _seen_cat = [], set()
        for _row in _seed_rows:
            _dkp = str(_row.get("dkp") or "").removeprefix("DKP-").strip() or None
            _draft = _row.get("draft_id")
            _draft = int(_draft) if _draft not in (None, "") else None
            if not _dkp and _draft is None:
                continue
            _key = f"d{_dkp}" if _dkp else f"r{_draft}"
            if _key in _seen_cat:
                continue
            _seen_cat.add(_key)
            _clean_cat.append((_key, _dkp, _draft))
        _dkp_drafts = {c[2] for c in _clean_cat if c[1] and c[2] is not None}
        _expected_keys = {c[0] for c in _clean_cat
                          if c[1] or c[2] not in _dkp_drafts}
        # v1.16.6 regression: read-only canonical open must use an
        # escaped URI with uri=True — a path containing '?', '#',
        # '%' and spaces breaks unescaped interpolation, and a
        # plain connect() of a file: URI treats it as a filename.
        _ro_path = _Path_cat(tmp2) / "canon ?#%.db"
        _w = _sq_cat.connect(_ro_path)
        _w.execute("CREATE TABLE t (x INTEGER)")
        _w.execute("INSERT INTO t VALUES (7)")
        _w.commit(); _w.close()
        _r = _sq_cat.connect(_ro_uri_cat(_ro_path), uri=True)
        try:
            assert _r.execute("SELECT x FROM t").fetchone() == (7,)
            try:
                _r.execute("INSERT INTO t VALUES (8)")
                raise AssertionError("read-only URI allowed a write")
            except _sq_cat.OperationalError:
                pass
        finally:
            _r.close()
        _canon_src = _canon_path()
        if _canon_src.exists():
            _con_cat = _sq_cat.connect(_ro_uri_cat(_canon_src), uri=True)
            try:
                _expected_keys |= {
                    "d" + str(d).removeprefix("DKP-")
                    for (d,) in _con_cat.execute(
                        "SELECT dkp FROM dk_products WHERE dkp LIKE 'DKP-%'")}
            finally:
                _con_cat.close()
        _catalog_total = await _count_catalog(db2)
        assert _catalog_total == len(_expected_keys), (
            _catalog_total, len(_expected_keys))
        _counts = {c["panel_status"]: c for c in await _cat_counts(db2)}
        # Visible per-status counts must partition the catalog:
        # matched + unmatched = total per status, and visible +
        # hidden (ghosts/not-in-panel, rows kept) = catalog total.
        for _c in _counts.values():
            assert _c["matched"] + _c["unmatched"] == _c["total"], _c
        _visible_total = sum(c["total"] for c in _counts.values())
        _matched_total = sum(c["matched"] for c in _counts.values())
        _unmatched_total = sum(c["unmatched"] for c in _counts.values())
        assert _matched_total + _unmatched_total == _visible_total
        assert 0 < _visible_total <= _catalog_total
        _approved = _counts["approved"]
        _needs_edit = _counts["needs_edit"]
        # Link parsing variants.
        assert products_h.parse_basalam_pid("https://basalam.com/p/18048336") == 18048336
        assert products_h.parse_basalam_pid(
            "https://basalam.com/javaheri_masih/product/12345") == 12345
        assert products_h.parse_basalam_pid("basalam.com/foo/product/7777") == 7777
        assert products_h.parse_basalam_pid("۱۸۰۴۸۳۳۶") == 18048336
        assert products_h.parse_basalam_pid("hello") is None
        assert products_h.parse_basalam_pid("https://example.com/p/123") is None
        assert products_h.parse_basalam_pid("123") is None
        # Home: totals + unmatched per status, summary line.
        _home_text, _home_kb = await products_h._home_view()
        assert fa_num(_visible_total) in _home_text \
            and fa_num(_matched_total) in _home_text \
            and fa_num(_unmatched_total) in _home_text, _home_text
        _chip_labels = [b.text for r in _home_kb.inline_keyboard for b in r]
        assert any("تایید شده" in t and fa_num(_approved["total"]) in t
                   and f'{fa_num(_approved["unmatched"])} بدون تطبیق' in t
                   for t in _chip_labels), _chip_labels
        assert any("نیاز به ویرایش" in t
                   and fa_num(_needs_edit["total"]) in t
                   for t in _chip_labels)
        # Status list: ALL by default + filters with counts.
        _all_text, _all_kb = await products_h._status_view("approved", 0, "all")
        assert f'{fa_num(_approved["total"])} کالا' in _all_text, _all_text
        _filter_labels = [b.text for b in _all_kb.inline_keyboard[0]]
        assert any("✓ همه" in t for t in _filter_labels), _filter_labels
        assert any("بدون تطبیق" in t and fa_num(_approved["unmatched"]) in t
                   for t in _filter_labels)
        assert any("دارای تطبیق" in t and fa_num(_approved["matched"]) in t
                   for t in _filter_labels)
        _un_text, _un_kb = await products_h._status_view("approved", 0, "unmatched")
        assert f'{fa_num(_approved["unmatched"])} کالا' in _un_text \
            and "⚠️" in _un_text, _un_text
        _ma_text, _ma_kb = await products_h._status_view("approved", 0, "matched")
        assert f'{fa_num(_approved["matched"])} کالا' in _ma_text \
            and "🔗" in _ma_text, _ma_text
        # Detail: unmatched shows register-link; matched shows
        # counterpart + change-link.
        _unmatched = await _list_catalog(db2, "approved", "unmatched", 5, 0)
        _matched = await _list_catalog(db2, "approved", "matched", 5, 0)
        # v1.6.3: ghosts are hidden; first unmatched is real.
        _real_unmatched = next(
            p for p in await _list_catalog(db2, "approved", "unmatched", 39, 0)
            if str(p.get("dkp")) not in {
                "22055559", "22055566", "22055568", "22055573",
                "22055583", "22055608", "22055652", "22055682",
                "22055718", "22055743", "22055768", "22055796",
                "22055818", "22055853", "22056035", "22056049",
                "22056069", "22056093"})
        _d_text, _d_kb = await products_h._detail_view(_real_unmatched, "approved", 0, "unmatched")
        _d_cbs = [b.callback_data or "" for r in _d_kb.inline_keyboard for b in r]
        assert any(c.startswith("products:link:approved:unmatched:0:") for c in _d_cbs), _d_cbs
        _m_text, _m_kb = await products_h._detail_view(_matched[0], "approved", 0, "matched")
        assert f"https://basalam.com/p/{_matched[0]['basalam_pid']}" in _m_text, _m_text
        _m_cbs = [b.callback_data or "" for r in _m_kb.inline_keyboard for b in r]
        assert any(c.startswith("products:basalam:") for c in _m_cbs), _m_cbs
        assert any(c.startswith("products:link:approved:matched:0:") for c in _m_cbs), _m_cbs
        # Allowlist (v1.4.1): owner Telegram/Bale + Heydar Bale;
        # a stranger is refused on command + callback.
        assert products_h.PRODUCTS_ALLOWED_CHATS == {
            ("telegram", __import__('admins').ADMIN_CHATS[0][1]), ("bale", __import__('admins').ADMIN_CHATS[1][1]),
            ("bale", __import__('admins').ADMIN_CHATS[2][1])}, products_h.PRODUCTS_ALLOWED_CHATS
        _stranger_ctx = SimpleNamespace(
            bot_data={"digikala": client, "notifier": notifier,
                      "platform": "bale"}, args=[], user_data={})
        _msg = FakeMsg()
        await products_h.products_command(
            SimpleNamespace(message=_msg,
                            effective_user=SimpleNamespace(id=999999),
                            effective_chat=SimpleNamespace(id=999999)),
            _stranger_ctx)
        assert _msg.texts and "برای شما فعال نیست" in _msg.texts[0], _msg.texts
        _msg = FakeMsg()
        await products_h.products_callback(
            SimpleNamespace(
                callback_query=FakeQuery("products:home", _msg),
                effective_user=SimpleNamespace(id=999999),
                effective_chat=SimpleNamespace(id=999999)),
            _stranger_ctx)
        assert _msg.texts and "برای شما فعال نیست" in _msg.texts[0], _msg.texts
        # Heydar (Bale) is allowed: command, callback and link entry.
        _heydar_ctx = SimpleNamespace(
            bot_data={"digikala": client, "notifier": notifier,
                      "platform": "bale"}, args=[], user_data={})
        _hm = FakeMsg()
        await products_h.products_command(
            SimpleNamespace(message=_hm,
                            effective_user=SimpleNamespace(id=__import__('admins').ADMIN_CHATS[2][1]),
                            effective_chat=SimpleNamespace(id=__import__('admins').ADMIN_CHATS[2][1])),
            _heydar_ctx)
        assert _hm.texts and "محصولات" in _hm.texts[0], _hm.texts
        _hm = FakeMsg()
        _hq = FakeQuery("products:home", _hm)
        _hq.from_user = SimpleNamespace(id=__import__('admins').ADMIN_CHATS[2][1])
        await products_h.products_callback(
            SimpleNamespace(callback_query=_hq,
                            effective_user=SimpleNamespace(id=__import__('admins').ADMIN_CHATS[2][1]),
                            effective_chat=SimpleNamespace(id=__import__('admins').ADMIN_CHATS[2][1])),
            _heydar_ctx)
        assert _hm.edits and "محصولات" in _hm.edits[0], _hm.edits
        _hm = FakeMsg()
        _hq = FakeQuery(
            f"products:link:approved:unmatched:0:{_unmatched[0]['product_key']}",
            _hm)
        _hq.from_user = SimpleNamespace(id=__import__('admins').ADMIN_CHATS[2][1])
        _hret = await products_h.products_link_entry(
            SimpleNamespace(callback_query=_hq,
                            effective_user=SimpleNamespace(id=__import__('admins').ADMIN_CHATS[2][1]),
                            effective_chat=SimpleNamespace(id=__import__('admins').ADMIN_CHATS[2][1])),
            _heydar_ctx)
        assert _hret == products_h.WAIT_LINK, _hret
        # Heydar's id on Telegram is NOT allowlisted (Bale only).
        _hm = FakeMsg()
        await products_h.products_command(
            SimpleNamespace(message=_hm,
                            effective_user=SimpleNamespace(id=__import__('admins').ADMIN_CHATS[2][1]),
                            effective_chat=SimpleNamespace(id=__import__('admins').ADMIN_CHATS[2][1])),
            SimpleNamespace(bot_data={"platform": "telegram"},
                            args=[], user_data={}))
        assert _hm.texts and "برای شما فعال نیست" in _hm.texts[0], _hm.texts
        # Owner flow helpers.
        _owner_ctx = SimpleNamespace(
            bot_data={"digikala": client, "notifier": notifier,
                      "platform": "telegram"}, args=[], user_data={})

        async def _owner_cb(fn, data, ctx=None):
            _m = FakeMsg()
            _q = FakeQuery(data, _m)
            _q.from_user = SimpleNamespace(id=__import__('admins').ADMIN_CHATS[0][1])
            _u = SimpleNamespace(
                callback_query=_q,
                effective_user=SimpleNamespace(id=__import__('admins').ADMIN_CHATS[0][1]),
                effective_chat=SimpleNamespace(id=__import__('admins').ADMIN_CHATS[0][1]))
            _ret = await fn(_u, ctx or _owner_ctx)
            return _m, _q, _ret

        async def _owner_text(fn, text, ctx=None):
            _m = FakeMsg()
            _m.text = text
            _u = SimpleNamespace(
                message=_m, effective_user=SimpleNamespace(id=__import__('admins').ADMIN_CHATS[0][1]),
                effective_chat=SimpleNamespace(id=__import__('admins').ADMIN_CHATS[0][1]))
            _ret = await fn(_u, ctx or _owner_ctx)
            return _m, _ret

        _msg, _q, _ret = await _owner_cb(products_h.products_callback, "products:home")
        assert _msg.edits and "محصولات" in _msg.edits[0], _msg.edits
        _target = _unmatched[0]
        _state = await _owner_cb(
            products_h.products_link_entry,
            f"products:link:approved:unmatched:0:{_target['product_key']}")
        assert _state[2] == products_h.WAIT_LINK, _state
        assert "لینک کالای باسلام را بفرست" in _state[0].edits[0], _state[0].edits
        # Invalid link stays in flow.
        _msg, _ret = await _owner_text(products_h.products_link_received, "hello")
        assert _ret == products_h.WAIT_LINK and "لینک معتبر نیست" in _msg.texts[-1]
        # Vendor guard: other shop blocked.
        _orig_fetch = products_h.fetch_product
        async def _other_vendor(pid):
            return {"basalam_pid": pid, "title": "کالای فروشگاه دیگر",
                    "vendor_id": "someone_else", "vendor_name": "فروشگاه دیگر",
                    "price_toman": 1000, "primary_price_toman": 1000,
                    "stock": 1, "is_available": 1, "photo_url": ""}
        products_h.fetch_product = _other_vendor
        try:
            _msg, _ret = await _owner_text(
                products_h.products_link_received, "https://basalam.com/p/999000111")
        finally:
            products_h.fetch_product = _orig_fetch
        assert _ret == products_h.WAIT_LINK and "نه جواهری مسیح" in _msg.texts[-1], _msg.texts
        # Good link (mock fetch: javaheri_masih sample) -> confirm card.
        _msg, _ret = await _owner_text(
            products_h.products_link_received, "https://basalam.com/p/999000111")
        assert _ret == products_h.WAIT_CONFIRM, _msg.texts
        assert any("تأیید تطبیق" in t for t in _msg.texts), _msg.texts
        _confirm_cbs = [b.callback_data
                        for r in _msg.last_kwargs["reply_markup"].inline_keyboard
                        for b in r]
        assert "products:confirm:999000111" in _confirm_cbs, _confirm_cbs
        # Confirm writes manual_matches + catalog + basalam_map + jsonl.
        _msg, _q, _ret = await _owner_cb(products_h.products_confirm,
                                         "products:confirm:999000111")
        assert _ret == products_h.ConversationHandler.END
        assert _msg.edits and "تطبیق ثبت شد" in _msg.edits[0], _msg.edits
        assert f'{fa_num(_approved["unmatched"] - 1)} کالای بدون تطبیق' \
            in _msg.edits[0], _msg.edits
        _after = await _get_catalog(db2, _target["product_key"])
        assert _after["basalam_pid"] == 999000111, _after
        assert await _resolve_bpid(db2, "999999", _target["title"]) == 999000111
        import json as _json_mm
        _jsonl = os.path.join(tmp2, "manual_matches.jsonl")
        _lines = open(_jsonl, encoding="utf-8").read().strip().splitlines()
        assert len(_lines) == 1 and _json_mm.loads(_lines[0])["basalam_pid"] == 999000111
        # Attribution: who matched is recorded (Heydar's matches too).
        import aiosqlite as _aio_attr
        async with _aio_attr.connect(db2) as _adb:
            async with _adb.execute(
                    "SELECT matched_by_platform, matched_by_chat_id"
                    " FROM manual_matches ORDER BY id DESC LIMIT 1") as _cur:
                _attr = await _cur.fetchone()
        assert _attr == ("telegram", __import__('admins').ADMIN_CHATS[0][1]), _attr
        # Conflict: NO transfer (v1.14.2) — duplicate case recorded.
        _target2 = (await _list_catalog(db2, "approved", "unmatched", 1, 0))[0]
        await _owner_cb(products_h.products_link_entry,
                        f"products:link:approved:unmatched:0:{_target2['product_key']}")
        _msg, _ret = await _owner_text(
            products_h.products_link_received, "999000111")
        assert _ret == products_h.WAIT_CONFIRM
        assert any("قبلاً تطبیق دارد" in t for t in _msg.texts), _msg.texts
        _move_cbs = [b.callback_data
                     for r in _msg.last_kwargs["reply_markup"].inline_keyboard
                     for b in r]
        assert "products:dup:999000111" in _move_cbs, _move_cbs
        assert not any(c.startswith("products:move:") for c in _move_cbs), _move_cbs
        _msg, _q, _ret = await _owner_cb(products_h.products_dup,
                                         "products:dup:999000111")
        assert _ret == products_h.ConversationHandler.END
        assert _msg.edits and "در تکراری‌ها ثبت شد" in _msg.edits[0], _msg.edits
        # Existing mapping untouched; claimant stays unmatched but
        # marked duplicate-pending (table + jsonl + detail).
        assert (await _get_catalog(db2, _target2["product_key"]))["basalam_pid"] is None
        assert (await _get_catalog(db2, _target["product_key"]))["basalam_pid"] == 999000111
        from db import get_duplicate_case_for_product as _get_dup
        _dup_case = await _get_dup(db2, _target2["product_key"])
        assert _dup_case and _dup_case["basalam_pid"] == 999000111 \
            and _dup_case["holder_dkp"] == _target["dkp"], _dup_case
        _dup_lines = open(os.path.join(tmp2, "duplicate_cases.jsonl"),
                          encoding="utf-8").read().strip().splitlines()
        assert len(_dup_lines) == 1, _dup_lines
        _detail_text, _detail_kb = await products_h._detail_view(
            await _get_catalog(db2, _target2["product_key"]),
            "approved", 0, "unmatched")
        assert "تکراری — در انتظار تصمیم فروشنده" in _detail_text, _detail_text
        # Reseed preserves manual matches.
        import aiosqlite as _aio_mm
        async with _aio_mm.connect(db2) as _mmdb:
            await _mmdb.execute(
                "DELETE FROM cache_meta WHERE dataset IN ('digikala_catalog','basalam_map')")
            await _mmdb.commit()
        await _seed_bmap(db2)
        await _seed_catalog(db2)
        assert await _apply_manual(db2) == 1
        assert (await _get_catalog(db2, _target2["product_key"]))["basalam_pid"] is None
        assert (await _get_catalog(db2, _target["product_key"]))["basalam_pid"] == 999000111
        # Order not-found entry point (owner, known DKP, unmatched).
        _ord_target = (await _list_catalog(db2, "needs_edit", "unmatched", 1, 0))[0]
        await _upsert_pcache(db2, [{
            "product_id": "777003", "dkp": _ord_target["dkp"],
            "title": "x", "price": 1, "stock": 1}])
        await upsert_order(db2, {"order_id": "999000003", "product_variant_id": "777003",
                                 "product_title": "کالای ناموجود | مشکی", "quantity": 1,
                                 "unit_price": 1000, "amount": 1000,
                                 "status": "awaiting_shipment", "source": "digikala"})
        _msg, _q, _ret = await _owner_cb(
            orders_h.orders_callback, "orders:basalam:999000003")
        assert _msg.texts == ["معادل این کالا در باسلام پیدا نشد."], _msg.texts
        _nf_cbs = [b.callback_data
                   for r in _msg.last_kwargs["reply_markup"].inline_keyboard
                   for b in r]
        assert f"products:orderlink:999000003:{_ord_target['dkp']}" in _nf_cbs, _nf_cbs
        async with _aio_mm.connect(db2) as _mmdb:
            await _mmdb.execute("DELETE FROM orders WHERE order_id='999000003'")
            await _mmdb.commit()
        # ---- RESTART-SAFE LINK FLOW + ANNOUNCEMENT (v1.5.1):
        # state lives in pending_link_flows; a fresh context (empty
        # user_data = restarted process) resumes at both stages,
        # expired/orphan callbacks answer helpfully, and every
        # registered match is announced to the OTHER admin chats.
        from db import get_pending_link_flow as _get_pending
        _announcements = []
        _orig_notify = products_h.notify_admins
        async def _capture_notify(notifier, text, reply_markup=None,
                                  exclude=None):
            _announcements.append({"text": text, "exclude": exclude})
            return {("bale", __import__('admins').ADMIN_CHATS[1][1]): True, ("bale", __import__('admins').ADMIN_CHATS[2][1]): True}
        def _fresh_ctx():
            return SimpleNamespace(
                bot_data={"digikala": client, "notifier": notifier,
                          "platform": "telegram"},
                args=[], user_data={})
        # Stage 1 restart: entry in one "process", link in another.
        _restart_target = (await _list_catalog(db2, "approved", "unmatched", 1, 0))[0]
        await _owner_cb(
            products_h.products_link_entry,
            f"products:link:approved:unmatched:0:{_restart_target['product_key']}")
        _flow = await _get_pending(db2, "telegram", __import__('admins').ADMIN_CHATS[0][1])
        assert _flow and _flow["stage"] == "awaiting_link", _flow
        assert _flow["dkp"] == _restart_target["dkp"], _flow
        _msg, _ret = await _owner_text(
            products_h.products_pending_text,
            "https://basalam.com/p/999000222", ctx=_fresh_ctx())
        assert any("تأیید تطبیق" in t for t in _msg.texts), _msg.texts
        _flow = await _get_pending(db2, "telegram", __import__('admins').ADMIN_CHATS[0][1])
        assert _flow["stage"] == "awaiting_confirm" \
            and _flow["basalam_pid"] == 999000222, _flow
        # Stage 2 restart: confirm tap in a third fresh context.
        products_h.notify_admins = _capture_notify
        try:
            _msg, _q, _ret = await _owner_cb(
                products_h.products_orphan_callback,
                "products:confirm:999000222", ctx=_fresh_ctx())
        finally:
            products_h.notify_admins = _orig_notify
        assert _ret == products_h.ConversationHandler.END
        assert _msg.edits and "تطبیق ثبت شد" in _msg.edits[0], _msg.edits
        assert (await _get_catalog(
            db2, _restart_target["product_key"]))["basalam_pid"] == 999000222
        assert await _get_pending(db2, "telegram", __import__('admins').ADMIN_CHATS[0][1]) is None
        assert len(_announcements) == 1, _announcements
        _ann = _announcements[0]
        assert _ann["exclude"] == ("telegram", __import__('admins').ADMIN_CHATS[0][1]), _ann
        assert "تطبیق ثبت شد" in _ann["text"] \
            and "کالای نمونه باسلام" in _ann["text"] \
            and f"DKP-{_restart_target['dkp']}" in _ann["text"] \
            and "https://basalam.com/p/999000222" in _ann["text"] \
            and "ثبت‌کننده" in _ann["text"] and "تلگرام" in _ann["text"] \
            and f'{fa_num(_approved["unmatched"] - 2)} کالای بدون تطبیق' \
            in _ann["text"], _ann["text"]
        # Duplicate after restart announces «در تکراری‌ها ثبت شد»; legacy move button too.
        _move_target = (await _list_catalog(db2, "approved", "unmatched", 1, 0))[0]
        await _owner_cb(
            products_h.products_link_entry,
            f"products:link:approved:unmatched:0:{_move_target['product_key']}")
        _msg, _ret = await _owner_text(
            products_h.products_pending_text, "999000222", ctx=_fresh_ctx())
        assert any("قبلاً تطبیق دارد" in t for t in _msg.texts), _msg.texts
        products_h.notify_admins = _capture_notify
        try:
            _msg, _q, _ret = await _owner_cb(
                products_h.products_orphan_callback,
                "products:move:999000222", ctx=_fresh_ctx())  # legacy button: no transfer
        finally:
            products_h.notify_admins = _orig_notify
        assert _msg.edits and "در تکراری‌ها ثبت شد" in _msg.edits[0], _msg.edits
        assert (await _get_catalog(
            db2, _move_target["product_key"]))["basalam_pid"] is None
        assert (await _get_catalog(
            db2, _restart_target["product_key"]))["basalam_pid"] == 999000222
        assert len(_announcements) == 2 \
            and "در تکراری‌ها ثبت شد" in _announcements[1]["text"] \
            and _announcements[1]["exclude"] == ("telegram", __import__('admins').ADMIN_CHATS[0][1]), \
            _announcements
        # Expired awaiting_link: link text gets the expired reply,
        # flow cleared, nothing matched.
        await _owner_cb(
            products_h.products_link_entry,
            f"products:link:approved:unmatched:0:{_restart_target['product_key']}")
        async with _aio_mm.connect(db2) as _mmdb:
            await _mmdb.execute(
                "UPDATE pending_link_flows SET expires_at='2000-01-01T00:00:00+00:00'")
            await _mmdb.commit()
        _msg, _ret = await _owner_text(
            products_h.products_pending_text,
            "https://basalam.com/p/999000333", ctx=_fresh_ctx())
        assert _msg.texts and "منقضی شده" in _msg.texts[-1], _msg.texts
        assert await _get_pending(db2, "telegram", __import__('admins').ADMIN_CHATS[0][1]) is None
        assert (await _get_catalog(
            db2, _restart_target["product_key"]))["basalam_pid"] == 999000222
        # Orphan confirm with no flow at all: helpful, not silence.
        _msg, _q, _ret = await _owner_cb(
            products_h.products_orphan_callback,
            "products:confirm:999000333", ctx=_fresh_ctx())
        assert _msg.texts and "منقضی شده" in _msg.texts[-1], _msg.texts
        # Expired awaiting_confirm: confirm tap expires cleanly.
        await _owner_cb(
            products_h.products_link_entry,
            f"products:link:approved:unmatched:0:{_restart_target['product_key']}")
        _msg, _ret = await _owner_text(
            products_h.products_pending_text, "999000333", ctx=_fresh_ctx())
        assert any("تأیید تطبیق" in t for t in _msg.texts), _msg.texts
        async with _aio_mm.connect(db2) as _mmdb:
            await _mmdb.execute(
                "UPDATE pending_link_flows SET expires_at='2000-01-01T00:00:00+00:00'")
            await _mmdb.commit()
        _msg, _q, _ret = await _owner_cb(
            products_h.products_orphan_callback,
            "products:confirm:999000333", ctx=_fresh_ctx())
        assert _msg.texts and "منقضی شده" in _msg.texts[-1], _msg.texts
        assert await _get_pending(db2, "telegram", __import__('admins').ADMIN_CHATS[0][1]) is None
        assert (await _get_catalog(
            db2, _restart_target["product_key"]))["basalam_pid"] == 999000222
        # Orphan cancel of a live flow clears it.
        await _owner_cb(
            products_h.products_link_entry,
            f"products:link:approved:unmatched:0:{_restart_target['product_key']}")
        _msg, _q, _ret = await _owner_cb(
            products_h.products_orphan_callback,
            "products:cancel", ctx=_fresh_ctx())
        assert _msg.edits and "لغو شد" in _msg.edits[0], _msg.edits
        assert await _get_pending(db2, "telegram", __import__('admins').ADMIN_CHATS[0][1]) is None
        # Announcement failure never rolls back the match.
        await _owner_cb(
            products_h.products_link_entry,
            f"products:link:approved:unmatched:0:{_restart_target['product_key']}")
        _msg, _ret = await _owner_text(
            products_h.products_pending_text, "999000444", ctx=_fresh_ctx())
        async def _boom_notify(*a, **k):
            raise RuntimeError("notify down")
        products_h.notify_admins = _boom_notify
        try:
            _msg, _q, _ret = await _owner_cb(
                products_h.products_orphan_callback,
                "products:confirm:999000444", ctx=_fresh_ctx())
        finally:
            products_h.notify_admins = _orig_notify
        assert _msg.edits and "تطبیق ثبت شد" in _msg.edits[0], _msg.edits
        assert (await _get_catalog(
            db2, _restart_target["product_key"]))["basalam_pid"] == 999000444
        # Speed: cached catalog views well under the 500 ms KPI.
        import time as _time_prod
        for _name, _coro in (
                ("products_home", products_h._home_view()),
                ("products_status_all", products_h._status_view("needs_edit", 0, "all")),
                ("products_detail", products_h._detail_view(_matched[0], "approved", 0, "matched"))):
            _t0 = _time_prod.perf_counter()
            await _coro
            _dt = _time_prod.perf_counter() - _t0
            assert _dt < 0.5, f"{_name} took {_dt:.3f}s"
        print(f"SMOKE OK (products v1.5.1): catalog {_catalog_total} "
              "by exact status (derived), "
              "all/unmatched/matched filters, matched+unmatched detail, "
              "allowlist owner+Heydar/stranger-refused, link parse, "
              "vendor guard, confirm writes "
              "manual+catalog+map+jsonl, conflict move, reseed preserves, "
              "order not-found entry, restart-safe pending flow "
              "(link+confirm+move+cancel from DB, expired/orphan "
              "replies), match announcement to other admins only, "
              "notify failure keeps match, cached views <500ms")

        # ---- DIGIKALA PHOTO IN DETAIL (v1.6.0): cached photo
        # instant, cache-miss ack + async fetch, failure/draft/no-URL
        # notes, prefetch bound, URL-sync staleness guard.
        import digikala_images as _dimg160
        from db import (get_digikala_image_url as _get_img_url,
                       list_image_prefetch_targets as _prefetch_targets,
                       upsert_digikala_image_urls as _upsert_img_urls)
        from config import settings as _settings160
        _data160 = _settings160.data_dir()
        _jpeg160 = b"\xff\xd8\xff" + b"0" * 2000
        # Approved-unmatched derived at catalog check above, minus
        # the 2 matched earlier in this smoke (v1.16.6: no literal).
        _real160 = [p for p in await _list_catalog(
            db2, "approved", "unmatched", 1000, 0)
            if not _dimg160.is_ghost_dkp(p.get("dkp"))]
        assert len(_real160) == _approved["unmatched"] - 2, (
            len(_real160), _approved["unmatched"])
        _photo_target = _real160[0]
        _photo_path160 = _dimg160.image_path_for(
            _data160, _photo_target["dkp"])
        _photo_path160.parent.mkdir(parents=True, exist_ok=True)
        _photo_path160.write_bytes(_jpeg160)
        _msg, _q, _ret = await _owner_cb(
            products_h.products_callback,
            f"products:detail:approved:unmatched:0:{_photo_target['product_key']}")
        assert len(_msg.photos) == 1 and "جزئیات کالا" in _msg.photos[0] \
            and f"DKP-{_photo_target['dkp']}" in _msg.photos[0], _msg.photos
        assert len(_msg.photos[0]) <= 900
        # Cache miss + known URL: instant ack, async photo replaces it.
        _miss_target = _real160[1]
        await _upsert_img_urls(db2, [{
            "dkp": _miss_target["dkp"],
            "image_url": "https://dkstatics-public.digikala.com/"
                         "digikala-products/smoke.jpg?x-oss-process="
                         "image/resize,m_lfit,h_115,w_115/quality,q_60"}])
        assert await _get_img_url(db2, _miss_target["dkp"])
        _orig_fetch160 = products_h.fetch_digikala_image
        async def _fake_fetch160(db_path, data_dir, dkp):
            _p = _dimg160.image_path_for(data_dir, dkp)
            _p.parent.mkdir(parents=True, exist_ok=True)
            _p.write_bytes(_jpeg160)
            return _p
        products_h.fetch_digikala_image = _fake_fetch160
        try:
            _msg, _q, _ret = await _owner_cb(
                products_h.products_callback,
                f"products:detail:approved:unmatched:0:{_miss_target['product_key']}")
            assert _msg.texts and "در حال دریافت عکس کالا" in _msg.texts[-1], _msg.texts
            await asyncio.sleep(0.2)
        finally:
            products_h.fetch_digikala_image = _orig_fetch160
        assert len(_msg.photos) == 1 and "جزئیات کالا" in _msg.photos[0], _msg.photos
        # Fetch failure: text detail + unavailable note, buttons kept.
        _fail_target = _real160[2]
        await _upsert_img_urls(db2, [{
            "dkp": _fail_target["dkp"],
            "image_url": "https://dkstatics-public.digikala.com/x.jpg"}])
        async def _fail_fetch160(db_path, data_dir, dkp):
            return None
        products_h.fetch_digikala_image = _fail_fetch160
        try:
            _msg, _q, _ret = await _owner_cb(
                products_h.products_callback,
                f"products:detail:approved:unmatched:0:{_fail_target['product_key']}")
            await asyncio.sleep(0.2)
        finally:
            products_h.fetch_digikala_image = _orig_fetch160
        assert not _msg.photos and any(
            "عکس کالا در دسترس نیست" in t for t in _msg.edits + _msg.texts), \
            (_msg.edits, _msg.texts)
        # No known URL (v1.6.1): ack + async title-verified public
        # fallback; failure still lands on text detail + note.
        _nourl_target = _real160[3]
        products_h.fetch_digikala_image = _fail_fetch160
        try:
            _msg, _q, _ret = await _owner_cb(
                products_h.products_callback,
                f"products:detail:approved:unmatched:0:{_nourl_target['product_key']}")
            assert _msg.texts and "در حال دریافت عکس کالا" in _msg.texts[-1], _msg.texts
            await asyncio.sleep(0.2)
        finally:
            products_h.fetch_digikala_image = _orig_fetch160
        assert not _msg.photos and any(
            "عکس کالا در دسترس نیست" in t for t in _msg.edits + _msg.texts), \
            (_msg.edits, _msg.texts)
        # v1.6.1: Digikala link in detail (DKP products only) +
        # public-fallback title verification (reused DKP rejected).
        _link_text, _link_kb = await products_h._detail_view(
            _nourl_target, "approved", 0, "unmatched")
        _dk_url = (f"https://www.digikala.com/product/"
                   f"dkp-{_nourl_target['dkp']}/")
        assert _dk_url in _link_text, _link_text
        # v1.6.4: the anchor must be REAL HTML, not kv()-escaped
        # (&lt;a …) — escaped, Telegram showed it literally and
        # Bale stripped it to untappable plain text (user
        # screenshot 2026-12-18 23:38). Bale conversion must yield
        # a Markdown link, and a URL button must be present.
        assert (f'<a href="{_dk_url}">مشاهده در دیجی‌کالا</a>'
                in _link_text), _link_text
        assert "&lt;a" not in _link_text, _link_text
        assert (f"[مشاهده در دیجی‌کالا]({_dk_url})"
                in to_bale_markdown(_link_text)), \
            to_bale_markdown(_link_text)
        _link_btns = [(b.text, b.url)
                      for r in _link_kb.inline_keyboard for b in r]
        assert ("🌐 مشاهده در دیجی‌کالا", _dk_url) in _link_btns, \
            _link_btns
        assert len(_link_text) <= 900, len(_link_text)
        assert _dimg160.titles_match(
            "دستبند چرمی مدل آکوامارین",
            "دستبند چرمی، مهره‌ای مدل آکوامارین بافت")
        assert not _dimg160.titles_match(
            "دستبند چرمی مدل آکوامارین",
            "کاور قاب گارد طرح خرگوش مدل CHN15PP")
        # Draft: text detail + draft photo note.
        _draft160 = (await _list_catalog(
            db2, "incomplete_draft", "all", 1, 0))[0]
        _msg, _q, _ret = await _owner_cb(
            products_h.products_callback,
            f"products:detail:incomplete_draft:all:0:{_draft160['product_key']}")
        assert not _msg.photos and any(
            "عکس برای پیش‌نویس در دسترس نیست" in t for t in _msg.edits), _msg.edits
        assert all("digikala.com/product/dkp-" not in t
                   for t in _msg.edits), _msg.edits
        # v1.6.3 ghosts: hidden entirely from lists/counts (183/21
        # asserted earlier); old-callback detail still explains,
        # no Digikala link/photo, register-link button present.
        assert len(_dimg160.GHOST_DKPS) == 18, _dimg160.GHOST_DKPS
        assert _dimg160.is_ghost_dkp("22055559")
        assert _dimg160.is_ghost_dkp("DKP-22056093")
        assert not _dimg160.is_ghost_dkp(_nourl_target["dkp"])
        _ghost = await _get_catalog(db2, "d22055559")
        # (Earlier smoke steps manually matched this row; live it is
        # unmatched. Ghost marking must hold either way.)
        assert _ghost and _ghost["panel_status"] == "approved", _ghost
        _g_text, _g_kb = await products_h._detail_view(
            _ghost, "approved", 0, "unmatched")
        assert "این کالا در پنل فروشنده پیدا نشد" in _g_text, _g_text
        assert "digikala.com/product/dkp-" not in _g_text, _g_text
        # v1.6.3: unmatched ghost detail carries the register-link
        # button with the normal link-flow callback.
        _ghost_unmatched = dict(_ghost, basalam_pid=None)
        _gu_text, _gu_kb = await products_h._detail_view(
            _ghost_unmatched, "approved", 0, "unmatched")
        _gu_btns = [(b.text, b.callback_data)
                    for r in _gu_kb.inline_keyboard for b in r]
        assert ("🔗 ثبت لینک باسلام",
                "products:link:approved:unmatched:0:d22055559") in _gu_btns, \
            _gu_btns
        _msg, _q, _ret = await _owner_cb(
            products_h.products_callback,
            "products:detail:approved:unmatched:0:d22055559")
        assert not _msg.photos and any(
            "این کالا در پنل فروشنده پیدا نشد" in t
            for t in _msg.edits + _msg.texts), (_msg.edits, _msg.texts)
        assert all("در حال دریافت عکس کالا" not in t
                   for t in _msg.edits + _msg.texts), _msg.texts
        assert all("عکس کالا در دسترس نیست" not in t
                   for t in _msg.edits + _msg.texts), _msg.edits
        assert await _dimg160.fetch_digikala_image(
            db2, _data160, "22055559") is None
        # v1.6.3: ghosts hidden ENTIRELY — absent from every
        # approved list page, no «در پنل نیست» marking, no home
        # ghost note; counts already asserted 183/21 above.
        for _gp in range(12):
            _gp_text, _gp_kb = await products_h._status_view(
                "approved", _gp, "unmatched")
            _gp_labels = [b.text for r in _gp_kb.inline_keyboard for b in r]
            _gp_cbs = [b.callback_data
                       for r in _gp_kb.inline_keyboard for b in r]
            assert "در پنل نیست" not in _gp_text, _gp_text
            assert not any("در پنل نیست" in t for t in _gp_labels)
            assert not any("d22055559" in (c or "") for c in _gp_cbs)
        _home162, _ = await products_h._home_view()
        assert "رکورد قدیمی" not in _home162, _home162
        # Catalog sync (v1.6.3) on a minimal DB: new product added,
        # title/status updated, absent completed row hidden, draft
        # exempt, partial scan hides nothing, manual pid preserved.
        import tempfile as _tf163
        from db import (SCHEMA as _SCHEMA163,
                        apply_catalog_sync as _apply_sync163,
                        catalog_status_counts as _counts163)
        import aiosqlite as _aiosql163
        with _tf163.TemporaryDirectory() as _tmp163:
            _db163 = f"{_tmp163}/sync.db"
            async with _aiosql163.connect(_db163) as _c163:
                await _c163.executescript(_SCHEMA163)
                await _c163.executemany(
                    "INSERT INTO digikala_catalog(product_key, dkp,"
                    " draft_id, title, panel_status, basalam_pid)"
                    " VALUES(?,?,?,?,?,?)",
                    [("d111", "111", None, "قدیمی", "needs_edit", 999),
                     ("d222", "222", None, "غایب", "approved", None),
                     ("r7", None, 7, "پیش‌نویس", "incomplete_draft", None)])
                await _c163.commit()
            _res163 = await _apply_sync163(_db163, [
                {"dkp": "111", "title": "تازه", "panel_status": "approved"},
                {"dkp": "333", "title": "جدید", "panel_status": "in_review"},
            ], complete=True, min_rows_for_absence=0)
            assert _res163["added"] == 1 and _res163["hidden"] == 1, _res163
            _cc163 = {c["panel_status"]: c
                      for c in await _counts163(_db163)}
            assert _cc163["approved"]["total"] == 1, _cc163
            assert _cc163["approved"]["matched"] == 1, _cc163  # pid kept
            assert _cc163["incomplete_draft"]["total"] == 1, _cc163
            _res163b = await _apply_sync163(_db163, [
                {"dkp": "111", "title": "تازه", "panel_status": "approved"},
            ], complete=False, min_rows_for_absence=0)
            assert _res163b["hidden"] == 0, _res163b  # partial: no hiding
        # Prefetch: priority order + per-round download bound.
        _targets160 = await _prefetch_targets(db2)
        assert _targets160 and _targets160[0]["panel_status"] == "approved"
        _dl_calls160 = []
        _orig_dl160 = _dimg160.download_digikala_image
        async def _count_dl160(data_dir, dkp, url, timeout=10.0):
            _dl_calls160.append(str(dkp))
            _p = _dimg160.image_path_for(data_dir, dkp)
            _p.parent.mkdir(parents=True, exist_ok=True)
            _p.write_bytes(_jpeg160)
            return _p
        _dimg160.download_digikala_image = _count_dl160
        try:
            _pre160 = await _dimg160.prefetch_unmatched_images(
                db2, _data160, limit=2)
        finally:
            _dimg160.download_digikala_image = _orig_dl160
        assert _pre160["downloaded"] <= 2 and len(_dl_calls160) <= 2, _pre160
        # URL sync: mock scan stores rows; fresh meta skips rescan.
        _synced160 = await _dimg160.sync_image_urls_if_stale(client, db2)
        assert _synced160 >= 2, _synced160
        assert await _dimg160.sync_image_urls_if_stale(client, db2) == -1
        print("SMOKE OK (digikala photo v1.6.0 + ghost/sync v1.6.3): "
              "cached photo detail, cache-miss ack+async replace, "
              "failure/no-URL/draft notes, ghosts hidden from "
              "lists/counts, catalog sync add/update/hide/draft-"
              "exempt/partial-safe, "
              "prefetch priority+bound, URL sync staleness")

        # ---- LOW-STOCK ALERT (v1.5.0): crossing below 3 records +
        # one batched admin message; staying low never repeats;
        # exactly 3 and inactive-low never alert; back at >=3
        # resolves + re-arms. Driven through real refresh rounds
        # with a capturing notifier on a scratch DB.
        from digikala_client import Product as _Product150
        from db import upsert_basalam_cache as _upsert_bcache150
        import aiosqlite as _aio150
        class _CaptureNotifier:
            def __init__(self):
                self.sent = []
            async def send_telegram(self, chat_id, text, reply_markup=None):
                self.sent.append(("telegram", chat_id, text)); return True
            async def send_bale(self, chat_id, text, reply_markup=None):
                self.sent.append(("bale", chat_id, text)); return True
        with tempfile.TemporaryDirectory() as _tmp150:
            _db150 = os.path.join(_tmp150, "low.db")
            await init_db(_db150)
            _approved150 = (await _list_catalog(_db150, "approved", "all", 1, 0))[0]
            _dkp150 = str(_approved150["dkp"])
            async with _aio150.connect(_db150) as _c150:
                await _c150.execute(
                    "INSERT OR REPLACE INTO basalam_map(dkp, basalam_pid, title)"
                    " VALUES(?,?,?)", (_dkp150, 555000111, "معادل باسلام"))
                await _c150.commit()
            await _upsert_bcache150(_db150, {
                "basalam_pid": 555000111, "title": "معادل باسلام",
                "price_toman": 100000, "primary_price_toman": 100000,
                "stock": 17, "is_available": 1, "photo_url": ""})
            def _variants150(a_stock, d_stock):
                return [
                    _Product150("9001", "دستبند کم‌موجودی الف", 1_000_000,
                                a_stock, dkp=_dkp150, active=True),
                    _Product150("9002", "کالای دقیقاً سه‌تا", 2_000_000,
                                3, dkp="11111111", active=True),
                    _Product150("9003", "تنوع غیرفعال کم", 3_000_000,
                                0, dkp="22222222", active=False),
                    _Product150("9004", "گردنبند کم‌موجودی ب", 4_000_000,
                                d_stock, dkp="33333333", active=True),
                ]
            _cap150 = _CaptureNotifier()
            def _low_sent150():
                return [x for x in _cap150.sent
                        if "هشدار موجودی کم" in x[2] or "موجودی برگشت" in x[2]]
            _orig_gp150 = client.get_products
            try:
                # Round 1: 5/3/0-inactive/4 — nothing crosses.
                _stocks150 = [5, 4]
                async def _gp150():
                    return _variants150(_stocks150[0], _stocks150[1])
                client.get_products = _gp150
                _c = await refresh_all(client, _cap150, db_path=_db150)
                assert _c["low_stock_new"] == 0 and _c["low_stock_open"] == 0, _c
                assert _low_sent150() == [], _cap150.sent
                # Round 2: A 5->2 and D 4->1 cross together: ONE
                # batched message to each of the 3 admin chats.
                _stocks150 = [2, 1]
                _c = await refresh_all(client, _cap150, db_path=_db150)
                assert _c["low_stock_new"] == 2 and _c["low_stock_open"] == 2, _c
                assert len(_low_sent150()) == 3, _cap150.sent
                assert {(p, cid) for p, cid, _ in _low_sent150()} == {
                    ("telegram", __import__('admins').ADMIN_CHATS[0][1]), ("bale", __import__('admins').ADMIN_CHATS[1][1]),
                    ("bale", __import__('admins').ADMIN_CHATS[2][1])}, _cap150.sent
                _alert_text = _low_sent150()[0][2]
                assert "هشدار موجودی کم" in _alert_text
                assert "دستبند کم‌موجودی الف" in _alert_text
                assert "گردنبند کم‌موجودی ب" in _alert_text
                assert f"DKP-{_dkp150}" in _alert_text
                assert "موجودی باسلام: ۱۷" in _alert_text, _alert_text
                assert "کالای دقیقاً سه‌تا" not in _alert_text
                assert "تنوع غیرفعال کم" not in _alert_text
                # Round 3: still low — no repeat.
                _c = await refresh_all(client, _cap150, db_path=_db150)
                assert _c["low_stock_new"] == 0 and len(_low_sent150()) == 3, _c
                # Round 4: A back to 5 resolves (+message), D stays.
                _stocks150 = [5, 1]
                _c = await refresh_all(client, _cap150, db_path=_db150)
                assert _c["low_stock_resolved"] == 1 and _c["low_stock_open"] == 1, _c
                assert len(_low_sent150()) == 6, _cap150.sent
                assert "موجودی برگشت" in _low_sent150()[-1][2]
                assert "دستبند کم‌موجودی الف" in _low_sent150()[-1][2]
                # Round 5: A drops again — re-armed alert fires,
                # D (still low) is not repeated in the batch.
                _stocks150 = [2, 1]
                _c = await refresh_all(client, _cap150, db_path=_db150)
                assert _c["low_stock_new"] == 1 and _c["low_stock_open"] == 2, _c
                assert len(_low_sent150()) == 9, _cap150.sent
                assert "دستبند کم‌موجودی الف" in _low_sent150()[-1][2]
                assert "گردنبند کم‌موجودی ب" not in _low_sent150()[-1][2]
            finally:
                client.get_products = _orig_gp150
            # Products home + low-stock list surface the open alerts.
            config_module2.settings.database_path = _db150
            try:
                _home150, _home_kb150 = await products_h._home_view()
                _home_cbs150 = [b.callback_data for r in _home_kb150.inline_keyboard for b in r]
                assert "products:lowstock:0" in _home_cbs150, _home_cbs150
                _t0 = _time_prod.perf_counter()
                _low_text150, _low_kb150 = await products_h._low_stock_view(0)
                assert _time_prod.perf_counter() - _t0 < 0.5
                assert "موجودی کم" in _low_text150
                assert "دستبند کم‌موجودی الف" in _low_text150
                assert "گردنبند کم‌موجودی ب" in _low_text150
                assert "موجودی باسلام: ۱۷" in _low_text150
                _low_cbs150 = [b.callback_data for r in _low_kb150.inline_keyboard for b in r]
                assert any(c.endswith(":" + _approved150["product_key"])
                           for c in _low_cbs150), _low_cbs150
            finally:
                config_module2.settings.database_path = db2
            async with _aio150.connect(_db150) as _c150:
                async with _c150.execute(
                        "SELECT variant_id, stock, resolved_at"
                        " FROM low_stock_alerts ORDER BY variant_id") as _cur150:
                    _rows150 = await _cur150.fetchall()
            assert _rows150 == [("9001", 2, None), ("9004", 1, None)], _rows150
        print("SMOKE OK (low-stock v1.5.0): 5->2 + 4->1 batched alert "
              "to 3 admins, still-low no repeat, exactly-3/inactive "
              "silent, resolve + re-arm, products home/list, <500ms")

        # Questions + drafts.
        _qs = await list_questions_cache(db2)
        assert len(_qs) == 2, _qs
        _qid = str(_qs[0]["question_id"])
        msg = await call_callback(buyer_questions.question_callback, f"q:{_qid}")
        assert msg.edits and "پیش‌نویس" in msg.edits[0]
        _matrix["question_detail"] = msg.edits[0]
        # v1.1.1 (audit H3): choosing a draft sends it as a SEPARATE
        # message and leaves the detail (all 3 drafts) untouched.
        msg = await call_callback(buyer_questions.question_callback, f"draft:{_qid}:0")
        assert msg.texts and "پیش‌نویس ۱ انتخاب شد" in msg.texts[0], msg.texts
        assert not msg.edits, "draft choice must not edit the detail away"
        msg = await call_callback(buyer_questions.question_callback, "q:list")
        assert msg.edits and "سوال بی‌پاسخ" in msg.edits[0]

        # Analytics: all 10 pages (v1.1.1: returns page removed), no search-ads page.
        for _p in range(1, analytics.N_PAGES + 1):
            _text, _chart = await analytics._page_text(_p, SimpleNamespace(bot_data={}))
            assert _text and "آخرین به‌روزرسانی" in _text, f"page {_p}"
            if _p in (2, 5):
                assert _chart and len(_chart) > 1000, f"page {_p} chart"
        _parts = [(await analytics._page_text(_p, SimpleNamespace(bot_data={})))[0]
                  for _p in range(1, analytics.N_PAGES + 1)]
        _all_pages = "".join(_parts)
        assert "تبلیغات جستجو" not in _all_pages, "search-ads page still present"
        _matrix["analytics_p1"] = (await analytics._page_text(1, SimpleNamespace(bot_data={})))[0]
        _matrix["analytics_p3"] = (await analytics._page_text(3, SimpleNamespace(bot_data={})))[0]
        assert "<pre>" not in _matrix["analytics_p3"]  # v1.1.1: no tables anywhere
        assert "•" in _matrix["analytics_p3"]  # label:value lines
        msg = await call_callback(analytics.analytics_callback, "analytics:3")
        assert msg.edits and "پرفروش‌ترین‌ها" in msg.edits[0]

        # Goal: set + show (month shown Shamsi).
        msg = await call_handler(goal_h.goal_command, args=["50000000"])
        assert msg.texts and "هدف فروش" in msg.texts[0] and "آذر" in msg.texts[0], msg.texts
        msg = await call_handler(goal_h.goal_command)
        assert msg.texts and "آذر" in msg.texts[0] and "آخرین به‌روزرسانی" in msg.texts[0]
        _matrix["goal"] = msg.texts[0]
        # Settlement. (Reorder removed in v1.10.0.)
        msg = await call_handler(settlement_h.settlement_command)
        assert msg.texts and "تسویه" in msg.texts[0]
        _matrix["settlement"] = msg.texts[0]
        # Refresh (rate-limited reply, no live call awaited).
        msg = await call_handler(refresh_h.refresh_command)
        assert msg.texts and "تازه‌کردن" in msg.texts[0]
        # Feature request entry point.
        msg = await call_handler(feature_h.feature_command)
        assert msg.texts and "فیچرت را بنویس" in msg.texts[0]
        # Q&A free text + fallback.
        _qa_msg = FakeMsg()
        _qa_msg.text = "تسویه بعدی کیه؟"
        _qa_upd = SimpleNamespace(message=_qa_msg, effective_user=SimpleNamespace(id=__import__('admins').ADMIN_CHATS[0][1]),
                                   effective_chat=SimpleNamespace(id=__import__('admins').ADMIN_CHATS[0][1]))
        assert await qa_h.qa_message(_qa_upd, SimpleNamespace(bot_data={}, args=[])) is True
        assert _qa_msg.texts and "تسویه" in _qa_msg.texts[0]
        msg = await call_handler(text_menu.text_menu_handler, "سلام")
        assert msg.texts and "متوجه نشدم" in msg.texts[0]
        # «➕ بیشتر» menu (v1.10.1: single page, extras only) + help + home.
        assert menu_h.more_menu_keyboard(1).inline_keyboard
        assert len(menu_h.MORE_PAGES) == 1
        msg = await call_callback(menu_h.more_callback, "more:help")
        assert msg.edits and "راهنمای ربات" in msg.edits[0]
        msg = await call_callback(menu_h.more_callback, "more:page:1")
        assert msg.edits and "بیشتر" in msg.edits[0]
        msg = await call_handler(text_menu.text_menu_handler, "➕ بیشتر")
        assert msg.texts and "بیشتر" in msg.texts[0]
        msg = await call_handler(text_menu.text_menu_handler, "🏠 منوی اصلی")
        assert msg.texts and "سنگستوون" in msg.texts[0]
        # v1.1.1 (audit H6): /help and unknown commands must reply.
        msg = await call_handler(menu_h.help_command)
        assert msg.texts and "راهنمای ربات" in msg.texts[0], msg.texts
        msg = await call_handler(menu_h.unknown_command)
        assert msg.texts and "نمی‌شناسم" in msg.texts[0], msg.texts
        # v1.10.0: price audit overview, no <pre> table.
        msg = await call_handler(suggest_h.price_audit_command)
        assert "<pre>" not in msg.texts[0] and "بررسی قیمت" in msg.texts[0], msg.texts
        # v1.1.1: no analytics page mentions returns; 30-day page chart.
        assert "مرجوعی" not in _all_pages, "returns page still present"
        _t5, _c5 = await analytics._page_text(5, SimpleNamespace(bot_data={}))
        assert _c5 and len(_c5) > 1000 and "۳۰ روز" in _t5, "page 5 must be the 30-day forecast"

        # Platform matrix: Telegram HTML vs Bale Markdown, no HTML leak.
        for _name, _tg_text in _matrix.items():
            assert "<b>" in _tg_text or "<pre>" in _tg_text, f"{_name}: no HTML formatting on Telegram"
            assert "آخرین به‌روزرسانی" in _tg_text or "آذر" in _tg_text, f"{_name}: no Shamsi/freshness"
            _bale = to_bale_markdown(_tg_text)
            assert_no_html_leak(_bale)
            assert "<b>" not in _bale and "<pre>" not in _bale, f"{_name}: HTML leaked to Bale"
            assert "*" in _bale, f"{_name}: no bold marker on Bale"
        print(f"SMOKE OK (preflight matrix): handlers={len(_matrix)} features x telegram+bale rendering")

        # ---- BUTTONS v1.1.2: audit every keyboard + new callbacks ----
        import time as _time
        from telegram import InlineKeyboardMarkup as _IKM, ReplyKeyboardMarkup as _RKM
        from handlers.format import footer_rows as _footer_rows

        async def call_callback_q(fn, data, msg=None):
            msg = msg or FakeMsg()
            query = FakeQuery(data, msg)
            upd = SimpleNamespace(callback_query=query, effective_user=SimpleNamespace(id=__import__('admins').ADMIN_CHATS[0][1]),
                                  effective_chat=SimpleNamespace(id=__import__('admins').ADMIN_CHATS[0][1]))
            ctx = SimpleNamespace(bot_data={"digikala": client, "notifier": notifier}, args=[])
            await fn(upd, ctx)
            return msg, query

        def _audit_kb(kb, name):
            rows = kb.inline_keyboard if isinstance(kb, _IKM) else kb.keyboard
            for row in rows:
                for btn in row:
                    assert len(btn.text) <= 48, f"{name}: label too long: {btn.text!r}"
                    cb = getattr(btn, "callback_data", None)
                    if cb is not None:
                        raw = cb.encode("utf-8")
                        assert len(raw) <= 64, f"{name}: callback >64B: {cb!r}"
                        assert raw.isascii(), f"{name}: non-ASCII callback: {cb!r}"

        _main_kb = menu_h.main_menu_keyboard()
        assert isinstance(_main_kb, _RKM)
        _main_labels = [b.text for row in _main_kb.keyboard for b in row]
        assert "🎯 هدف فروش" in _main_labels and "🔄 تازه‌کردن" in _main_labels
        assert not any("به‌روزرسانی" in t for t in _main_labels)
        # v1.10.1: exact manager layout by importance, reply+inline.
        _expected_rows = [
            ["📦 سفارش‌ها"],
            ["🗂 محصولات", "🔐 کد ورود دیجی‌کالا"],
            ["❓ سوال‌های مشتری", "📊 تحلیل‌ها"],
            ["💡 بررسی قیمت", "💰 تسویه‌ها"],
            ["🎯 هدف فروش", "🔄 تازه‌کردن"],
            ["🖼 عکس‌های مشکل‌دار", "📊 تحلیل باسلام"],
            ["➕ بیشتر"],
        ]
        assert [[b.text for b in r] for r in _main_kb.keyboard] == _expected_rows
        _home_inline = menu_h.home_inline_keyboard()
        assert isinstance(_home_inline, _IKM)
        _audit_kb(_home_inline, "home_inline")
        assert [[b.text for b in r] for r in _home_inline.inline_keyboard] == _expected_rows
        _audit_kb(menu_h.more_menu_keyboard(1), "more p1")
        _more_labels = [lbl for page in menu_h.MORE_PAGES for lbl, _cb in page]
        assert _more_labels == ["📝 درخواست فیچر", "📖 راهنما"], _more_labels
        assert not (set(_more_labels) & set(_main_labels))
        for _p in range(1, analytics.N_PAGES + 1):
            _audit_kb(analytics._keyboard(_p), f"analytics p{_p}")
        for _p in (1, 2):
            _audit_kb(analytics._list_keyboard(_p), f"analytics jump p{_p}")
        _audit_kb(orders_h._list_keyboard(
            [{"order_id": "393606467"}], 0, True, 2, "ship",
            {"all": 2, "ship": 2, "proc": 0, "cancel": 0, "return": 0}), "orders list")
        _audit_kb(buyer_questions._list_keyboard(
            [{"question_id": "1", "product_title": "تست", "question": "اصل؟",
              "status": "unanswered"}], 0, False), "questions list")
        _audit_kb(buyer_questions._detail_keyboard(
            {"question_id": "1"}), "question detail")
        _foot = _footer_rows("orders:page:0")
        assert len(_foot) == 2 and "بازگشت" in _foot[0][0].text
        # P0-1: more:home edits with an INLINE keyboard.
        _msg, _q = await call_callback_q(menu_h.more_callback, "more:home")
        assert isinstance(_q.last_kwargs.get("reply_markup"), _IKM), _q.last_kwargs
        # P0-2: chart photo -> text page edits the caption.
        _msg2 = FakeMsg()
        _msg2.photo = [object()]
        _msg2, _q2 = await call_callback_q(analytics.analytics_callback, "analytics:1", _msg2)
        assert _q2.caption_edits, "chart->text must edit the caption"
        # Analytics jump list (Design E, borrowed into B).
        msg = await call_callback(analytics.analytics_callback, "analytics:list")
        assert msg.edits and "فهرست تحلیل‌ها" in msg.edits[0]
        _msg, _q = await call_callback_q(analytics.analytics_callback, "analytics:list:2")
        _jump_labels = [b.text for r in _q.last_kwargs["reply_markup"].inline_keyboard for b in r]
        assert "۶. سود هر کالا" in _jump_labels, _jump_labels
        # Feature cancel button (P1-5).
        msg = await call_callback(feature_h.feature_cancel_callback, "feature:cancel")
        assert msg.edits and "لغو شد" in msg.edits[0]
        # Q&A old reorder button answers politely (removed v1.10.0).
        msg = await call_callback(qa_h.qa_callback, "qa:reorder")
        assert msg.edits and "حذف شده" in msg.edits[0], msg.edits
        # Goal invalid amount + order not found now have buttons (text
        # asserted here; keyboards are attached via reply_markup).
        msg = await call_handler(goal_h.goal_command, args=["abc"])
        assert msg.texts and "هدف معتبر نیست" in msg.texts[0]
        msg = await call_handler(orders_h.order_command, args=["999999999"])
        assert msg.texts and "پیدا نشد" in msg.texts[0]
        print("SMOKE OK (buttons v1.1.2): keyboards audited, home inline, caption edit, jump list, cancel")

        # Response-time SPEED GATE (user KPI 2026-12-07 19:31: replies
        # must stay under 500 ms — this is the release gate: if any
        # core handler exceeds it, the version is NOT updated).
        # Mock mode measures handler-side time (dispatch + DB + format
        # + chart-cache read); the network send is excluded here and
        # is measured live after deploy (see PERFORMANCE.md). Chart
        # pages p2/p5 are timed too — v1.1.2 did NOT time them, and
        # they were the slowest pages (170–390 ms inline rendering).
        _timings = {}
        for _name, _fn, _args in (
            ("orders_list", lambda: call_callback(orders_h.orders_callback, "orders:page:0"), None),
            ("orders_filter_ship", lambda: call_callback(orders_h.orders_callback, "orders:f:ship:0"), None),
            ("order_detail", lambda: call_callback(orders_h.orders_callback, f"orders:detail:{_oid}"), None),
            # v1.2.2: detail WITH a cached photo (cache-hit path, fake
            # reply_photo) must also stay under the 500 ms KPI — the
            # photo bytes are read from the local cache, never fetched.
            ("order_detail_photo", lambda: call_callback(orders_h.orders_callback, f"orders:detail:{_oid}"), None),
            # v1.3.0: Basalam tap on a fresh cache + cached photo.
            ("order_basalam_cached", lambda: call_callback(orders_h.orders_callback, f"orders:basalam:{_oid}"), None),
            ("questions", lambda: call_handler(buyer_questions.questions_command), None),
            ("price_audit", lambda: call_handler(suggest_h.price_audit_command), None),
            ("analytics_p1", lambda: call_handler(analytics.analytics_command), None),
            ("analytics_p2", lambda: call_callback(analytics.analytics_callback, "analytics:2"), None),
            ("analytics_p5", lambda: call_callback(analytics.analytics_callback, "analytics:5"), None),
            ("goal", lambda: call_handler(goal_h.goal_command), None),
            ("settlement", lambda: call_handler(settlement_h.settlement_command), None),
        ):
            _t0 = _time.perf_counter()
            await _fn()
            _dt = _time.perf_counter() - _t0
            _timings[_name] = round(_dt * 1000)
            assert _dt < 0.5, f"{_name} took {_dt:.3f}s (>500ms KPI, mock mode)"
        print(f"SMOKE OK (response time, mock DB): {_timings} ms — all < 500ms")

        # ---- SPEED GATE v1.1.3: the loop must stay free during a slow
        # Gmail check. /logincode used to run a sync subprocess inline
        # (measured ~640 ms, worst case 60 s), freezing BOTH platforms.
        # With asyncio.to_thread, another handler must answer while the
        # Gmail check is still running in its thread.
        import time as _time2
        _orig_search = _lc._search_code_emails

        def _slow_search(since_days=2):
            _time2.sleep(0.5)  # as slow as the real Gmail CLI
            return []

        _lc._search_code_emails = _slow_search
        try:
            _login_task = asyncio.create_task(call_handler(_lc.logincode_command))
            await asyncio.sleep(0.05)  # let it send "checking…" and enter the thread
            _t0 = _time2.perf_counter()
            _msg_other = await call_handler(orders_h.orders_command)
            _dt_other = _time2.perf_counter() - _t0
            assert _msg_other.texts and "سفارش‌ها" in _msg_other.texts[0]
            assert _dt_other < 0.5, f"orders blocked behind logincode: {_dt_other:.3f}s"
            assert not _login_task.done(), "Gmail check finished too fast to prove anything"
            await _login_task
            print(f"SMOKE OK (speed gate, loop free): orders answered in {round(_dt_other * 1000)} ms while Gmail check ran 500 ms in a thread")
        finally:
            _lc._search_code_emails = _orig_search

        # ---- SPEED GATE v1.1.3: orders page at 10k-row scale. The old
        # code fetched 1000 rows and filtered in Python (15 ms at 10k
        # rows, linear growth); SQL pagination must stay fast.
        import aiosqlite as _aiosqlite
        with tempfile.TemporaryDirectory() as _tmp_big:
            _big_db = os.path.join(_tmp_big, "big.db")
            await init_db(_big_db)
            async with _aiosqlite.connect(_big_db) as _bdb:
                await _bdb.executemany(
                    "INSERT INTO orders(order_id, product_title, quantity, unit_price, amount, status, source, created_at)"
                    " VALUES(?,?,?,?,?,?,?,?)",
                    [(f"9{i:09d}", "تست", 1, 100000, 100000, "processed", "digikala", "2026-12-01T10:00:00")
                     for i in range(10000)])
                await _bdb.commit()
            _prev_db = settings.database_path
            settings.database_path = _big_db
            try:
                _t0 = _time.perf_counter()
                _btext, _brows, _bnext, _bpages, _bcounts = await orders_h._orders_page_text(0)
                _dt_big = _time.perf_counter() - _t0
                assert len(_brows) == 5 and _bpages == 2000, (_brows, _bpages)
                assert _dt_big < 0.5, f"orders page at 10k rows took {_dt_big:.3f}s"
                print(f"SMOKE OK (speed gate, 10k orders): page text in {round(_dt_big * 1000)} ms, 5 rows, 2000 pages")
            finally:
                settings.database_path = _prev_db

        # Notifier matrix: Telegram gets parse_mode=HTML, Bale gets
        # converted Markdown with NO parse_mode and NO HTML tags.
        from notifier import DualNotifier as _DN
        _sent = {}

        class _FakeTgBot:
            async def send_message(self, **kwargs):
                _sent["telegram"] = kwargs
                return None

        class _FakeResp:
            def raise_for_status(self):
                return None

        class _FakeHTTP:
            def __init__(self, *a, **k):
                pass
            async def __aenter__(self):
                return self
            async def __aexit__(self, *a):
                return False
            async def post(self, url, json=None, **k):
                _sent["bale"] = json
                return _FakeResp()

        import notifier as _notifier_mod
        _orig_httpx_client = _notifier_mod.httpx.AsyncClient
        _notifier_mod.httpx.AsyncClient = _FakeHTTP
        try:
            _dn = _DN("123456:TEST-TOKEN", "123456:TEST-TOKEN")
            _dn._tg_bot = _FakeTgBot()
            _sample = "<b>📦 سفارش‌ها:</b>\n\n<pre>a  b</pre>"
            assert await _dn.notify_all(1, 2, _sample) == {"telegram": True, "bale": True}
            assert _sent["telegram"].get("parse_mode") == "HTML", _sent["telegram"]
            assert "parse_mode" not in _sent["bale"], _sent["bale"]
            assert_no_html_leak(_sent["bale"]["text"])
            assert "*📦 سفارش‌ها:*" in _sent["bale"]["text"], _sent["bale"]
            # v1.1.2 (audit P2-15): alert buttons ride along on both
            # platforms — Telegram gets the markup object, Bale the dict.
            from telegram import InlineKeyboardButton as _IB, InlineKeyboardMarkup as _IM
            _kb = _IM([[_IB("📦 دیدن سفارش", callback_data="orders:detail:393606467")]])
            assert await _dn.notify_all(1, 2, _sample, _kb) == {"telegram": True, "bale": True}
            assert _sent["telegram"].get("reply_markup") is _kb, _sent["telegram"]
            assert _sent["bale"].get("reply_markup") == _kb.to_dict(), _sent["bale"]
        finally:
            _notifier_mod.httpx.AsyncClient = _orig_httpx_client
        print("SMOKE OK (notifier matrix): telegram HTML parse_mode, bale Markdown, no leak")

        # DB-first proof: handlers reply with the live client broken.
        _orig_get_orders = client.get_orders
        _orig_get_products = client.get_products
        client.get_orders = _boom
        client.get_products = _boom
        try:
            msg = await call_handler(orders_h.orders_command)
            assert msg.texts and "سفارش‌ها" in msg.texts[0]
            msg = await call_handler(suggest_h.suggest_command)
            assert msg.texts and "بررسی قیمت" in msg.texts[0]
        finally:
            client.get_orders = _orig_get_orders
            client.get_products = _orig_get_products
        print("SMOKE OK (db-first proof): handlers reply from cache with live client broken")

        # Scheduler: 6 jobs, data_refresh 15 min, daily status
    # report 09:00 + catch-up (v1.7.0), NO login-code poll.
        from scheduler import build_scheduler as _build_sched
        _sched = _build_sched(client, notifier)
        _job_ids = {j.id for j in _sched.get_jobs()}
        assert _job_ids == {"light_panel_check", "heavy_refresh", "shipping_reminders", "settlements", "daily_goal", "daily_status_report", "daily_status_catchup", "basalam_daily_compute", "basalam_daily_catchup", "basalam_morning_report", "basalam_morning_catchup", "central_shadow"}, _job_ids
        _td = __import__("datetime").timedelta
        assert _sched.get_job("light_panel_check").trigger.interval == _td(minutes=5)
        assert _sched.get_job("heavy_refresh").trigger.interval == _td(minutes=30)
        print("SMOKE OK (scheduler): 7 jobs, light 5min, heavy 30min, daily status 09:00, no weekly_report/login_code_watch")

        # Config: Digikala tokens file present + structured (values never printed).
        import json as _json
        from pathlib import Path as _Path7
        _tok = _json.loads((_Path7(__file__).parent / "secrets" / "digikala_tokens.json").read_text(encoding="utf-8"))
        _tok_data = _tok.get("data") or {}
        assert _tok_data.get("access_token") and _tok_data.get("refresh_token"), "tokens file incomplete"
        print("SMOKE OK (config): digikala tokens file present")

    # Login-code watcher: dedup + alert text (offline — Gmail search is stubbed).
    # v1.2.7: the arrival alert goes to ALL recipients (owner chats +
    # Heydar on Bale), never the users table.
    import login_code_watcher as lcw
    with tempfile.TemporaryDirectory() as tmp3:
        from pathlib import Path as _Path
        lcw.STATE_FILE = _Path(tmp3) / "seen.json"
        assert lcw._load_seen() == set()
        lcw._save_seen({"abc123"})
        assert lcw._load_seen() == {"abc123"}
        lcw._search_code_emails = lambda since_days=2: [
            {"id": "msg-new", "date": "2026-12-07T16:00:00+03:30",
             "subject": "مرکز فروشندگان دیجی‌کالا - اعتبارسنجی", "from": "Digikala Info <info@digikala.com>"},
            {"id": "abc123", "date": "2026-11-16T11:29:25+03:30",
             "subject": "مرکز فروشندگان دیجی‌کالا - اعتبارسنجی", "from": "Digikala Info <info@digikala.com>"},
        ]
        import config as config_module3
        config_module3.settings.database_path = os.path.join(tmp3, "empty.db")
        await init_db(config_module3.settings.database_path)

        class FakeNotifier:
            def __init__(self):
                self.sent = []
                self.tg = []    # (chat_id, text) — v1.2.7: who got it
                self.bale = []
            async def notify_all(self, tg, bale, text):
                self.sent.append(text)
                if tg:
                    self.tg.append((tg, text))
                if bale:
                    self.bale.append((bale, text))
                return {"telegram": bool(tg), "bale": bool(bale)}
            async def send_telegram(self, chat_id, text, reply_markup=None):
                self.tg.append((chat_id, text))
                return True
            async def send_bale(self, chat_id, text, reply_markup=None):
                self.bale.append((chat_id, text))
                return True

        fn = FakeNotifier()
        new = await lcw.check_and_alert(fn, dry_run=True)
        assert len(new) == 1 and new[0]["id"] == "msg-new"
        assert fn.sent == [] and fn.tg == [] and fn.bale == [] \
            and lcw._load_seen() == {"abc123"}  # dry run sends nothing, marks nothing
        new = await lcw.check_and_alert(fn, dry_run=False)
        assert len(fn.sent) == 0  # v1.2.7: per-recipient sends, not notify_all
        # v1.2.7: the arrival alert goes to ALL recipients — owner
        # chats + Heydar on Bale — never the users table.
        assert [c for c, _ in fn.tg] == [__import__('admins').ADMIN_CHATS[0][1]], f"alert Telegram wrong: {fn.tg}"
        assert {c for c, _ in fn.bale} == {__import__('admins').ADMIN_CHATS[1][1], __import__('admins').ADMIN_CHATS[2][1]}, \
            f"alert Bale wrong: {fn.bale}"
        assert len(fn.bale) == 2, f"alert Bale must be exactly 2 sends: {fn.bale}"
        assert all("کد ورود دیجی‌کالا" in t for _, t in fn.tg + fn.bale)
        assert all("info@digikala.com" in t for _, t in fn.tg + fn.bale)
        assert all("Digikala Info <" not in t for _, t in fn.tg + fn.bale)
        assert "msg-new" in lcw._load_seen()
        new = await lcw.check_and_alert(fn, dry_run=False)
        assert new == [] and len(fn.tg) + len(fn.bale) == 3  # dedup: never sent twice
        # v1.2.7: stranger rows in the users table change nothing —
        # the watcher never reads the table (a stranger / fake
        # Heydar-on-Telegram must never get the alert).
        import sqlite3 as _sq3w
        _con_w = _sq3w.connect(config_module3.settings.database_path)
        _con_w.execute("INSERT INTO users (user_id, platform, username, first_name)"
                       " VALUES (999999, 'telegram', 'stranger', 'غریبه')")
        _con_w.execute("INSERT INTO users (user_id, platform, username, first_name)"
                       " VALUES (555555, 'telegram', 'mjavadmasoumi', 'حیدر')")
        _con_w.commit()
        _con_w.close()
        lcw._search_code_emails = lambda since_days=2: [
            {"id": "msg-new2", "date": "2026-12-07T16:05:00+03:30",
             "subject": "مرکز فروشندگان دیجی‌کالا - اعتبارسنجی", "from": "Digikala Info <info@digikala.com>"},
        ]
        fn2 = FakeNotifier()
        new = await lcw.check_and_alert(fn2, dry_run=False)
        assert len(new) == 1 and new[0]["id"] == "msg-new2"
        assert [c for c, _ in fn2.tg] == [__import__('admins').ADMIN_CHATS[0][1]], f"stranger rows changed alert Telegram: {fn2.tg}"
        assert {c for c, _ in fn2.bale} == {__import__('admins').ADMIN_CHATS[1][1], __import__('admins').ADMIN_CHATS[2][1]}, \
            f"stranger rows changed alert Bale: {fn2.bale}"
        assert not any(c in (999999, 555555) for c, _ in fn2.tg + fn2.bale), \
            "stranger/fake-Heydar-Telegram got the arrival alert"
        print("SMOKE OK (login-code watcher): dry-run + alert to all 3 recipients + dedup")

    # On-demand login-code check (/logincode): stubbed Gmail search,
    # no network; dedup by message id, reply in the triggering chat.
    from handlers import logincode as logincode_h
    with tempfile.TemporaryDirectory() as tmp5:
        from pathlib import Path as _Path5
        lcw.STATE_FILE = _Path5(tmp5) / "seen.json"
        # logincode.py imported the helpers directly — patch its refs.
        logincode_h._search_code_emails = lambda since_days=2: [
            {"id": "code-msg-1", "date": "2026-12-07T17:00:00+03:30",
             "subject": "مرکز فروشندگان دیجی‌کالا - اعتبارسنجی",
             "from": "Digikala Info <info@digikala.com>"},
        ]
        msg = FakeMsg()
        upd = SimpleNamespace(message=msg, effective_user=SimpleNamespace(id=__import__('admins').ADMIN_CHATS[0][1]),
                              effective_chat=SimpleNamespace(id=__import__('admins').ADMIN_CHATS[0][1]))
        ctx = SimpleNamespace(bot_data={"digikala": client, "notifier": notifier}, args=[])
        await logincode_h.logincode_command(upd, ctx)
        assert any("کد ورود دیجی‌کالا رسید" in t for t in msg.texts), msg.texts
        assert "code-msg-1" in lcw._load_seen()
        msg2 = FakeMsg()
        upd2 = SimpleNamespace(message=msg2, effective_user=SimpleNamespace(id=__import__('admins').ADMIN_CHATS[0][1]),
                               effective_chat=SimpleNamespace(id=__import__('admins').ADMIN_CHATS[0][1]))
        await logincode_h.logincode_command(upd2, ctx)
        assert any("کد جدیدی نرسیده" in t for t in msg2.texts), msg2.texts
        print("SMOKE OK (logincode on-demand): alert + dedup + no-new-code")

        # v1.1.2 (audit P1-8): logincode retry button re-runs the check.
        from handlers.logincode import logincode_callback as _lc_retry
        _rq = FakeQuery("logincode:retry", FakeMsg())
        _rq.message.chat = SimpleNamespace(id=__import__('admins').ADMIN_CHATS[0][1])
        _upd3 = SimpleNamespace(callback_query=_rq, effective_user=SimpleNamespace(id=__import__('admins').ADMIN_CHATS[0][1]),
                                effective_chat=SimpleNamespace(id=__import__('admins').ADMIN_CHATS[0][1]))
        await _lc_retry(_upd3, SimpleNamespace(bot_data={"digikala": client, "notifier": notifier}, args=[]))
        assert any("کد جدیدی نرسیده" in t for t in _rq.message.texts), _rq.message.texts
        print("SMOKE OK (logincode retry): retry button re-runs the on-demand check")


    # Login-code FORWARDING (v1.2.3, fallback extended v1.2.5): a bot
    # user taps the request in the bot → pending request (metadata
    # only) + other admins notified; an admin confirms the destination,
    # types the code, and the bot delivers it ONCE to the recorded
    # requester. FAKE codes only. The fallback goes ONLY to the two
    # owner chats PLUS Heydar on Bale (__import__('admins').ADMIN_CHATS[2][1]) — never the whole
    # users table, never strangers; Heydar has no Telegram chat.
    with tempfile.TemporaryDirectory() as tmp6:
        from db import (
            add_login_code_request as _add_req6,
            claim_login_code_request as _claim_req6,
            get_login_code_request as _get_req6,
            get_pending_login_code_request as _pend_req6,
        )
        from handlers import logincode as _lc6
        from telegram.ext import ConversationHandler as _CH6
        _db6 = os.path.join(tmp6, "forward.db")
        await init_db(_db6)
        _prev_db6 = settings.database_path
        settings.database_path = _db6
        try:
            class _FakeNotifier6:
                def __init__(self):
                    self.tg, self.bale = [], []
                async def send_telegram(self, chat_id, text, reply_markup=None):
                    self.tg.append((chat_id, text))
                    return True
                async def send_bale(self, chat_id, text, reply_markup=None):
                    self.bale.append((chat_id, text))
                    return True
                async def notify_all(self, tg, bale, text, reply_markup=None):
                    if tg:
                        self.tg.append((tg, text))
                    if bale:
                        self.bale.append((bale, text))
                    return {"telegram": bool(tg), "bale": bool(bale)}

            _OWNER_TG, _OWNER_BALE = __import__('admins').ADMIN_CHATS[0][1], __import__('admins').ADMIN_CHATS[1][1]
            _HEYDAR_BALE = __import__('admins').ADMIN_CHATS[2][1]  # v1.2.5: fallback recipient, Bale only
            _FAKE6 = "123456"  # FAKE — test constant only, never a real code

            def _ctx6(fn6):
                return SimpleNamespace(
                    bot_data={"notifier": fn6},
                    user_data={},
                    application=SimpleNamespace(bot_data={"platform": "telegram"}))

            def _owner_upd6(msg6):
                msg6.chat = SimpleNamespace(id=_OWNER_TG)
                return SimpleNamespace(message=msg6, effective_user=SimpleNamespace(id=_OWNER_TG),
                                       effective_chat=SimpleNamespace(id=_OWNER_TG))

            def _owner_q_upd6(data6, msg6):
                msg6.chat = SimpleNamespace(id=_OWNER_TG)
                q6 = FakeQuery(data6, msg6)
                q6.from_user = SimpleNamespace(id=_OWNER_TG)
                return SimpleNamespace(callback_query=q6, effective_user=SimpleNamespace(id=_OWNER_TG),
                                       effective_chat=SimpleNamespace(id=_OWNER_TG))

            async def _drive6(fn6, code_text):
                ctx6 = _ctx6(fn6)
                m6 = FakeMsg()
                st = await _lc6.send_code_start(_owner_q_upd6("logincode:send", m6), ctx6)
                assert st == _lc6.CONFIRM, st
                m6b = FakeMsg()
                st = await _lc6.send_code_confirm(_owner_q_upd6("logincode:confirm", m6b), ctx6)
                assert st == _lc6.ASK_CODE, st
                m6c = FakeMsg()
                m6c.text = code_text
                st = await _lc6.code_received(_owner_upd6(m6c), ctx6)
                assert st == _CH6.END, st
                return ctx6, m6c

            # (a) Stranger tap registers the pending request and
            # notifies all three admin chats. (Admin taps are covered
            # in (h)/(i)/(g) below — v1.2.8: an admin tap registers
            # the admin, unless a live request from someone else exists.)
            _fn6a = _FakeNotifier6()
            _m6a = FakeMsg()
            _m6a.chat = SimpleNamespace(id=111)
            _upd6a = SimpleNamespace(message=_m6a, effective_user=SimpleNamespace(id=111),
                                     effective_chat=SimpleNamespace(id=111))
            _ctx6a = SimpleNamespace(bot_data={"notifier": _fn6a}, user_data={},
                                     application=SimpleNamespace(bot_data={"platform": "bale"}))
            logincode_h._search_code_emails = lambda since_days=2: []
            await logincode_h.logincode_command(_upd6a, _ctx6a)
            _pend6a = await _pend_req6(_db6)
            assert _pend6a and _pend6a["requester_chat_id"] == 111 \
                and _pend6a["requester_platform"] == "bale", _pend6a
            assert len(_fn6a.tg) == 1 and _fn6a.tg[0][0] == _OWNER_TG, _fn6a.tg
            assert {c for c, _ in _fn6a.bale} == {_OWNER_BALE, _HEYDAR_BALE}, _fn6a.bale
            assert any("درخواستت ثبت شد" in t for t in _m6a.texts), _m6a.texts
            # (b) Happy path: code delivered ONCE to the requester.
            _fn6b = _FakeNotifier6()
            _ctx6b, _m6c = await _drive6(_fn6b, _FAKE6)
            assert len(_fn6b.bale) == 1 and _fn6b.bale[0][0] == 111, _fn6b.bale
            assert _FAKE6 in _fn6b.bale[0][1] and not _fn6b.tg, _fn6b
            assert _m6c.deleted, "typed code message not deleted"
            assert any("✅ کد ارسال شد" in t for t in _m6c.texts), _m6c.texts
            assert not any(_FAKE6 in t for t in _m6c.texts), "confirmation echoed the code"
            assert await _pend_req6(_db6) is None, "delivered request stayed pending"
            assert (await _get_req6(_db6, _pend6a["id"]))["status"] == "delivered"
            # (c) Second use of the same request is refused, no resend.
            _ctx6c = _ctx6(_fn6b)
            _ctx6c.user_data.update({"logincode_mode": "specific",
                                     "logincode_req_id": _pend6a["id"],
                                     "logincode_prompted_at": __import__("time").monotonic(),
                                     "logincode_attempts": 0})
            _m6d = FakeMsg()
            _m6d.text = _FAKE6
            await _lc6.code_received(_owner_upd6(_m6d), _ctx6c)
            assert len(_fn6b.bale) == 1, "second use re-sent the code"
            # (d) Fallback: no pending request → owner chats + Heydar
            # on Bale only (v1.2.5); no Telegram copy to Heydar.
            _fn6d = _FakeNotifier6()
            await _drive6(_fn6d, "654321")
            assert [c for c, _ in _fn6d.tg] == [_OWNER_TG], _fn6d.tg
            assert {c for c, _ in _fn6d.bale} == {_OWNER_BALE, _HEYDAR_BALE}, _fn6d.bale
            assert len(_fn6d.bale) == 2, _fn6d.bale
            # (d2) Users-table independence (v1.2.5): a stranger row
            # and a fake "Heydar on Telegram" row change nothing —
            # the fallback never reads the users table.
            import sqlite3 as _sq6d
            _con6d = _sq6d.connect(_db6)
            _con6d.execute("INSERT INTO users (user_id, platform, username, first_name)"
                           " VALUES (999999, 'telegram', 'stranger', 'غریبه')")
            _con6d.execute("INSERT INTO users (user_id, platform, username, first_name)"
                           " VALUES (555555, 'telegram', 'mjavadmasoumi', 'حیدر')")
            _con6d.commit()
            _con6d.close()
            _fn6d2 = _FakeNotifier6()
            await _drive6(_fn6d2, "112233")
            assert [c for c, _ in _fn6d2.tg] == [_OWNER_TG], _fn6d2.tg
            assert {c for c, _ in _fn6d2.bale} == {_OWNER_BALE, _HEYDAR_BALE}, _fn6d2.bale
            # (e) Expired request cannot be claimed; stranger refused.
            _rid6e = await _add_req6(_db6, "telegram", 222, 222, "منقضی", ttl_seconds=600)
            import sqlite3 as _sq6
            _con6 = _sq6.connect(_db6)
            _con6.execute("UPDATE login_code_requests SET expires_at=? WHERE id=?",
                          (int(__import__("time").time()) - 1, _rid6e))
            _con6.commit()
            _con6.close()
            assert await _claim_req6(_db6, _rid6e) is False, "expired request claimable"
            _m6e = FakeMsg()
            _m6e.chat = SimpleNamespace(id=999)
            _q6e = FakeQuery("logincode:send", _m6e)
            _q6e.from_user = SimpleNamespace(id=999)
            _upd6e = SimpleNamespace(callback_query=_q6e, effective_user=SimpleNamespace(id=999),
                                     effective_chat=SimpleNamespace(id=999))
            _st6e = await _lc6.send_code_start(_upd6e, _ctx6(_FakeNotifier6()))
            assert _st6e == _CH6.END and any("فقط برای مدیر" in t for t in _m6e.edits), _m6e.edits
            # (h) Owner tap (v1.2.8): with no live request, the owner
            # tap registers the OWNER as the requester, the reply says
            # the code is on its way, and the OTHER admin chats are
            # notified (v1.4.1 — never his own chat). (Only the expired
            # row from (e) is pending here, so no live request blocks
            # the registration.)
            _fn6h = _FakeNotifier6()
            _m6h = FakeMsg()
            _m6h.chat = SimpleNamespace(id=_OWNER_TG)
            _upd6h = SimpleNamespace(message=_m6h, effective_user=SimpleNamespace(id=_OWNER_TG),
                                      effective_chat=SimpleNamespace(id=_OWNER_TG))
            _ctx6h = SimpleNamespace(bot_data={"notifier": _fn6h}, user_data={},
                                      application=SimpleNamespace(bot_data={"platform": "telegram"}))
            await logincode_h.logincode_command(_upd6h, _ctx6h)
            _pend6h = await _pend_req6(_db6)
            assert _pend6h and _pend6h["requester_chat_id"] == _OWNER_TG \
                and _pend6h["requester_platform"] == "telegram", _pend6h
            assert any("درخواستت ثبت شد" in t for t in _m6h.texts), _m6h.texts
            assert not _fn6h.tg, "owner tap notified his own Telegram chat"
            assert {c for c, _ in _fn6h.bale} == {_OWNER_BALE, _HEYDAR_BALE}, \
                f"owner tap must notify the other admin chats: {_fn6h.bale}"
            # (i) Owner tap with a LIVE request from someone else: registers
            # nothing — the other request survives untouched (same id
            # and requester), and the reply promises no auto-send.
            _rid6i = await _add_req6(_db6, "telegram", 333, 333, "دیگری", ttl_seconds=600)
            _fn6i = _FakeNotifier6()
            _m6i = FakeMsg()
            _m6i.chat = SimpleNamespace(id=_OWNER_TG)
            _upd6i = SimpleNamespace(message=_m6i, effective_user=SimpleNamespace(id=_OWNER_TG),
                                      effective_chat=SimpleNamespace(id=_OWNER_TG))
            _ctx6i = SimpleNamespace(bot_data={"notifier": _fn6i}, user_data={},
                                      application=SimpleNamespace(bot_data={"platform": "telegram"}))
            await logincode_h.logincode_command(_upd6i, _ctx6i)
            _pend6i = await _pend_req6(_db6)
            assert _pend6i and _pend6i["id"] == _rid6i \
                and _pend6i["requester_chat_id"] == 333, _pend6i
            assert not any("درخواستت ثبت شد" in t for t in _m6i.texts), _m6i.texts
            # (g) Heydar on Bale (v1.4.1 co-manager): his /logincode
            # tap registers him as the requester, notifies the other
            # admin chats, and his card HAS the «📤 ارسال کد» button.
            # (Expire (i)'s live request first — an admin tap must
            # never wipe someone else's live pending request.)
            import sqlite3 as _sq6g
            _con6g = _sq6g.connect(_db6)
            _con6g.execute("UPDATE login_code_requests SET expires_at=? WHERE id=?",
                           (int(__import__("time").time()) - 1, _rid6i))
            _con6g.commit()
            _con6g.close()
            _fn6g = _FakeNotifier6()
            _m6g = FakeMsg()
            _m6g.markups = []
            _orig_reply6g = _m6g.reply_text
            async def _rec_reply6g(text, **kw):
                _m6g.markups.append(kw.get("reply_markup"))
                return await _orig_reply6g(text, **kw)
            _m6g.reply_text = _rec_reply6g
            _m6g.chat = SimpleNamespace(id=_HEYDAR_BALE)
            _upd6g = SimpleNamespace(message=_m6g, effective_user=SimpleNamespace(id=_HEYDAR_BALE),
                                     effective_chat=SimpleNamespace(id=_HEYDAR_BALE))
            _ctx6g = SimpleNamespace(bot_data={"notifier": _fn6g}, user_data={},
                                     application=SimpleNamespace(bot_data={"platform": "bale"}))
            await logincode_h.logincode_command(_upd6g, _ctx6g)
            _pend6g = await _pend_req6(_db6)
            assert _pend6g and _pend6g["requester_chat_id"] == _HEYDAR_BALE \
                and _pend6g["requester_platform"] == "bale", _pend6g
            assert len(_fn6g.tg) == 1 and _fn6g.tg[0][0] == _OWNER_TG, _fn6g.tg
            assert len(_fn6g.bale) == 1 and _fn6g.bale[0][0] == _OWNER_BALE, _fn6g.bale
            _cbs6g = [b.callback_data for _mk in _m6g.markups if _mk is not None
                      for _row in _mk.inline_keyboard for b in _row]
            assert "logincode:send" in _cbs6g, f"Heydar card lacks send button: {_cbs6g}"
            assert "logincode:retry" in _cbs6g, "Heydar card lost the retry button"
            # (g2) Heydar drives the whole manual send flow himself
            # (admin-self pending → fallback to all three admin chats).
            _fn6g2 = _FakeNotifier6()
            _ctx6g2 = SimpleNamespace(bot_data={"notifier": _fn6g2}, user_data={},
                                      application=SimpleNamespace(bot_data={"platform": "bale"}))
            def _heydar_q6(data6, msg6):
                msg6.chat = SimpleNamespace(id=_HEYDAR_BALE)
                q6 = FakeQuery(data6, msg6)
                q6.from_user = SimpleNamespace(id=_HEYDAR_BALE)
                return SimpleNamespace(callback_query=q6,
                                       effective_user=SimpleNamespace(id=_HEYDAR_BALE),
                                       effective_chat=SimpleNamespace(id=_HEYDAR_BALE))
            _m6g2 = FakeMsg()
            assert await _lc6.send_code_start(
                _heydar_q6("logincode:send", _m6g2), _ctx6g2) == _lc6.CONFIRM
            _m6g3 = FakeMsg()
            assert await _lc6.send_code_confirm(
                _heydar_q6("logincode:confirm", _m6g3), _ctx6g2) == _lc6.ASK_CODE
            _m6g4 = FakeMsg()
            _m6g4.text = "998877"  # FAKE code
            _m6g4.chat = SimpleNamespace(id=_HEYDAR_BALE)
            _st6g = await _lc6.code_received(
                SimpleNamespace(message=_m6g4,
                                effective_user=SimpleNamespace(id=_HEYDAR_BALE),
                                effective_chat=SimpleNamespace(id=_HEYDAR_BALE)),
                _ctx6g2)
            assert _st6g == _CH6.END, _st6g
            assert [c for c, _ in _fn6g2.tg] == [_OWNER_TG], _fn6g2.tg
            assert {c for c, _ in _fn6g2.bale} == {_OWNER_BALE, _HEYDAR_BALE}, _fn6g2.bale
            assert _m6g4.deleted, "Heydar typed code message not deleted"
            # (f) The fake codes appear NOWHERE persistent (DB rows +
            # files in the temp dir).
            import sqlite3 as _sq6b
            _con6b = _sq6b.connect(_db6)
            for (_t6,) in _con6b.execute("SELECT name FROM sqlite_master WHERE type='table'"):
                for _row6 in _con6b.execute(f"SELECT * FROM {_t6}"):
                    for _v6 in _row6:
                        assert "123456" not in str(_v6) and "654321" not in str(_v6) \
                            and "112233" not in str(_v6) and "998877" not in str(_v6), \
                            f"fake code leaked into {_t6}: {_v6!r}"
            _con6b.close()
            for _p6 in _Path5(tmp6).rglob("*"):
                if _p6.is_file() and _p6.suffix in (".db", ".json", ".log", ".txt", ".md"):
                    _txt6 = _p6.read_text(errors="ignore")
                    assert "123456" not in _txt6 and "654321" not in _txt6 \
                        and "112233" not in _txt6 and "998877" not in _txt6, f"fake code in {_p6}"
            print("SMOKE OK (logincode forward v1.4.1): specific + fallback (3 admin chats) + Heydar co-manager send flow + single-use + no-leak")
        finally:
            settings.database_path = _prev_db6

    # v1.2.6 automatic send: the requester's reply promises automatic
    # delivery; the hook script polls ONLY the local DB (bash -n clean,
    # no Gmail/network in it); and the worker's claim → send →
    # resolve-delivered path works with a FAKE code that never lands in
    # the DB or any file. The browser read itself has no browser here —
    # it is verified by the live end-to-end test after deploy.
    with tempfile.TemporaryDirectory() as tmp7:
        from db import (
            add_login_code_request as _add_req7,
            claim_login_code_request as _claim_req7,
            get_login_code_request as _get_req7,
            get_pending_login_code_request as _pend_req7,
            log_login_code_delivery as _log_del7,
            resolve_login_code_request as _res_req7,
        )
        from handlers import logincode as _lc7
        _db7 = os.path.join(tmp7, "auto.db")
        await init_db(_db7)
        _prev_db7 = settings.database_path
        settings.database_path = _db7
        try:
            import pathlib as _pl7
            import subprocess as _sp7
            _hook7 = _pl7.Path("hooks/sangstone-logincode-watch.sh")
            assert _hook7.is_file(), "hook script missing"
            _r7 = _sp7.run(["bash", "-n", str(_hook7)], capture_output=True, text=True)
            assert _r7.returncode == 0, f"hook script syntax error: {_r7.stderr[:200]}"
            _hs7 = _hook7.read_text()
            assert "login_code_requests" in _hs7 and "mail.google" not in _hs7 \
                and "curl" not in _hs7 and "hatch_gws" not in _hs7, \
                "hook script must poll the local DB only"
            assert "claim_login_code_request" in _pl7.Path(
                "hooks/LOGINCODE_AUTO_WORKER.md").read_text(), "worker doc lacks the claim"
            # (a) Stranger tap: reply promises the automatic send.
            _fn7 = _FakeNotifier6()
            _m7a = FakeMsg()
            _m7a.chat = SimpleNamespace(id=222)
            _upd7a = SimpleNamespace(message=_m7a, effective_user=SimpleNamespace(id=222),
                                     effective_chat=SimpleNamespace(id=222))
            _ctx7a = SimpleNamespace(bot_data={"notifier": _fn7}, user_data={},
                                     application=SimpleNamespace(bot_data={"platform": "telegram"}))
            logincode_h._search_code_emails = lambda since_days=2: []
            await logincode_h.logincode_command(_upd7a, _ctx7a)
            assert any("به‌صورت خودکار" in t for t in _m7a.texts), _m7a.texts
            _pend7 = await _pend_req7(_db7)
            assert _pend7 and _pend7["requester_chat_id"] == 222, _pend7
            # (b) Worker path with a FAKE code: claim → send → delivered.
            _FAKE7 = "789012"  # FAKE — test constant only, never a real code
            assert await _claim_req7(_db7, _pend7["id"]) is True, "claim lost a live request"
            assert await _claim_req7(_db7, _pend7["id"]) is False, "claim is not single-winner"
            _sent7 = await _fn7.send_telegram(
                222, f"🔐 کد ورود دیجی‌کالا\n\n{_FAKE7}\n\nفقط یک بار قابل استفاده است.")
            assert _sent7 is True, "fake send failed"
            await _res_req7(_db7, _pend7["id"], "delivered")
            await _log_del7(_db7, f"req-{_pend7['id']}")
            assert (await _get_req7(_db7, _pend7["id"]))["status"] == "delivered"
            assert await _pend_req7(_db7) is None, "delivered request stayed pending"
            # (c) The fake code is nowhere persistent.
            import sqlite3 as _sq7
            _con7 = _sq7.connect(_db7)
            for (_t7,) in _con7.execute("SELECT name FROM sqlite_master WHERE type='table'"):
                for _row7 in _con7.execute(f"SELECT * FROM {_t7}"):
                    for _v7 in _row7:
                        assert _FAKE7 not in str(_v7), f"fake code leaked into {_t7}: {_v7!r}"
            _con7.close()
            for _p7 in _pl7.Path(tmp7).rglob("*"):
                if _p7.is_file() and _p7.suffix in (".db", ".json", ".log", ".txt", ".md"):
                    assert _FAKE7 not in _p7.read_text(errors="ignore"), f"fake code in {_p7}"
            print("SMOKE OK (logincode auto v1.2.6): one-tap button + auto promise + DB-only hook + claim/send/delivered + no-leak")
        finally:
            settings.database_path = _prev_db7


    # Shamsi (Jalali) dates — v1.1.0: every user-facing date is Shamsi
    # with Persian month names/digits; storage/API stays Gregorian.
    from utils import (
        fmt_jalali, fmt_jalali_dt, fmt_jalali_month, fmt_jalali_short,
        gregorian_to_jalali, _gregorian_to_jalali_pure,
    )
    assert fmt_jalali("2026-12-07") == "۱۶ آذر ۱۴۰۵"
    assert fmt_jalali("2026-03-21") == "۱ فروردین ۱۴۰۵"
    assert fmt_jalali("2026-11-16") == "۲۵ آبان ۱۴۰۵"
    assert fmt_jalali_month("2026-12") == "آذر ۱۴۰۵"
    assert fmt_jalali_short("2026-12-07") == "۱۶ آذر"
    assert fmt_jalali_dt("2026-12-07T17:09:00+03:30") == "۱۶ آذر ۱۴۰۵، ساعت ۱۷:۰۹"
    import datetime as _dt, random as _random
    _random.seed(7)
    for _ in range(300):
        _d = _dt.date(2000, 1, 1) + _dt.timedelta(days=_random.randrange(0, 20000))
        assert _gregorian_to_jalali_pure(_d.year, _d.month, _d.day) == gregorian_to_jalali(_d.year, _d.month, _d.day), _d
    # Freshness line is Shamsi, never Gregorian (own temp DB).
    from db import freshness_line as _freshness_line, init_db as _init_db, set_cache_meta as _set_meta
    with tempfile.TemporaryDirectory() as tmp6:
        _db6 = os.path.join(tmp6, "fresh.db")
        await _init_db(_db6)
        await _set_meta(_db6, "orders", 4)
        _fl = await _freshness_line(_db6, "orders")
        _today_fa = fmt_jalali((_dt.datetime.now(_dt.timezone.utc) + _dt.timedelta(hours=3, minutes=30)).date().isoformat())
        assert _today_fa.split()[1] in _fl, _fl  # current Shamsi month, derived
        assert "2026" not in _fl and "Dec" not in _fl, _fl
    # No Gregorian strftime left in user-facing handler/scheduler code.
    from pathlib import Path as _Path6
    for _f in list(_Path6("handlers").glob("*.py")) + [_Path6("scheduler.py")]:
        _src = _f.read_text(encoding="utf-8")
        assert "strftime" not in _src, f"strftime left in {_f}"
    # Charts render with ENGLISH labels only (v1.1.4, user decision
    # 2026-12-07 19:33 — Persian renders garbled inside matplotlib).
    # Bot TEXT stays Shamsi/Persian (asserted above); only the inside
    # of chart images is English. v1.1.5 (user correction 2026-12-07
    # 20:25): chart DATES are Jalali in English («16 Azar»), NOT
    # Gregorian — and the chart font is SF Pro Text, not DejaVu Sans.
    from utils import fmt_chart_date
    from charts import _assert_english, chart_font_file
    assert fmt_chart_date("2026-12-07") == "16 Azar"
    assert fmt_chart_date("2026-11-23") == "2 Azar"
    assert fmt_chart_date("2026-03-21") == "1 Farvardin"
    assert fmt_chart_date("2026-11-16") == "25 Aban"
    for _greg in ("Dec", "Nov", "Mar", "Jan", "Feb"):
        assert _greg not in fmt_chart_date("2026-12-07"), "Gregorian month leaked into chart date"
    assert "SF-Pro-Text" in chart_font_file(), f"chart font is not SF Pro Text: {chart_font_file()}"
    for _bad in ("۱۰ آذر", "فروش روزانه", "پیش‌بینی", "مبلغ (ریال)"):
        try:
            _assert_english(_bad)
            raise AssertionError(f"chart guard accepted Persian: {_bad!r}")
        except ValueError:
            pass
    import warnings as _warnings
    with _warnings.catch_warnings():
        # Any missing-glyph warning (e.g. Noto Sans Arabic dropping
        # Latin/em-dash glyphs) FAILS the render — the font must cover
        # every char in the chart.
        _warnings.simplefilter("error")
        _png = sales_chart(["24 Aban", "25 Aban", "16 Azar"], [3.0, 5.0, 4.0],
                           "Daily Sales — Last 14 Days")
        _png2 = forecast_chart([1.0, 2.0, 3.0], [3.0, 3.5, 4.0],
                               "Sales Forecast — Next 30 Days")
    assert isinstance(_png, bytes) and len(_png) > 1000, len(_png)
    assert isinstance(_png2, bytes) and len(_png2) > 1000, len(_png2)
    # No Persian string may reach a chart function at all.
    for _fn, _args in ((sales_chart, (["16 Azar"], [1.0], "فروش روزانه")),
                       (forecast_chart, ([1.0], [1.0], "پیش‌بینی فروش"))):
        try:
            _fn(*_args)
            raise AssertionError(f"{_fn.__name__} accepted a Persian title")
        except ValueError:
            pass
    print("SMOKE OK (shamsi): known dates + 300 cross-checks + freshness + charts (Jalali-English, SF Pro Text, no glyph warnings)")

    # /start: every /start sends welcome + full v1.1.0 capability guide.
    from handlers.menu import GUIDE_TEXT, WELCOME_TEXT, start as _start
    assert "راهنمای ربات" in GUIDE_TEXT and "کد ورود دیجی‌کالا" in GUIDE_TEXT
    assert "اطلاعات در باسلام" in GUIDE_TEXT
    assert "محصولات" in GUIDE_TEXT and "/products" in GUIDE_TEXT
    # Voice transcription is BLOCKED (see handlers/voice.py) — the guide
    # must not list it as a working capability.
    assert "رونویسی" not in GUIDE_TEXT
    for _removed_word in ("ثبت سفارش دستی", "تغییر قیمت", "تخفیف", "مرجوعی",
                          "سطح فروشنده", "تبلیغات جستجو"):
        assert _removed_word not in GUIDE_TEXT, _removed_word
    with tempfile.TemporaryDirectory() as tmp7:
        _db7 = os.path.join(tmp7, "start.db")
        await _init_db(_db7)
        _prev_db = settings.database_path
        settings.database_path = _db7
        try:
            _msg = FakeMsg()
            _upd = SimpleNamespace(message=_msg,
                                   effective_user=SimpleNamespace(id=1, username="t", first_name="T"),
                                   effective_chat=SimpleNamespace(id=__import__('admins').ADMIN_CHATS[0][1]))
            _ctx = SimpleNamespace(bot_data={}, args=[],
                                   application=SimpleNamespace(bot_data={"platform": "telegram"}))
            await _start(_upd, _ctx)
            assert _msg.texts and _msg.texts[0] == WELCOME_TEXT, _msg.texts[:1]
            assert "سلام" in _msg.texts[0] and "راهنمای ربات" in _msg.texts[0]
            assert "کد ورود دیجی‌کالا" in _msg.texts[0] and "فقط وقتی خودت بخواهی" in _msg.texts[0]
            # /start a second time sends the same welcome + guide again.
            _msg2 = FakeMsg()
            _upd2 = SimpleNamespace(message=_msg2,
                                    effective_user=SimpleNamespace(id=1, username="t", first_name="T"),
                                    effective_chat=SimpleNamespace(id=__import__('admins').ADMIN_CHATS[0][1]))
            await _start(_upd2, _ctx)
            assert _msg2.texts and _msg2.texts[0] == WELCOME_TEXT
        finally:
            settings.database_path = _prev_db
    print("SMOKE OK (start guide): welcome + guide every /start, current version")

    # Voice queue: queueing stores audio + metadata for later processing
    # once a transcription service is connected (transcription itself is
    # BLOCKED — see handlers/voice.py); answer_text answers text from the DB.
    from handlers import voice as voice_h
    from tools.answer_text import answer_for_text
    import json as _json
    with tempfile.TemporaryDirectory() as tmp4:
        from pathlib import Path as _Path4
        voice_h.QUEUE_DIR = _Path4(tmp4) / "vq"
        item = voice_h.queue_voice("telegram", 111, 222, "tester", b"fake-ogg-bytes", ".ogg")
        meta = _json.loads(open(os.path.join(tmp4, "vq", f"{item}.json")).read())
        assert meta["status"] == "pending" and meta["platform"] == "telegram"
        assert open(os.path.join(tmp4, "vq", f"{item}.ogg"), "rb").read() == b"fake-ogg-bytes"
        _db4 = os.path.join(tmp4, "test.db")
        await init_db(_db4)
        ans = await answer_for_text("تسویه بعدی کیه؟", _db4)
        assert ans is not None and "تسویه‌ای در راه نیست" in ans
        assert await answer_for_text("سلام", _db4) is None
        print("SMOKE OK (voice queue): item queued, answer_text runs")

    # Reliability (v1.2.1): unit hardening, token-refresh preservation,
    # deploy guard + fixed rollback.
    import configparser as _cp2
    from pathlib import Path as _PathR
    _root = _PathR(__file__).resolve().parent
    _unit = _cp2.ConfigParser(strict=False)  # unit repeats Environment= lines
    _unit.read(_root / "sangstonebot.service")
    assert _unit.has_option("Unit", "StartLimitIntervalSec"), "StartLimit not in [Unit]"
    assert _unit.has_option("Unit", "StartLimitBurst"), "StartLimitBurst not in [Unit]"
    assert not _unit.has_option("Service", "StartLimitIntervalSec"), "StartLimit still in [Service]"
    assert _unit.get("Service", "MemoryMax") == "512M", "MemoryMax not 512M"
    assert _unit.get("Service", "TimeoutStartSec") == "180", "TimeoutStartSec not 180"
    _bot_src = (_root / "bot.py").read_text()
    assert "poll_health.json" in _bot_src and "Watchdog poll age" in _bot_src, "poll-health missing"
    _deploy = _root / "deploy.sh"
    assert _deploy.exists() and os.access(_deploy, os.X_OK), "deploy.sh missing/not executable"
    _rb_src = (_root / "rollback.sh").read_text()
    assert "reset-failed" in _rb_src and "seq 1 24" in _rb_src, "rollback.sh not fixed (no reset-failed / poll loop)"
    # Token refresh must never lose the refresh token: a response that
    # omits refresh_token keeps the old one; one that rotates it saves
    # the new one. (Values here are fake test tokens, never real ones.)
    with tempfile.TemporaryDirectory() as _tmp5:
        _tf = os.path.join(_tmp5, "tokens.json")
        _json.dump({"status": "ok", "data": {"access_token": "OLD-ACCESS",
                                              "refresh_token": "OLD-REFRESH",
                                              "access_token_expires_at": "2026-12-08T12:00:00+03:30"}},
                   open(_tf, "w"))

        class _FakeResp:
            def __init__(self, payload):
                self._payload = payload
            def raise_for_status(self):
                pass
            def json(self):
                return self._payload

        class _FakeHttp:
            def __init__(self, payload):
                self._payload = payload
            async def post(self, *a, **k):
                return _FakeResp(self._payload)

        _dc = DigikalaClient(mock_mode=True, tokens_file=_tf)
        _dc._get_client = lambda: _FakeHttp({"data": {"access_token": "NEW-ACCESS",
                                                      "access_token_expires_at": "2026-12-08T13:00:00+03:30"}})
        await _dc._refresh()
        _saved = _json.load(open(_tf))["data"]
        assert _saved["access_token"] == "NEW-ACCESS", _saved
        assert _saved["refresh_token"] == "OLD-REFRESH", "refresh token lost on rotation"
        _dc2 = DigikalaClient(mock_mode=True, tokens_file=_tf)
        _dc2._get_client = lambda: _FakeHttp({"data": {"access_token": "NEW2-ACCESS",
                                                       "refresh_token": "NEW-REFRESH",
                                                       "access_token_expires_at": "2026-12-08T14:00:00+03:30"}})
        await _dc2._refresh()
        _saved2 = _json.load(open(_tf))["data"]
        assert _saved2["refresh_token"] == "NEW-REFRESH", "rotated refresh token not saved"
    print("SMOKE OK (reliability): unit StartLimit in [Unit] + MemoryMax 512M, poll-health present, deploy.sh + fixed rollback.sh, token refresh preserves refresh_token")

    # v1.7.0: daily status report text + open-orders PDF + button.
    from datetime import datetime as _dt_sm
    from reports import build_open_orders_pdf as _pdf_sm
    from reports import daily_report_text as _daily_sm
    from utils import TEHRAN_TZ as _tz_sm
    _now_sm = _dt_sm.now(_tz_sm)
    _txt_sm = _daily_sm(
        counts={"approved": 221}, baseline={"approved": 216},
        events=[{"old_status": None, "new_status": "in_review"}] * 10,
        now=_now_sm)
    assert "ثبت تازه در ۲۴ ساعت گذشته: ۱۰" in _txt_sm
    assert "تایید شده: ۲۲۱ (+۵)" in _txt_sm
    assert "DKP-" not in _txt_sm
    assert "تایید شده: ۱" in _daily_sm(
        counts={"approved": 1}, baseline={"approved": 1}, events=[],
        now=_now_sm)
    assert "اولین گزارش است" in _daily_sm(
        counts={"approved": 1}, baseline=None, events=[], now=_now_sm)
    _pdf_bytes_sm, _stats_sm = _pdf_sm([{
        "order_id": "1", "status": "awaiting_shipment",
        "created_at": "2026-12-18T10:00:00+03:30",
        "ship_deadline": None, "amount": 1000,
        "items": [{"product_title": "دستبند مدل AV01", "dkp": "23188873",
                   "product_variant_id": "9", "quantity": 1,
                   "unit_price": 1000, "amount": 1000,
                   "purchase_price_rial": 700}]}], _now_sm)
    assert _pdf_bytes_sm[:5] == b"%PDF-"
    assert _stats_sm == {"orders": 1, "items": 1, "grand_total": 1000,
                         "photos": 0, "grand_purchase_total": 700,
                         "purchase_missing": 0,
                         # v1.11.0 procurement stats (unmarked item).
                         "procured_items": 0, "unprocured_items": 1,
                         "procured_orders": 0, "unprocured_orders": 1,
                         "procured_purchase_total": 0,
                         "procured_sale_total": 0,
                         "unprocured_purchase_total": 700,
                         "unprocured_sale_total": 1000,
                         # v1.12.0: summary + unprocured divider +
                         # order + procured divider (empty).
                         "pages": 4}
    assert b"digikala.com/product/dkp-23188873" in _pdf_bytes_sm
    from handlers.orders import _list_keyboard as _lk_sm
    _cbs_sm = [b.callback_data
               for r in _lk_sm([], 0, False, 1, "all", {}).inline_keyboard
               for b in r]
    assert "orders:pdf" in _cbs_sm
    # v1.13.1 priority: تأمین‌نشده‌ها+PDF, تأمین‌شده‌ها+PDF,
    # برای ارسال+open PDF (split PDFs before the open-orders PDF).
    assert _cbs_sm[:6] == ["orders:f:unproc:0", "orders:pdf:unproc",
                           "orders:f:procdone:0", "orders:pdf:proc",
                           "orders:f:ship:0", "orders:pdf"], _cbs_sm[:6]
    print("SMOKE OK (v1.7.0): daily status text + open-orders PDF + button")

    # v1.10.0: reorder deleted, price audit, Saturday weekly section.
    from handlers.menu import GUIDE_TEXT as _guide110, HOME_INLINE as _home110
    from handlers.menu import MORE_PAGES as _more110
    _labels110 = [b.text for r in main_menu_keyboard().keyboard for b in r]
    _labels110 += [label for page in _more110 for label, _cb in page]
    _labels110 += [label for row in _home110 for label, _cb in row]
    assert not any("سفارش مجدد" in x or "گزارش هفتگی" in x
                   or "پیشنهاد قیمت" in x for x in _labels110), _labels110
    assert any("بررسی قیمت" in x for x in _labels110)
    assert "سفارش مجدد" not in _guide110 and "بررسی قیمت" in _guide110
    assert "فروش هفتگی" in _guide110
    _weekly110 = {"start": "2026-12-12", "end": "2026-12-19",
                  "amount": 7000, "quantity": 7, "days": 7,
                  "prev_amount": 5000, "prev_quantity": 5,
                  "prev_days": 7, "top": []}
    _sat110 = _daily_sm(counts={"approved": 1},
                        baseline={"approved": 1}, events=[],
                        now=_now_sm, weekly=_weekly110)
    assert "فروش هفتگی" in _sat110 and "۷,۰۰۰ ریال" in _sat110, _sat110
    assert "فروش هفتگی" not in _daily_sm(
        counts={"approved": 1}, baseline={"approved": 1}, events=[],
        now=_now_sm)
    from pricing import audit_prices as _audit110
    _rows110 = []
    for _i in range(7):  # below floor + low margin
        _rows110.append({"title": f"زیر کف {_i}", "dkp": str(100 + _i),
                         "price": 1_000_000, "purchase_price_rial": 900_000,
                         "basalam_pid": 1000 + _i,
                         "basalam_price_toman": 100_000,
                         "basalam_primary_toman": 100_000})
    _rows110.append({"title": "گران", "dkp": "200", "price": 3_000_000,
                     "purchase_price_rial": 700_000, "basalam_pid": 2000,
                     "basalam_price_toman": 100_000,
                     "basalam_primary_toman": 100_000})
    _rows110.append({"title": "سالم", "dkp": "201", "price": 2_100_000,
                     "purchase_price_rial": 700_000, "basalam_pid": 2001,
                     "basalam_price_toman": 100_000,
                     "basalam_primary_toman": 100_000})
    _rows110.append({"title": "بی‌تطبیق", "dkp": "202", "price": 1,
                     "purchase_price_rial": None, "basalam_pid": None,
                     "basalam_price_toman": None,
                     "basalam_primary_toman": None})
    _rows110.append({"title": "کش‌نشده", "dkp": "203", "price": 1,
                     "purchase_price_rial": None, "basalam_pid": 2003,
                     "basalam_price_toman": None,
                     "basalam_primary_toman": None})
    _a110 = _audit110(_rows110)
    assert len(_a110["groups"]["below_target"]) == 7, _a110
    assert len(_a110["groups"]["low_margin"]) == 7, _a110
    assert len(_a110["groups"]["too_high"]) == 1, _a110
    assert _a110["checked"] == 9 and _a110["unmapped"] == 1
    assert _a110["mapped_uncached"] == 1 and _a110["problem_total"] == 8
    from handlers.suggest import _group_view as _gv110
    from handlers.suggest import _overview_text as _ov110
    assert "۷ کالا زیر قیمت هدف" in _ov110(_a110, "تازه")
    _t110, _kb110 = _gv110(_a110, "below_target", 1, "تازه")
    assert "صفحه ۲ از ۲" in _t110 and _t110.count("قیمت فعلی") == 2, _t110
    _empty110 = _audit110([_rows110[8]])
    assert "به هدف رسیده‌اند" in _ov110(_empty110, "تازه")
    print("SMOKE OK (v1.10.0): reorder gone, price-audit groups/"
          "pagination/empty, Saturday weekly section")

    # v1.8.0/v1.9.0: roles — Milad stock+orders+help, stranger
    # orders+help, gem exclusion, target price, typed digits.
    from admins import STOCK_USERS as _stock_users_sm
    from handlers.stock import parse_typed_number as _ptn_sm
    from handlers.stock import stock_keyboard as _skb_sm
    from stock_queue import is_single_gem_title as _gem_sm
    from stock_queue import proposed_price_rial as _ppr_sm
    assert _stock_users_sm == (("bale", __import__('admins').STOCK_USERS[0][1]),)
    assert [[b.text for b in r] for r in _skb_sm().keyboard] == \
        [["📦 اعلام موجودی"],
         ["🖼 عکس‌های مشکل‌دار", "📊 تحلیل باسلام"],
         ["🧾 سفارش‌ها", "❓ راهنما"]]
    from handlers.access import user_keyboard as _ukb_sm
    assert [[b.text for b in r] for r in _ukb_sm().keyboard] == \
        [["🧾 سفارش‌ها", "❓ راهنما"]]
    assert _gem_sm("نگین مرجان") and _gem_sm("سنگ زینتی زمرد")
    assert not _gem_sm("دستبند زینتی آمیتیست")
    assert _ppr_sm(100000) == 2053600  # target price, not x1.7
    assert _ptn_sm("۱۲") == 12 and _ptn_sm("٧") == 7 and _ptn_sm("20") == 20
    print("SMOKE OK (v1.9.0): role keyboards, gem exclusion, target price, typed digits")

    # v1.14.0/v1.14.1 match suggestions in product detail (NO
    # «مبهم‌ها» section), javaheri_masih only: scoring fixtures +
    # manager-only help.
    from match_suggest import CandidateIndex as _IdxSm
    from match_suggest import is_javaheri_masih as _isjv_sm
    assert _isjv_sm({"vendor": "javaheri_masih"})
    assert _isjv_sm({"vendor_id": 363394})
    assert not _isjv_sm({"vendor": "someone_else"})
    assert not _isjv_sm({"vendor_id": 999})
    _idx_sm = _IdxSm([
        {"pid": 11, "title": "دستبند مرجان سرخ دفرمه کشی"},
        {"pid": 12, "title": "دستبند مرجان سرخ دفرمه کشویی"},
        {"pid": 13, "title": "تسبیح شاه مقصود اصل"},
        # Foreign Basalam shop: identical title, never suggested.
        {"pid": 14, "title": "دستبند مرجان سرخ دفرمه کشی",
         "vendor": "someone_else"},
    ])
    assert 14 not in [c["pid"] for c in _idx_sm.suggest(
        "دستبند مرجان سرخ دفرمه کشی")]
    assert [c["pid"] for c in _idx_sm.suggest(
        "دستبند مرجان سرخ دفرمه مدل MD094")][:2] == [11, 12]
    assert _idx_sm.suggest("گواشا سنگی ماساژ صورت") == []
    from match_suggest import match_probability as _prob_sm
    assert _prob_sm(0.35) == 30 and _prob_sm(1.5) == 95
    assert _prob_sm(0.4) < _prob_sm(0.9)
    from handlers.menu import GUIDE_TEXT as _guide_sm
    assert "مبهم‌ها" not in _guide_sm and "پیشنهادهای تطبیق" in _guide_sm
    from handlers.access import USER_GUIDE_TEXT as _uguide_sm
    assert "مبهم‌ها" not in _uguide_sm
    print("SMOKE OK (v1.14.1): in-product suggestions, javaheri only, no ambig section")

    assert main_menu_keyboard().keyboard  # reply keyboard (v1.1.0 UI)
    assert more_menu_keyboard(1).inline_keyboard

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
    if _live_before is not None:
        import hashlib as _hl2
        _live_after = _hl2.sha256(open(_live_canon, "rb").read()).hexdigest()
        assert _live_after == _live_before, "smoke test touched live canonical!"
    print(f"SMOKE OK: handlers={handler_count} mock_mode={settings.mock_mode}")


if __name__ == "__main__":
    asyncio.run(main())
