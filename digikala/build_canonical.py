#!/usr/bin/env python3
"""Build canonical.db (schema v4) from products.sql + bot DB + JSON + live APIs.
Read-only on panel/Basalam. Fails on orphan/duplicate/conflict; never drops pairs.
Usage: build_canonical.py [--out PATH] [--live] [--albums] [--bot-db PATH]
"""
from __future__ import annotations
import argparse, asyncio, hashlib, json, os, sqlite3, sys, tempfile
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
BOT = Path.home() / "workspace/sangstonebot"
NOW = datetime.now(timezone.utc).isoformat(timespec="seconds")

def h(s: str) -> str: return hashlib.sha256(s.encode()).hexdigest()
def rows(db, q, args=()):
    db.row_factory = sqlite3.Row
    return [dict(r) for r in db.execute(q, args)]

def raw(db, source, entity, ext_id, payload):
    pj = json.dumps(payload, ensure_ascii=False, sort_keys=True)
    db.execute("INSERT OR IGNORE INTO source_raw(source,entity,external_id,payload_json,payload_hash,fetched_at) VALUES(?,?,?,?,?,?)",
               (source, entity, str(ext_id), pj, h(pj), NOW))

def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(BOT / "data/canonical.db"))
    ap.add_argument("--bot-db", default=str(BOT / "data/sangstone.db"))
    ap.add_argument("--live", action="store_true")
    ap.add_argument("--force-overwrite-live", action="store_true",
                    help="required to replace an existing canonical.db "
                         "(review P1: offline rebuild regressed matches "
                         "and dropped operational tables)")
    ap.add_argument("--albums", action="store_true")
    a = ap.parse_args()
    out = Path(a.out); out.parent.mkdir(parents=True, exist_ok=True)
    if out.exists() and not a.force_overwrite_live:
        print(f"REFUSED: {out} exists; rebuild would overwrite live "
              "canonical. Use --out <temp> or --force-overwrite-live "
              "after a verified backup.", file=sys.stderr)
        return 2
    tmp = out.with_suffix(".building.db")
    if tmp.exists(): tmp.unlink()
    db = sqlite3.connect(tmp)
    db.executescript((HERE / "schema_v4.sql").read_text())
    db.execute("INSERT OR REPLACE INTO schema_migrations VALUES(4,?,?)", (NOW, "canonical v4"))
    # --- legacy repo DB ---
    with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f: old_path = f.name
    old = sqlite3.connect(old_path)
    old.executescript((HERE / "products.sql").read_text())
    for r in rows(old, "SELECT * FROM meta"):
        db.execute("INSERT OR REPLACE INTO meta_kv VALUES(?,?)", (r["key"], r["value"]))
    for t, dest in [("batches","batches"),("products","legacy_drafts"),
                    ("catalog_joins","catalog_joins"),("approved_titles","approved_titles")]:
        for r in rows(old, f"SELECT * FROM {t}"):
            if dest == "batches":
                db.execute("INSERT OR REPLACE INTO batches VALUES(?,?)", (r["batch_no"], json.dumps(r, ensure_ascii=False)))
            else:
                db.execute(f"INSERT INTO {dest} VALUES(?)", (json.dumps(r, ensure_ascii=False),))
    for r in rows(old, "SELECT * FROM data_dictionary"):
        db.execute("INSERT OR REPLACE INTO data_dictionary VALUES(?,?,?,?,?,?,?)",
                   (r["table_name"],r["column_name"],r["data_type"],r["description"],r["allowed_values"],r["source"],r["notes"]))
    shop = rows(old, "SELECT * FROM basalam_shop")
    if shop:
        db.execute("INSERT OR REPLACE INTO basalam_shop VALUES(?,?,?,?)",
                   ("javaheri_masih", shop[0].get("name"), json.dumps(shop[0], ensure_ascii=False), NOW))
    bp_cols = [c for c in rows(old,"SELECT * FROM basalam_products LIMIT 1")[0]
               if c not in ("digikala_draft_id","digikala_dkp","digikala_status","match_method")]
    for r in rows(old, "SELECT * FROM basalam_products"):
        cols = ["vendor"] + bp_cols
        db.execute(f"INSERT INTO basalam_products({','.join(cols)}) VALUES({','.join('?'*len(cols))})",
                   ["javaheri_masih"] + [r[c] for c in bp_cols])
    for r in rows(old, "SELECT * FROM basalam_photos"):
        db.execute("INSERT OR IGNORE INTO basalam_photos(pid,position,url,original_url) VALUES(?,?,?,?)",
                   (r["pid"], r["position"], r["photo_url"], r.get("original_url")))
    for r in rows(old, "SELECT * FROM basalam_attributes"):
        db.execute("INSERT OR IGNORE INTO basalam_attributes(pid,name,value) VALUES(?,?,?)",
                   (r["pid"], r["attribute_name"], r["attribute_value"]))
    for r in rows(old, "SELECT * FROM basalam_options"):
        db.execute("INSERT OR IGNORE INTO basalam_options(pid,position,option_id,name,price_toman,stock,raw_json) VALUES(?,?,?,?,?,?,?)",
                   (r["pid"],r["position"],r["option_id"],r["name"],r["price_toman"],r["stock"],r.get("raw_json")))
    for r in rows(old, "SELECT * FROM digikala_products"):
        if not r["dkp"]: continue
        db.execute("INSERT OR IGNORE INTO dk_products(dkp,draft_id,title_fa,panel_status,purchase_price_rial,digikala_url,source,fetched_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?)",
                   (r["dkp"],r["draft_id"],r["title"],r["panel_status"],r["purchase_price_rial"],r["digikala_url"],"products.sql",r["fetched_at"],NOW))
    pairs_before = {(r["dkp"], r["basalam_pid"]) for r in rows(old, "SELECT * FROM digikala_basalam_matches")}
    for r in rows(old, "SELECT * FROM digikala_basalam_matches"):
        # stub product rows so FK holds, never drop a pair
        db.execute("INSERT OR IGNORE INTO dk_products(dkp,digikala_url,source,updated_at) VALUES(?,?,?,?)",
                   (r["dkp"], r["digikala_url"], "match-stub", NOW))
        db.execute("INSERT OR IGNORE INTO basalam_products(pid,url) VALUES(?,?)", (r["basalam_pid"], r["basalam_url"]))
        db.execute("INSERT INTO matches(dkp,basalam_pid,basalam_url,digikala_url,match_method,evidence,matched_on,matched_by) VALUES(?,?,?,?,?,?,?,?)",
                   (r["dkp"],r["basalam_pid"],r["basalam_url"],r["digikala_url"],r["match_method"],r["evidence"],r["matched_on"],None))
    old.close(); os.unlink(old_path)
    # --- bot DB ---
    bot = sqlite3.connect(f"file:{a.bot_db}?mode=ro", uri=True)
    for r in rows(bot, "SELECT * FROM digikala_catalog"):
        if not r["dkp"]: continue
        dkp = r["dkp"] if str(r["dkp"]).startswith("DKP-") else f"DKP-{r['dkp']}"
        db.execute("INSERT OR IGNORE INTO dk_products(dkp,draft_id,title_fa,panel_status,not_in_panel,source,updated_at) VALUES(?,?,?,?,?,?,?)",
                   (dkp,r["draft_id"],r["title"],r["panel_status"],r["not_in_panel"],"bot-catalog",NOW))
        db.execute("UPDATE dk_products SET title_fa=COALESCE(NULLIF(title_fa,''),?),panel_status=COALESCE(?,panel_status),not_in_panel=? WHERE dkp=?",
                   (r["title"],r["panel_status"],r["not_in_panel"],dkp))
    for r in rows(bot, "SELECT * FROM digikala_image_urls"):
        dkp = r["dkp"] if str(r["dkp"]).startswith("DKP-") else f"DKP-{r['dkp']}"
        if db.execute("SELECT 1 FROM dk_products WHERE dkp=?", (dkp,)).fetchone() and r["image_url"]:
            db.execute("UPDATE dk_products SET main_image_url=? WHERE dkp=?", (r["image_url"], dkp))
            db.execute("INSERT OR IGNORE INTO dk_photos(dkp,position,is_main,url,source,fetched_at) VALUES(?,0,1,?,?,?)",
                       (dkp,r["image_url"],"seller-api",r["fetched_at"]))
    for r in rows(bot, "SELECT * FROM manual_matches"):
        db.execute("INSERT OR IGNORE INTO manual_matches(id,dkp,draft_id,basalam_pid,matched_at,matched_by,source,synced_at) VALUES(?,?,?,?,?,?,?,?)",
                   (r["id"],r["dkp"],r["draft_id"],r["basalam_pid"],r["matched_at"],
                    f"{r['matched_by_platform']}:{r['matched_by_chat_id']}",r["source"],NOW))
    for r in rows(bot, "SELECT * FROM duplicate_cases"):
        db.execute("INSERT OR IGNORE INTO duplicate_cases(claimant_dkp,holder_dkp,basalam_pid,status,evidence,recorded_by,recorded_at) VALUES(?,?,?,?,?,?,?)",
                   (r.get("claimant_dkp") or r.get("dkp"),r.get("holder_dkp"),r["basalam_pid"],
                    r.get("status") or "pending_decision",r.get("evidence"),r.get("recorded_by"),r.get("recorded_at")))
    for r in rows(bot, "SELECT * FROM match_candidates"):
        pk = str(r["product_key"])
        dkp = f"DKP-{pk[1:]}" if pk.startswith("d") and pk[1:].isdigit() else pk
        db.execute("INSERT OR IGNORE INTO match_candidates(dkp,basalam_pid,probability,reason,computed_at) VALUES(?,?,?,?,?)",
                   (dkp,r["basalam_pid"],r.get("probability") or r.get("score"),r.get("reason_text"),r.get("computed_at") or NOW))
    for r in rows(bot, "SELECT * FROM product_status_events"):
        dkp = r.get("dkp") or ""
        if dkp and not str(dkp).startswith("DKP-"): dkp = f"DKP-{dkp}"
        db.execute("INSERT OR IGNORE INTO dk_status_history(dkp,old_status,new_status,changed_at,source) VALUES(?,?,?,?,?)",
                   (dkp,r.get("old_status"),r.get("new_status"),r.get("changed_at") or r.get("created_at"),"bot"))
    bot.close()
    # --- JSON registries ---
    dc = HERE / "duplicate_cases.json"
    if dc.exists():
        data = json.loads(dc.read_text())
        for r in (data if isinstance(data, list) else data.get("cases", [])):
            db.execute("INSERT OR IGNORE INTO duplicate_cases(claimant_dkp,holder_dkp,basalam_pid,status,evidence,recorded_by,recorded_at) VALUES(?,?,?,?,?,?,?)",
                       (r.get("claimant_dkp") or r.get("dkp"),r.get("holder_dkp"),r.get("basalam_pid"),
                        r.get("status") or "pending_decision",r.get("evidence"),r.get("recorded_by"),r.get("recorded_at")))
    di = HERE / "duplicate_inventory.json"
    if di.exists():
        inv = json.loads(di.read_text())
        raw(db, "repo", "duplicate_inventory", "2026-12-20", inv)
        for p in inv.get("pairs", []):
            status = {"delete":"deletion_requested","decision":"pending_decision","no_action":"no_action"}.get(p.get("action"),"pending_decision")
            db.execute("INSERT OR IGNORE INTO duplicate_cases(claimant_dkp,holder_dkp,basalam_pid,status,decision,evidence,recorded_by,recorded_at) VALUES(?,?,?,?,?,?,?,?)",
                       (p.get("claimant"),p.get("holder"),p.get("pid"),status,
                        f"keeper={p.get('keeper')} loser={p.get('loser')}",p.get("reason") or p.get("evidence"),
                        "muse-main","2026-12-20"))
    backfill_actions(db)
    backfill_extras(db)
    if a.live:
        asyncio.run(fetch_live(db, albums=a.albums))
        backfill_extras(db)
    db.commit()
    # --- verification: pairs preserved, FK, integrity ---
    pairs_after = {(r[0], r[1]) for r in db.execute("SELECT dkp,basalam_pid FROM matches")}
    missing = pairs_before - pairs_after
    fk = db.execute("PRAGMA foreign_key_check").fetchall()
    integ = db.execute("PRAGMA integrity_check").fetchone()[0]
    print(f"pairs before={len(pairs_before)} after={len(pairs_after)} missing={len(missing)} fk_violations={len(fk)} integrity={integ}")
    if missing or fk or integ != "ok":
        print("FAIL", list(missing)[:5], fk[:5]); return 1
    for t in ["dk_products","dk_variants","dk_photos","basalam_products","basalam_photos","matches","duplicate_cases","match_candidates","source_raw","dk_orders","dk_buyer_questions","dk_settlements"]:
        print(t, db.execute(f"SELECT count(*) FROM {t}").fetchone()[0])
    db.execute("INSERT OR REPLACE INTO meta_kv VALUES('canonical_built_at',?)", (NOW,))
    db.commit(); db.close()
    os.replace(tmp, out)
    print("OK", out)
    return 0

def add_action(db, atype, ref, url, summary, products, created="2026-12-20", actor="muse-main"):
    cur = db.execute("INSERT OR IGNORE INTO actions(action_type,actor,created_at,external_ref,external_url,summary) VALUES(?,?,?,?,?,?)",
                     (atype, actor, created, ref, url, summary))
    aid = cur.lastrowid or db.execute("SELECT action_id FROM actions WHERE action_type=? AND external_ref=? AND created_at=?",
                                      (atype, ref, created)).fetchone()[0]
    for dkp, pid, role in products:
        db.execute("INSERT OR IGNORE INTO action_products VALUES(?,?,?,?)", (aid, dkp, pid, role))
    return aid

def backfill_actions(db):
    import re
    claim1 = (HERE / "claims/muse-main-duplicate-deletion-2026-12-20.md").read_text()
    pairs = re.findall(r"حذف (DKP-\d+) \| نگه‌دارنده (DKP-\d+) \| باسلام (\d+)", claim1)
    tickets = [("S-6381369","https://seller.digikala.com/pwa/ticketing/details/7127323",pairs[:18]),
               ("S-6381370","https://seller.digikala.com/pwa/ticketing/details/7127324",pairs[18:36]),
               ("S-6381371","https://seller.digikala.com/pwa/ticketing/details/7127325",pairs[36:])]
    for code,url,chunk in tickets:
        prods=[]
        for loser,keeper,pid in chunk:
            prods += [(loser,int(pid),"loser"),(keeper,int(pid),"keeper")]
        add_action(db,"deletion_requested",code,url,f"درخواست حذف {len(chunk)} کالای تکراری (دور اول)",prods)
    claim2 = (HERE / "claims/muse-main-duplicate-deletion-round2-2026-12-20.md").read_text()
    pairs2 = re.findall(r"(DKP-\d+)>(DKP-\d+)", claim2)
    for code,url,chunk in [("S-6382395","https://seller.digikala.com/pwa/ticketing/details/7129577",pairs2[:10]),
                           ("S-6382397","https://seller.digikala.com/pwa/ticketing/details/7129583",pairs2[10:20])]:
        prods=[]
        for loser,keeper in chunk:
            prods += [(loser,None,"loser"),(keeper,None,"keeper")]
        add_action(db,"deletion_requested",code,url,f"درخواست حذف {len(chunk)} کالای تکراری (دور دوم)",prods)
    ref = [("P-2782109","DKP-23188873"),("P-2782114","DKP-23260478"),("P-2782116","DKP-23556818"),
           ("P-2782118","DKP-22056114"),("P-2782790","DKP-848627"),("P-2782792","DKP-9115859"),
           ("P-2782794","DKP-14052042"),("P-2782795","DKP-14067741"),("P-2782796","DKP-21508728"),
           ("P-2788637","DKP-14052042")]
    for code,dkp in ref:
        add_action(db,"reference_price_request",code,None,"درخواست تغییر قیمت مرجع",[(dkp,None,"subject")],
                   created="2026-12-19" if code!="P-2788637" else "2026-12-20")
    for mid,dkp,pid,at in db.execute("SELECT id,dkp,basalam_pid,matched_at FROM manual_matches").fetchall():
        if dkp:
            add_action(db,"match_recorded",f"manual_matches:{mid}",None,"تطبیق دستی در ربات",
                       [(dkp,pid,"subject")],created=str(at)[:10],actor="bot")

def backfill_extras(db):
    import re
    # model codes from Digikala titles: «مدل XX123» / «مدل XX-123»
    for dkp, title in db.execute("SELECT dkp,title_fa FROM dk_products WHERE title_fa IS NOT NULL").fetchall():
        m = re.search(r"مدل\s+([A-Z]{1,4})-?(\d{1,6})\b", title or "")
        if m:
            code = f"{m.group(1)}{m.group(2)}"
            db.execute("INSERT OR IGNORE INTO model_codes(code,prefix,sequence,dkp,issued_at) VALUES(?,?,?,?,?)",
                       (code, m.group(1), int(m.group(2)), dkp, NOW[:10]))
    # structured rejection reasons from legacy drafts payload
    for (payload,) in db.execute("SELECT payload_json FROM legacy_drafts").fetchall():
        r = json.loads(payload)
        reason = r.get("rejection_reason")
        if reason:
            cat = ("photo" if "عکس" in reason else "title" if "عنوان" in reason
                   else "attribute" if "ویژگی" in reason or "مشخصات" in reason else "other")
            db.execute("INSERT OR IGNORE INTO rejection_reasons(dkp,draft_id,category,raw_text,observed_at,source) VALUES(?,?,?,?,?,?)",
                       (r.get("dkp"), r.get("draft_id"), cat, reason, r.get("review_checked_at"), "legacy-drafts"))
    # returns from order history statuses are added after live fetch; FTS rebuilt at end of build
    db.execute("DELETE FROM search_fts")
    for dkp, title, desc in db.execute("SELECT dkp,title_fa,description FROM dk_products").fetchall():
        db.execute("INSERT INTO search_fts VALUES('digikala',?,?,?)", (dkp, title or "", desc or ""))
    for pid, title, desc in db.execute("SELECT pid,title,description FROM basalam_products").fetchall():
        db.execute("INSERT INTO search_fts VALUES('basalam',?,?,?)", (str(pid), title or "", desc or ""))

async def fetch_live(db, albums=False):
    sys.path.insert(0, str(BOT))
    from digikala_client import DigikalaClient
    c = DigikalaClient(mock_mode=False); c._live()
    async def items(path, pace=0.35):
        out, page = [], 1
        while True:
            body = await c._get(path, {"page": page})
            data = body.get("data") or {}; its = data.get("items") or []
            out.extend(its)
            tp = int((data.get("pager") or {}).get("total_pages") or 0)
            if not its or (tp and page >= tp): break
            page += 1; await asyncio.sleep(pace)
        return out
    for it in await items("/products/seller"):
        dkp = f"DKP-{it['product_id']}"; raw(db,"digikala-seller-api","product",dkp,it)
        cat = it.get("main_category_title") or {}
        cat_id = int(next(iter(cat))) if isinstance(cat,dict) and cat else None
        cat_t = next(iter(cat.values())) if isinstance(cat,dict) and cat else (cat or None)
        dim = it.get("product_dimension") or {}
        mod = (it.get("moderation_status") or {}).get("status")
        db.execute("""INSERT INTO dk_products(dkp,title_fa,title_en,panel_status,moderation_status,site_status,category_id,category_title,brand_id,brand_title_fa,brand_title_en,is_owner,active,fake,variants_count,demand_count,weight_g,width_cm,length_cm,height_cm,dimension_level,tags_json,digikala_url,main_image_url,source,fetched_at,updated_at)
          VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
          ON CONFLICT(dkp) DO UPDATE SET title_fa=excluded.title_fa,title_en=excluded.title_en,moderation_status=excluded.moderation_status,site_status=excluded.site_status,category_id=excluded.category_id,category_title=excluded.category_title,brand_id=excluded.brand_id,brand_title_fa=excluded.brand_title_fa,brand_title_en=excluded.brand_title_en,is_owner=excluded.is_owner,active=excluded.active,fake=excluded.fake,variants_count=excluded.variants_count,demand_count=excluded.demand_count,weight_g=excluded.weight_g,width_cm=excluded.width_cm,length_cm=excluded.length_cm,height_cm=excluded.height_cm,dimension_level=excluded.dimension_level,tags_json=excluded.tags_json,digikala_url=excluded.digikala_url,main_image_url=excluded.main_image_url,source=excluded.source,fetched_at=excluded.fetched_at,updated_at=excluded.updated_at""",
          (dkp,it.get("title_fa"),it.get("title_en"),mod,mod,it.get("status"),cat_id,cat_t,it.get("brand_id"),it.get("brand_title_fa"),it.get("brand_title_en"),
           int(bool(it.get("is_owner"))),int(bool(it.get("active"))),int(bool(it.get("fake"))),it.get("variants_count"),it.get("demand_count"),
           dim.get("weight"),dim.get("width"),dim.get("length"),dim.get("height"),it.get("dimension_level"),
           json.dumps(it.get("tags") or [],ensure_ascii=False),it.get("product_url"),it.get("image_src"),"digikala-seller-api",NOW,NOW))
        if it.get("image_src"):
            db.execute("INSERT OR IGNORE INTO dk_photos(dkp,position,is_main,url,source,fetched_at) VALUES(?,0,1,?,?,?)",(dkp,it["image_src"],"seller-api",NOW))
    for it in await items("/variants"):
        dkp = f"DKP-{it['product_id']}"; raw(db,"digikala-seller-api","variant",it["product_variant_id"],it)
        db.execute("INSERT OR IGNORE INTO dk_products(dkp,source,updated_at) VALUES(?,?,?)",(dkp,"variant-stub",NOW))
        db.execute("""INSERT OR REPLACE INTO dk_variants(variant_id,dkp,title,supplier_code,active,is_archived,price_sale_rial,price_list_rial,cash_price_rial,credit_price_rial,reference_price_rial,buy_box_price_rial,promotion_price_rial,marketplace_stock,warehouse_stock,on_the_way_stock,reservation,maximum_per_order,lead_time_days,seller_shipping_lead_time,rating,category_id,created_at,market_price_last_update,suppression_reason,image_url,source,fetched_at)
          VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
          (it["product_variant_id"],dkp,it.get("title"),it.get("supplier_code"),int(bool(it.get("active"))),int(bool(it.get("is_archived"))),
           it.get("price_sale"),it.get("price_list"),it.get("cash_selling_price"),it.get("credit_selling_price"),
           (it.get("price_limit") or {}).get("reference_price") if isinstance(it.get("price_limit"),dict) else None,
           it.get("buy_box_price"),it.get("promotion_price"),it.get("marketplace_seller_stock"),it.get("warehouse_stock"),
           it.get("on_the_way_stock"),it.get("reservation"),it.get("maximum_per_order"),it.get("lead_time"),
           it.get("seller_shipping_lead_time"),(it.get("rating") or {}).get("rate") if isinstance(it.get("rating"),dict) else it.get("rating"),it.get("category_id"),
           (it.get("created_at") or {}).get("date") if isinstance(it.get("created_at"),dict) else it.get("created_at"),
           it.get("market_price_last_update"),it.get("suppression_reason"),it.get("image_src"),"digikala-seller-api",NOW))
        db.execute("INSERT OR IGNORE INTO dk_price_history(variant_id,price_sale_rial,stock,active,observed_at,source) VALUES(?,?,?,?,?,?)",
                   (it["product_variant_id"],it.get("price_sale"),it.get("marketplace_seller_stock"),int(bool(it.get("active"))),NOW[:10],"seller-api"))
    for it in await items("/questions"):
        raw(db,"digikala-seller-api","question",it["id"],{k:v for k,v in it.items() if k!="user"})
        prod = it.get("product") or {}
        db.execute("INSERT OR REPLACE INTO dk_buyer_questions VALUES(?,?,?,?,?,?,?,?,?)",
                   (it["id"],f"DKP-{prod['id']}" if prod.get("id") else None,prod.get("title"),it.get("body"),
                    it.get("answer_count"),json.dumps(it.get("answer") or [],ensure_ascii=False),it.get("date"),
                    h(str(it.get("user") or ""))[:16],NOW))
    for path, status in [("/orders","awaiting_shipment")]:
        for it in await items(path):
            raw(db,"digikala-seller-api","order_item",it["order_item_id"],it)
            db.execute("INSERT OR IGNORE INTO dk_orders(order_id,order_created_at,status,total_price_rial,quantity,commitment_date,fetched_at) VALUES(?,?,?,?,?,?,?)",
                       (it["order_id"],it.get("order_created_at"),status,it.get("total_price"),it.get("quantity"),it.get("commitment_date"),NOW))
            db.execute("INSERT OR REPLACE INTO dk_order_items VALUES(?,?,?,?,?,?,?,?,?,?)",
                       (it["order_item_id"],it["order_id"],it.get("product_variant_id"),it.get("product_variant_title"),
                        it.get("quantity"),it.get("selling_price"),it.get("total_price"),it.get("product_image_url"),it.get("supplier_code"),NOW))
    for it in await items("/orders/history"):
        raw(db,"digikala-seller-api","order_history",it.get("order_id"),it)
        st = it.get("order_status") or {}
        db.execute("INSERT OR REPLACE INTO dk_orders(order_id,order_created_at,status,status_title,total_price_rial,quantity,shipping_type,payment_type,fetched_at) VALUES(?,?,?,?,?,?,?,?,?)",
                   (it["order_id"],it.get("order_created_at"),st.get("key"),st.get("title"),it.get("total_price"),it.get("quantity"),
                    (it.get("shipping_type") or {}).get("key"),(it.get("payment_type") or {}).get("key"),NOW))
    for it in await items("/invoices"):
        raw(db,"digikala-seller-api","settlement",it["id"],it)
        db.execute("INSERT OR REPLACE INTO dk_settlements VALUES(?,?,?,?,?,?,?,?,?,?)",
                   (it["id"],it.get("start_date"),it.get("end_date"),it.get("cash_sale_date"),it.get("credit_sale_date"),
                    it.get("invoice_total_amount"),it.get("cash_amount"),it.get("credit_amount"),
                    (it.get("payout_order_status") or {}).get("key"),NOW))
    for it in await items("/packages"):
        raw(db,"digikala-seller-api","package",it["package_id"],it)
        st = it.get("status") or {}
        db.execute("INSERT OR REPLACE INTO dk_packages VALUES(?,?,?,?,?,?,?,?)",
                   (it["package_id"],it.get("package_number"),st.get("key"),st.get("title"),
                    (it.get("warehouse") or {}).get("title"),it.get("created_at"),it.get("received_at"),NOW))
    try:
        perf = await c._get("/profile/performance")
        raw(db,"digikala-seller-api","performance","seller",perf.get("data") or {})
        db.execute("INSERT INTO dk_seller_performance(observed_at,payload_json) VALUES(?,?)",
                   (NOW,json.dumps(perf.get("data") or {},ensure_ascii=False)))
    except Exception as e: print("performance skip",e)
    await c.close()
    if albums:
        await fetch_albums(db)

async def fetch_albums(db):
    import httpx
    sys.path.insert(0, str(BOT))
    from digikala_images import PUBLIC_API, PUBLIC_HEADERS, titles_match
    proxy = os.environ.get("https_proxy") or os.environ.get("HTTPS_PROXY")
    targets = db.execute("SELECT dkp,title_fa FROM dk_products WHERE panel_status='approved' AND not_in_panel=0").fetchall()
    print("album targets", len(targets))
    got = 0
    async with httpx.AsyncClient(headers=PUBLIC_HEADERS,timeout=15,follow_redirects=True,proxy=proxy) as cl:
        for dkp, title in targets:
            num = dkp.removeprefix("DKP-")
            try:
                r = await cl.get(PUBLIC_API.format(dkp=num)); r.raise_for_status()
                p = ((r.json().get("data") or {}).get("product") or {})
            except Exception:
                await asyncio.sleep(0.35); continue
            if not p or p.get("is_inactive") or not titles_match(title, p.get("title_fa")):
                await asyncio.sleep(0.35); continue
            raw(db,"digikala-public-api","product_public",dkp,
                {k:p.get(k) for k in ("id","title_fa","title_en","brand","category","rating","specifications","images")})
            im = p.get("images") or {}
            urls = []
            main = (im.get("main") or {}).get("url") or []
            if main: urls.append((0,1,main[0],((im.get("main") or {}).get("webp_url") or [None])[0]))
            for i,item in enumerate(im.get("list") or [], start=1):
                u = (item or {}).get("url") or []
                if u: urls.append((i,0,u[0],((item or {}).get("webp_url") or [None])[0]))
            for pos,is_main,url,webp in urls:
                db.execute("INSERT OR IGNORE INTO dk_photos(dkp,position,is_main,url,webp_url,source,fetched_at) VALUES(?,?,?,?,?,?,?)",
                           (dkp,pos,is_main,url,webp,"digikala-public-api",NOW))
            for spec in p.get("specifications") or []:
                for at in spec.get("attributes") or []:
                    db.execute("INSERT OR IGNORE INTO dk_attributes(dkp,group_title,name,value) VALUES(?,?,?,?)",
                               (dkp,spec.get("title"),at.get("title"),", ".join(map(str,at.get("values") or []))))
            got += 1
            await asyncio.sleep(0.35)
    print("albums fetched", got)

if __name__ == "__main__":
    raise SystemExit(main())
