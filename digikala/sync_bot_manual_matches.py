#!/usr/bin/env python3
"""Sync Sangstone-bot manual matches into digikala/matching_updates.json.

Root-cause fix 2026-12-20: a match registered in the bot must reach the
repository database fast and must never be lost. This script is the
deterministic sync path used by the manual-match hook worker, the main
agent and the matching crons:

  python3 digikala/sync_bot_manual_matches.py            # dry-run report
  python3 digikala/sync_bot_manual_matches.py --apply    # write overlay
  python3 digikala/sync_bot_manual_matches.py --check    # exit 1 if any
        bot manual match is neither synced, superseded, nor documented
        on the duplicate/decision inventory (the hook uses this)

Classification per manual_matches row (id order, latest wins):
  synced      matching_updates.json already has DKP -> same pid
  superseded  a later bot row moved the pid to another DKP, or moved
              this DKP to another pid (documented in bot history)
  documented  pair is on digikala/duplicate_inventory.json (delete /
              decision / no_action) — known, not force-matched
  syncable    certain and one-to-one free, or an explicit bot move
              (moved_from_dkp == current holder): written with
              method=manual_bot_link and move_from when applicable
  conflict    pid held by another live listing without an explicit
              move, or DKP already mapped to a different pid:
              NEVER overwritten; reported for the seller decision list

After --apply the caller rebuilds products.sql, regenerates the bot
seed (regen_bot_basalam_map.py), verifies counts, commits and pushes.
Basalam scope is javaheri_masih only; pids are taken from the bot link
flow which already enforces the vendor guard.
"""
import argparse
import datetime as dt
import json
import sqlite3
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
BOT_DB = Path.home() / "workspace/sangstonebot/data/sangstone.db"
BOT_JSONL = Path.home() / "workspace/sangstonebot/data/manual_matches.jsonl"
UPDATES = REPO / "digikala/matching_updates.json"
INVENTORY = REPO / "digikala/duplicate_inventory.json"
DUP_REGISTRY = REPO / "digikala/duplicate_cases.json"
BOT_DUP_JSONL = Path.home() / "workspace/sangstonebot/data/duplicate_cases.jsonl"


def load_manual_rows():
    if BOT_DB.exists():
        con = sqlite3.connect(f"file:{BOT_DB}?mode=ro", uri=True)
        con.row_factory = sqlite3.Row
        try:
            rows = [dict(r) for r in con.execute(
                "SELECT * FROM manual_matches ORDER BY id")]
            if rows:
                return rows, str(BOT_DB)
        finally:
            con.close()
    rows = []
    if BOT_JSONL.exists():
        for line in BOT_JSONL.read_text(encoding="utf-8").splitlines():
            if line.strip():
                rows.append(json.loads(line))
    return rows, str(BOT_JSONL)


def load_duplicate_cases():
    """Bot duplicate_cases (v1.14.2 no-transfer registry)."""
    if BOT_DB.exists():
        con = sqlite3.connect(f"file:{BOT_DB}?mode=ro", uri=True)
        con.row_factory = sqlite3.Row
        try:
            return [dict(r) for r in con.execute(
                "SELECT * FROM duplicate_cases ORDER BY id")]
        except sqlite3.OperationalError:
            return []
        finally:
            con.close()
    rows = []
    if BOT_DUP_JSONL.exists():
        for line in BOT_DUP_JSONL.read_text(encoding="utf-8").splitlines():
            if line.strip():
                rows.append(json.loads(line))
    return rows


def norm_dkp(value):
    if not value:
        return None
    value = str(value).strip()
    return value if value.startswith("DKP-") else f"DKP-{value}"


def classify(rows, updates, inventory_pairs):
    pid_owner = {}
    for dkp, change in updates.items():
        pid = int(change["basalam_pid"])
        # A move_from entry is the current holder; the superseded
        # holder entry stays in the overlay as history.
        if change.get("move_from") or pid not in pid_owner:
            pid_owner[pid] = dkp
    last_for_pid = {}
    last_for_dkp = {}
    for row in rows:
        if row.get("dkp"):
            last_for_pid[int(row["basalam_pid"])] = row["id"]
            last_for_dkp[row["dkp"]] = row["id"]
    out = []
    for row in rows:
        dkp, pid = row.get("dkp"), int(row["basalam_pid"])
        item = {"id": row["id"], "dkp": dkp, "draft_id": row.get("draft_id"),
                "basalam_pid": pid,
                "moved_from_dkp": row.get("moved_from_dkp")}
        if not dkp:
            item["class"] = "draft_only"
        elif last_for_pid.get(pid) != row["id"] or \
                last_for_dkp.get(dkp) != row["id"]:
            item["class"] = "superseded"
        elif updates.get(dkp, {}).get("basalam_pid") == pid:
            item["class"] = "synced"
        elif (dkp, pid) in inventory_pairs:
            item["class"] = "documented"
            item["inventory_action"] = inventory_pairs[(dkp, pid)]
        elif dkp in updates:
            item["class"] = "conflict"
            item["reason"] = (f"DKP already mapped to pid "
                              f"{updates[dkp]['basalam_pid']}")
        elif pid in pid_owner and row.get("moved_from_dkp") != pid_owner[pid]:
            item["class"] = "conflict"
            item["reason"] = (f"pid held by {pid_owner[pid]} without "
                              f"explicit bot move; seller decision list")
        else:
            item["class"] = "syncable"
            if pid in pid_owner:
                item["move_from"] = pid_owner[pid]
        out.append(item)
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--apply", action="store_true",
                    help="write syncable rows into matching_updates.json")
    ap.add_argument("--check", action="store_true",
                    help="exit 1 if any row is syncable or conflict")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()

    rows, source = load_manual_rows()
    for row in rows:  # bot DB stores bare numbers, jsonl stores DKP-…
        row["dkp"] = norm_dkp(row.get("dkp"))
        row["moved_from_dkp"] = norm_dkp(row.get("moved_from_dkp"))
    updates = json.loads(UPDATES.read_text(encoding="utf-8")) \
        if UPDATES.exists() else {}
    inventory_pairs = {}
    if INVENTORY.exists():
        inv = json.loads(INVENTORY.read_text(encoding="utf-8"))
        for pair in inv.get("pairs", []):
            for side in ("claimant", "holder", "keeper", "loser"):
                if pair.get(side):
                    inventory_pairs[(pair[side], int(pair["pid"]))] = \
                        pair.get("action")
    classified = classify(rows, updates, inventory_pairs)
    by_id = {r["id"]: r for r in rows}
    # Duplicate cases: every bot-recorded case must reach the repo
    # registry (digikala/duplicate_cases.json) — same cannot-be-lost
    # guarantee as manual matches (seller rule 2026-12-20 11:57).
    dup_rows = load_duplicate_cases()
    registry = json.loads(DUP_REGISTRY.read_text(encoding="utf-8")) \
        if DUP_REGISTRY.exists() else []
    known = {(c.get("claimant_dkp"), int(c["basalam_pid"]))
             for c in registry}
    dup_unsynced = []
    for r in dup_rows:
        case = {
            "claimant_dkp": norm_dkp(r.get("claimant_dkp")),
            "claimant_title": r.get("claimant_title") or "",
            "claimant_status": r.get("claimant_status") or "",
            "holder_dkp": norm_dkp(r.get("holder_dkp")),
            "holder_title": r.get("holder_title") or "",
            "holder_status": r.get("holder_status") or "",
            "basalam_pid": int(r["basalam_pid"]),
            "basalam_url": f"https://basalam.com/p/{int(r['basalam_pid'])}",
            "recorded_at": r.get("recorded_at"),
            "recorded_by_platform": r.get("recorded_by_platform"),
            "source": "bot_duplicate_registry",
            "status": r.get("status") or "pending_decision",
            "bot_case_id": r.get("id"),
        }
        if (case["claimant_dkp"], case["basalam_pid"]) not in known:
            dup_unsynced.append(case)
    dup_applied = []
    if args.apply and dup_unsynced:
        registry.extend(dup_unsynced)
        DUP_REGISTRY.write_text(
            json.dumps(registry, ensure_ascii=False, indent=1) + "\n",
            encoding="utf-8")
        dup_applied = dup_unsynced

    applied = []
    if args.apply:
        today = dt.date.today().isoformat()
        for item in classified:
            if item["class"] != "syncable":
                continue
            row = by_id[item["id"]]
            entry = {
                "basalam_pid": item["basalam_pid"],
                "method": "manual_bot_link",
                "evidence": (f"registered in Sangstone bot via Basalam link "
                             f"(manual_matches id={item['id']}); synced by "
                             f"digikala/sync_bot_manual_matches.py"),
                "matched_on": str(row.get("matched_at") or today)[:10],
                "account": "muse-main",
                "batch": f"manual-match-sync-{today}",
            }
            if row.get("title"):
                entry["title"] = row["title"]
            if row.get("panel_status"):
                entry["panel_status"] = row["panel_status"]
            if item.get("move_from"):
                entry["move_from"] = item["move_from"]
                entry["evidence"] += (
                    f"; explicit bot move from {item['move_from']} "
                    f"(manager decision in bot confirmation flow)")
            updates[item["dkp"]] = entry
            applied.append(item)
        if applied:
            UPDATES.write_text(
                json.dumps(updates, ensure_ascii=False, indent=1) + "\n",
                encoding="utf-8")

    counts = {}
    for item in classified:
        counts[item["class"]] = counts.get(item["class"], 0) + 1
    report = {"source": source, "rows": len(rows), "counts": counts,
              "applied": [a["id"] for a in applied],
              "unsynced": [i for i in classified
                           if i["class"] in ("syncable", "conflict")],
              "duplicate_cases": len(dup_rows),
              "duplicate_applied": len(dup_applied),
              "duplicate_unsynced": [] if dup_applied else dup_unsynced}
    if args.json:
        print(json.dumps(report, ensure_ascii=False))
    else:
        print(f"manual rows={len(rows)} counts={counts} "
              f"applied={[a['id'] for a in applied]} "
              f"duplicate_cases={len(dup_rows)} "
              f"duplicate_unsynced={len(report['duplicate_unsynced'])}")
        for item in report["unsynced"]:
            print(f"  {item['class']} id={item['id']} {item['dkp']} "
                  f"pid={item['basalam_pid']} {item.get('reason', '')}")
    if args.check and (report["unsynced"]
                       or report["duplicate_unsynced"]):
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
