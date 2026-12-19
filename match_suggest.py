"""Match suggestions inside each product (v1.14.0, v1.14.1).

Seller 2026-12-20: «مورد مبهم داشتی در ربات، وقتی کاربر دستی
تطبیق‌ها رو ثبت می‌کنه، موارد مبهمی که بینش موندی رو پیشنهاد بده
تا کاربر راهنمایی بشه و راحت‌تر بتونه تطبیق‌ها رو انجام بده.»
Correction same night: NO separate «مبهم‌ها» section — suggestions
live inside each unmatched product's detail, within its status
list; and Basalam is searched ONLY in shop javaheri_masih
(جواهری مسیح, vendor 363394), nowhere else.

Automated matching leaves examined-unmatched products whose
Basalam counterpart is ambiguous (candidate pid held by another
live identity, weak generic title, several equally strong
candidates). This module precomputes, for every unmatched Digikala
product, the top Basalam candidates by title similarity against
the shipped Basalam catalog snapshot (basalam_catalog.json —
javaheri_masih products ONLY, exported from the repository
database digikala/products.sql; regenerate it from there when the
catalog is rebuilt). When matching_candidates.json (the matching
round's evidence-based candidates, most probable first) covers a
product, its probabilities/order win over title similarity.
Candidates are SUGGESTIONS only: the manager
judges the photos and confirms through the existing manual-match
flow (vendor guard, explicit-tap conflict move, announce, repo
sync). Nothing here ever registers a match.

Refresh cadence: seed_basalam_catalog is hash-idempotent at
startup and in every 15-minute refresh round; candidates are
recomputed in the same round (cache.refresh_all), so taps only
read match_candidates from the DB (<500 ms).
"""
from __future__ import annotations

import hashlib
import json
import math
import re
from collections import Counter, defaultdict
from pathlib import Path

import aiosqlite

# Similarity floor for a candidate to be shown at all. Calibrated
# on the live catalog 2026-12-20: below ~0.35 the top hit is
# usually a different stone/type and would mislead more than help.
MIN_SCORE = 0.35
TOP_N = 3
# Two candidates within this score gap are «چند گزینه هم‌قدرت».
CLOSE_GAP = 0.08
# Seller 2026-12-20: «در باسلام فقط باید در جواهری مسیح بگردی.
# نه هیچ جای دیگه‌ای!» — every candidate/lookup is javaheri_masih
# only; anything from another Basalam shop is excluded/rejected.
EXPECTED_VENDOR = "javaheri_masih"
EXPECTED_VENDOR_ID = 363394


def is_javaheri_masih(row: dict) -> bool:
    """True unless the row carries a vendor/shop identity that is
    NOT javaheri_masih. Rows without vendor fields come from the
    shipped javaheri_masih-only snapshot and pass; any explicit
    foreign vendor (slug or id) is rejected."""
    vendor = str(row.get("vendor") or row.get("vendor_id_slug")
                 or row.get("shop") or "").strip()
    if vendor and vendor != EXPECTED_VENDOR:
        return False
    vendor_id = row.get("vendor_id")
    if vendor_id not in (None, "", EXPECTED_VENDOR_ID,
                         str(EXPECTED_VENDOR_ID), EXPECTED_VENDOR):
        return False
    return True

_STOP = {"مدل", "و", "با", "برای", "در", "از", "به", "سایز", "عدد",
         "پک", "بسته", "کد"}
# Product-type words: a candidate missing the query's type word is
# penalised (a گردنبند is not a دستبند however similar the stone).
_TYPES = {"دستبند", "گردنبند", "نگین", "آویز", "انگشتر", "گوشواره",
          "تسبیح", "مهره", "پلاک", "زنجیر", "سرویس", "نیمست",
          "کرکوش", "شیخک", "گواشا", "ریسه"}
_DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩",
                        "01234567890123456789")
_ARABIC = str.maketrans("يككةؤإأ", "یککهواا")
_CODE_RE = re.compile(r"[a-z]{1,4}\d{1,6}")


def normalize_tokens(title: str | None) -> list[str]:
    """Title -> comparable tokens. Persian/Arabic letters unified,
    ZWNJ split, digits Latin, model codes (ya12, MG18517) also
    extracted when glued to a Persian word («کدya12»)."""
    text = (title or "").translate(_ARABIC).replace("\u200c", " ")
    text = text.translate(_DIGITS).lower()
    codes = _CODE_RE.findall(text)
    text = re.sub(r"[^\w\s]", " ", text, flags=re.UNICODE)
    tokens = [w for w in text.split() if w not in _STOP and len(w) > 1]
    for code in codes:
        if code not in tokens:
            tokens.append(code)
    return tokens


def _is_code(token: str) -> bool:
    return bool(_CODE_RE.fullmatch(token))


class CandidateIndex:
    """IDF-weighted title index over the Basalam catalog."""

    def __init__(self, catalog: list[dict]):
        # javaheri_masih only — foreign-shop rows never suggest.
        catalog = [c for c in catalog if is_javaheri_masih(c)]
        self.catalog = catalog
        self.docs = [normalize_tokens(c.get("title")) for c in catalog]
        df: Counter = Counter()
        for doc in self.docs:
            for token in set(doc):
                df[token] += 1
        n = max(len(catalog), 1)
        self.idf = {w: math.log(1 + n / (1 + c)) for w, c in df.items()}
        self.index: dict[str, list[int]] = defaultdict(list)
        for i, doc in enumerate(self.docs):
            for token in set(doc):
                self.index[token].append(i)
        self.doc_norm = [
            math.sqrt(sum(self.idf[w] ** 2 for w in set(doc))) or 1.0
            for doc in self.docs]

    def suggest(self, title: str | None, top: int = TOP_N) -> list[dict]:
        """Top candidates for one Digikala title: [{pid, score}]
        best first, only scores >= MIN_SCORE."""
        query = set(normalize_tokens(title))
        if not query:
            return []
        scores: Counter = Counter()
        for token in query:
            weight = self.idf.get(token, 2.0) ** 2
            # A shared model code is the strongest single signal.
            if _is_code(token):
                weight *= 3.0
            for i in self.index.get(token, ()):
                scores[i] += weight
        q_norm = math.sqrt(
            sum(self.idf.get(w, 2.0) ** 2 for w in query)) or 1.0
        q_types = query & _TYPES
        ranked = []
        for i, raw in scores.items():
            score = raw / (q_norm * self.doc_norm[i])
            doc = set(self.docs[i])
            if doc == query:
                score += 0.5
            if q_types and not (q_types & doc):
                score *= 0.7
            if score >= MIN_SCORE:
                ranked.append((score, i))
        ranked.sort(key=lambda item: (-item[0], self.catalog[item[1]]["pid"]))
        return [{"pid": int(self.catalog[i]["pid"]),
                 "score": round(score, 4)}
                for score, i in ranked[:top]]


def match_probability(score: float) -> int:
    """Honest display probability (%) from the similarity score.

    The score is IDF-weighted title similarity (plus model-code /
    exact-title bonuses), NOT a measured accuracy — so the mapping
    stays conservative and caps at 95: a suggestion is never shown
    as certain. 0.35 (the display floor) -> 30%, 0.7 -> 59%,
    1.0 -> 85%, exact-title matches -> 95%."""
    return max(1, min(95, int((score or 0) * 85 + 0.5)))


def candidate_reason(candidate: dict, candidates: list[dict]) -> str:
    """Why this is only a suggestion, in plain Persian. Never
    presents a guess as certain."""
    reasons = []
    if candidate.get("reason_text"):
        reasons.append(str(candidate["reason_text"]))
    if candidate.get("holder_key"):
        reasons.append("این کالای باسلام الان به کالای دیگری در "
                       "دیجی‌کالا وصل است؛ انتخابش یعنی جابه‌جایی تطبیق")
    scores = [c.get("score") or 0 for c in candidates]
    if len(scores) > 1 and scores[0] - scores[1] <= CLOSE_GAP:
        reasons.append("چند گزینه هم‌قدرت وجود دارد و از روی عنوان "
                       "نمی‌شود قطعی گفت کدام است")
    if not reasons:
        reasons.append("عنوان‌ها شبیه‌اند ولی تطبیق قطعی نیست؛ "
                       "عکس‌ها را مقایسه کن")
    return "؛ ".join(reasons)


# -- DB layer ---------------------------------------------------------

async def seed_basalam_catalog(path: str,
                               seed_path: str | None = None) -> int:
    """Seed basalam_catalog from basalam_catalog.json beside this
    module. Hash-idempotent like the other seeds; a missing or
    broken seed leaves the existing table untouched."""
    seed = Path(seed_path) if seed_path else \
        Path(__file__).resolve().parent / "basalam_catalog.json"
    try:
        raw = seed.read_bytes()
        digest = hashlib.sha256(raw).hexdigest()
        rows = json.loads(raw.decode("utf-8"))
        clean = []
        for row in rows:
            pid = row.get("pid")
            if not pid:
                continue
            if not is_javaheri_masih(row):
                continue  # another Basalam shop: never seeded
            clean.append((
                int(pid), str(row.get("title") or ""),
                int(row.get("price_toman") or 0),
                int(row.get("original_price_toman") or 0),
                int(row.get("stock") or 0),
                str(row.get("photo_url") or ""),
                EXPECTED_VENDOR))
    except Exception:
        async with aiosqlite.connect(path) as db:
            try:
                async with db.execute(
                        "SELECT COUNT(*) FROM basalam_catalog") as cur:
                    return int((await cur.fetchone())[0] or 0)
            except Exception:
                return 0
    async with aiosqlite.connect(path) as db:
        async with db.execute(
                "SELECT row_count, note FROM cache_meta"
                " WHERE dataset='basalam_catalog'") as cur:
            meta = await cur.fetchone()
        async with db.execute(
                "SELECT COUNT(*) FROM basalam_catalog") as cur:
            current = int((await cur.fetchone())[0] or 0)
        if meta and meta[1] == digest and current > 0:
            return current
        from db import tehran_now_str
        await db.execute("DELETE FROM basalam_catalog")
        await db.executemany(
            "INSERT INTO basalam_catalog(pid, title, price_toman,"
            " original_price_toman, stock, photo_url, vendor)"
            " VALUES(?,?,?,?,?,?,?)", clean)
        await db.execute(
            "INSERT INTO cache_meta(dataset, last_updated_at,"
            " row_count, source, note) VALUES('basalam_catalog',?,?,?,?)"
            " ON CONFLICT(dataset) DO UPDATE SET"
            " last_updated_at=excluded.last_updated_at,"
            " row_count=excluded.row_count, source=excluded.source,"
            " note=excluded.note",
            (tehran_now_str(), len(clean), "seed", digest))
        await db.commit()
    return len(clean)


def _compute(unmatched: list[dict], catalog: list[dict],
             recorded: dict) -> list[tuple]:
    """Pure compute (run in a thread): match_candidates rows
    (product_key, pid, score, rank, probability, reason_text).
    Recorded matching-round candidates (matching_candidates.json,
    most probable first) win when they cover the product and the
    pid is in the javaheri_masih catalog; title similarity fills
    the rest. Foreign-shop pids never appear."""
    catalog_pids = {int(c["pid"]) for c in catalog
                    if is_javaheri_masih(c)}
    index = CandidateIndex(catalog)
    rows = []
    for product in unmatched:
        key = product["product_key"]
        entry = recorded.get(key)
        if entry:
            rank = 0
            for cand in entry.get("candidates", [])[:TOP_N]:
                pid = int(cand.get("pid") or 0)
                if not pid or pid not in catalog_pids:
                    continue
                rank += 1
                rows.append((key, pid,
                             float(cand.get("score") or 0), rank,
                             float(cand.get("probability") or 0),
                             _recorded_reason(entry, cand)))
            if rank:
                continue
        for rank, cand in enumerate(
                index.suggest(product.get("title")), start=1):
            rows.append((key, cand["pid"], cand["score"], rank,
                         0.0, ""))
    return rows


_REASON_FA = {
    "weak_generic_title": "عنوان کلی است و از روی آن نمی‌شود قطعی گفت",
    "no_candidate": "گزینه روشنی در جواهری مسیح پیدا نشد",
    "pid_held_by_other_identity":
        "این کالای باسلام الان به کالای دیگری در دیجی‌کالا وصل است؛ "
        "انتخابش یعنی جابه‌جایی تطبیق",
    "equally_strong_candidates":
        "چند گزینه هم‌قدرت وجود دارد و از روی عنوان نمی‌شود قطعی گفت کدام است",
    "strong_but_not_certain": "شاهد قوی است ولی هنوز قطعی نیست؛ عکس‌ها را مقایسه کن",
    "pid_held_by_catalog_join":
        "این کالای باسلام به یک کالای تکراری/کاتالوگی وصل است",
    "embedded_pid_held_by_other_identity":
        "کد باسلام داخل عنوان هست ولی آن کالا به محصول دیگری وصل است",
    "duplicate_claimant": "چند کالای دیجی‌کالا مدعی همین کالای باسلام‌اند",
}


def _recorded_reason(entry: dict, cand: dict) -> str:
    parts = []
    base = _REASON_FA.get(str(entry.get("reason") or ""))
    if base:
        parts.append(base)
    if cand.get("held_by"):
        parts.append("الان به کالای دیگری وصل است؛ انتخابش یعنی جابه‌جایی تطبیق")
    if cand.get("code_conflict"):
        parts.append("کد مدل گزینه با عنوان دیجی‌کالا نمی‌خواند")
    return "؛ ".join(dict.fromkeys(parts))


def load_recorded_candidates(seed_path: str | None = None) -> dict:
    """matching_candidates.json beside this module, keyed by
    product_key (d<dkp>). Missing/broken file -> {} (title
    similarity still works)."""
    seed = Path(seed_path) if seed_path else \
        Path(__file__).resolve().parent / "matching_candidates.json"
    try:
        data = json.loads(seed.read_text(encoding="utf-8"))
        entries = data.get("entries") or {}
        out = {}
        for dkp, entry in entries.items():
            num = str(dkp).removeprefix("DKP-").strip()
            if num.isdigit() and isinstance(entry, dict):
                out[f"d{num}"] = entry
        return out
    except Exception:
        return {}


async def refresh_match_candidates(path: str) -> dict:
    """Recompute candidates for every displayed unmatched product.
    Called from the 15-minute refresh round; taps never compute."""
    import asyncio

    from db import tehran_now_str
    async with aiosqlite.connect(path) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
                "SELECT product_key, title FROM digikala_catalog"
                " WHERE basalam_pid IS NULL"
                " AND COALESCE(not_in_panel,0)=0") as cur:
            unmatched = [dict(r) for r in await cur.fetchall()]
        async with db.execute(
                "SELECT pid, title, vendor FROM basalam_catalog"
                " WHERE vendor=?", (EXPECTED_VENDOR,)) as cur:
            catalog = [dict(r) for r in await cur.fetchall()]
    if not catalog:
        return {"unmatched": len(unmatched), "with_candidates": 0,
                "candidates": 0}
    recorded = load_recorded_candidates()
    rows = await asyncio.to_thread(_compute, unmatched, catalog, recorded)
    now = tehran_now_str()
    async with aiosqlite.connect(path) as db:
        await db.execute("DELETE FROM match_candidates")
        await db.executemany(
            "INSERT INTO match_candidates(product_key, basalam_pid,"
            " score, rank, probability, reason_text, computed_at)"
            " VALUES(?,?,?,?,?,?,?)",
            [(k, pid, score, rank, prob, reason, now)
             for k, pid, score, rank, prob, reason in rows])
        await db.commit()
    return {"unmatched": len(unmatched),
            "with_candidates": len({r[0] for r in rows}),
            "candidates": len(rows)}


async def get_match_candidates(path: str, product_key: str) -> list[dict]:
    """Candidates for one product (best first) with catalog info
    and, when the pid is already matched elsewhere, the holder.
    javaheri_masih rows only."""
    async with aiosqlite.connect(path) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
                "SELECT mc.basalam_pid AS pid, mc.score, mc.rank,"
                " mc.probability, mc.reason_text,"
                " bc.title, bc.price_toman, bc.original_price_toman,"
                " bc.stock, bc.photo_url,"
                " holder.product_key AS holder_key,"
                " holder.title AS holder_title, holder.dkp AS holder_dkp"
                " FROM match_candidates mc"
                " JOIN basalam_catalog bc ON bc.pid = mc.basalam_pid"
                "  AND bc.vendor=?"
                " LEFT JOIN digikala_catalog holder"
                "   ON holder.basalam_pid = mc.basalam_pid"
                "  AND holder.product_key != mc.product_key"
                " WHERE mc.product_key=? ORDER BY mc.rank",
                (EXPECTED_VENDOR, product_key)) as cur:
            return [dict(r) for r in await cur.fetchall()]


