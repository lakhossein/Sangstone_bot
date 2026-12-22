#!/usr/bin/env python3
"""Fixture test: claim expiry in the pre-registration gate.

Run: python3 digikala/test_check_basalam_pid_claims.py
Seller decision 2026-12-22 15:29 Tehran: only an OPEN claim blocks;
a closed claim, or a claim older than seven days, does not block.
Live-listing / duplicate-case blocking must stay exactly as before.
"""
import datetime
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import check_basalam_pid as gate

NOW = datetime.datetime(2026, 12, 22, 15, 29, tzinfo=gate.TEHRAN)
PID = 23700914


def sources(claims=None, db_rows=None, inventory=None, bot=None,
            updates=None):
    return (updates or {}, db_rows or {}, inventory or {},
            claims or {}, bot or {})


def claim_entry(text, git_dt=None, mtime_dt=None):
    blocks, detail = gate.claim_blocks(text, git_dt=git_dt,
                                       mtime_dt=mtime_dt, now=NOW)
    return [("fixture-claim.md", blocks, detail)]


def verdict(src):
    return gate.check(PID, src)[0]


def main():
    # Open recent claim blocks (in-file Persian date, 5 days old).
    recent = ("# ادعای دسته\nحساب: muse-thomas — تاریخ: ۲۰۲۶-۱۲-۱۷\n"
              "- وضعیت: در حال انجام\n")
    assert verdict(sources(claims={PID: claim_entry(recent)})) \
        == "BLOCKED"

    # Closed claim does not block, even when recent; the closed
    # status at the top wins over older open states below it.
    closed = ("**وضعیت فعلی: بسته شد؛ ۱۸ دسامبر ۲۰۲۶، به دستور مالک.**\n"
              "- وضعیت: در حال انجام\n")
    assert verdict(sources(claims={PID: claim_entry(closed)})) == "FREE"

    # Open claim older than seven days does not block (13 Dec -> 22 Dec).
    stale = "# ادعا\n- مالک: muse-main؛ شروع: ۱۳ دسامبر ۲۰۲۶؛ وضعیت: باز\n"
    assert verdict(sources(claims={PID: claim_entry(stale)})) == "FREE"

    # Boundary: exactly 7 days of evidence still blocks; 7d+1s frees.
    edge = "# ادعا\n- وضعیت: باز؛ شروع: 2026-12-14\n"
    blocks, _ = gate.claim_blocks(
        edge, now=datetime.datetime(2026, 12, 21, 23, 59, 59,
                                    tzinfo=gate.TEHRAN))
    assert blocks is True
    blocks, _ = gate.claim_blocks(
        edge, now=datetime.datetime(2026, 12, 22, 0, 0, 0,
                                    tzinfo=gate.TEHRAN))
    assert blocks is False

    # Recent git activity revives an old-dated open claim (protocol:
    # stale = no update for seven days).
    git_recent = datetime.datetime(2026, 12, 21, 10, 0,
                                   tzinfo=gate.TEHRAN)
    assert verdict(sources(claims={PID: claim_entry(
        stale, git_dt=git_recent)})) == "BLOCKED"

    # No status declaration and no date evidence: fail-safe block.
    assert verdict(sources(claims={PID: claim_entry("# ادعا\n")})) \
        == "BLOCKED"

    # Live listing still blocks even with only a closed claim mention.
    assert verdict(sources(
        claims={PID: claim_entry(closed)},
        db_rows={PID: [("DKP-1", "approved")]})) == "BLOCKED"

    # Unknown panel status is still live (2026-12-22 hardening).
    assert verdict(sources(
        db_rows={PID: [("DKP-1", "some_future_status")]})) == "BLOCKED"

    # Open duplicate case still blocks.
    assert verdict(sources(inventory={PID: [
        {"action": "open_duplicate_case:DKP-2"}]})) == "BLOCKED"

    # Settled case with live claimant still blocks.
    assert verdict(sources(inventory={PID: [
        {"action": "duplicate_case_live_claimant:DKP-2:approved"}]})) \
        == "BLOCKED"

    # Dead holder only: FREE-WITH-MOVE, stale claim note attached.
    v, reasons = gate.check(PID, sources(
        claims={PID: claim_entry(stale)},
        db_rows={PID: [("DKP-3", "deleted")]}))
    assert v == "FREE-WITH-MOVE" and "non-blocking" in reasons[0]

    # Nothing anywhere: FREE.
    assert verdict(sources()) == "FREE"

    print("test_check_basalam_pid_claims: all assertions passed")
    return 0




def counterpart_tests():
    # Batch276 hole: pid with no match row but a live approved
    # counterpart (title overlap) blocks.
    live = [("DKP-23577931", "دستبند کشی دلربا دفرمه مدل DB838",
             "approved")]
    rs = gate.counterpart_reasons(
        "دستبند دلربا سرمه ای سان استون دفرمه کشی", live)
    assert rs and "DKP-23577931" in rs[0], rs
    # Match-candidate evidence blocks even with a weak title.
    rs = gate.counterpart_reasons(
        "دستبند چرمی هفت سنگ", [],
        candidates=[("DKP-23607701", 0.35, "strong_but_not_certain")])
    assert rs and "DKP-23607701" in rs[0], rs
    # Pending patch row blocks.
    assert gate.counterpart_reasons("هر عنوانی", [], patch_hit=True)
    # Unrelated live product does not block.
    assert gate.counterpart_reasons(
        "گردنبند فیروزه نیشابور", live) == []
    # check() honours the counterparts source (6-tuple).
    src = sources() + ({PID: ["possible existing counterpart X"]},)
    assert gate.check(PID, src)[0] == "BLOCKED"
    print("counterpart tests OK")


counterpart_tests()

if __name__ == "__main__":
    raise SystemExit(main())
