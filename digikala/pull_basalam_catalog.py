#!/usr/bin/env python3
"""Pull the full Basalam catalog of shop javaheri_masih and turn the snapshot
into rows for the basalam_* tables of digikala/products.sql.

Read-only on Basalam. Mirrors the vendored basalam-mcp server's request shape
(same hosts, GET, no auth) with plain `requests`. Egress proxy comes from the
https_proxy environment variable; never hardcode it.

Normally driven by build_products_sql.py:
  python3 build_products_sql.py                  # rebuild DB from committed snapshot
  python3 build_products_sql.py --refresh-basalam  # re-pull Basalam, update snapshot, rebuild

Snapshot layout (committed, so any account rebuilds the identical database):
  digikala/basalam_snapshot/shop.json          raw vendor profile
  digikala/basalam_snapshot/list.json          list scan (totals, passes, cards by pid)
  digikala/basalam_snapshot/details.jsonl.gz   one line per product: {pid, fetched_at, detail}
  digikala/basalam_snapshot/meta.json          snapshot_at + pull counts
  digikala/basalam_snapshot/digikala_panel_products.json  OPTIONAL panel-list extract
      {"completed": [{"dkp": "DKP-...", "title": "...", "status": "..."}],
       "incomplete": [{"draft_id": 123, "title": "..."}]}
      When present, title matching also runs against panel titles.

The working checkpoint lives in ~/workspace/basalam-catalog/snapshot/ (plain
details.jsonl, append-only) so an interrupted pull resumes without refetching.

Rate-limit discipline: on 403 wait 60s and retry the same request once; on 429
wait (Retry-After or 60s/120s backoff) and retry at most twice. If a block
persists, stop, keep the checkpoint, and raise Blocked.
"""
from __future__ import annotations

import gzip
import json
import re
import time
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

VENDOR = "javaheri_masih"
CORE = "https://core.basalam.com/api_v2"
SERVICES = "https://services.basalam.com/web/v1"
SITE = "https://basalam.com"
HEADERS = {
    "Accept": "application/json",
    "Accept-Language": "fa-IR,fa;q=0.9,en;q=0.8",
    "Origin": SITE,
    "Referer": f"{SITE}/",
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
    ),
}
HERE = Path(__file__).resolve().parent
COMMITTED_SNAPSHOT = HERE / "basalam_snapshot"
WORK_SNAPSHOT = Path.home() / "workspace/basalam-catalog/snapshot"

# raw_json per product would add ~10-25 KB x ~6.5k products to products.sql,
# pushing it past the size guard; the committed snapshot holds the raw data.
INCLUDE_RAW_JSON = False


class Blocked(Exception):
    """Persistent 403/429: stop the pull, keep the checkpoint."""


def now_iso() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


# ---------------------------------------------------------------------- pull

class Puller:
    def __init__(self, delay: float = 0.35):
        import requests  # only needed for pulling, not for rebuilding

        self._requests = requests
        self.delay = delay
        self.session = requests.Session()  # proxies from https_proxy env
        self.session.headers.update(HEADERS)
        self.requests_made = 0

    def get(self, url: str, params: dict | None = None):
        retries_403 = retries_429 = retries_net = 0
        while True:
            try:
                r = self.session.get(url, params=params, timeout=25)
            except self._requests.RequestException:
                retries_net += 1
                if retries_net > 2:
                    raise
                time.sleep(2 * retries_net)
                continue
            self.requests_made += 1
            if r.status_code == 403:
                if retries_403 >= 1:
                    raise Blocked(f"403 persisted on {url}")
                retries_403 += 1
                print(f"  403 on {url}; waiting 60s, retrying once", flush=True)
                time.sleep(60)
                continue
            if r.status_code == 429:
                if retries_429 >= 2:
                    raise Blocked(f"429 persisted on {url}")
                retries_429 += 1
                wait = r.headers.get("Retry-After", "")
                wait_s = float(wait) if wait.replace(".", "", 1).isdigit() else 60 * retries_429
                print(f"  429 on {url}; waiting {wait_s:.0f}s (retry {retries_429}/2)", flush=True)
                time.sleep(wait_s)
                continue
            if r.status_code >= 500:
                retries_net += 1
                if retries_net > 2:
                    return r.status_code, None
                time.sleep(2 * retries_net)
                continue
            time.sleep(self.delay)
            if r.status_code == 404:
                return 404, None
            r.raise_for_status()
            return r.status_code, r.json()


def _scan_list(p: Puller, shop_count: int) -> dict:
    """Full list scan, newest first, 30/page, dedupe by pid.

    Neighbouring pages can repeat products and the search layer can drop rows,
    so if the unique count falls short of the reported total, extra passes
    with other sorts fill the gaps (first-seen card wins).
    """
    cards: dict[int, dict] = {}
    passes, total = [], None
    for sort in ("newest", "price", "pricedesc", "sales"):
        if sort != "newest" and total is not None and len(cards) >= total:
            break
        start, seen, pass_total = 0, 0, None
        while True:
            _, body = p.get(
                f"{SERVICES}/search/product/search",
                {"sort": sort, "from": start, "size": 30,
                 "filters.vendorIdentifier": VENDOR},
            )
            rows = body.get("products") or []
            pass_total = (body.get("meta") or {}).get("count", pass_total)
            for row in rows:
                seen += 1
                cards.setdefault(int(row["id"]), row)
            start += 30
            if not rows or (pass_total is not None and start >= pass_total):
                break
        total = pass_total if total is None else total
        passes.append({"sort": sort, "rows_seen": seen, "total_reported": pass_total,
                       "unique_after_pass": len(cards)})
        print(f"list pass {sort}: rows={seen} total={pass_total} "
              f"unique={len(cards)} shop_count={shop_count}", flush=True)
        if total is not None and len(cards) >= total:
            break
    return {
        "scanned_at": now_iso(),
        "total_reported": total,
        "shop_product_count": shop_count,
        "unique_pids": len(cards),
        "passes": passes,
        "cards": {str(k): cards[k] for k in sorted(cards)},
    }


def pull_catalog(delay: float = 0.35) -> dict:
    """Refresh the working checkpoint, then write the committed snapshot."""
    import requests

    WORK_SNAPSHOT.mkdir(parents=True, exist_ok=True)
    p = Puller(delay)
    _, shop = p.get(f"{CORE}/vendor/identifier/{VENDOR}")
    (WORK_SNAPSHOT / "shop.json").write_text(
        json.dumps(shop, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"shop: {shop.get('title')} id={shop.get('id')} "
          f"products={shop.get('product_count')}", flush=True)

    listing = _scan_list(p, int(shop.get("product_count") or 0))
    (WORK_SNAPSHOT / "list.json").write_text(
        json.dumps(listing, ensure_ascii=False), encoding="utf-8")

    details_path = WORK_SNAPSHOT / "details.jsonl"
    done: set[int] = set()
    if details_path.exists():
        with details_path.open(encoding="utf-8") as f:
            for line in f:
                if line.strip():
                    done.add(int(json.loads(line)["pid"]))
    todo = [pid for pid in sorted(int(k) for k in listing["cards"]) if pid not in done]
    print(f"details: {len(done)} checkpointed, {len(todo)} to fetch", flush=True)
    failures, fetched, t0 = [], 0, time.time()
    with details_path.open("a", encoding="utf-8") as out:
        for i, pid in enumerate(todo, 1):
            try:
                status, body = p.get(f"{CORE}/product/{pid}")
            except Blocked:
                (WORK_SNAPSHOT / "failures.json").write_text(
                    json.dumps(failures, ensure_ascii=False, indent=1), encoding="utf-8")
                raise
            except requests.RequestException as e:
                failures.append({"pid": pid, "error": type(e).__name__})
                continue
            if status == 404 or body is None:
                failures.append({"pid": pid, "error": f"HTTP {status}"})
                continue
            out.write(json.dumps({"pid": pid, "fetched_at": now_iso(), "detail": body},
                                 ensure_ascii=False) + "\n")
            out.flush()
            fetched += 1
            if i % 250 == 0 or i == len(todo):
                rate = i / max(time.time() - t0, 1)
                eta = (len(todo) - i) / rate / 60 if rate else 0
                print(f"  details {i}/{len(todo)} fetched={fetched} "
                      f"failures={len(failures)} eta~{eta:.0f}min", flush=True)
    (WORK_SNAPSHOT / "failures.json").write_text(
        json.dumps(failures, ensure_ascii=False, indent=1), encoding="utf-8")

    # Sales counts: the detail API reports salesCount 0 and the list card
    # undercounts (159 vs 217 on pid 18048336), so read the same stats
    # endpoint the product page / bs_product tool uses, checkpointed alike.
    stats_path = WORK_SNAPSHOT / "stats.jsonl"
    stats_done: set[int] = set()
    if stats_path.exists():
        with stats_path.open(encoding="utf-8") as f:
            for line in f:
                if line.strip():
                    stats_done.add(int(json.loads(line)["pid"]))
    stats_todo = [pid for pid in sorted(int(k) for k in listing["cards"])
                  if pid not in stats_done]
    print(f"sales stats: {len(stats_done)} checkpointed, {len(stats_todo)} to fetch",
          flush=True)
    stats_failures, t0 = [], time.time()
    with stats_path.open("a", encoding="utf-8") as out:
        for i, pid in enumerate(stats_todo, 1):
            try:
                status, body = p.get(
                    f"{SERVICES}/order-processing/orders-calculate-stats",
                    {"product_id": pid,
                     "resource_count": "number-of-sales-per-product"})
            except Blocked:
                raise
            except requests.RequestException as e:
                stats_failures.append({"pid": pid, "error": type(e).__name__})
                continue
            if status == 404 or body is None:
                stats_failures.append({"pid": pid, "error": f"HTTP {status}"})
                continue
            out.write(json.dumps({"pid": pid, "sales_count": body.get("result"),
                                  "fetched_at": now_iso()}, ensure_ascii=False) + "\n")
            out.flush()
            if i % 500 == 0 or i == len(stats_todo):
                rate = i / max(time.time() - t0, 1)
                eta = (len(stats_todo) - i) / rate / 60 if rate else 0
                print(f"  sales stats {i}/{len(stats_todo)} "
                      f"failures={len(stats_failures)} eta~{eta:.0f}min", flush=True)

    meta = {
        "snapshot_at": now_iso(),
        "shop_product_count": shop.get("product_count"),
        "list_total_reported": listing["total_reported"],
        "list_unique_pids": listing["unique_pids"],
        "details_checkpointed": len(done) + fetched,
        "detail_failures": failures,
        "stats_failures": stats_failures,
        "requests_made": p.requests_made,
    }
    (WORK_SNAPSHOT / "meta.json").write_text(
        json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
    write_committed_snapshot()
    print("pull summary:", json.dumps({k: v for k, v in meta.items()
                                       if k != "detail_failures"}, ensure_ascii=False),
          f"failures={len(failures)}", flush=True)
    return meta


def write_committed_snapshot() -> None:
    """Copy the working checkpoint into digikala/basalam_snapshot/ (gz, mtime=0
    so identical input gives identical bytes)."""
    COMMITTED_SNAPSHOT.mkdir(parents=True, exist_ok=True)
    for name in ("shop.json", "meta.json"):
        src = WORK_SNAPSHOT / name
        if src.exists():
            (COMMITTED_SNAPSHOT / name).write_bytes(src.read_bytes())
    # Trim list cards to the fields the build/report needs (raw cards are
    # ~18 MB of search-index noise); the working checkpoint keeps them whole.
    listing = json.loads((WORK_SNAPSHOT / "list.json").read_text(encoding="utf-8"))
    keep = ("id", "name", "price", "primaryPrice", "stock", "IsAvailable",
            "sales_count", "categoryTitle", "has_variation", "isFreeShipping")
    listing["cards"] = {k: {f: v.get(f) for f in keep}
                        for k, v in listing["cards"].items()}
    (COMMITTED_SNAPSHOT / "list.json").write_text(
        json.dumps(listing, ensure_ascii=False), encoding="utf-8")
    for src_name, dst_name in (("details.jsonl", "details.jsonl.gz"),
                               ("stats.jsonl", "stats.jsonl.gz")):
        src = WORK_SNAPSHOT / src_name
        if src.exists():
            with open(COMMITTED_SNAPSHOT / dst_name, "wb") as fh:
                with gzip.GzipFile(filename="", mode="wb", fileobj=fh, mtime=0,
                                   compresslevel=9) as gz:
                    gz.write(src.read_bytes())


# ------------------------------------------------------------------ snapshot

def find_snapshot() -> Path:
    """Committed snapshot first (identical for every account), then the local
    working checkpoint. Fail loudly when neither exists: silently dropping
    the Basalam tables would lose another account's data."""
    if (COMMITTED_SNAPSHOT / "details.jsonl.gz").exists():
        return COMMITTED_SNAPSHOT
    if (WORK_SNAPSHOT / "details.jsonl").exists():
        return WORK_SNAPSHOT
    raise FileNotFoundError(
        "Basalam snapshot missing: neither "
        f"{COMMITTED_SNAPSHOT}/details.jsonl.gz nor {WORK_SNAPSHOT}/details.jsonl "
        "exists. Run: python3 build_products_sql.py --refresh-basalam")


def load_snapshot(snap: Path) -> dict:
    shop = json.loads((snap / "shop.json").read_text(encoding="utf-8"))
    listing = json.loads((snap / "list.json").read_text(encoding="utf-8"))
    meta = {}
    if (snap / "meta.json").exists():
        meta = json.loads((snap / "meta.json").read_text(encoding="utf-8"))
    details: dict[int, dict] = {}
    gz = snap / "details.jsonl.gz"
    if gz.exists():
        fh = gzip.open(gz, "rt", encoding="utf-8")
    else:
        fh = (snap / "details.jsonl").open(encoding="utf-8")
    with fh:
        for line in fh:
            if line.strip():
                rec = json.loads(line)
                details[int(rec["pid"])] = rec  # last write wins on refetch
    stats: dict[int, int | None] = {}
    stats_gz, stats_plain = snap / "stats.jsonl.gz", snap / "stats.jsonl"
    if stats_gz.exists() or stats_plain.exists():
        fh = gzip.open(stats_gz, "rt", encoding="utf-8") if stats_gz.exists() \
            else stats_plain.open(encoding="utf-8")
        with fh:
            for line in fh:
                if line.strip():
                    rec = json.loads(line)
                    stats[int(rec["pid"])] = rec.get("sales_count")
    panel = _load_panel()
    return {"shop": shop, "listing": listing, "meta": meta,
            "details": details, "stats": stats, "panel": panel, "path": snap}


PANEL_STATUS_FA = {
    "تایید شده": "approved", "تأیید شده": "approved",
    "نیاز به ویرایش": "needs_edit", "نیاز به ویرایش مجدد": "needs_reedit", "در حال بررسی": "in_review",
    "حذف شده": "deleted", "کالای تکراری": "duplicate",
    "تکمیل نشده": "incomplete_draft", "ناقص": "incomplete_draft",
}


def _panel_dkp(value):
    if value is None:
        return None
    s = str(value).strip()
    return s if s.upper().startswith("DKP-") else f"DKP-{s}"


def _load_panel() -> dict | None:
    """Panel-list snapshot: panel_completed.json + panel_incomplete.json in
    the committed snapshot folder (legacy combined digikala_panel_products.json
    also accepted). Normalized to {completed:[{dkp,status,title}],
    incomplete:[{draft_id,status,title}], fetched_at} with DKP- codes and
    English status values."""
    completed, incomplete, fetched = [], [], None
    found = False
    for name, sink in (("panel_completed.json", completed),
                       ("panel_incomplete.json", incomplete)):
        path = COMMITTED_SNAPSHOT / name
        if not path.exists():
            continue
        found = True
        data = json.loads(path.read_text(encoding="utf-8"))
        fetched = fetched or data.get("extracted_at") or data.get("fetched_at")
        rows = data if isinstance(data, list) else (
            data.get("products") or data.get("drafts") or data.get("items") or [])
        for r in rows:
            sink.append({
                "dkp": _panel_dkp(r.get("dkp")),
                "draft_id": r.get("draft_id") or r.get("id"),
                "title": r.get("title"),
                "status": PANEL_STATUS_FA.get(r.get("status"), r.get("status")),
            })
    legacy = COMMITTED_SNAPSHOT / "digikala_panel_products.json"
    if legacy.exists():
        found = True
        data = json.loads(legacy.read_text(encoding="utf-8"))
        fetched = fetched or data.get("fetched_at") or data.get("extracted_at")
        for r in data.get("completed") or []:
            completed.append({"dkp": _panel_dkp(r.get("dkp")),
                              "draft_id": r.get("draft_id"),
                              "title": r.get("title"),
                              "status": PANEL_STATUS_FA.get(r.get("status"),
                                                            r.get("status"))})
        for r in data.get("incomplete") or []:
            incomplete.append({"dkp": _panel_dkp(r.get("dkp")),
                               "draft_id": r.get("draft_id") or r.get("id"),
                               "title": r.get("title"),
                               "status": PANEL_STATUS_FA.get(r.get("status"),
                                                             r.get("status"))})
    if not found:
        return None
    return {"completed": completed, "incomplete": incomplete,
            "fetched_at": fetched}


# ------------------------------------------------------------------- mapping

_FA_DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")


def normalize_title(title: str | None) -> str:
    """Normalization for title_near matching: whitespace, ZWNJ, Arabic/Persian
    letter variants, digits. Nothing else — no stemming, no word drops."""
    if not title:
        return ""
    t = title.translate(_FA_DIGITS)
    t = t.replace("‌", " ").replace("ي", "ی").replace("ك", "ک") \
         .replace("ة", "ه").replace("ؤ", "و").replace("ـ", "")
    t = re.sub(r"[+،؛:()«»\[\]{}/\\|_-]+", " ", t)
    return re.sub(r"\s+", " ", t).strip()


def _candidate(key, draft_id=None, dkp=None, status=None, catalog_dkp=None,
               panel_status=None):
    return {"key": key, "draft_id": draft_id, "dkp": dkp, "status": status,
            "catalog_dkp": catalog_dkp, "panel_status": panel_status}


def compute_mapping(basalam_titles: dict[int, str], products: list[dict],
                    catalog: list[dict], approved: list[dict],
                    panel: dict | None) -> tuple[dict[int, dict], dict]:
    """Per Basalam pid: digikala_draft_id/dkp/status + match_method.

    Recorded matches (products.basalam_pid / catalog_joins.basalam_pid) win.
    Remaining pids are title-matched (exact, then normalized) against
    products old/new titles, approved titles, catalog basalam titles and,
    when present, the panel-list snapshot. A title match is accepted only
    when unique on both sides; ambiguous titles stay unmatched and are
    counted/listed in the returned report. Derived matches are never
    presented as recorded fact (match_method says how each was found).
    """
    mapping: dict[int, dict] = {}
    report = {"ambiguous_titles": [], "both_recorded": []}

    by_pid_products: dict[int, list[dict]] = defaultdict(list)
    for p in products:
        if p.get("basalam_pid"):
            by_pid_products[int(p["basalam_pid"])].append(p)
    by_pid_catalog = {int(c["basalam_pid"]): c for c in catalog if c.get("basalam_pid")}

    for pid in basalam_titles:
        prods = by_pid_products.get(pid) or []
        cat = by_pid_catalog.get(pid)
        completed = [p for p in prods if p.get("dkp")]
        if completed:
            row = sorted(completed, key=lambda p: p["draft_id"])[0]
            mapping[pid] = {"digikala_draft_id": row["draft_id"],
                            "digikala_dkp": row["dkp"],
                            "digikala_status": "published",
                            "match_method": "recorded"}
            if cat and cat.get("variant_id"):
                report["both_recorded"].append(pid)
        elif cat and cat.get("variant_id"):
            mapping[pid] = {"digikala_draft_id": None,
                            "digikala_dkp": cat.get("catalog_dkp"),
                            "digikala_status": "catalog_joined",
                            "match_method": "recorded"}
        elif prods:
            row = sorted(prods, key=lambda p: p["draft_id"])[0]
            mapping[pid] = {"digikala_draft_id": row["draft_id"],
                            "digikala_dkp": None,
                            "digikala_status": "draft_parked",
                            "match_method": "recorded"}

    # Title candidates from every Digikala-side title source, deduped by
    # identity (same DKP seen in products + approved + panel = one candidate).
    candidates: dict[str, dict] = {}
    title_to_keys: dict[str, set[str]] = defaultdict(set)

    def add_candidate(cand: dict, titles: list[str | None]):
        old = candidates.get(cand["key"])
        if old:  # merge: fill gaps, keep first non-null identity fields
            for k, v in cand.items():
                if old.get(k) is None and v is not None:
                    old[k] = v
        else:
            candidates[cand["key"]] = cand
        for t in titles:
            if t:
                title_to_keys[t].add(cand["key"])

    for p in products:
        key = p["dkp"] if p.get("dkp") else f"draft:{p['draft_id']}"
        add_candidate(_candidate(key, draft_id=p["draft_id"], dkp=p.get("dkp"),
                                 status=p.get("status")),
                      [p.get("old_title"), p.get("new_title")])
    for a in approved:
        add_candidate(_candidate(a["dkp"], dkp=a["dkp"], status="approved"),
                      [a.get("title")])
    for c in catalog:
        if c.get("variant_id"):
            add_candidate(_candidate(c["catalog_dkp"], dkp=c.get("catalog_dkp"),
                                     status="catalog_joined",
                                     catalog_dkp=c.get("catalog_dkp")),
                          [c.get("basalam_title")])
    if panel:
        for row in panel.get("completed") or []:
            add_candidate(_candidate(row["dkp"], dkp=row["dkp"],
                                     status=row.get("status") or "published",
                                     panel_status=row.get("status")),
                          [row.get("title")])
        for row in panel.get("incomplete") or []:
            add_candidate(_candidate(f"draft:{row['draft_id']}",
                                     draft_id=row["draft_id"],
                                     status="draft_incomplete"),
                          [row.get("title")])

    def status_of(cand: dict) -> str:
        if cand.get("panel_status") in ("deleted", "duplicate"):
            return cand["panel_status"]
        if cand.get("catalog_dkp") and not cand.get("draft_id"):
            return "catalog_joined"
        if cand.get("dkp"):
            return "published"
        if cand.get("status") == "draft_incomplete":
            return "draft_incomplete"
        return "draft_parked"

    def title_core(title: str) -> str:
        """Normalized title with the Digikala model/code token and pack-count
        tail removed, so recipe titles can meet original Basalam titles."""
        t = normalize_title(title)
        t = re.sub(r"\s+(?:مدل|کد)\s*[A-Za-z][A-Za-z0-9.-]*", "", t)
        t = re.sub(r"\s+پک\s*\d+\s*عددی\s*$", "", t)
        return re.sub(r"\s+", " ", t).strip()

    def title_tokens(title: str) -> str:
        return " ".join(sorted(title_core(title).split()))

    unmatched = [pid for pid in basalam_titles if pid not in mapping]
    for method, key_fn in (("title_exact", lambda t: t),
                           ("title_near", normalize_title),
                           ("title_core", title_core),
                           ("title_tokens", title_tokens)):
        # Basalam side uniqueness under this pass's key.
        basalam_key_count = Counter(key_fn(basalam_titles[pid]) for pid in basalam_titles)
        cand_by_key: dict[str, set[str]] = defaultdict(set)
        for title, keys in title_to_keys.items():
            cand_by_key[key_fn(title)] |= keys
        still = []
        for pid in unmatched:
            k = key_fn(basalam_titles[pid])
            keys = cand_by_key.get(k) or set()
            if not keys:
                still.append(pid)
            elif len(keys) == 1 and basalam_key_count[k] == 1:
                cand = candidates[next(iter(keys))]
                mapping[pid] = {"digikala_draft_id": cand.get("draft_id"),
                                "digikala_dkp": cand.get("dkp"),
                                "digikala_status": status_of(cand),
                                "match_method": method}
            else:
                still.append(pid)
                if method == "title_tokens":
                    report["ambiguous_titles"].append(
                        {"pid": pid, "title": basalam_titles[pid],
                         "basalam_title_count": basalam_key_count[k],
                         "candidate_count": len(keys)})
        unmatched = still

    # Final derived pass: high token-overlap (Jaccard >= 0.85, margin >= 0.10
    # over the runner-up, numeric tokens identical), unique on both sides.
    # Labelled title_fuzzy; anything weaker stays unmatched.
    assigned_keys = {candidates[k]["key"] for k in candidates
                     if any(m.get("digikala_dkp") == candidates[k].get("dkp")
                            and m.get("digikala_dkp") for m in mapping.values())}
    cand_tokens: dict[str, set] = {}
    for title, keys in title_to_keys.items():
        tk = set(title_core(title).split())
        for k in keys:
            if k not in assigned_keys and len(tk) > len(cand_tokens.get(k, ())):
                cand_tokens[k] = tk
    index: dict[str, list[str]] = defaultdict(list)
    for k, tk in cand_tokens.items():
        for w in tk:
            index[w].append(k)

    def numeric(tk):
        return {w for w in tk if any(ch.isdigit() for ch in w)}

    proposals = []
    for pid in unmatched:
        tk = set(title_core(basalam_titles[pid]).split())
        if not tk:
            continue
        seen = Counter()
        for w in tk:
            for k in index.get(w, []):
                seen[k] += 1
        scored = []
        for k in seen:
            ctk = cand_tokens[k]
            j = len(tk & ctk) / max(len(tk | ctk), 1)
            if j >= 0.85 and numeric(tk) == numeric(ctk):
                scored.append((j, k))
        scored.sort(reverse=True)
        if scored and (len(scored) == 1 or scored[0][0] - scored[1][0] >= 0.10):
            proposals.append((scored[0][0], pid, scored[0][1]))
    proposals.sort(reverse=True)
    used_pids, used_keys = set(), set()
    for score, pid, key in proposals:
        if pid in used_pids or key in used_keys:
            continue
        cand = candidates[key]
        mapping[pid] = {"digikala_draft_id": cand.get("draft_id"),
                        "digikala_dkp": cand.get("dkp"),
                        "digikala_status": status_of(cand),
                        "match_method": "title_fuzzy"}
        used_pids.add(pid)
        used_keys.add(key)
    unmatched = [pid for pid in unmatched if pid not in used_pids]

    for pid in unmatched:
        mapping[pid] = {"digikala_draft_id": None, "digikala_dkp": None,
                        "digikala_status": "not_imported", "match_method": None}
    report["by_method"] = dict(Counter(m["match_method"] for m in mapping.values()))
    report["by_status"] = dict(Counter(m["digikala_status"] for m in mapping.values()))
    return mapping, report


# ---------------------------------------------------------------------- rows

def _toman(rial):
    return None if rial is None else round(rial / 10)


def purchase_price_rial(undiscounted_toman):
    """Purchase price: 70% of the Basalam UNDISCOUNTED price, in Rial,
    rounded to the nearest 100 (Ekhtesasi 2026-12-19; same definition as
    the bot DB column). undiscounted Toman x10 = Rial, x0.7 -> x7."""
    if not undiscounted_toman:
        return None
    return round(undiscounted_toman * 7 / 100) * 100


def _category_path(cat) -> str | None:
    titles, node = [], cat
    while isinstance(node, dict) and node.get("title"):
        titles.append(node["title"])
        node = node.get("parent")
    return " > ".join(reversed(titles)) or None


_PHOTO_SUFFIX = re.compile(r"_\d+X\d+X\d+\.jpg$")


def _original_url(url):
    """Strip the resize suffix; verified live 2026-12-12 (HEAD 200, larger body)."""
    if not url:
        return None
    stripped = _PHOTO_SUFFIX.sub("", url)
    return stripped if stripped != url else None


SHOP_COLS = ["id", "identifier", "name", "active", "status", "created",
             "last_activity", "city", "province", "type", "products_count",
             "shipping_methods", "notice", "summary", "url"]
PRODUCT_COLS = ["pid", "title", "price_toman", "original_price_toman",
                "purchase_price_rial",
                "discount_pct", "discount_ends", "in_stock", "stock",
                "prep_days", "weight_g", "sales_count", "free_shipping",
                "free_shipping_over_toman", "rating", "review_count",
                "category_path", "category_id", "description", "url",
                "packaged_weight_g", "packaging_dimensions_json", "unit_type",
                "unit_quantity", "per_piece_wording", "basalam_status",
                "fetched_at"] + (["raw_json"] if INCLUDE_RAW_JSON else []) + \
               ["digikala_draft_id", "digikala_dkp", "digikala_status",
                "match_method"]
PHOTO_COLS = ["pid", "position", "photo_url", "original_url"]
ATTR_COLS = ["pid", "attribute_name", "attribute_value"]
OPTION_COLS = ["pid", "position", "option_id", "name", "price_toman", "stock",
               "raw_json"]


def basalam_rows(snapshot: dict, products: list[dict], catalog: list[dict],
                 approved: list[dict]) -> dict:
    """All basalam_* rows + mapping report, from a loaded snapshot."""
    shop, listing, details = snapshot["shop"], snapshot["listing"], snapshot["details"]
    cards = {int(k): v for k, v in listing["cards"].items()}
    titles = {pid: (rec["detail"].get("title") or "") for pid, rec in details.items()}
    mapping, report = compute_mapping(titles, products, catalog, approved,
                                      snapshot.get("panel"))

    city = shop.get("city") or {}
    shop_row = dict(zip(SHOP_COLS, (
        shop.get("id"), shop.get("identifier"), shop.get("title"),
        1 if shop.get("is_active") else 0,
        (shop.get("status") or {}).get("title"),
        (shop.get("created_at") or "")[:10] or None,
        shop.get("last_activity"), city.get("title"),
        (city.get("parent") or {}).get("title"),
        json.dumps([c["title"] for c in shop.get("category_type") or []],
                   ensure_ascii=False),
        shop.get("product_count"),
        json.dumps([m["title"] for m in shop.get("shipping_methods") or []],
                   ensure_ascii=False),
        shop.get("notice"), shop.get("summary"),
        f"{SITE}/{shop.get('identifier')}",
    )))

    product_rows, photo_rows, attr_rows, option_rows = [], [], [], []
    for pid in sorted(details):
        rec, d = details[pid], details[pid]["detail"]
        card = cards.get(pid) or {}
        price, primary = d.get("price"), d.get("primary_price")
        disc = d.get("discount") or {}
        discount_pct = disc.get("discount_percent")
        if discount_pct is None and primary and price and primary > price:
            discount_pct = round((1 - price / primary) * 100)
        limits = ((d.get("free_shipping") or {}).get("meta_data") or {}).get("limits") or {}
        sales = (snapshot.get("stats") or {}).get(pid)
        if sales is None:
            sales = card.get("sales_count")
        if sales is None and d.get("salesCount"):
            sales = d["salesCount"]
        row = {
            "pid": pid, "title": d.get("title"), "price_toman": _toman(price),
            "original_price_toman": _toman(primary)
                if primary and price and primary > price else None,
            "purchase_price_rial": purchase_price_rial(
                _toman(primary) if primary else _toman(price)),
            "discount_pct": discount_pct, "discount_ends": disc.get("rollback_at"),
            "in_stock": 1 if d.get("is_available") else 0,
            "stock": d.get("inventory"), "prep_days": d.get("preparation_day"),
            "weight_g": d.get("net_weight"), "sales_count": sales,
            "free_shipping": 1 if d.get("is_free_shipping") else 0,
            "free_shipping_over_toman": _toman(limits.get("to_iran")),
            "rating": d.get("rating") or None,
            "review_count": d.get("review_count"),
            "category_path": _category_path(d.get("category")),
            "category_id": (d.get("category") or {}).get("id"),
            "description": d.get("description"), "url": f"{SITE}/p/{pid}",
            "packaged_weight_g": d.get("packaged_weight"),
            "packaging_dimensions_json": json.dumps(
                d.get("packaging_dimensions"), ensure_ascii=False)
                if d.get("packaging_dimensions") is not None else None,
            "unit_type": (d.get("unit_type") or {}).get("title"),
            "unit_quantity": d.get("unit_quantity"),
            "per_piece_wording": 1 if any(
                w in " ".join([d.get("title") or "", d.get("description") or ""]
                              + [str(a.get("value") or "")
                                 for a in d.get("attributes") or []])
                for w in ("یک عدد", "تک مهره", "قیمت برای یک", "هر عدد")) else 0,
            "basalam_status": (d.get("status") or {}).get("title"),
            "fetched_at": rec["fetched_at"],
            **mapping[pid],
        }
        if INCLUDE_RAW_JSON:
            row["raw_json"] = json.dumps(d, ensure_ascii=False, sort_keys=True)
        product_rows.append(row)
        for i, ph in enumerate(d.get("photos") or [], 1):
            url = ph.get("large") or ph.get("medium") or ph.get("small")
            photo_rows.append(dict(zip(PHOTO_COLS, (pid, i, url, _original_url(url)))))
        for a in d.get("attributes") or []:
            attr_rows.append(dict(zip(ATTR_COLS, (pid, a.get("key"), a.get("value")))))
        for i, o in enumerate(d.get("variants") or [], 1):
            name = ", ".join(
                str((x.get("value") or {}).get("title"))
                for x in o.get("properties") or []
                if (x.get("value") or {}).get("title")) or None
            option_rows.append(dict(zip(OPTION_COLS, (
                pid, i, o.get("id"), name, _toman(o.get("price")), o.get("stock"),
                json.dumps(o, ensure_ascii=False, sort_keys=True)))))

    snapshot_at = snapshot["meta"].get("snapshot_at") or listing.get("scanned_at")
    return {"shop": [shop_row], "products": product_rows, "photos": photo_rows,
            "attributes": attr_rows, "options": option_rows,
            "digikala_products": digikala_product_rows(snapshot, products,
                                                       catalog, mapping),
            "snapshot_at": snapshot_at, "mapping_report": report}


DIGIKALA_PRODUCT_COLS = ["dkp", "draft_id", "title", "panel_status",
                         "basalam_pid", "match_method", "fetched_at",
                         "purchase_price_rial", "digikala_url"]
MATCH_COLS = ["dkp", "basalam_pid", "basalam_url", "digikala_url",
              "match_method", "evidence", "matched_on"]


def digikala_product_rows(snapshot: dict, products: list[dict],
                          catalog: list[dict], mapping: dict) -> list[dict]:
    """Rows for digikala_products from the panel-list snapshot, each with its
    Basalam counterpart where identified (recorded first, then the reverse
    of the unique title matches). Empty when no panel snapshot is present;
    unidentified rows keep basalam_pid/match_method NULL, never forced."""
    panel = snapshot.get("panel")
    if not panel:
        return []
    fetched_at = panel.get("fetched_at")
    recorded_by_draft = {p["draft_id"]: int(p["basalam_pid"])
                         for p in products if p.get("basalam_pid")}
    recorded_by_dkp = {}
    for p in products:
        if p.get("dkp") and p.get("basalam_pid"):
            recorded_by_dkp.setdefault(p["dkp"], int(p["basalam_pid"]))
    for c in catalog:
        if c.get("catalog_dkp") and c.get("basalam_pid"):
            recorded_by_dkp.setdefault(c["catalog_dkp"], int(c["basalam_pid"]))
    title_by_draft, title_by_dkp = {}, {}
    for pid, m in mapping.items():
        if m["match_method"] and m["match_method"] != "recorded":
            if m.get("digikala_draft_id"):
                title_by_draft[m["digikala_draft_id"]] = (pid, m["match_method"])
            if m.get("digikala_dkp"):
                title_by_dkp[m["digikala_dkp"]] = (pid, m["match_method"])
    rows = []
    for row in panel.get("completed") or []:
        dkp = row.get("dkp")
        if dkp in recorded_by_dkp:
            pid, method = recorded_by_dkp[dkp], "recorded"
        elif dkp in title_by_dkp:
            pid, method = title_by_dkp[dkp]
        else:
            pid, method = None, None
        rows.append({"dkp": dkp, "draft_id": row.get("draft_id"),
                     "title": row.get("title"),
                     "panel_status": row.get("status"),
                     "basalam_pid": pid, "match_method": method,
                     "fetched_at": row.get("fetched_at") or fetched_at})
    for row in panel.get("incomplete") or []:
        draft_id = row.get("draft_id")
        if draft_id in recorded_by_draft:
            pid, method = recorded_by_draft[draft_id], "recorded"
        elif draft_id in title_by_draft:
            pid, method = title_by_draft[draft_id]
        else:
            pid, method = None, None
        rows.append({"dkp": row.get("dkp"), "draft_id": draft_id,
                     "title": row.get("title"),
                     "panel_status": row.get("status") or "incomplete_draft",
                     "basalam_pid": pid, "match_method": method,
                     "fetched_at": row.get("fetched_at") or fetched_at})
    return rows


SCHEMA = """
CREATE TABLE basalam_shop (
    id INTEGER PRIMARY KEY,
    identifier TEXT,
    name TEXT,
    active INTEGER,
    status TEXT,
    created TEXT,
    last_activity TEXT,
    city TEXT,
    province TEXT,
    type TEXT,
    products_count INTEGER,
    shipping_methods TEXT,
    notice TEXT,
    summary TEXT,
    url TEXT
);
CREATE TABLE basalam_products (
    pid INTEGER PRIMARY KEY,
    title TEXT,
    price_toman INTEGER,
    original_price_toman INTEGER,
    purchase_price_rial INTEGER,
    discount_pct REAL,
    discount_ends TEXT,
    in_stock INTEGER,
    stock INTEGER,
    prep_days INTEGER,
    weight_g INTEGER,
    sales_count INTEGER,
    free_shipping INTEGER,
    free_shipping_over_toman INTEGER,
    rating REAL,
    review_count INTEGER,
    category_path TEXT,
    category_id INTEGER,
    description TEXT,
    url TEXT,
    packaged_weight_g INTEGER,
    packaging_dimensions_json TEXT,
    unit_type TEXT,
    unit_quantity REAL,
    per_piece_wording INTEGER,
    basalam_status TEXT,
    fetched_at TEXT,
    digikala_draft_id INTEGER,
    digikala_dkp TEXT REFERENCES digikala_products(dkp) DEFERRABLE INITIALLY DEFERRED,
    digikala_status TEXT,
    match_method TEXT
);
CREATE TABLE basalam_photos (
    pid INTEGER NOT NULL REFERENCES basalam_products(pid),
    position INTEGER NOT NULL,
    photo_url TEXT,
    original_url TEXT,
    PRIMARY KEY (pid, position)
);
CREATE TABLE basalam_attributes (
    pid INTEGER NOT NULL REFERENCES basalam_products(pid),
    attribute_name TEXT,
    attribute_value TEXT
);
CREATE TABLE basalam_options (
    pid INTEGER NOT NULL REFERENCES basalam_products(pid),
    position INTEGER NOT NULL,
    option_id INTEGER,
    name TEXT,
    price_toman INTEGER,
    stock INTEGER,
    raw_json TEXT,
    PRIMARY KEY (pid, position)
);
CREATE TABLE digikala_products (
    dkp TEXT UNIQUE,
    draft_id INTEGER,
    title TEXT,
    panel_status TEXT,
    basalam_pid INTEGER REFERENCES basalam_products(pid) DEFERRABLE INITIALLY DEFERRED,
    match_method TEXT,
    fetched_at TEXT,
    purchase_price_rial INTEGER,
    digikala_url TEXT
);
CREATE TABLE digikala_basalam_matches (
    dkp TEXT PRIMARY KEY REFERENCES digikala_products(dkp),
    basalam_pid INTEGER NOT NULL UNIQUE REFERENCES basalam_products(pid),
    basalam_url TEXT NOT NULL,
    digikala_url TEXT NOT NULL,
    match_method TEXT,
    evidence TEXT,
    matched_on TEXT
);
CREATE INDEX idx_digikala_basalam_matches_pid ON digikala_basalam_matches(basalam_pid);
CREATE INDEX idx_digikala_products_dkp ON digikala_products(dkp);
CREATE INDEX idx_digikala_products_draft ON digikala_products(draft_id);
CREATE INDEX idx_digikala_products_basalam_pid ON digikala_products(basalam_pid);
CREATE INDEX idx_basalam_products_status ON basalam_products(digikala_status);
CREATE INDEX idx_basalam_products_dkp ON basalam_products(digikala_dkp);
CREATE VIEW basalam_digikala_mapping AS
SELECT
    b.pid AS pid,
    b.title AS title,
    b.digikala_draft_id AS digikala_draft_id,
    b.digikala_dkp AS digikala_dkp,
    p.batch_no AS batch_no,
    p.status AS product_status,
    c.catalog_dkp AS catalog_dkp,
    b.digikala_status AS digikala_status,
    b.match_method AS match_method,
    dp.panel_status AS panel_status
FROM basalam_products b
LEFT JOIN products p ON p.draft_id = b.digikala_draft_id
LEFT JOIN catalog_joins c ON c.basalam_pid = b.pid AND c.variant_id IS NOT NULL
LEFT JOIN digikala_products dp
  ON (b.digikala_dkp IS NOT NULL AND dp.dkp = b.digikala_dkp)
  OR (b.digikala_dkp IS NULL AND b.digikala_draft_id IS NOT NULL
      AND dp.draft_id = b.digikala_draft_id);
""".strip()

if INCLUDE_RAW_JSON:  # keep DDL in sync with PRODUCT_COLS if ever re-enabled
    SCHEMA = SCHEMA.replace("    fetched_at TEXT,\n    digikala_draft_id",
                            "    fetched_at TEXT,\n    raw_json TEXT,\n    digikala_draft_id")


def dictionary_rows() -> list[tuple]:
    """English dictionary rows for the basalam_* tables and the mapping view,
    in the generator's (table, column, type, description, allowed, source,
    notes) shape; column='' is the table-level row."""
    src_detail = "Basalam product detail API (core.basalam.com/api_v2/product/<pid>) via committed snapshot digikala/basalam_snapshot/"
    raw = [
        ("basalam_shop", "", None,
         "Profile of the Basalam shop javaheri_masih at snapshot time; the source catalog for the Digikala import.",
         "Basalam vendor API (core.basalam.com/api_v2/vendor/identifier/javaheri_masih) via committed snapshot.",
         "One row. products_count is the count the shop profile reported; basalam_products holds the products actually pulled."),
        ("basalam_products", "", None,
         "Every product in the Basalam shop at snapshot time, with its Digikala counterpart codes where identified.",
         src_detail,
         "One row per Basalam product. digikala_* columns are filled at build time; match_method says whether the correspondence is recorded fact or a derived title match."),
        ("basalam_photos", "", None,
         "All photos of each Basalam product in display order.",
         src_detail,
         "photo_url is the API 800px version; original_url is the derived original-size URL."),
        ("basalam_attributes", "", None,
         "Attribute key/value pairs of each Basalam product (Persian).",
         src_detail, "One row per attribute; a product may repeat an attribute name."),
        ("basalam_options", "", None,
         "Purchasable variants/options of Basalam products; only products with variants appear.",
         src_detail, "raw_json preserves the complete variant object."),
        ("basalam_digikala_mapping", "", None,
         "View: one row per Basalam product with its Digikala draft id, DKP code, batch, recorded product status, catalog-join DKP, import status and match method. Not-yet-imported products appear with NULL codes.",
         "basalam_products LEFT JOIN products (on draft_id) and catalog_joins (on basalam_pid).",
         "Use this to see the Basalam<->Digikala code correspondence and what remains to import."),
        ("digikala_products", "", None,
         "Every product in the Digikala seller panel (completed list and incomplete drafts) from the panel-list snapshot, each with its Basalam counterpart where identified. Unidentified rows keep basalam_pid NULL and are the explicit residual to resolve.",
         "Panel-list snapshot digikala/basalam_snapshot/digikala_panel_products.json; correspondence from products/catalog_joins (recorded) and unique title matching.",
         "One row per panel product/draft. Empty until a panel-list snapshot is supplied. Completeness is two-sided: every Basalam product in basalam_products, every Digikala product here identified or explicitly unidentified."),
        ("digikala_products", "dkp", "TEXT", "Digikala product code (DKP-...); NULL for incomplete drafts.", None, "Panel completed list.", None),
        ("digikala_products", "draft_id", "INTEGER", "Incomplete-draft id; NULL for completed products unless the extract carries it.", None, "Panel incomplete list.", None),
        ("digikala_products", "title", "TEXT", "Panel product title (Persian).", None, "Panel list extract.", "Title matching against basalam_products.title uses this title."),
        ("digikala_products", "panel_status", "TEXT", "Panel status as extracted (e.g. approved, needs_edit, in_review, incomplete_draft).", None, "Panel list extract.", "Stored exactly as supplied by the extract."),
        ("digikala_products", "basalam_pid", "INTEGER", "Basalam product id of the counterpart; NULL when not identified.", None, "Recorded basalam_pid in products/catalog_joins, else unique title match.", "NULL is the explicit unidentified residual, never a forced guess."),
        ("digikala_products", "match_method", "TEXT", "How the Basalam counterpart was established; NULL when not identified.", "recorded, source_evidence, model_code, title_exact, title_numeric_exact, title_strong, title_near, title_core, title_tokens, title_fuzzy, manual_bot_link, duplicate_loser", "Derived at build time.", "Title matches are derived, not recorded fact. duplicate_loser: this listing lost a one-to-one duplicate resolution for the same Basalam pid; see the duplicate inventory."),
        ("digikala_products", "fetched_at", "TEXT", "When the panel list was extracted (ISO 8601), where the snapshot records it.", None, "Panel-list snapshot metadata.", None),
        ("digikala_products", "purchase_price_rial", "INTEGER", "Purchase price in Rial: 70% of the matched Basalam product's UNDISCOUNTED price, rounded to the nearest 100; NULL when unmapped or the Basalam price is unknown.", None, "Derived at build time from basalam_products (original_price_toman, else price_toman) via basalam_pid.", "round(undiscounted_toman * 7 / 100) * 100. Same definition as basalam_products.purchase_price_rial and the bot DB column (Ekhtesasi 2026-12-19)."),
        ("digikala_products", "digikala_url", "TEXT", "Digikala product page URL; NULL for incomplete drafts without a DKP.", None, "Derived: https://www.digikala.com/product/dkp-<number>/ from dkp.", None),
        ("digikala_basalam_matches", "", None,
         "One-to-one Basalam<->Digikala mapping (seller rule 2026-12-20: one Basalam product must not have two Digikala listings). One row per matched DKP; basalam_pid is UNIQUE and both codes are foreign keys. Every row carries the Basalam link and the Digikala link.",
         "digikala_products.basalam_pid after recorded/matching_updates/submission-report harvest and one-to-one duplicate resolution.",
         "Row count equals digikala_products rows with dkp and basalam_pid both set. Duplicate listings for one pid are resolved to a single keeper here; losers keep basalam_pid NULL with match_method duplicate_loser and are listed in the duplicate inventory."),
        ("digikala_basalam_matches", "dkp", "TEXT", "Digikala product code (DKP-...).", None, "digikala_products.dkp.", "Primary key; foreign key to digikala_products(dkp)."),
        ("digikala_basalam_matches", "basalam_pid", "INTEGER", "Basalam product id in shop javaheri_masih.", None, "basalam_products.pid.", "UNIQUE (one-to-one); foreign key to basalam_products(pid)."),
        ("digikala_basalam_matches", "basalam_url", "TEXT", "Basalam product page URL.", None, "Derived: https://basalam.com/p/<pid>.", "NOT NULL on every match row."),
        ("digikala_basalam_matches", "digikala_url", "TEXT", "Digikala product page URL.", None, "Derived: https://www.digikala.com/product/dkp-<number>/ from dkp.", "NOT NULL on every match row."),
        ("digikala_basalam_matches", "match_method", "TEXT", "How the counterpart was established.", "recorded, source_evidence, model_code, title_exact, title_numeric_exact, title_strong, title_near, title_core, title_tokens, title_fuzzy, manual_bot_link", "digikala_products.match_method.", None),
        ("digikala_basalam_matches", "evidence", "TEXT", "Evidence source for the match (report/claim/matching batch), where recorded.", None, "matching_updates.json evidence or submission-report harvest source.", None),
        ("digikala_basalam_matches", "matched_on", "TEXT", "Date the match was recorded (YYYY-MM-DD), where known.", None, "matching_updates.json matched_on.", None),
        # basalam_shop columns
        ("basalam_shop", "id", "INTEGER", "Basalam vendor id.", None, "Vendor profile id.", "Primary key."),
        ("basalam_shop", "identifier", "TEXT", "Shop identifier in basalam.com/<identifier>.", None, "Vendor profile identifier.", None),
        ("basalam_shop", "name", "TEXT", "Shop display name (Persian).", None, "Vendor profile title.", None),
        ("basalam_shop", "active", "INTEGER", "1 if the shop is active, else 0.", "0, 1", "Vendor profile is_active.", None),
        ("basalam_shop", "status", "TEXT", "Shop status label (Persian).", None, "Vendor profile status.title.", None),
        ("basalam_shop", "created", "TEXT", "Shop creation date (YYYY-MM-DD).", None, "Vendor profile created_at.", None),
        ("basalam_shop", "last_activity", "TEXT", "Last shop activity timestamp as reported by Basalam.", None, "Vendor profile last_activity.", None),
        ("basalam_shop", "city", "TEXT", "Shop city (Persian).", None, "Vendor profile city.title.", None),
        ("basalam_shop", "province", "TEXT", "Shop province (Persian).", None, "Vendor profile city.parent.title.", None),
        ("basalam_shop", "type", "TEXT", "Shop category types as a JSON array of Persian labels.", None, "Vendor profile category_type[].title.", None),
        ("basalam_shop", "products_count", "INTEGER", "Product count reported by the shop profile at snapshot time.", None, "Vendor profile product_count.", "May differ slightly from the basalam_products row count if listings changed during the pull."),
        ("basalam_shop", "shipping_methods", "TEXT", "Shipping method labels as a JSON array (Persian).", None, "Vendor profile shipping_methods[].title.", None),
        ("basalam_shop", "notice", "TEXT", "Shop notice text (Persian), full.", None, "Vendor profile notice.", None),
        ("basalam_shop", "summary", "TEXT", "Shop summary text (Persian), full.", None, "Vendor profile summary.", None),
        ("basalam_shop", "url", "TEXT", "Shop page URL.", None, "Derived: https://basalam.com/<identifier>.", None),
        # basalam_products columns
        ("basalam_products", "pid", "INTEGER", "Basalam product id (number in basalam.com/p/<pid>).", None, "Product detail id.", "Primary key; products.basalam_pid and catalog_joins.basalam_pid reference this id space."),
        ("basalam_products", "title", "TEXT", "Product title (Persian).", None, "Product detail title.", "Title matching for the Digikala correspondence uses this title."),
        ("basalam_products", "price_toman", "INTEGER", "Current selling price in Toman (API Rial / 10); discounted price when a discount is active.", None, "Product detail price (Rial).", "Basalam UI displays Toman; Digikala price fields are Rial, so multiply by 10 when entering a Digikala price. Never copy this Toman number into a Rial field."),
        ("basalam_products", "original_price_toman", "INTEGER", "Undiscounted pre-discount price in Toman (API Rial / 10); NULL when not discounted.", None, "Product detail primary_price (Rial).", "Set only when primary_price > price. This is the undiscounted base; price_toman is the current, possibly discounted, price."),
        ("basalam_products", "purchase_price_rial", "INTEGER", "Purchase price in Rial: 70% of the UNDISCOUNTED Basalam price, rounded to the nearest 100; NULL when no price.", None, "Derived at build time from primary_price (else price) in the product detail.", "round(undiscounted_toman * 7 / 100) * 100, where undiscounted_toman is original_price_toman when discounted, else price_toman. Same definition as the bot DB column (Ekhtesasi 2026-12-19)."),
        ("basalam_products", "discount_pct", "REAL", "Discount percentage; NULL when not discounted.", None, "Product detail discount.discount_percent, else derived from prices.", None),
        ("basalam_products", "discount_ends", "TEXT", "Discount end timestamp; NULL when no dated discount.", None, "Product detail discount.rollback_at.", None),
        ("basalam_products", "in_stock", "INTEGER", "1 if available for purchase, else 0.", "0, 1", "Product detail is_available.", None),
        ("basalam_products", "stock", "INTEGER", "Inventory count.", None, "Product detail inventory.", None),
        ("basalam_products", "prep_days", "INTEGER", "Preparation days before shipping.", None, "Product detail preparation_day.", None),
        ("basalam_products", "weight_g", "INTEGER", "Net weight in grams.", None, "Product detail net_weight.", "A 1 g bead product is a one-bead sale unit (see products.sale_unit)."),
        ("basalam_products", "sales_count", "INTEGER", "Lifetime sales count from the shop list scan.", None, "Sales-stats endpoint (services.basalam.com orders-calculate-stats), read per product at snapshot time.", "The detail API reports salesCount 0 and the list card undercounts, so neither is used when the stats value exists."),
        ("basalam_products", "free_shipping", "INTEGER", "1 if this product ships free, else 0.", "0, 1", "Product detail is_free_shipping.", None),
        ("basalam_products", "free_shipping_over_toman", "INTEGER", "Order total in Toman above which shipping to Iran is free; NULL when no threshold.", None, "Product detail free_shipping.meta_data.limits.to_iran (Rial / 10).", "Stored in Toman even though the API value is Rial."),
        ("basalam_products", "rating", "REAL", "Average star rating; NULL when unrated.", None, "Product detail rating.", None),
        ("basalam_products", "review_count", "INTEGER", "Number of reviews.", None, "Product detail review_count.", None),
        ("basalam_products", "category_path", "TEXT", "Full Basalam category path, root to leaf, joined with ' > ' (Persian).", None, "Product detail category parent chain.", None),
        ("basalam_products", "category_id", "INTEGER", "Leaf Basalam category id.", None, "Product detail category.id.", None),
        ("basalam_products", "description", "TEXT", "Full product description (Persian).", None, "Product detail description.", None),
        ("basalam_products", "url", "TEXT", "Product page URL.", None, "Derived: https://basalam.com/p/<pid>.", None),
        ("basalam_products", "packaged_weight_g", "INTEGER", "Packaged weight in grams.", None, "Product detail packaged_weight.", None),
        ("basalam_products", "packaging_dimensions_json", "TEXT", "Packaging dimensions object as JSON; NULL when not recorded.", None, "Product detail packaging_dimensions.", None),
        ("basalam_products", "unit_type", "TEXT", "Sale unit type label (Persian), e.g. gram or piece.", None, "Product detail unit_type.title.", "Registration input: sale-unit evidence together with weight_g and per_piece_wording."),
        ("basalam_products", "unit_quantity", "REAL", "Quantity per sale unit in unit_type units.", None, "Product detail unit_quantity.", None),
        ("basalam_products", "per_piece_wording", "INTEGER", "1 when title/description/attributes state per-piece pricing (e.g. 'price for one bead'), else 0.", "0, 1", "Derived at build time from title, description and attribute values.", "Sale-unit evidence for Digikala registration; the source text itself is in description/attributes."),
        ("basalam_products", "basalam_status", "TEXT", "Basalam product status label (Persian).", None, "Product detail status.title.", None),
        ("basalam_products", "fetched_at", "TEXT", "When this product detail was fetched (ISO 8601 with offset).", None, "Pull checkpoint.", None),
        ("basalam_products", "digikala_draft_id", "INTEGER", "Digikala incomplete-draft id of the counterpart, where identified.", None, "products.draft_id (recorded) or title match against products/panel incomplete list.", "NULL when published without a recorded draft or not identified. See match_method."),
        ("basalam_products", "digikala_dkp", "TEXT", "Digikala product code (DKP-...) of the one-to-one counterpart keeper, where identified.", None, "products.dkp / catalog_joins.catalog_dkp (recorded) or title match against products/approved/panel titles; kept in sync with digikala_basalam_matches at build time.", "NULL when not published or not identified. Foreign key to digikala_products(dkp), deferred for load order. See match_method."),
        ("basalam_products", "digikala_status", "TEXT", "Import state of this Basalam product in Digikala.",
         "published, catalog_joined, draft_parked, draft_incomplete, deleted, duplicate, not_imported",
         "Derived at build time from products, catalog_joins and title matching.",
         "published = has a DKP; catalog_joined = sellable via a joined catalog variant; draft_parked = processed draft parked/unmatched in the recorded batches; draft_incomplete = title-matched to a panel incomplete draft; deleted/duplicate = title-matched to a deleted/duplicate panel product; not_imported = no Digikala counterpart identified yet."),
        ("basalam_products", "match_method", "TEXT", "How the Digikala correspondence was established; NULL when not identified.",
         "recorded, source_evidence, model_code, title_exact, title_numeric_exact, title_strong, title_near, title_core, title_tokens, title_fuzzy",
         "recorded = basalam_pid recorded in products/catalog_joins; title_exact = unique exact title; title_near = unique after whitespace/ZWNJ/letter/digit normalization; title_core = unique after also removing the model/code token and pack-count tail; title_tokens = unique token-set equality after core normalization; title_fuzzy = unique high token overlap (Jaccard >= 0.85, margin >= 0.10, numeric tokens identical); source_evidence/model_code/title_numeric_exact/title_strong = manually verified matching-batch entries from matching_updates.json.",
         "Title matches are derived, not recorded fact; ambiguous titles are left unmatched."),
        # basalam_photos columns
        ("basalam_photos", "pid", "INTEGER", "Basalam product id.", None, "basalam_products.pid.", "Foreign key to basalam_products."),
        ("basalam_photos", "position", "INTEGER", "1-based photo position.", None, "Product detail photos[] order.", None),
        ("basalam_photos", "photo_url", "TEXT", "800px photo URL as returned by the API (large size).", None, "Product detail photos[].large.", None),
        ("basalam_photos", "original_url", "TEXT", "Original-size photo URL, derived by stripping the _800X800X70.jpg resize suffix.", None, "Derived from photo_url.", "Pattern verified live 2026-12-12 by downloading samples: originals are 2127-2400px square (~0.6-1.1 MB) vs the 800x800 resized version; the raw API photo object carries only resized sizes, so the original is derived by stripping the suffix."),
        # basalam_attributes columns
        ("basalam_attributes", "pid", "INTEGER", "Basalam product id.", None, "basalam_products.pid.", "Foreign key to basalam_products."),
        ("basalam_attributes", "attribute_name", "TEXT", "Attribute name (Persian).", None, "Product detail attributes[].key.", None),
        ("basalam_attributes", "attribute_value", "TEXT", "Attribute value (Persian).", None, "Product detail attributes[].value.", None),
        # basalam_options columns
        ("basalam_options", "pid", "INTEGER", "Basalam product id.", None, "basalam_products.pid.", "Foreign key to basalam_products."),
        ("basalam_options", "position", "INTEGER", "1-based option position.", None, "Product detail variants[] order.", None),
        ("basalam_options", "option_id", "INTEGER", "Variant id.", None, "Product detail variants[].id.", None),
        ("basalam_options", "name", "TEXT", "Option name: property values joined with ', '.", None, "Product detail variants[].properties[].value.title.", None),
        ("basalam_options", "price_toman", "INTEGER", "Variant price in Toman (API Rial / 10).", None, "Product detail variants[].price (Rial).", "Do not generalize this option price to a different Digikala variant; match the exact option/sale unit first."),
        ("basalam_options", "stock", "INTEGER", "Variant stock.", None, "Product detail variants[].stock.", None),
        ("basalam_options", "raw_json", "TEXT", "Complete raw variant object as JSON.", None, "Product detail variants[].", "Keys sorted. Amounts inside raw_json keep the API unit (Rial), unlike price_toman."),
        # view columns
        ("basalam_digikala_mapping", "pid", "INTEGER", "Basalam product id.", None, "basalam_products.pid.", None),
        ("basalam_digikala_mapping", "title", "TEXT", "Basalam product title (Persian).", None, "basalam_products.title.", None),
        ("basalam_digikala_mapping", "digikala_draft_id", "INTEGER", "Digikala draft id of the counterpart, where identified.", None, "basalam_products.digikala_draft_id.", None),
        ("basalam_digikala_mapping", "digikala_dkp", "TEXT", "Digikala product code (DKP-...) of the counterpart, where identified.", None, "basalam_products.digikala_dkp.", None),
        ("basalam_digikala_mapping", "batch_no", "INTEGER", "Recorded batch that processed the counterpart draft; NULL when not from the recorded batches.", None, "products.batch_no joined on draft_id.", None),
        ("basalam_digikala_mapping", "product_status", "TEXT", "Recorded outcome of the counterpart draft (completed/parked/unmatched/test_only); NULL when not in the recorded batches.", None, "products.status joined on draft_id.", None),
        ("basalam_digikala_mapping", "catalog_dkp", "TEXT", "Catalog DKP joined for this Basalam product, where a sellable catalog join exists.", None, "catalog_joins.catalog_dkp joined on basalam_pid with a variant.", None),
        ("basalam_digikala_mapping", "digikala_status", "TEXT", "Import state in Digikala.", "published, catalog_joined, draft_parked, draft_incomplete, deleted, duplicate, not_imported", "basalam_products.digikala_status.", None),
        ("basalam_digikala_mapping", "match_method", "TEXT", "How the correspondence was established; NULL when not identified.", "recorded, source_evidence, model_code, title_exact, title_numeric_exact, title_strong, title_near, title_core, title_tokens, title_fuzzy", "basalam_products.match_method.", "Title matches are derived, not recorded fact."),
        ("basalam_digikala_mapping", "panel_status", "TEXT", "Panel status of the Digikala counterpart (approved/needs_edit/in_review/incomplete_draft/...); NULL when no panel snapshot or no counterpart.", None, "digikala_products.panel_status joined on DKP or draft id.", None),
    ]
    if INCLUDE_RAW_JSON:
        raw.append(("basalam_products", "raw_json", "TEXT",
                    "Complete raw product-detail API response as JSON.",
                    None, src_detail, "Keys sorted."))
    return raw
