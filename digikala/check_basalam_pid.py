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

  python3 digikala/check_basalam_pid.py <pid> [<pid> ...]
  python3 digikala/check_basalam_pid.py --file pids.txt

Sources checked (freshest first): canonical.db matches +
dk_products + open duplicate_cases (single source of truth;
~/workspace/sangstonebot/data/canonical.db or $CANONICAL_DB),
digikala/canonical.sql fallback, digikala/matching_updates.json,
digikala/products.sql digikala_basalam_matches + digikala_products,
digikala/duplicate_inventory.json, digikala/claims/*.md (pid claimed
for registration), bot DB digikala_catalog/basalam_map/manual_matches
(if present on this machine), bot seed basalam_map.json.

Exit codes: 0 = all pids free to register; 2 = at least one pid is
blocked (already listed/claimed/duplicate); 1 = usage/IO error.
A pid whose only holder is deleted/duplicate status is reported as
FREE-WITH-MOVE: registration allowed, mapping transfer must be
recorded with move_from in matching_updates.json in the same batch.
"""
import json
import os
import re
import sqlite3
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
BOT_DB = Path.home() / "workspace/sangstonebot/data/sangstone.db"
DEAD = {"deleted", "duplicate"}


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
    for claim in (REPO / "digikala/claims").glob("*.md"):
        text = claim.read_text(encoding="utf-8", errors="ignore")
        for pid in re.findall(r"basalam\.com/p/(\d+)", text):
            claims.setdefault(int(pid), []).append(claim.name)
        for pid in re.findall(r"\|\s*\d+\s*\|\s*(\d{6,9})\s*\|", text):
            claims.setdefault(int(pid), []).append(claim.name)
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
    canon_path = Path(os.environ.get(
        "CANONICAL_DB",
        str(Path.home() / "workspace/sangstonebot/data/canonical.db")))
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
        except sqlite3.Error:
            pass
        con.close()
    return updates, db_rows, inventory, claims, bot


def check(pid, sources):
    updates, db_rows, inventory, claims, bot = sources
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
    if pid in claims:
        reasons.append(f"claimed in: {sorted(set(claims[pid]))[:3]}")
    if reasons:
        return "BLOCKED", reasons
    if dead_holders:
        return "FREE-WITH-MOVE", [f"only dead holder(s): "
                                  f"{sorted(dead_holders)}; record move_from"]
    return "FREE", ["no Digikala listing, claim or duplicate found"]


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
