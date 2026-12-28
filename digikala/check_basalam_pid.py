#!/usr/bin/env python3
"""Pre-registration one-to-one check for a Basalam pid (javaheri_masih).

Seller rule 2026-12-20: «نباید از یک کالای باسلام دو تا در دیجی کالا
باشه. باید یک به یک باشه.» Seller rule 2026-12-22 14:58 Tehran:
«ببین کالای تکراری جدید نباید ثبت بشه. اگه تو هر وضعیتی غیر از
تاییدشده هم هستند باید حذف بشه. منظورم برای اونهایی که تایید شدند
هستش.» (no new duplicate registration; a duplicate in any status
other than approved is deleted; approved duplicates stay and get
variants). Before ANY account registers a Basalam
product in Digikala it MUST run this check; registration is forbidden
when the pid already has a non-deleted Digikala listing anywhere.
The gate fails closed: only a holder every status-bearing source
agrees is deleted/duplicate is dead; an unknown/missing panel status
or a settled duplicate case whose claimant/holder listing is still
live and not matched to another pid blocks registration.

Claim mentions (seller decision 2026-12-22 15:29 Tehran: «دروازه را
اصلاح کن: فقط ادعای باز مسدود کند و ادعای بسته یا کهنه‌تر از هفت
روز مسدود نکند»): a pid mentioned in digikala/claims/*.md blocks
only while that claim is OPEN and not older than seven days. Closed
= the first status declaration in the file says «بسته شد» (status
line, result heading, or «ادعا بسته شد»); a file with no status
declaration is treated as open (fail-safe). Age is measured from the
claim's latest activity evidence — the latest date recorded in the
file (Persian/Arabic digits and «۱۷ دسامبر ۲۰۲۶» forms parsed;
date-only counts as end of that Tehran day) or the file's last git
commit, whichever is later; file mtime only when neither exists.
Older than seven days means strictly more than 7x24h before now
(Asia/Tehran). An open claim aged <=7 days still BLOCKs. Live
listing / open duplicate case / settled-case-live-listing blocking
is unchanged, so freeing a stale claim mention never reopens the
duplicate-registration hole those checks close.

  python3 digikala/check_basalam_pid.py <pid> [<pid> ...]
  python3 digikala/check_basalam_pid.py --file pids.txt

Sources checked (freshest first): canonical.db matches +
dk_products + open duplicate_cases (single source of truth;
~/workspace/sangstonebot/data/canonical.db or $CANONICAL_DB),
digikala/canonical.sql.gz fallback (gunzip), digikala/matching_updates.json,
digikala/products.sql digikala_basalam_matches + digikala_products,
digikala/duplicate_inventory.json, digikala/claims/*.md (pid claimed
for registration), bot DB digikala_catalog/basalam_map/manual_matches
(if present on this machine), bot seed basalam_map.json.

Existing-counterpart check (batch276 hole, 2026-12-22): a pid with
no match row can still correspond to a live panel product (approved
without a match, pending-patch counterpart, registration from the
last 48h by either account) — six batch-276 queue pids did, and
registering them created duplicates. The gate therefore also BLOCKs
on ambiguous counterpart evidence: a match_candidates row naming a
live DKP for the pid, strong title overlap with a live unmatched
product, or the pid appearing in a pending single-writer patch
(digikala/patches/*.json). Ambiguity is resolved by matching/
clarification first, never by registering.

Exit codes: 0 = all pids free to register; 2 = at least one pid is
blocked (already listed/claimed/duplicate); 1 = usage/IO error.
A pid whose only holder is deleted/duplicate status is reported as
FREE-WITH-MOVE: registration allowed, mapping transfer must be
recorded with move_from in matching_updates.json in the same batch.
"""
import datetime
import json
import os
import re
import sqlite3
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
BOT_DB = Path.home() / "workspace/sangstonebot/data/sangstone.db"
DEAD = {"deleted", "duplicate"}
TEHRAN = datetime.timezone(datetime.timedelta(hours=3, minutes=30),
                           "Asia/Tehran")
CLAIM_MAX_AGE = datetime.timedelta(days=7)
_DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")
_MONTHS = {"ژانویه": 1, "فوریه": 2, "مارس": 3, "آوریل": 4, "مه": 5,
           "ژوئن": 6, "ژوئیه": 7, "اوت": 8, "آگوست": 8, "سپتامبر": 9,
           "اکتبر": 10, "نوامبر": 11, "دسامبر": 12}
_CLOSED_RES = [re.compile(p) for p in (
    r"وضعیت[^:\n]{0,20}:\s*بسته شد",
    r"^#{1,4}.*بسته شد",
    r"ادعا بسته شد",
    r"^[-*]?\s*بسته شد[؛،.]",
    r"مالک:[^.\n]*؛\s*بسته شد",
)]
_OPEN_RES = [re.compile(
    r"وضعیت[^:\n]{0,20}:\s*(باز|فعال|در حال انجام|در حال آماده|آماده)")]


def _norm(text):
    return text.translate(_DIGITS).replace("‌", " ")


def claim_status(text):
    """First status declaration wins (current status sits at the top;
    older states below it are history). No declaration -> 'open'."""
    for line in text.splitlines():
        line = _norm(line)
        if any(p.search(line) for p in _CLOSED_RES):
            return "closed"
        if any(p.search(line) for p in _OPEN_RES):
            return "open"
    return "open"


def claim_recorded_dates(text):
    """Gregorian dates recorded in the claim text (ISO or Persian
    «۱۷ دسامبر ۲۰۲۶» form, either digit set)."""
    text = _norm(text)
    out = []
    for y, m, d in re.findall(r"\b(202\d)-(\d{1,2})-(\d{1,2})\b", text):
        try:
            out.append(datetime.date(int(y), int(m), int(d)))
        except ValueError:
            pass
    for d, mon, y in re.findall(
            r"\b(\d{1,2})\s+(" + "|".join(_MONTHS) + r")\s+(202\d)\b",
            text):
        try:
            out.append(datetime.date(int(y), _MONTHS[mon], int(d)))
        except ValueError:
            pass
    return out


def claim_blocks(text, git_dt=None, mtime_dt=None, now=None):
    """(blocks, detail) for one claim file mentioning a pid.

    Closed claims never block. Open claims block while their latest
    activity evidence (latest in-file date, end of Tehran day; last
    git commit; mtime only as last resort) is <=7 days old."""
    now = now or datetime.datetime.now(TEHRAN)
    if claim_status(text) == "closed":
        return False, "closed"
    evidence = []
    dates = [d for d in claim_recorded_dates(text)
             if d <= now.date()]
    if dates:
        evidence.append(datetime.datetime.combine(
            max(dates), datetime.time(23, 59, 59), TEHRAN))
    if git_dt is not None:
        evidence.append(git_dt)
    if not evidence and mtime_dt is not None:
        evidence.append(mtime_dt)
    if not evidence:
        return True, "open, no date evidence (fail-safe)"
    basis = max(evidence)
    age = now - basis
    if age > CLAIM_MAX_AGE:
        return False, f"open but stale ({age.days}d, basis {basis.date()})"
    return True, f"open, {age.days}d old (basis {basis.date()})"


def _claim_git_dates():
    """Last commit datetime per claim file, one git log pass."""
    try:
        out = subprocess.run(
            ["git", "-C", str(REPO), "log", "--format=@%cI",
             "--name-only", "--", "digikala/claims"],
            capture_output=True, text=True, timeout=60).stdout
    except (OSError, subprocess.TimeoutExpired):
        return {}
    dates, cur = {}, None
    for line in out.splitlines():
        if line.startswith("@"):
            try:
                cur = datetime.datetime.fromisoformat(line[1:])
            except ValueError:
                cur = None
        elif line.strip() and cur is not None \
                and line.strip() not in dates:
            dates[line.strip()] = cur
    return dates


_STOP = {"مدل", "طبیعی", "اصلی", "سنگ", "دستبند", "کشویی", "کشی",
         "بافت", "چرمی", "چرم", "زنانه", "مردانه", "جدید", "ویژه"}


def title_tokens(text):
    """Distinctive title tokens for counterpart similarity."""
    text = _norm(text or "").replace("ي", "ی").replace("ك", "ک")
    text = re.sub(r"مدل\s*\S+", " ", text)
    text = re.sub(r"[^\w\s]", " ", text)
    return {t for t in text.split() if len(t) > 1 and t not in _STOP}


def counterpart_reasons(basalam_title, live_products, candidates=(),
                        patch_hit=False, resolved_false=()):
    """Possible existing Digikala counterpart for a pid with NO match
    row (batch276 hole, 2026-12-22: six queue pids already had live
    products — five old approved, one registered same day by the
    other account — and passed because the queue/gate only saw
    'no active match'). Fail-safe: ambiguous evidence blocks.

    live_products: [(dkp, title_fa, panel_status)] live panel rows.
    candidates: [(dkp, probability, reason)] match_candidates rows
    for this pid whose dkp is live. patch_hit: pid appears in a
    pending single-writer patch (digikala/patches/*.json)."""
    reasons = []
    if patch_hit:
        reasons.append("pending patch counterpart (digikala/patches/)")
    for dkp, prob, why in candidates:
        if dkp in resolved_false:
            continue
        reasons.append(f"match candidate {dkp} p={prob} ({why})")
    btoks = title_tokens(basalam_title)
    if len(btoks) >= 2:
        for dkp, title, status, *rest in live_products:
            if dkp in resolved_false:
                continue
            ttoks = rest[0] if rest else title_tokens(title)
            if not (btoks & ttoks):
                continue
            shared = len(btoks & ttoks)
            if not shared:
                continue
            overlap = shared / max(1, min(len(btoks), len(ttoks)))
            if (shared >= 2 and overlap >= 0.8) or \
                    (shared >= 3 and overlap >= 0.6):
                reasons.append(
                    f"possible existing counterpart {dkp} ({status}, "
                    f"title overlap {overlap:.2f}): {title}")
    return reasons


def load_sources():
    updates = {}
    path = REPO / "digikala/matching_updates.json"
    if path.exists():
        for dkp, change in json.loads(path.read_text(encoding="utf-8")).items():
            updates.setdefault(int(change["basalam_pid"]), []).append(
                (dkp, "matching_updates"))
    db_rows = {}
    sql = REPO / "digikala/products.sql"
    if sql.exists():
        with tempfile.TemporaryDirectory() as td:
            con = sqlite3.connect(Path(td) / "p.db")
            con.executescript(sql.read_text(encoding="utf-8"))
            for dkp, pid, status in con.execute(
                    "SELECT dkp, basalam_pid, panel_status "
                    "FROM digikala_products WHERE basalam_pid IS NOT NULL"):
                db_rows.setdefault(int(pid), []).append((dkp, status))
            con.close()
    inventory = {}
    path = REPO / "digikala/duplicate_inventory.json"
    if path.exists():
        inv = json.loads(path.read_text(encoding="utf-8"))
        for pair in inv.get("pairs", []):
            inventory.setdefault(int(pair["pid"]), []).append(pair)
    claims = {}
    git_dates = _claim_git_dates()
    now = datetime.datetime.now(TEHRAN)
    for claim in (REPO / "digikala/claims").glob("*.md"):
        text = claim.read_text(encoding="utf-8", errors="ignore")
        pids = {int(p) for p in re.findall(r"basalam\.com/p/(\d+)", text)}
        pids |= {int(p) for p in
                 re.findall(r"\|\s*\d+\s*\|\s*(\d{6,9})\s*\|", text)}
        if not pids:
            continue
        blocks, detail = claim_blocks(
            text,
            git_dt=git_dates.get(f"digikala/claims/{claim.name}"),
            mtime_dt=datetime.datetime.fromtimestamp(
                claim.stat().st_mtime, TEHRAN),
            now=now)
        for pid in pids:
            claims.setdefault(pid, []).append(
                (claim.name, blocks, detail))
    bot = {}
    if BOT_DB.exists():
        con = sqlite3.connect(f"file:{BOT_DB}?mode=ro", uri=True)
        try:
            for dkp, pid, status in con.execute(
                    "SELECT dkp, basalam_pid, panel_status "
                    "FROM digikala_catalog WHERE basalam_pid IS NOT NULL"):
                bot.setdefault(int(pid), []).append(
                    (f"DKP-{dkp}" if dkp else None, status))
            for dkp, pid in con.execute(
                    "SELECT dkp, basalam_pid FROM basalam_map"):
                bot.setdefault(int(pid), []).append((f"DKP-{dkp}", "bot_map"))
        except sqlite3.Error:
            pass
        con.close()
    # Canonical first (2026-12-21 hard gate): matches are the
    # one-to-one truth; a pid matched to a live DKP is BLOCKED even
    # if every legacy source is stale. Open duplicate cases block too.
    # Pending single-writer patches (other accounts deliver matching/
    # registration results as digikala/patches/<account>-<batch>.json;
    # muse-main applies them to canonical). A pid named in a pending
    # patch already has a counterpart claim: block (batch276 hole).
    patch_pids = set()
    patches_dir = REPO / "digikala/patches"
    if patches_dir.is_dir():
        for pf in patches_dir.glob("*.json"):
            try:
                rows = json.loads(pf.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            if isinstance(rows, dict):
                rows = rows.get("rows", [])
            for row in rows if isinstance(rows, list) else []:
                if isinstance(row, dict) and row.get("basalam_pid"):
                    patch_pids.add(int(row["basalam_pid"]))
    counterparts = {}
    canon_path = Path(os.environ.get(
        "CANONICAL_DB",
        str(Path.home() / "workspace/sangstonebot/data/canonical.db")))
    _tmp_canon = None
    if not canon_path.exists():
        # GitHub-only account: rebuild canonical from the public
        # export (account_claims included since 2026-12-25) so the
        # gate sees matches/candidates/claims, not only archives.
        gz = REPO / "digikala/canonical.sql.gz"
        if gz.exists():
            import gzip as _gz
            _tmp_canon = tempfile.TemporaryDirectory()
            canon_path = Path(_tmp_canon.name) / "canonical.db"
            con = sqlite3.connect(canon_path)
            con.executescript(_gz.open(gz, "rt", encoding="utf-8").read())
            con.close()
    if canon_path.exists():
        con = sqlite3.connect(f"file:{canon_path}?mode=ro", uri=True)
        try:
            for dkp, pid, status in con.execute(
                    "SELECT m.dkp, m.basalam_pid, p.panel_status"
                    " FROM matches m LEFT JOIN dk_products p ON p.dkp=m.dkp"
                    " WHERE m.deleted_at IS NULL"):
                bot.setdefault(int(pid), []).append(
                    (dkp, status or "canonical_match"))
            for (claimant, holder, pid, status, c_status, h_status,
                 c_pid, h_pid) in con.execute(
                    "SELECT dc.claimant_dkp, dc.holder_dkp,"
                    " dc.basalam_pid, dc.status, cp.panel_status,"
                    " hp.panel_status,"
                    " (SELECT m.basalam_pid FROM matches m"
                    "  WHERE m.dkp = dc.claimant_dkp"
                    "  AND m.deleted_at IS NULL),"
                    " (SELECT m.basalam_pid FROM matches m"
                    "  WHERE m.dkp = dc.holder_dkp"
                    "  AND m.deleted_at IS NULL)"
                    " FROM duplicate_cases dc"
                    " LEFT JOIN dk_products cp"
                    "  ON cp.dkp = dc.claimant_dkp"
                    " LEFT JOIN dk_products hp"
                    "  ON hp.dkp = dc.holder_dkp"
                    " WHERE dc.basalam_pid IS NOT NULL"):
                if status in ("pending_decision", "deletion_requested"):
                    action = f"open_duplicate_case:{claimant}"
                elif (c_status and c_status not in DEAD
                        and c_pid in (None, pid)):
                    # Settled case, but the claimant listing is still
                    # live and not matched to another pid: registering
                    # this pid fresh would create a new duplicate
                    # (seller rule 2026-12-22).
                    action = (f"duplicate_case_live_claimant:"
                              f"{claimant}:{c_status}")
                elif (h_status and h_status not in DEAD
                        and h_pid in (None, pid)):
                    action = (f"duplicate_case_live_holder:"
                              f"{holder}:{h_status}")
                else:
                    continue
                inventory.setdefault(int(pid), []).append(
                    {"action": action})
            # Existing-counterpart check (batch276 hole): a pid with
            # no match row can still correspond to a live panel
            # product (approved-unmatched, pending-patch counterpart,
            # registration from the last 48h by either account).
            # Evidence: match_candidates rows, strong title overlap
            # with a live unmatched product, pending patch rows.
            live_unmatched = [
                (dkp, title, status, title_tokens(title))
                for dkp, title, status in con.execute(
                    "SELECT p.dkp, p.title_fa, p.panel_status"
                    " FROM dk_products p WHERE p.not_in_panel=0"
                    " AND p.deleted_at IS NULL"
                    " AND p.panel_status NOT IN ('deleted','duplicate')"
                    " AND NOT EXISTS (SELECT 1 FROM matches m"
                    "  WHERE m.dkp=p.dkp AND m.deleted_at IS NULL)")]
            live_status = dict(con.execute(
                "SELECT dkp, panel_status FROM dk_products"
                " WHERE not_in_panel=0 AND deleted_at IS NULL"))
            cand = {}
            for dkp, pid, prob, why in con.execute(
                    "SELECT dkp, basalam_pid, probability, reason"
                    " FROM match_candidates"):
                if live_status.get(dkp) not in (None, "deleted",
                                                "duplicate"):
                    cand.setdefault(int(pid), []).append((dkp, prob, why))
            # Database claims (2026-12-24 rule): an open claim
            # <=7 days old naming this pid blocks, same as the old
            # claim files. Central is authority; the export carries
            # account_claims for GitHub-only accounts.
            try:
                for actor, key, claimed, note in con.execute(
                        "SELECT actor, claim_key, claimed_at, note"
                        " FROM account_claims WHERE released_at IS NULL"):
                    text = f"{key} {note or ''}"
                    pids = {int(x) for x in
                            re.findall(r"basalam\.com/p/(\d+)", text)}
                    pids |= {int(x) for x in re.findall(
                        r"\bpid[:= ]+(\d{6,9})\b", text)}
                    if not pids:
                        continue
                    try:
                        age = now - datetime.datetime.fromisoformat(
                            claimed).replace(tzinfo=datetime.timezone.utc)
                    except ValueError:
                        age = datetime.timedelta(0)
                    blocks = age <= CLAIM_MAX_AGE
                    for pid in pids:
                        claims.setdefault(pid, []).append(
                            (f"account_claims:{actor}:{key}", blocks,
                             f"open db claim, {age.days}d old"))
            except sqlite3.Error:
                pass
            resolved_false = {}
            try:
                for pid_r, dkp_r in con.execute(
                        "SELECT basalam_pid, dkp FROM"
                        " counterpart_resolutions"
                        " WHERE resolution='false_counterpart'"):
                    resolved_false.setdefault(int(pid_r), set()).add(dkp_r)
            except sqlite3.Error:
                pass
            matched_pids = {int(r[0]) for r in con.execute(
                "SELECT basalam_pid FROM matches"
                " WHERE deleted_at IS NULL")}
            for pid, title in con.execute(
                    "SELECT pid, title FROM basalam_products"
                    " WHERE deleted_at IS NULL"):
                pid = int(pid)
                if pid in matched_pids:
                    continue
                rs = counterpart_reasons(
                    title, live_unmatched, cand.get(pid, ()),
                    patch_hit=pid in patch_pids,
                    resolved_false=resolved_false.get(pid, ()))
                if rs:
                    counterparts[pid] = rs
        except sqlite3.Error:
            pass
        con.close()
    return updates, db_rows, inventory, claims, bot, counterparts


def check(pid, sources):
    updates, db_rows, inventory, claims, bot = sources[:5]
    counterparts = sources[5] if len(sources) > 5 else {}
    reasons = []
    # Status-bearing rows per holder, kept apart from status-less
    # presence (bot_map seed, matching_updates overlay).
    statuses = {}
    presence = set()
    for dkp, _src in updates.get(pid, []):
        presence.add(dkp)
    for dkp, status in db_rows.get(pid, []) + bot.get(pid, []):
        if not dkp:
            continue
        if status == "bot_map":
            presence.add(dkp)
        else:
            statuses.setdefault(dkp, set()).add(status)
    live_holders = set()
    dead_holders = set()
    for dkp in set(statuses) | presence:
        sts = statuses.get(dkp, set())
        # Fail closed (2026-12-22): a holder is dead only when every
        # status-bearing source agrees it is deleted/duplicate. Any
        # other status — including unknown/future values and
        # canonical_match with no panel row — is a live listing, and
        # a stale dead row never overrides a live status. Status-less
        # presence alone blocks, but does not resurrect a holder all
        # sources agree is dead.
        if sts and sts <= DEAD:
            dead_holders.add(dkp)
        else:
            live_holders.add(dkp)
    if live_holders:
        reasons.append(f"already listed: {sorted(live_holders)}")
    if pid in inventory:
        actions = sorted({p.get("action") for p in inventory[pid]})
        reasons.append(f"duplicate inventory: {actions}")
    blocking = sorted({f"{name} ({detail})"
                       for name, blocks, detail in claims.get(pid, [])
                       if blocks})
    if blocking:
        reasons.append(f"claimed in: {blocking[:3]}")
    if counterparts.get(pid):
        reasons.append("possible existing counterpart: "
                       + "; ".join(counterparts[pid][:3]))
    if reasons:
        return "BLOCKED", reasons
    stale = sorted({f"{name} ({detail})"
                    for name, blocks, detail in claims.get(pid, [])
                    if not blocks})
    note = (f"; non-blocking claim mention(s): {stale[:3]}"
            if stale else "")
    if dead_holders:
        return "FREE-WITH-MOVE", [f"only dead holder(s): "
                                  f"{sorted(dead_holders)}; "
                                  f"record move_from{note}"]
    return "FREE", [f"no Digikala listing, open claim or duplicate "
                    f"found{note}"]


def main(argv):
    pids = []
    args = list(argv)
    if "--file" in args:
        idx = args.index("--file")
        pids += [int(x) for x in re.findall(
            r"\d{6,9}", Path(args[idx + 1]).read_text(encoding="utf-8"))]
        del args[idx:idx + 2]
    pids += [int(a) for a in args if a.isdigit()]
    if not pids:
        print(__doc__)
        return 1
    sources = load_sources()
    blocked = 0
    for pid in pids:
        verdict, reasons = check(pid, sources)
        if verdict == "BLOCKED":
            blocked += 1
        print(f"{pid}: {verdict} — {'; '.join(reasons)}")
    return 2 if blocked else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
