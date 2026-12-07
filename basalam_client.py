"""Basalam adapter for reorder suggestions (shop: javaheri_masih).

Live Basalam access is via the project's existing read-only Basalam
connection when available; this module is deliberately small: it only
needs stock per product, and turns (sales, stock) into a reorder list.
In mock mode it returns deterministic sample stock so the /reorder flow
can be tested offline. TODO: wire the live path to the real Basalam
client/token once supplied — no endpoint is guessed here.
"""
from __future__ import annotations

from dataclasses import dataclass

SHOP = "javaheri_masih"


@dataclass
class BasalamClient:
    mock_mode: bool = True
    api_key: str = ""

    async def get_stock(self, product_id: str) -> dict:
        if self.mock_mode:
            # Sample: low stock on the fast seller, plenty on the slow one.
            sample = {
                "DKP-23242884": {"product_id": product_id, "stock": 2, "basalam_price": 320_000},
                "DKP-23242890": {"product_id": product_id, "stock": 12, "basalam_price": 610_000},
                "DKP-23242894": {"product_id": product_id, "stock": 1, "basalam_price": 900_000},
                "DKP-23242900": {"product_id": product_id, "stock": 9, "basalam_price": 430_000},
            }
            return sample.get(product_id, {"product_id": product_id, "stock": 5, "basalam_price": 0})
        raise NotImplementedError("TODO: wire live Basalam stock lookup (shop javaheri_masih).")

    async def suggest_reorder(self, sales: list[dict]) -> list[dict]:
        """sales: [{'product_id','title','sales_per_day','stock'}...]
        Suggest reordering when stock covers < 14 days of sales."""
        suggestions = []
        for item in sales:
            speed = float(item.get("sales_per_day") or 0)
            stock = int(item.get("stock") or 0)
            if speed <= 0:
                continue
            days_left = stock / speed
            if days_left < 14:
                need = max(0, int(30 * speed) - stock)
                suggestions.append({
                    "product_id": item["product_id"], "title": item.get("title", item["product_id"]),
                    "stock": stock, "sales_per_day": speed,
                    "days_left": round(days_left, 1), "suggested_qty": need,
                })
        return sorted(suggestions, key=lambda s: s["days_left"])
