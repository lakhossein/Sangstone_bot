"""Guided ambiguous matching (v1.14.0).

Seller 2026-12-20: «مورد مبهم داشتی در ربات، وقتی کاربر دستی
تطبیق‌ها رو ثبت می‌کنه، موارد مبهمی که بینش موندی رو پیشنهاد بده
تا کاربر راهنمایی بشه و راحت‌تر بتونه تطبیق‌ها رو انجام بده.»

Automated matching leaves examined-unmatched products whose
Basalam counterpart is ambiguous (candidate pid held by another
live identity, weak generic title, several equally strong
candidates). This module precomputes, for every unmatched Digikala
product, the top Basalam candidates by title similarity against
the shipped Basalam catalog snapshot (basalam_catalog.json —
6,518 javaheri_masih products exported from the repository
database digikala/products.sql; regenerate it from there when the
catalog is rebuilt). Candidates are SUGGESTIONS only: the manager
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
            clean.append((
                int(pid), str(row.get("title") or ""),
                int(row.get("price_toman") or 0),
                int(row.get("original_price_toman") or 0),
                int(row.get("stock") or 0),
                str(row.get("photo_url") or "")))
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
            " original_price_toman, stock, photo_url)"
            " VALUES(?,?,?,?,?,?)", clean)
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


def _compute(unmatched: list[dict], catalog: list[dict]) -> list[tuple]:
    """Pure compute (run in a thread): match_candidates rows."""
    index = CandidateIndex(catalog)
    rows = []
    for product in unmatched:
        for rank, cand in enumerate(
                index.suggest(product.get("title")), start=1):
            rows.append((product["product_key"], cand["pid"],
                         cand["score"], rank))
    return rows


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
                "SELECT pid, title FROM basalam_catalog") as cur:
            catalog = [dict(r) for r in await cur.fetchall()]
    if not catalog:
        return {"unmatched": len(unmatched), "with_candidates": 0,
                "candidates": 0}
    rows = await asyncio.to_thread(_compute, unmatched, catalog)
    now = tehran_now_str()
    async with aiosqlite.connect(path) as db:
        await db.execute("DELETE FROM match_candidates")
        await db.executemany(
            "INSERT INTO match_candidates(product_key, basalam_pid,"
            " score, rank, computed_at) VALUES(?,?,?,?,?)",
            [(k, pid, score, rank, now) for k, pid, score, rank in rows])
        # Skips for products matched meanwhile are dead weight.
        await db.execute(
            "DELETE FROM match_skips WHERE product_key IN"
            " (SELECT product_key FROM digikala_catalog"
            "  WHERE basalam_pid IS NOT NULL)")
        await db.commit()
    return {"unmatched": len(unmatched),
            "with_candidates": len({r[0] for r in rows}),
            "candidates": len(rows)}


async def get_match_candidates(path: str, product_key: str) -> list[dict]:
    """Candidates for one product with catalog info and, when the
    pid is already matched elsewhere, the current holder."""
    async with aiosqlite.connect(path) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
                "SELECT mc.basalam_pid AS pid, mc.score, mc.rank,"
                " bc.title, bc.price_toman, bc.original_price_toman,"
                " bc.stock, bc.photo_url,"
                " holder.product_key AS holder_key,"
                " holder.title AS holder_title, holder.dkp AS holder_dkp"
                " FROM match_candidates mc"
                " JOIN basalam_catalog bc ON bc.pid = mc.basalam_pid"
                " LEFT JOIN digikala_catalog holder"
                "   ON holder.basalam_pid = mc.basalam_pid"
                "  AND holder.product_key != mc.product_key"
                " WHERE mc.product_key=? ORDER BY mc.rank",
                (product_key,)) as cur:
            return [dict(r) for r in await cur.fetchall()]


# Queue order: approved first (they can sell), then in-review,
# needs-edit, and the rest; oldest DKP first inside a status.
_STATUS_PRIORITY = (
    "CASE panel_status WHEN 'approved' THEN 0 WHEN 'in_review' THEN 1"
    " WHEN 'needs_edit' THEN 2 WHEN 'needs_reedit' THEN 3"
    " WHEN 'incomplete_draft' THEN 4 WHEN 'duplicate' THEN 5"
    " ELSE 6 END")


async def ambiguous_counts(path: str) -> dict:
    """{unmatched, with_candidates, remaining, skipped} over the
    displayed catalog. remaining = with candidates, not skipped."""
    async with aiosqlite.connect(path) as db:
        async with db.execute(
                "SELECT"
                " (SELECT COUNT(*) FROM digikala_catalog"
                "   WHERE basalam_pid IS NULL"
                "   AND COALESCE(not_in_panel,0)=0),"
                " (SELECT COUNT(DISTINCT mc.product_key)"
                "   FROM match_candidates mc"
                "   JOIN digikala_catalog dc"
                "     ON dc.product_key = mc.product_key"
                "   WHERE dc.basalam_pid IS NULL"
                "   AND COALESCE(dc.not_in_panel,0)=0),"
                " (SELECT COUNT(DISTINCT mc.product_key)"
                "   FROM match_candidates mc"
                "   JOIN digikala_catalog dc"
                "     ON dc.product_key = mc.product_key"
                "   LEFT JOIN match_skips ms"
                "     ON ms.product_key = mc.product_key"
                "   WHERE dc.basalam_pid IS NULL"
                "   AND COALESCE(dc.not_in_panel,0)=0"
                "   AND ms.product_key IS NULL),"
                " (SELECT COUNT(*) FROM match_skips ms"
                "   JOIN digikala_catalog dc"
                "     ON dc.product_key = ms.product_key"
                "   WHERE dc.basalam_pid IS NULL"
                "   AND COALESCE(dc.not_in_panel,0)=0)") as cur:
            row = await cur.fetchone()
    unmatched, with_candidates, remaining, skipped = \
        (int(v or 0) for v in row)
    return {"unmatched": unmatched, "with_candidates": with_candidates,
            "remaining": remaining, "skipped": skipped,
            "without_candidates": unmatched - with_candidates}


async def next_ambiguous_product(path: str) -> dict | None:
    """First unmatched, unskipped product that has candidates,
    ordered by best candidate probability descending (seller
    2026-12-20: «به ترتیب بیشترین احتمال تطبیق») so the most
    likely matches come first; ties keep status priority, then
    oldest DKP — a stable order."""
    async with aiosqlite.connect(path) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
                "SELECT dc.* FROM digikala_catalog dc"
                " WHERE dc.basalam_pid IS NULL"
                " AND COALESCE(dc.not_in_panel,0)=0"
                " AND EXISTS (SELECT 1 FROM match_candidates mc"
                "             WHERE mc.product_key = dc.product_key)"
                " AND NOT EXISTS (SELECT 1 FROM match_skips ms"
                "                 WHERE ms.product_key = dc.product_key)"
                " ORDER BY (SELECT MAX(mc.score) FROM match_candidates mc"
                "           WHERE mc.product_key = dc.product_key) DESC,"
                f" {_STATUS_PRIORITY},"
                " CAST(COALESCE(dc.dkp, dc.draft_id) AS INTEGER),"
                " dc.product_key LIMIT 1") as cur:
            row = await cur.fetchone()
            return dict(row) if row else None


async def skip_ambiguous_product(path: str, product_key: str,
                                 skipped_by: str = "") -> None:
    from db import tehran_now_str
    async with aiosqlite.connect(path) as db:
        await db.execute(
            "INSERT INTO match_skips(product_key, skipped_at, skipped_by)"
            " VALUES(?,?,?) ON CONFLICT(product_key) DO UPDATE SET"
            " skipped_at=excluded.skipped_at,"
            " skipped_by=excluded.skipped_by",
            (product_key, tehran_now_str(), skipped_by))
        await db.commit()


async def reset_ambiguous_skips(path: str) -> int:
    async with aiosqlite.connect(path) as db:
        cur = await db.execute("DELETE FROM match_skips")
        await db.commit()
        return int(cur.rowcount or 0)
