#!/usr/bin/env python3
"""Rebuild digikala/products.sql from the Sangestoon product-import records.

Sources are read, never modified:
  * closing reports in the goal workspace (batchN-closing-report.md)
  * work JSONs in ~/workspace/digikala-batches-handoff/work
  * approved titles / rejection notes in the goal hidden_files folder
  * the Nov-13 Basalam export only as a title lookup for matched pids
  * panel_review_updates.json for verified follow-up review outcomes
  * matching_updates.json for manually verified Basalam<->Digikala matches
  * accounts/* submission/registration reports for recorded DKP<->pid pairs
    (one-to-one only; duplicate listings are never second holders)
  * basalam_snapshot/ — committed Basalam catalog snapshot (shop, list scan,
    per-product details, sales stats; optional digikala_panel_products.json
    panel-list extract for title matching). See pull_basalam_catalog.py.

Run with the system python3; no third-party packages are needed to rebuild.
Output is deterministic for a given source tree (meta.generated_at is today).

  python3 build_products_sql.py                    rebuild from the snapshot
  python3 build_products_sql.py --refresh-basalam  re-pull the Basalam catalog
                                                   (read-only, throttled,
                                                   checkpointed), update the
                                                   committed snapshot, rebuild
"""

from __future__ import annotations

import datetime as dt
import glob
import json
import os
import re
import sqlite3
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pull_basalam_catalog as basalam  # noqa: E402

HOME = Path.home()
GOAL = HOME / "workspace/goals/digikala-incomplete-product-completion"
REPORTS = GOAL / "files"
if not REPORTS.exists():
    REPORTS = Path(__file__).resolve().parent / "batches"
HIDDEN = GOAL / "hidden_files"
WORK = HOME / "workspace/digikala-batches-handoff/work"
DATA = HOME / "workspace/digikala-batches-handoff/data"
OUT = Path(__file__).resolve().with_name("products.sql")

FA_DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")
MONTHS_FA = {
    "ژانویه": 1, "فوریه": 2, "مارس": 3, "آوریل": 4, "مه": 5, "ژوئن": 6,
    "ژوئیه": 7, "اوت": 8, "سپتامبر": 9, "اکتبر": 10, "نوامبر": 11, "دسامبر": 12,
}

# Verified batch-level facts.  Totals/counts are also cross-checked against the
# closing-report rows below; a mismatch aborts generation instead of forcing data.
BATCH_META = {
    1: dict(extracted_at="2026-11-13", closed_at="2026-11-14", completed=34, parked=15,
            before=(704, 1253), after=(738, 1219), usage=None,
            notes="50 oldest drafts incl. test-only draft 8570631 (never submit). Titles/descriptions left unchanged; panel text AI not needed."),
    2: dict(extracted_at="2026-11-14", closed_at="2026-11-14", completed=44, parked=6,
            before=(738, 1219), after=(792, 1175), usage=None,
            notes="Completed total also rose by the 10 duplicate catalog joins registered the same day. Titles/descriptions left unchanged."),
    3: dict(extracted_at="2026-11-14", closed_at="2026-11-14", completed=39, parked=11,
            before=(792, 1175), after=(831, 1136), usage=None,
            notes="Titles/descriptions left unchanged; panel text AI not needed."),
    4: dict(extracted_at="2026-11-14", closed_at="2026-11-15", completed=46, parked=4,
            before=(831, 1136), after=(877, 1090), usage=None,
            notes="Ran 2026-11-14/15. Titles/descriptions left unchanged; panel text AI not needed."),
    5: dict(extracted_at="2026-11-15", closed_at="2026-11-15", completed=40, parked=10,
            before=(877, 1090), after=(917, 1050), usage=None,
            notes="Titles/descriptions left unchanged; panel text AI not needed."),
    6: dict(extracted_at="2026-11-15", closed_at="2026-11-15", completed=39, parked=11,
            before=(917, 1050), after=(956, 1011), usage=None,
            notes="2 unmatched drafts. Titles/descriptions left unchanged; no panel AI."),
    7: dict(extracted_at="2026-11-15", closed_at="2026-11-15", completed=43, parked=7,
            before=(956, 1011), after=(999, 968), usage=None,
            notes="1 unmatched draft. All 43 completed later found needs_edit on 2026-12-04 (0 approved). Titles/descriptions left unchanged."),
    8: dict(extracted_at="2026-11-21", closed_at="2026-11-21", completed=4, parked=46,
            before=(1309, 658), after=(1313, 654), usage=None,
            notes="Before totals are the live totals at extraction: between 2026-11-15 and 2026-11-21 about 310 drafts were completed in the other account (999/968 -> 1309/658). 1 unmatched draft. All 4 completed already needs_edit by the 2026-12-07 audit."),
    9: dict(extracted_at="2026-12-07", closed_at="2026-12-07", completed=9, parked=41,
            before=(1313, 654), after=(1322, 645), usage=15,
            notes="New titles typed manually; panel text AI not used. weekly_usage_pct is the 17:44 pre-completion reading. 1 unmatched draft. All 9 completed flipped to needs_edit (reasons read 2026-12-07/08); 2 resubmitted after photo fix on 2026-12-07 and flipped again by 2026-12-08."),
    10: dict(extracted_at="2026-12-07", closed_at="2026-12-07", completed=8, parked=42,
             before=(1322, 645), after=(1330, 637), usage=34,
             notes="FIT-1400 mains; brand-origin cleared/empty; panel AI rewrote or generated all 8 descriptions. weekly_usage_pct is the 19:50 pre-completion reading. All 8 completed flipped to needs_edit by 2026-12-08."),
    11: dict(extracted_at="2026-12-08", closed_at="2026-12-09", completed=7, parked=43,
             before=(1330, 637), after=(1337, 630), usage=80,
             notes="Finalized title recipe. All 33 bead products are one-bead sale units (live Basalam, 1 g) with no single-bead angle, so all parked. 1 unmatched draft. weekly_usage_pct is after the second completion run (2026-12-09 16:33)."),
    12: dict(extracted_at="2026-12-11", closed_at="2026-12-11", completed=6, parked=44,
             before=(1337, 630), after=(1343, 624), usage=1,
             notes="Ordering deviation: took the 50 newest unprocessed drafts (8754576-8752943), not the 50 oldest; batch 13 must start at 8739829 ascending. 19 one-bead bead products parked; 9 unmatched. weekly_usage_pct is after the run. Description actions are recorded only in aggregate in the report (4 rewritten with panel AI, 2 left unchanged), so per-item description_action is NULL."),
}

# Review outcomes, only where verified.  (status, checked_at, rejection_reason, extra_note)
REVIEW = {}
for _d in []:
    pass

FINALIZED_TITLES = {
    "DKP-23474649": "دستبند جاسپر دالماتیان دفرمه مدل DJ01",
    "DKP-23475411": "مهره زبرجد سنتتیک سایز 8 مدل ZB01",
    "DKP-23475474": "گردنبند زنانه یاقوت سرخ رگه‌دار مدل YA01",
    "DKP-23475554": "مهره زینتی زیرکن قرمز تراش قلب مدل ZR01 پک 10 عددی",
    "DKP-23474772": "مهره جاسپر توت‌فرنگی سایز 8 مدل SJ01",
}

REJECTION = {
    "DKP-23474604": "Specs + photo flagged (read 2026-12-07): brand-origin previous value Iran must be empty for متفرقه brand; main-photo arrangement sample linked (dkp-23325578, another seller's looped bead strand); per-photo notes were not shown because the photo step redirected to specs.",
    "DKP-23474625": "Category only (read 2026-12-07): experts propose سنگ زینتی instead of ملزومات زیورآلات; main photo passed. Changing category resets general-info/specs and requires stone dimensions; verified 24x18 mm from live Basalam pid 14406040, thickness unknown and not guessed, so not resubmitted.",
    "DKP-23474649": "Photo flagged 2026-12-07 (cropped/out of frame; background not uniform; wrong arrangement per sample dkp-23464016), then resubmitted with a fixed main photo and brand-origin cleared. By 2026-12-08: title formula flagged, description flagged (full sentences with verbs + mismatch with product; old text was therapeutic claims), main photo IMG_17149951 shadow around product (read 2026-12-08 night). Finalized-but-NOT-applied title: دستبند جاسپر دالماتیان دفرمه مدل DJ01. Photo repair failed 2026-12-08 (contact shadow persists); needs a new seller photo and a factual description rewrite.",
    "DKP-23474669": "Specs + photo flagged (read 2026-12-07): brand-origin previous value Iran; main photo IMG_17116119 cropped/out of frame, background stains, and count mismatch vs title/specs table.",
    "DKP-23474685": "Specs + title + photo flagged (read 2026-12-07): brand-origin previous value Iran; description mismatch (old therapeutic/energy claims); main photo IMG_17116316 cropped/out of frame.",
    "DKP-23474702": "Specs + title + photo flagged (read 2026-12-07): brand-origin previous value Iran; description mismatch (old calming-energy claims); main photo IMG_17116380 cropped/out of frame and background stains.",
    "DKP-23474721": "Specs + title + photo flagged (read 2026-12-07): brand-origin previous value Iran; description mismatch; main photo IMG_17116413 cropped/out of frame and background stains. Photo repair parked: grey patch inside the loop persists (contact shadow).",
    "DKP-23474743": "Specs + photo flagged 2026-12-07 (brand-origin note; main photo cropped + background stains), resubmitted with FIT-1400 fixed main photo; by 2026-12-08 the new main photo IMG_17150030 was flagged cropped/out of frame again. Needs a new seller photo.",
    "DKP-23474772": "Title + photo flagged (read 2026-12-08): title formula (ماهیت کالا+برند+مدل); main photo IMG_17150191 cropped/out of frame. Finalized-but-NOT-applied title: مهره جاسپر توت‌فرنگی سایز 8 مدل SJ01. Every source angle is cropped; needs a new seller photo.",
    "DKP-23475347": "Photo only (read 2026-12-08): background stains; wrong arrangement per linked sample dkp-20637927.",
    "DKP-23475381": "Photo only (read 2026-12-08): background stains; product too small, panel asks for about 80% of frame.",
    "DKP-23475411": "Title + photo flagged (read 2026-12-08): title formula (ماهیت کالا+برند+مدل); main photo IMG_17150101 count note — if sold as multiple pieces state the exact count at the end of the title, otherwise fix the photo. Live Basalam pid 22015708 verified 2026-12-08: sale unit is ONE bead (1 g), so the finalized title needs no count. Finalized-but-NOT-applied title: مهره زبرجد سنتتیک سایز 8 مدل ZB01. No single-bead angle exists; needs a one-bead close-up seller photo.",
    "DKP-23475428": "Photo only (read 2026-12-08): background stains; product too small, panel asks for about 80% of frame.",
    "DKP-23475444": "Photo only (read 2026-12-08): cropped/out of frame; background stains; wrong arrangement per linked sample dkp-23325691.",
    "DKP-23475474": "Title + photo flagged (read 2026-12-08): title formula (ماهیت کالا+زنانه+برند+مدل); main photo IMG_17150162 busy/inappropriate environment, jagged/irregular cutout, shadow around product. Finalized-but-NOT-applied title: گردنبند زنانه یاقوت سرخ رگه‌دار مدل YA01. All notes persist in every repair variant; needs a new seller photo.",
    "DKP-23475494": "Photo only (read 2026-12-08): product too small, panel asks for about 80% of frame.",
    "DKP-23475554": "Title + photo flagged (read 2026-12-08): title syntax (ماهیت کالا+زینتی+نوع سنگ+برند+مدل+[بسته/مجموعه...عددی]); main photo IMG_17150180 background stains, count mismatch (photo shows ~24 hearts, pack is 10), wrong arrangement per linked sample dkp-23419493. Finalized-but-NOT-applied title: مهره زینتی زیرکن قرمز تراش قلب مدل ZR01 پک 10 عددی. No angle shows exactly 10 hearts; needs a new seller photo.",
}

# Extra per-draft facts verified outside the JSONs (sale units, notes).
EXTRA = {
    8570631: dict(notes="Test-only draft; must never be submitted."),
    8725855: dict(notes="Panel list note said product information not completed; recheck wizard for a possibly incomplete non-photo step when completing."),
    8737022: dict(sale_unit="one_bead", basalam_weight_g=1.0,
                  notes="Sale unit verified live 2026-12-08: one bead (pid 22015708, 1 g, 16,200 Toman)."),
    8737807: dict(sale_unit="pack_10", basalam_weight_g=2.0,
                  notes="Pack of 10 verified live (Basalam title پک ده عددی, weight 2 g); submitted photo shows ~24 hearts."),
    8734447: dict(sale_unit="one_piece", basalam_weight_g=1.0,
                  notes="Chit-o stone dimensions verified 24x18 mm (live Basalam pid 14406040, 1 g); thickness unknown."),
    8754568: dict(sale_unit="one_piece", basalam_weight_g=1.0,
                  notes="Same Basalam product as batch-9 draft 8734447 (pid 14406040); dimensions 24x18 mm, thickness unknown."),
    8737804: dict(sale_unit="pack_2"),
    8754571: dict(sale_unit="pack_2"),
    8754566: dict(sale_unit="pack_10"),
    8754565: dict(sale_unit="pack_10"),
    8753823: dict(sale_unit="pack_2"),
    8753784: dict(sale_unit="pack_2"),
}


def fa_num(s):
    return int(str(s).translate(FA_DIGITS).replace(",", "").replace("٬", ""))


def load_json(path):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def rows_of(data):
    if isinstance(data, list):
        return data
    for key in ("items", "drafts", "rows", "results", "completed_drafts"):
        if isinstance(data.get(key), list):
            return data[key]
    return []


def sql_value(v):
    if v is None:
        return "NULL"
    if isinstance(v, bool):
        return "1" if v else "0"
    if isinstance(v, (int, float)):
        return repr(v)
    return "'" + str(v).replace("'", "''") + "'"


def insert(table, cols, rows):
    out = []
    for row in rows:
        vals = ", ".join(sql_value(row.get(c)) for c in cols)
        out.append(f"INSERT INTO {table} ({', '.join(cols)}) VALUES ({vals});")
    return out


def model_code(title):
    if not title:
        return None
    # Code token immediately after مدل / کد (Latin letters/digits, optional dash/dot).
    m = re.search(r"(?:مدل|کد)\s*([A-Za-z][A-Za-z0-9]*(?:[-.][A-Za-z0-9]+)?|\d{5,})", title)
    if m:
        return m.group(1)
    return None


def approved_model_code(title):
    code = model_code(title)
    if code:
        return code
    # Bare code tokens in approved titles (e.g. KS2, s6, 123, hematit).
    toks = re.findall(r"[A-Za-z][A-Za-z0-9-]*\d[A-Za-z0-9-]*|\b\d{3,}\b|hematit", title)
    return toks[-1] if toks else None


def parse_report(batch):
    path = REPORTS / f"batch{batch}-closing-report.md"
    text = path.read_text(encoding="utf-8")
    rows = []
    for line in text.splitlines():
        m = re.match(r"\|\s*(\d{7})\s*\|(.*)\|\s*$", line)
        if not m:
            continue
        cells = [c.strip() for c in m.group(2).split("|")]
        if len(cells) != 4:
            raise ValueError(f"{path.name}: bad table row {line!r}")
        title, pid, photo, status = cells
        rows.append(dict(draft_id=int(m.group(1)), report_title=title,
                         report_pid=None if pid in ("—", "-", "") else fa_num(pid),
                         report_photo=photo, report_status=status))
    # Batches 1-20 have 50 rows; batch 21 (final phase-1 batch) has 43.
    if not rows or len({r["draft_id"] for r in rows}) != len(rows):
        raise ValueError(f"{path.name}: expected unique draft rows, got {len(rows)}")
    return path, text, rows


def batch1_park_details():
    path = REPORTS / "batch1-parked-photos-shoot-list.md"
    details = {}
    if not path.exists():
        return details
    for line in path.read_text(encoding="utf-8").splitlines():
        m = re.match(r"\|\s*(\d{7})\s*\|(.*)\|\s*$", line)
        if not m:
            continue
        cells = [c.strip() for c in m.group(2).split("|")]
        # Group A: title|pid|defect|new shot ; Group B: title|pid|n|defect|new shot
        defect = cells[-2] if len(cells) >= 4 else None
        if defect:
            details[int(m.group(1))] = defect
    return details


def draft_titles(batch):
    titles = {}
    path = WORK / f"drafts-batch{batch}.json"
    if path.exists():
        for r in rows_of(load_json(path)):
            if r.get("draft") and r.get("title"):
                titles[int(r["draft"])] = r["title"]
    if batch == 1:
        path = WORK / "drafts-pages-121-126.json"
        if path.exists():
            for r in rows_of(load_json(path)):
                if r.get("draft") and r.get("title"):
                    titles.setdefault(int(r["draft"]), r["title"])
    return titles


def match_records(batch):
    path = WORK / f"match-batch{batch}.json"
    out = {}
    if not path.exists():
        return out
    for r in rows_of(load_json(path)):
        if not r.get("draft"):
            continue
        if batch == 1 and not r.get("in_oldest_50", True):
            continue
        out[int(r["draft"])] = r
    return out


def title_records(batch):
    path = WORK / f"titles-batch{batch}.json"
    out = {}
    if path.exists():
        for r in rows_of(load_json(path)):
            if r.get("draft"):
                out[int(r["draft"])] = r
    return out


def qc_records(batch):
    out = {}
    for pat in (f"batch{batch}/qc.json", f"batch{batch}_leftover/qc.json"):
        path = WORK / pat
        if path.exists():
            for r in rows_of(load_json(path)):
                if r.get("draft"):
                    out[int(r["draft"])] = r
    return out


def completion_records(batch):
    out = {}
    for path in sorted(glob.glob(str(WORK / f"batch{batch}_upload/*/completion.json"))):
        data = load_json(path)
        ran = data.get("ran") or data.get("run") or data.get("closed") or ""
        m = re.search(r"(20\d\d-\d\d-\d\d)", str(ran))
        ran_date = m.group(1) if m else None
        for r in rows_of(data):
            if r.get("draft"):
                rec = dict(r)
                rec["_ran_date"] = ran_date
                out[int(r["draft"])] = rec  # later retry record wins
    return out


def basalam_export_titles():
    titles = {}
    path = DATA / "products.json"
    if path.exists():
        for r in load_json(path):
            if r.get("id") and r.get("title"):
                titles[int(r["id"])] = r["title"]
    return titles


def closest_pid(match):
    if not match:
        return None, None
    for key in ("closest_pid", "closest_basalam_pid"):
        if match.get(key):
            return int(match[key]), match.get("closest_title")
    diff = match.get("difference") or match.get("note") or ""
    m = re.search(r"pid\s*(\d+)", diff)
    if m:
        t = re.search(r"«([^»]+)»|'([^']+)'", diff)
        return int(m.group(1)), (t.group(1) or t.group(2)) if t else None
    cands = match.get("candidates") or []
    if cands and cands[0].get("pid"):
        return int(cands[0]["pid"]), cands[0].get("title")
    return None, None


def categorize_park(detail, sale_unit):
    t = (detail or "").translate(FA_DIGITS).lower()
    if sale_unit == "one_bead":
        return "single_bead_no_angle"
    if re.search(r"403|هیچ عکس|0 عکس|no photo|no source photo|هیچ عکس منبعی|هیچ عکس منبع", t):
        return "no_photo"
    if re.search(r"سایه تماسی|contact shadow", t):
        return "contact_shadow"
    if re.search(r"همه عکس‌ها زیر|هر \d+ عکس زیر|all \d+ photos under|all photos under|only photo.*below the 620|زیر 620 پیکسل‌اند|زیر حد مجاز", t):
        return "too_small_source"
    if re.search(r"نه \d+ عدد|نه یک|تعداد.*نمی‌خواند|count mismatch|نه 2 حلقه|نه دو|پنج آویز|پنج گردنبند|نه قلب|دو قلب|پنج نگین|پنج میخ|توده ده‌ها|صدها حلقه|چیدمان جفت ندارد", t):
        return "count_mismatch"
    if re.search(r"توده.*(حلقه|نگین|میخ)|bulk pile|pile of hundreds|scattered|پراکنده.*خرجکار|5 تا 10 عدد خرجکار", t):
        return "bulk_pile"
    if re.search(r"فرومی‌پاشد|فروپاشی|شبح|پریده|تکه‌تکه|نصف .* گم شده|collapsed|ghost|fragment|translucent|pale|white beads on white|silver-on-white|washed out|vanished|sliver|dots", t):
        # A pale/translucent collapse is the recorded failure mode even when
        # some alternate angles are in hand.
        if re.search(r"پریده|شفاف|تکه‌تکه|گم شده|pale|translucent|white|silver|شبح|ghost", t):
            return "pale_collapse"
    if re.search(r"جعبه|کارت|استند|مانکن|متن|برچسب|دیسک|لیوان|پارچه|پر طاووس|gift box|display card|stand|mannequin|text|composite|pad|disc|mug|feather|fabric|book page|wood|چوبی|مرمر|سنگ مرمر|صفحه تیره|پس‌زمینه تیره|گیاه|قاب خطی", t):
        return "stand_box_text"
    hand = bool(re.search(r"در دست|روی دست|انگشت|مچ|کف دست|مش|hand|finger|palm|wrist|model \(neck|worn", t))
    cropped = bool(re.search(r"بریده|کادر.*بریده|cropped|frame edge", t))
    if cropped and not hand:
        return "cropped"
    if hand:
        # Cropped no-hand angles plus hand alternates: the cropped strand/pile
        # is the primary recorded failure in batches 9-12 summaries.
        if cropped and re.search(r"بریده‌شده در لبه|بریده در لبه|cropped at", t):
            return "cropped"
        return "hand"
    if cropped:
        return "cropped"
    if re.search(r"زیر 620|under 620|below the 620|below the pipeline|408x408|530x530|576 پیکسل|611x611|584x584", t):
        return "too_small_source"
    return "other"


def description_action(batch, comp, status):
    if status != "completed":
        return None
    if comp and comp.get("description"):
        d = comp["description"].lower()
        if d.startswith("rewritten"):
            return "rewritten_ai"
        if d.startswith("generated"):
            return "generated_ai"
        if d.startswith("left unchanged"):
            return "unchanged"
    if batch <= 9:
        # Closing reports batches 1-9: titles/descriptions healthy or panel
        # text AI not used; descriptions were not rewritten.
        return "unchanged"
    return None  # batch 12: aggregate only, not itemized


def brand_origin_action(batch, draft_id, comp, status):
    if status != "completed":
        return None
    if comp and comp.get("brand_origin"):
        b = comp["brand_origin"].lower()
        if b.startswith("cleared"):
            return "cleared"
        if "no such field" in b or "does not exist" in b or "no brand-origin field" in b:
            return "no_field"
        if b.startswith("already empty"):
            return "already_empty"
    if batch == 12:
        return "no_field" if draft_id == 8752965 else "cleared"
    return None


def discover_batches():
    """Batch numbers with a closing report, so a future batch is picked up
    automatically once its report (and work JSONs) exist."""
    found = []
    for path in REPORTS.glob("batch*-closing-report.md"):
        m = re.fullmatch(r"batch(\d+)-closing-report\.md", path.name)
        if m:
            # DKP remediation has its own append-only audit and no draft IDs.
            with path.open(encoding="utf-8") as report:
                if report.readline().strip() == "<!-- catalog-remediation:dkp-only -->":
                    continue
            found.append(int(m.group(1)))
    return sorted(found)


def build_products(export_titles):
    if not WORK.exists():
        existing = load_existing_table("products")
        if existing:
            for row in existing:
                row["_close_title"] = None
            return apply_muse_thomas_overlays(existing)
    products = []
    b1_details = batch1_park_details()
    b1_manifest = {}
    mp = WORK / "batch1_final_v3_manifest.json"
    if mp.exists():
        b1_manifest = load_json(mp).get("items", {})

    for batch in discover_batches():
        _, _, report_rows = parse_report(batch)
        drafts = draft_titles(batch)
        matches = match_records(batch)
        titles = title_records(batch)
        qcs = qc_records(batch)
        comps = completion_records(batch)

        for rr in report_rows:
            draft_id = rr["draft_id"]
            match = matches.get(draft_id, {})
            title_rec = titles.get(draft_id, {})
            qc = qcs.get(draft_id, {})
            comp = comps.get(draft_id, {})
            extra = EXTRA.get(draft_id, {})

            status_text = rr["report_status"]
            if draft_id == 8570631:
                status = "test_only"
            elif "تکمیل و منتشر شد" in status_text:
                status = "completed"
            elif match.get("match_type") == "none" or "بی‌تطبیق" in rr["report_photo"] or "منتظر تصمیم" in status_text:
                status = "unmatched"
            else:
                status = "parked"

            dkp = None
            m = re.search(r"DKP-(\d+)", status_text)
            if m:
                dkp = "DKP-" + m.group(1)
            elif comp.get("dkp"):
                d = str(comp["dkp"])
                dkp = d if d.startswith("DKP-") else "DKP-" + d
            if status != "completed":
                dkp = None

            old_title = (drafts.get(draft_id) or match.get("draft_title") or match.get("title")
                          or title_rec.get("old_title") or qc.get("title"))
            if status != "completed" and batch >= 9:
                old_title = old_title or rr["report_title"]
            if batch <= 8:
                old_title = old_title or rr["report_title"]

            new_title = None
            if status == "completed":
                new_title = comp.get("title") or comp.get("new_title") or rr["report_title"]

            pid = rr["report_pid"] or match.get("pid") or title_rec.get("pid") or qc.get("pid")
            pid = int(pid) if pid else None
            if status == "unmatched" or draft_id == 8570631:
                pid = None
            close_pid, close_title = closest_pid(match) if status == "unmatched" else (None, None)

            candidate_title = None
            if pid:
                candidate_title = match.get("cand_title") or export_titles.get(pid)
            match_type = match.get("match_type") or match.get("method") or qc.get("match_type")
            if draft_id == 8570631:
                match_type = "none"
            elif match_type == "fuzzy":
                match_type = "none"
            elif match_type is None and pid and old_title and candidate_title:
                # Batch-2 leftovers have no match file; their recorded titles
                # differ at most by whitespace, which is the near-match rule.
                norm = lambda s: re.sub(r"\s+", " ", s).strip()
                match_type = "exact" if old_title == candidate_title else (
                    "near" if norm(old_title) == norm(candidate_title) else None)

            basalam_title = candidate_title or (
                old_title if pid and match_type == "exact" else None)

            # Photo status / source / note.
            photo_status = qc.get("status")
            if batch == 1:
                if status == "completed":
                    photo_status = "ready_as_is" if draft_id in (8725908, 8725937) else "ready"
                elif status == "parked":
                    photo_status = "none"
                else:
                    photo_status = None
            if status in ("parked", "unmatched"):
                photo_status = "none" if status == "parked" else photo_status
                if status == "unmatched":
                    photo_status = None
            photo_source = qc.get("source_photo")
            if batch == 1 and str(draft_id) in b1_manifest:
                photo_source = b1_manifest[str(draft_id)].get("source_photo")
            if status != "completed":
                photo_source = photo_source if status == "parked" and qc.get("source_photo") else None
                if status == "parked":
                    photo_source = None
            photo_note = qc.get("defect") or qc.get("verdict") or rr["report_photo"]
            if batch == 1 and draft_id in (8725908, 8725937):
                photo_note = "Weak acceptance: faint grey shadow inside the bracelet loop; reviewer-rejection risk (closing report exception)."

            park_detail = None
            park_reason = None
            if status == "parked":
                park_detail = (qc.get("defect") or qc.get("verdict")
                               or b1_details.get(draft_id) or rr["report_photo"])
            elif status == "unmatched":
                park_detail = (qc.get("defect") or match.get("note") or match.get("difference")
                               or rr["report_photo"])
                park_reason = "unmatched"

            sale_unit = qc.get("sale_unit") or extra.get("sale_unit")
            weight = extra.get("basalam_weight_g")
            evidence = qc.get("sale_unit_evidence") or ""
            wm = re.search(r"weight\s*([\d.]+)g", evidence)
            if wm and weight is None:
                weight = float(wm.group(1))
            if draft_id == 8754568:
                sale_unit = "one_piece"
            if sale_unit is None and old_title:
                pm = re.search(r"(?:پک|بسته)\s*(\d+)\s*عددی|(\d+)\s*عددی.*(?:پک|بسته)|\((\d+)عددی\)|(\d+)عددی\s*(?:حلقه|خرج)", old_title)
                if pm:
                    n = next(g for g in pm.groups() if g)
                    sale_unit = f"pack_{n}"
            if status == "parked" and park_reason is None:
                park_reason = categorize_park(park_detail, sale_unit)

            if draft_id == 8570631:
                needs = 0
            elif status == "parked":
                needs = 1
            elif status == "completed" and photo_status == "ready_as_is":
                needs = 1
            elif status == "unmatched":
                needs = 1 if qc.get("needs_better_photo") else 0
            else:
                needs = 0

            submitted_at = None
            if status == "completed":
                submitted_at = comp.get("_ran_date") or BATCH_META.get(batch, {}).get("closed_at")
                if batch == 1:
                    submitted_at = "2026-11-13/2026-11-14"

            notes = []
            if extra.get("notes"):
                notes.append(extra["notes"])
            if qc.get("notes"):
                notes.append(qc["notes"])
            if qc.get("new_shot"):
                notes.append("New shot needed: " + qc["new_shot"])
            if evidence:
                notes.append("Sale-unit evidence: " + evidence)
            if comp.get("note"):
                notes.append(comp["note"])
            if match.get("note") and status == "unmatched":
                notes.append(match["note"])
            if close_title:
                notes.append("Closest Basalam title: " + close_title)
            if match.get("difference"):
                notes.append("Match difference: " + match["difference"])
            if qc.get("nphotos") is not None:
                notes.append(f"Basalam source photos: {qc['nphotos']}.")
            if qc.get("source_tried"):
                notes.append("Source angles tried: " + ", ".join(map(str, qc["source_tried"])) + ".")
            if qc.get("source_photo") and status != "completed":
                notes.append(f"Best/attempted source angle: {qc['source_photo']} (not submitted).")
            if qc.get("v3"):
                notes.append("Photo pipeline QC: " + json.dumps(qc["v3"], ensure_ascii=False, sort_keys=True))
            if batch == 1 and str(draft_id) in b1_manifest:
                notes.append("Photo pipeline QC: " + json.dumps(
                    b1_manifest[str(draft_id)], ensure_ascii=False, sort_keys=True))
            if comp.get("photos") is not None:
                notes.append(f"Photos uploaded: {comp['photos']}.")
            if comp.get("album_photos"):
                album = comp["album_photos"]
                notes.append("Album photos: " + (
                    ", ".join(map(str, album)) if isinstance(album, list) else str(album)) + ".")
            if comp.get("second_publish_click"):
                notes.append("Publish needed a second click (silent first-click failure).")
            if comp.get("rejected"):
                notes.append("Upload rejections: " + json.dumps(comp["rejected"], ensure_ascii=False))
            if status != "completed" and title_rec.get("new_title"):
                notes.append("Prepared (not submitted) title: " + title_rec["new_title"])
            if batch == 12 and status == "completed":
                notes.append("Description action recorded only in aggregate for batch 12 (4 rewritten with panel AI, 2 left unchanged); per-item action not itemized in sources.")
                if draft_id == 8754575:
                    notes.append("First unsaved title edit was lost when navigating to specs before saving; re-entered and saved via ادامه.")
            if dkp in FINALIZED_TITLES:
                notes.append("Finalized-but-NOT-applied title: " + FINALIZED_TITLES[dkp])

            products.append(dict(
                draft_id=draft_id, batch_no=batch, old_title=old_title,
                new_title=new_title, model_code=model_code(new_title),
                basalam_pid=pid, basalam_title=basalam_title,
                match_type=match_type, closest_basalam_pid=close_pid,
                dkp=dkp, status=status, photo_status=photo_status,
                photo_source=photo_source, photo_note=photo_note,
                park_reason=park_reason, park_detail=park_detail,
                needs_new_photo=needs, sale_unit=sale_unit,
                basalam_weight_g=weight,
                description_action=description_action(batch, comp, status),
                brand_origin_action=brand_origin_action(batch, draft_id, comp, status),
                submitted_at=submitted_at, review_status=None,
                review_checked_at=None, rejection_reason=REJECTION.get(dkp) if dkp else None,
                notes=" ".join(notes) if notes else None,
                _close_title=close_title,
            ))

    apply_review(products)
    return products


def apply_review(products):
    by_dkp = {p["dkp"]: p for p in products if p["dkp"]}
    for p in products:
        if p["status"] != "completed":
            continue
        b = p["batch_no"]
        if b == 7:
            p["review_status"] = "needs_edit"
            p["review_checked_at"] = "2026-12-04"
            p["rejection_reason"] = p["rejection_reason"] or (
                "All 43 batch-7 products needs_edit, 0 approved (read-only check 2026-12-04); "
                "per-item reason not shown in list, only generic «کالا تایید نشده. آن را ویرایش کنید».")
        elif b == 8:
            p["review_status"] = "needs_edit"
            p["review_checked_at"] = "2026-12-07"
            p["rejection_reason"] = p["rejection_reason"] or (
                "Already needs_edit by the 2026-12-07 completed-list audit; per-item reason not read.")
        elif b in (9, 10):
            p["review_status"] = "needs_edit"
            p["review_checked_at"] = "2026-12-08"
        elif b == 11:
            if p["dkp"] in ("DKP-23485933", "DKP-23486082"):
                p["review_status"] = "needs_edit"
                p["review_checked_at"] = "2026-12-09"
                p["rejection_reason"] = ("Flipped to needs_edit by the afternoon of 2026-12-09; "
                                         "rejection reason not yet read.")
            else:
                p["review_status"] = "in_review"
                p["review_checked_at"] = "2026-12-09"
                p["notes"] = ((p["notes"] + " ") if p["notes"] else "") + \
                    "Verified in_review at submission 2026-12-09; later status unverified."
        elif b == 12:
            p["review_status"] = "in_review"
            p["review_checked_at"] = "2026-12-11"
            p["notes"] = ((p["notes"] + " ") if p["notes"] else "") + \
                "Verified in_review at submission 2026-12-11; later status unverified."
    return by_dkp


def build_batches(products):
    if not WORK.exists():
        existing = load_existing_table("batches")
        if existing:
            return existing
    rows = []
    for batch in discover_batches():
        meta = BATCH_META.get(batch)
        mine = [p for p in products if p["batch_no"] == batch]
        completed = sum(p["status"] == "completed" for p in mine)
        parked = sum(p["status"] in ("parked", "unmatched") for p in mine)
        unmatched = sum(p["status"] == "unmatched" for p in mine)
        if meta is not None and (len(mine), completed, parked) != (50, meta["completed"], meta["parked"]):
            raise ValueError(
                f"batch {batch}: rows/completed/parked {(len(mine), completed, parked)} "
                f"!= expected {(50, meta['completed'], meta['parked'])}")
        if meta is None:
            # Future batch: counts come from its closing-report rows; dates,
            # panel totals, and usage stay NULL until recorded in BATCH_META.
            meta = dict(extracted_at=None, closed_at=None, before=(None, None),
                        after=(None, None), usage=None,
                        notes="Counts derived from the closing report; batch metadata not yet recorded in BATCH_META.")
        rows.append(dict(
            batch_no=batch, extracted_at=meta["extracted_at"], closed_at=meta["closed_at"],
            drafts_total=len(mine), completed_count=completed, parked_count=parked,
            unmatched_count=unmatched,
            panel_completed_before=meta["before"][0], panel_incomplete_before=meta["before"][1],
            panel_completed_after=meta["after"][0], panel_incomplete_after=meta["after"][1],
            weekly_usage_pct=meta["usage"], report_file=f"batch{batch}-closing-report.md",
            notes=meta["notes"]))
    return rows


def build_catalog_joins():
    if not (WORK / "duplicates-match.json").exists():
        existing = load_existing_table("catalog_joins")
        if existing:
            return existing
    match = {r["dkp"]: r for r in rows_of(load_json(WORK / "duplicates-match.json"))}
    pricing = rows_of(load_json(WORK / "duplicates-pricing.json"))
    joins = {}
    for r in rows_of(load_json(WORK / "duplicates-join-results.json")):
        joins[r["duplicate_dkp"]] = r
    rows = []
    for i, price in enumerate(pricing, 1):
        dup = price["dkp"]
        m = match.get(dup, {})
        j = joins.get(dup, {})
        joinable = 1 if j.get("catalog_dkp") else 0
        notes = [
            f"Duplicate DKP-{dup}; match={m.get('match')}.",
            f"Basalam original {price['basalam_original_toman']} Toman, discounted "
            f"{price['basalam_discounted_toman']} Toman; base used={price['base_used']}; "
            f"formula sell {price['sell_toman']} Toman.",
        ]
        if j.get("catalog_title"):
            notes.append("Catalog title: " + j["catalog_title"])
        for key in ("status", "probe", "reference_note", "ratchet_failure_error"):
            if j.get(key):
                notes.append(f"{key}: {j[key]}")
        for key in ("reference_toman", "commission_pct", "failed_prices_toman",
                    "ratchet_failures_toman", "ratchet_accepted_toman",
                    "probe_failures_toman", "registered"):
            if j.get(key) is not None:
                notes.append(f"{key}={j[key]}")
        if not joinable:
            notes.append("sell_price_toman is the computed formula price; no variant was registered and stock is NULL.")
        rows.append(dict(
            item_no=i, basalam_pid=m.get("pid"), basalam_title=m.get("title"),
            catalog_dkp=("DKP-" + str(j["catalog_dkp"])) if j.get("catalog_dkp") else None,
            joinable=joinable, base_price_toman=price["basalam_original_toman"],
            purchase_price_toman=price["purchase_toman"],
            sell_price_toman=j.get("final_price_toman", price["sell_toman"]),
            stock=j.get("stock") if joinable else None,
            variant_id=str(j["variant_code"]) if j.get("variant_code") else None,
            notes=" ".join(notes)))
    if len(rows) != 16 or sum(r["joinable"] for r in rows) != 10:
        raise ValueError(f"catalog joins: {len(rows)} rows, {sum(r['joinable'] for r in rows)} joinable")
    return rows


def build_approved_titles():
    path = HIDDEN / "approved-titles-2026-12-08.md"
    if not path.exists():
        existing = load_existing_table("approved_titles")
        if existing:
            return existing
    rows = []
    for line in path.read_text(encoding="utf-8").splitlines():
        m = re.match(r"\d+\.\s+(DKP-\d+)\s+—\s+(.+?)\s+—\s+([^-—]+?)(?:\s+\(.*\))?$", line)
        if not m:
            continue
        dkp, title, ptype = m.group(1), m.group(2).strip(), m.group(3).strip()
        rows.append(dict(dkp=dkp, title=title, model_code=approved_model_code(title),
                         product_type=ptype, read_at="2026-12-08"))
    if len(rows) != 59:
        raise ValueError(f"approved titles: expected 59, got {len(rows)}")
    return rows


SCHEMA = """
CREATE TABLE meta (
    key TEXT PRIMARY KEY,
    value TEXT
);
CREATE TABLE batches (
    batch_no INTEGER PRIMARY KEY,
    extracted_at TEXT,
    closed_at TEXT,
    drafts_total INTEGER,
    completed_count INTEGER,
    parked_count INTEGER,
    unmatched_count INTEGER,
    panel_completed_before INTEGER,
    panel_incomplete_before INTEGER,
    panel_completed_after INTEGER,
    panel_incomplete_after INTEGER,
    weekly_usage_pct INTEGER,
    report_file TEXT,
    notes TEXT
);
CREATE TABLE products (
    draft_id INTEGER PRIMARY KEY,
    batch_no INTEGER REFERENCES batches(batch_no),
    old_title TEXT,
    new_title TEXT,
    model_code TEXT,
    basalam_pid INTEGER,
    basalam_title TEXT,
    match_type TEXT,
    closest_basalam_pid INTEGER,
    dkp TEXT,
    status TEXT,
    photo_status TEXT,
    photo_source TEXT,
    photo_note TEXT,
    park_reason TEXT,
    park_detail TEXT,
    needs_new_photo INTEGER,
    sale_unit TEXT,
    basalam_weight_g REAL,
    description_action TEXT,
    brand_origin_action TEXT,
    submitted_at TEXT,
    review_status TEXT,
    review_checked_at TEXT,
    rejection_reason TEXT,
    notes TEXT,
    FOREIGN KEY (batch_no) REFERENCES batches(batch_no)
);
CREATE TABLE catalog_joins (
    item_no INTEGER PRIMARY KEY,
    basalam_pid INTEGER,
    basalam_title TEXT,
    catalog_dkp TEXT,
    joinable INTEGER,
    base_price_toman INTEGER,
    purchase_price_toman INTEGER,
    sell_price_toman INTEGER,
    stock INTEGER,
    variant_id TEXT,
    notes TEXT
);
CREATE TABLE approved_titles (
    dkp TEXT PRIMARY KEY,
    title TEXT,
    model_code TEXT,
    product_type TEXT,
    read_at TEXT
);
CREATE TABLE data_dictionary (
    table_name TEXT,
    column_name TEXT,
    data_type TEXT,
    description TEXT,
    allowed_values TEXT,
    source TEXT,
    notes TEXT,
    PRIMARY KEY (table_name, column_name)
);
CREATE INDEX idx_products_status ON products(status);
CREATE INDEX idx_products_needs_new_photo ON products(needs_new_photo);
CREATE INDEX idx_products_dkp ON products(dkp);
CREATE INDEX idx_products_basalam_pid ON products(basalam_pid);
CREATE INDEX idx_products_batch_no ON products(batch_no);
""".strip()

PRODUCT_COLS = ["draft_id", "batch_no", "old_title", "new_title", "model_code",
                "basalam_pid", "basalam_title", "match_type", "closest_basalam_pid",
                "dkp", "status", "photo_status", "photo_source", "photo_note",
                "park_reason", "park_detail", "needs_new_photo", "sale_unit",
                "basalam_weight_g", "description_action", "brand_origin_action",
                "submitted_at", "review_status", "review_checked_at",
                "rejection_reason", "notes"]
BATCH_COLS = ["batch_no", "extracted_at", "closed_at", "drafts_total", "completed_count",
              "parked_count", "unmatched_count", "panel_completed_before",
              "panel_incomplete_before", "panel_completed_after", "panel_incomplete_after",
              "weekly_usage_pct", "report_file", "notes"]
CATALOG_COLS = ["item_no", "basalam_pid", "basalam_title", "catalog_dkp", "joinable",
                "base_price_toman", "purchase_price_toman", "sell_price_toman", "stock",
                "variant_id", "notes"]
APPROVED_COLS = ["dkp", "title", "model_code", "product_type", "read_at"]


DICTIONARY_COLS = ["table_name", "column_name", "data_type", "description",
                   "allowed_values", "source", "notes"]


def dictionary_rows():
    """English data dictionary: one table row (column_name='') plus one row
    per column of every table, including data_dictionary itself."""
    raw = [
        # ---- table-level rows ----
        ("meta", "", None, "Database identity and provenance settings.", None,
         "Generator constants and generation date.",
         "One row per setting key. Query this first to identify the store, schema version, and generation date."),
        ("batches", "", None, "Summary of each draft-completion batch (50 drafts; final phase-1 batch 21 has 43): dates, outcome counts, panel totals before/after, weekly usage, and exceptions.", None,
         "Closing reports, work JSON metadata, and verified panel totals.",
         "One row per batch. Counts are cross-checked against products during generation; a mismatch aborts the build."),
        ("products", "", None, "Every draft processed in the recorded batches with its Basalam match, submitted title/DKP where completed, photo QC outcome, park reason, sale-unit evidence, review outcome, and notes.", None,
         "Closing reports merged with drafts/match/titles/QC/completion/sale-unit work JSONs and panel review checks.",
         "One row per processed draft, including the test-only draft and unmatched drafts. This is not a full panel inventory; unprocessed drafts are not included."),
        ("catalog_joins", "", None, "The 16 duplicate-status products and whether each could be sold by joining an exactly matching Digikala catalog product, with pricing and the registered variant where joined.", None,
         "duplicates-match.json, duplicates-pricing.json, duplicates-join-results.json.",
         "One row per duplicate item, in the original item order 1-16. Ten joined and sellable; six unjoinable."),
        ("approved_titles", "", None, "Titles of the 59 approved Sangestoon products read verbatim from the panel, used as the evidence base for the finalized title recipe.", None,
         "Panel read on 2026-12-08 (approved-titles-2026-12-08.md).",
         "One row per approved product title read. These are reference examples, not batch submissions."),
        ("data_dictionary", "", None, "Documentation for every table and column in this database: meaning, allowed values, source, and caveats.", None,
         "Hardcoded in build_products_sql.py.",
         "One row per table (column_name='') plus one row per column. Regeneration keeps these rows; update them when the schema changes."),
        # ---- meta ----
        ("meta", "key", "TEXT", "Setting name.", "store_digikala, seller_code, shop_basalam, schema_version, generated_at, source, basalam_snapshot_at, basalam_product_count",
         "Generator constants.", "Primary key."),
        ("meta", "value", "TEXT", "Setting value as text, including dates and numeric codes.", None,
         "Generator constants; generated_at is the build date.",
         "seller_code is stored as text to preserve it exactly as an identifier."),
        # ---- batches ----
        ("batches", "batch_no", "INTEGER", "Batch sequence number in processing order.", None,
         "Closing report file numbering.", "Primary key; products.batch_no references it."),
        ("batches", "extracted_at", "TEXT", "Date the batch's drafts were extracted from the incomplete-products list (YYYY-MM-DD).", None,
         "Drafts JSON metadata and closing reports.", "Batch 11 was extracted on the night of 2026-12-08 and completed on 2026-12-09."),
        ("batches", "closed_at", "TEXT", "Date the batch was closed with its closing report (YYYY-MM-DD).", None,
         "Closing reports.", "Completion work may span the previous day; see products.submitted_at."),
        ("batches", "drafts_total", "INTEGER", "Number of drafts in the batch.", None,
         "Closing report rows.", "50 for batches 1-20, 43 for final phase-1 batch 21; batch 1 includes the test-only draft."),
        ("batches", "completed_count", "INTEGER", "Drafts completed and published for review in this batch.", None,
         "Closing reports, cross-checked against products.status='completed'.", None),
        ("batches", "parked_count", "INTEGER", "Drafts not completed in this batch, including unmatched drafts.", None,
         "Closing reports, cross-checked against products.status in ('parked','unmatched').",
         "Batch 1 parked_count excludes the test-only draft."),
        ("batches", "unmatched_count", "INTEGER", "Drafts with no acceptable Basalam match under the strict matching rule.", None,
         "Match JSONs and closing reports.", "A subset of parked_count."),
        ("batches", "panel_completed_before", "INTEGER", "Total products in the panel completed list before the batch ran.", None,
         "Panel totals recorded in closing reports and batch records.",
         "Batch 8 before-total reflects about 310 drafts completed in the other account since batch 7."),
        ("batches", "panel_incomplete_before", "INTEGER", "Total drafts in the panel incomplete list before the batch ran.", None,
         "Panel totals recorded in closing reports and batch records.", None),
        ("batches", "panel_completed_after", "INTEGER", "Total products in the panel completed list after the batch closed.", None,
         "Panel totals recorded in closing reports.",
         "May rise by more than completed_count when other work lands the same day (batch 2 catalog joins; batch 8 other-account work before extraction)."),
        ("batches", "panel_incomplete_after", "INTEGER", "Total drafts in the panel incomplete list after the batch closed.", None,
         "Panel totals recorded in closing reports.", None),
        ("batches", "weekly_usage_pct", "INTEGER", "Weekly usage percentage recorded around the batch run.", None,
         "Usage readings recorded in batch records and closing reports.",
         "NULL for batches 1-8 (not recorded). Timing differs by batch and is stated in batches.notes; do not treat values as exactly comparable."),
        ("batches", "report_file", "TEXT", "Closing report filename for the batch.", None,
         "Goal workspace files folder.", "The report is the human-readable per-draft record behind the products rows."),
        ("batches", "notes", "TEXT", "Batch-level exceptions and context: ordering deviations, title/photo era, sale-unit findings, usage-reading timing, and aggregate-only facts.", None,
         "Closing reports and verified batch records.", "Read before comparing batches; several totals and rules changed between eras."),
        # ---- products ----
        ("products", "draft_id", "INTEGER", "Digikala incomplete-draft ID as shown in the seller panel.", None,
         "Closing reports and drafts JSONs.", "Primary key. Draft 8570631 is test-only and must never be submitted."),
        ("products", "batch_no", "INTEGER", "Batch in which the draft was processed.", None,
         "Closing report the row came from.", "Foreign key to batches.batch_no."),
        ("products", "old_title", "TEXT", "Original draft title before any completion work.", None,
         "Drafts JSONs, match JSONs, titles JSONs; closing report for parked rows in batches 9-12 and all rows in batches 1-8.",
         "For batches 1-8 titles were submitted unchanged, so old_title equals new_title on completed rows."),
        ("products", "new_title", "TEXT", "Title actually submitted to the panel for a completed product.", None,
         "Completion records and closing reports (completed rows show the submitted title).",
         "NULL unless status='completed'. Prepared-but-unsubmitted titles for parked drafts and finalized-but-unapplied titles for title-flagged products are in notes/rejection_reason, never here."),
        ("products", "model_code", "TEXT", "Short model/code token extracted from new_title after the model/code marker word.", None,
         "Derived from new_title during generation.",
         "NULL when the submitted title has no Latin/digit code, including batches 9-10 titles where a stone name followed the model marker."),
        ("products", "basalam_pid", "INTEGER", "Matched Basalam product ID in shop javaheri_masih.", None,
         "Match JSONs and closing reports.",
         "NULL for unmatched drafts and the test draft. Matching was strict: exact title, or near only for whitespace differences."),
        ("products", "basalam_title", "TEXT", "Title of the matched Basalam product.", None,
         "Match JSON candidate title, or the Basalam export title lookup by pid; for exact matches it equals old_title by definition.",
         "NULL when there is no matched Basalam product."),
        ("products", "match_type", "TEXT", "How the draft was matched to Basalam.", "exact, near, none",
         "Match JSONs; batch-2 leftovers derived from their recorded draft/Basalam titles.",
         "near means whitespace-only title difference. none includes the test draft, which is not counted as unmatched."),
        ("products", "closest_basalam_pid", "INTEGER", "Closest Basalam candidate found for an unmatched draft, recorded for a later decision.", None,
         "Match JSON notes/difference fields and QC records.",
         "Only set for unmatched drafts. The closest candidate was not accepted as a match; its title is in park_detail/notes."),
        ("products", "dkp", "TEXT", "Digikala product code assigned when the draft was completed and published, formatted DKP-<number>.", None,
         "Closing reports and completion records.",
         "Set exactly when status='completed'; NULL for parked, unmatched, and test-only rows."),
        ("products", "status", "TEXT", "Outcome of processing the draft in its batch.", "completed, parked, unmatched, test_only",
         "Closing reports merged with match records.",
         "completed = published for review; parked = matched but not completable, usually photo; unmatched = no acceptable Basalam match; test_only = draft 8570631, never submit."),
        ("products", "photo_status", "TEXT", "Main-photo QC outcome.", "ready, ready_as_is, none",
         "QC JSONs; batch 1 from closing report exceptions and parked list.",
         "ready = clean pass; ready_as_is = submitted with a known minor defect; none = no acceptable main photo. NULL for unmatched and test-only rows, where photo QC did not run."),
        ("products", "photo_source", "TEXT", "Which Basalam source angle (p1, p2, ...) became the submitted main photo.", None,
         "QC JSONs and batch-1 final manifest.",
         "Only for completed rows. Attempted angles for parked rows are in notes."),
        ("products", "photo_note", "TEXT", "Photo QC verdict or defect wording for the chosen/attempted main photo.", None,
         "QC JSON defect/verdict fields; closing report photo column where no QC record exists.",
         "Original recorded wording is preserved, including Persian text."),
        ("products", "park_reason", "TEXT", "Categorized primary reason a draft was not completed.", "hand, cropped, count_mismatch, single_bead_no_angle, stand_box_text, contact_shadow, pale_collapse, too_small_source, no_photo, unmatched, bulk_pile, other",
         "Categorized during generation from park_detail and sale_unit.",
         "NULL for completed and test-only rows. park_detail keeps the original wording so the category can be audited or corrected."),
        ("products", "park_detail", "TEXT", "Original recorded reason the draft was parked or left unmatched.", None,
         "QC JSONs, batch-1 parked shoot list, match notes, closing reports.",
         "NULL for completed and test-only rows. Wording is preserved as recorded, including Persian text."),
        ("products", "needs_new_photo", "INTEGER", "Whether the item belongs on the end-of-project list of products needing a new seller photo.", "0, 1",
         "QC needs_better_photo flags, closing report exceptions, and status/photo_status rules.",
         "1 for parked photo failures and ready_as_is defect rows; 0 for clean ready rows and the test draft. Unmatched rows keep their recorded QC flag."),
        ("products", "sale_unit", "TEXT", "Verified sale unit of the Basalam product, e.g. one_bead, one_piece, pack_2, pack_10.", "one_bead, one_piece, pack_<count>",
         "Live Basalam sale-unit checks (batches 11-12 and flagged products) and explicit pack counts in titles/reports.",
         "NULL means the sale unit was never checked, not that it is one piece. One-bead products need a single-bead main photo."),
        ("products", "basalam_weight_g", "REAL", "Basalam product weight in grams where verified during a sale-unit check.", None,
         "Live Basalam checks recorded in QC evidence and rejection notes.",
         "NULL where not checked. The stale export weight was not used because it may not represent the sale unit."),
        ("products", "description_action", "TEXT", "What was done to the product description at submission.", "rewritten_ai, generated_ai, unchanged",
         "Completion records (batches 10-11) and closing reports (batches 1-9: panel text AI not used, descriptions unchanged).",
         "NULL for non-completed rows and for batch 12, where actions were recorded only in aggregate (4 rewritten, 2 unchanged)."),
        ("products", "brand_origin_action", "TEXT", "What was done to the brand-origin spec field at submission; it must be empty for the generic brand.", "cleared, already_empty, no_field",
         "Completion records (batches 10-11) and batch-12 closing report.",
         "NULL for non-completed rows and batches 1-9, where the field was not addressed or not recorded per item."),
        ("products", "submitted_at", "TEXT", "Date the product was completed/published in the panel (YYYY-MM-DD).", None,
         "Completion record run dates; batch closing date where no per-item record exists.",
         "NULL unless completed. Batch 1 is a date range (2026-11-13/2026-11-14) because per-item dates were not recorded."),
        ("products", "review_status", "TEXT", "Last verified Digikala review outcome for a completed product.", "in_review, in_review_changes, needs_edit, needs_reedit, approved, deleted, duplicate, ready_to_publish",
         "Panel review checks and audits on review_checked_at.",
         "Only as verified on review_checked_at; later flips are not reflected until rechecked. NULL for batches 1-6 completed rows (never systematically checked) and all non-completed rows. No batch product is currently recorded approved."),
        ("products", "review_checked_at", "TEXT", "Date review_status was verified in the panel (YYYY-MM-DD).", None,
         "Review-check records.", "For in_review rows this is the submission date; later status is unverified and noted in notes."),
        ("products", "rejection_reason", "TEXT", "Panel rejection reasons read from the edit wizard, plus fix/resubmission outcome where applicable.", None,
         "Rejection-reason records (batches 9-10), batch-7 review check, batch-8 audit, batch-11 flip observation.",
         "NULL where no reason was read. Finalized-but-unapplied titles for the five title-flagged products are included here and in notes."),
        ("products", "notes", "TEXT", "Catch-all recorded detail with no dedicated column: QC notes, new-shot requirements, sale-unit evidence, match differences, attempted angles, upload details, prepared unsubmitted titles, and exceptions.", None,
         "QC/match/completion JSONs, closing reports, and verified exception records.",
         "NULL means nothing extra was recorded. Check notes before acting on a row; several decisions and caveats live only here."),
        # ---- catalog_joins ----
        ("catalog_joins", "item_no", "INTEGER", "Original duplicate item number, 1-16.", None,
         "Duplicates pricing/match record order.", "Primary key."),
        ("catalog_joins", "basalam_pid", "INTEGER", "Matched Basalam product ID for the duplicate item.", None,
         "duplicates-match.json.", None),
        ("catalog_joins", "basalam_title", "TEXT", "Title of the matched Basalam product.", None,
         "duplicates-match.json.", None),
        ("catalog_joins", "catalog_dkp", "TEXT", "Digikala catalog product joined for selling, formatted DKP-<number>.", None,
         "duplicates-join-results.json.", "NULL when joinable=0. The duplicate product's own DKP is in notes."),
        ("catalog_joins", "joinable", "INTEGER", "Whether an exactly matching catalog product existed and a variant was registered.", "0, 1",
         "duplicates-join-results.json.", "1 = sellable through the catalog join; 0 = no exact catalog match."),
        ("catalog_joins", "base_price_toman", "INTEGER", "Original pre-discount live Basalam price in Toman used as the pricing base.", None,
         "duplicates-pricing.json (fresh live Basalam check).",
         "Never the discounted price; discounted price is preserved in notes. Stored in Toman; a Digikala Rial field needs this value x 10."),
        ("catalog_joins", "purchase_price_toman", "INTEGER", "Registered purchase price in Toman: base minus 30%.", None,
         "duplicates-pricing.json.", None),
        ("catalog_joins", "sell_price_toman", "INTEGER", "Sell price in Toman.", None,
         "duplicates-join-results.json final price; duplicates-pricing.json formula price for unjoinable items.",
         "For joinable items this is the final registered price (highest the reference range accepted). For unjoinable items it is only the computed formula price; no variant exists. Stored in Toman; the registered Digikala variant price is Rial (x 10)."),
        ("catalog_joins", "stock", "INTEGER", "Registered variant stock.", None,
         "duplicates-join-results.json.", "10 for joined variants; NULL for unjoinable items so no live variant is implied."),
        ("catalog_joins", "variant_id", "TEXT", "Registered Digikala variant code for the catalog join.", None,
         "duplicates-join-results.json.", "NULL when joinable=0. Stored as text because it is an identifier."),
        ("catalog_joins", "notes", "TEXT", "Duplicate DKP, match type, discounted price, formula price, catalog title, commission, reference price, failed/probed prices, registration time, and unjoinable reason.", None,
         "All three duplicates JSONs.", "Price probing history matters if prices are ever revisited; the reference range has both a floor and a ceiling."),
        # ---- approved_titles ----
        ("approved_titles", "dkp", "TEXT", "Approved Digikala product code, formatted DKP-<number>.", None,
         "Panel read on 2026-12-08.", "Primary key."),
        ("approved_titles", "title", "TEXT", "Approved product title exactly as read from the panel.", None,
         "Panel read on 2026-12-08.", "Evidence for the title recipe: stone/type before the model marker, short code after it."),
        ("approved_titles", "model_code", "TEXT", "Model/code token extracted from the approved title where one exists.", None,
         "Derived from title during generation.",
         "NULL where the title carries a stone name instead of a code after the model marker."),
        ("approved_titles", "product_type", "TEXT", "Panel product type/category label recorded with the approved title.", None,
         "Panel read on 2026-12-08.", None),
        ("approved_titles", "read_at", "TEXT", "Date the approved titles were read from the panel (YYYY-MM-DD).", None,
         "Approved-titles record.", "2026-12-08 for all 59 rows."),
        # ---- data_dictionary ----
        ("data_dictionary", "table_name", "TEXT", "Name of the documented table.", None,
         "Hardcoded in build_products_sql.py.", "Part of the primary key."),
        ("data_dictionary", "column_name", "TEXT", "Name of the documented column, or empty string for the table-level row.", None,
         "Hardcoded in build_products_sql.py.",
         "Part of the primary key. column_name='' rows describe the table and its grain."),
        ("data_dictionary", "data_type", "TEXT", "SQLite declared type of the column.", "TEXT, INTEGER, REAL",
         "Schema in build_products_sql.py.", "NULL on table-level rows."),
        ("data_dictionary", "description", "TEXT", "Precise English explanation of what the table or column means.", None,
         "Hardcoded in build_products_sql.py.", "Product data itself stays in its recorded language; only this documentation is English."),
        ("data_dictionary", "allowed_values", "TEXT", "Exact allowed values for enum-like columns, comma-separated.", None,
         "Hardcoded in build_products_sql.py.",
         "NULL where the column is not enum-like. Values are stored exactly as listed."),
        ("data_dictionary", "source", "TEXT", "Where the values come from: closing reports, work JSONs, panel audits, live Basalam checks, or derivation.", None,
         "Hardcoded in build_products_sql.py.", "Use this to trace any value back to its source record."),
        ("data_dictionary", "notes", "TEXT", "Caveats that matter when using the column later, including NULL meaning and era differences.", None,
         "Hardcoded in build_products_sql.py.",
         "NULL in the data generally means never recorded, not zero and not false, unless the note says otherwise."),
    ]
    raw += basalam.dictionary_rows()
    return [dict(zip(DICTIONARY_COLS, r)) for r in raw]


def load_existing_table(table):
    """Rows from the committed products.sql, used when the original work
    JSONs / hidden files are not present on this machine so a rebuild
    never silently drops recorded data."""
    if not OUT.exists():
        return []
    con = sqlite3.connect(":memory:")
    try:
        con.executescript(OUT.read_text(encoding="utf-8"))
        con.row_factory = sqlite3.Row
        return [dict(r) for r in con.execute(f"SELECT * FROM {table}")]
    except sqlite3.Error:
        return []
    finally:
        con.close()


def muse_thomas_overlays():
    """Draft->DKP submissions and the latest daily panel statuses
    recorded in accounts/muse-thomas reports (repo-committed sources)."""
    base = OUT.parent.parent / "accounts" / "muse-thomas"
    draft_dkp = {}
    for name in ("batch49-submission-2026-12-14.md",
                 "batch50-submission-2026-12-14.md",
                 "bracelet-interior-fix-2026-12-14.md",
                 "batch48-photo-prep-2026-12-14.md"):
        path = base / name
        if not path.exists():
            continue
        text = path.read_text(encoding="utf-8")
        for draft, dkp in re.findall(r"\|\s*(\d{7})\s*\|[^\n]*?(DKP-\d+)", text):
            draft_dkp[int(draft)] = dkp
        for draft, dkp in re.findall(r"\b(\d{7})\s+(DKP-\d+)\b", text):
            draft_dkp[int(draft)] = dkp
        for draft, dkp in re.findall(r"(\d{7})[^\n]{0,120}?(DKP-\d+)", text):
            draft_dkp.setdefault(int(draft), dkp)
    daily = {}
    daily_date = None
    reports = sorted(base.glob("daily-status-????-??-??.md"))
    path = reports[-1] if reports else None
    if path is not None:
        daily_date = path.stem.removeprefix("daily-status-")
        section = None
        mapping = {"تأییدشده": "approved", "نیاز به ویرایش/ردشده": "needs_edit",
                   "نیاز به ویرایش مجدد": "needs_reedit",
                   "در حال بررسی": "in_review",
                   "در حال بررسی تغییرات": "in_review_changes",
                   "حذف‌شده": "deleted", "تکراری": "duplicate",
                   "آماده انتشار": "ready_to_publish"}
        for line in path.read_text(encoding="utf-8").splitlines():
            m = re.match(r"##\s+(.+?)\s*\(\d+\)", line)
            if m:
                section = mapping.get(m.group(1).strip())
                continue
            m = re.match(r"\|\s*(DKP-\d+)\s*\|\s*([^|]+?)\s*\|(?:\s*([^|]*?)\s*\|)?", line)
            if m and section:
                reason = (m.group(3) or "").strip() or None
                if reason and reason.startswith("خوانده‌نشد"):
                    reason = None
                daily[m.group(1)] = dict(panel_status=section,
                                         title=m.group(2).strip(),
                                         rejection_reason=reason)
    return draft_dkp, daily, daily_date


def apply_muse_thomas_overlays(products, digikala_products=None):
    draft_dkp, daily, daily_date = muse_thomas_overlays()
    for row in products:
        dkp = draft_dkp.get(row["draft_id"])
        if dkp and row["status"] != "completed":
            row.update(status="completed", dkp=dkp, needs_new_photo=0,
                       submitted_at=row.get("submitted_at") or "2026-12-14")
        change = daily.get(row.get("dkp") or "")
        if change:
            row["review_status"] = change["panel_status"]
            row["review_checked_at"] = daily_date
            if change["rejection_reason"]:
                row["rejection_reason"] = change["rejection_reason"]
            elif change["panel_status"] not in ("needs_edit", "needs_reedit"):
                row["rejection_reason"] = None
            if change["title"]:
                row["new_title"] = change["title"]
                row["model_code"] = model_code(change["title"]) or row.get("model_code")
    if digikala_products is not None:
        by_dkp = {r["dkp"]: r for r in digikala_products if r.get("dkp")}
        draft_by_dkp = {v: k for k, v in draft_dkp.items()}
        for dkp, change in daily.items():
            row = by_dkp.get(dkp)
            if row is None:
                row = dict(dkp=dkp, draft_id=draft_by_dkp.get(dkp), title=None,
                           panel_status=None, basalam_pid=None,
                           match_method="recorded", fetched_at=None)
                digikala_products.append(row)
                by_dkp[dkp] = row
            if not row.get("fetched_at") or (daily_date or "") >= row["fetched_at"]:
                row.update(title=change["title"] or row.get("title"),
                           panel_status=change["panel_status"],
                           fetched_at=daily_date)
            if row.get("draft_id") is None:
                row["draft_id"] = draft_by_dkp.get(dkp)
        # Submitted drafts are no longer incomplete: drop their stale
        # incomplete panel rows so the mapping view stays one row per
        # Basalam product.
        submitted = set(draft_dkp)
        digikala_products[:] = [r for r in digikala_products
                                if not (r.get("dkp") is None
                                        and r.get("draft_id") in submitted)]
    return products


def preserve_recorded_pairs(bas):
    """Carry DKP<->Basalam pairs recorded in the previous products.sql into
    the fresh panel snapshot, so title edits in the panel never regress the
    mapping. Only fills rows that have no Basalam pid yet and Basalam
    products not already mapped to another DKP."""
    prev = {r["dkp"]: r for r in load_existing_table("digikala_products")
            if r.get("dkp") and r.get("basalam_pid")}
    for r in load_existing_table("basalam_products"):
        if r.get("digikala_dkp") and r.get("pid"):
            prev.setdefault(r["digikala_dkp"],
                            {"basalam_pid": r["pid"],
                             "match_method": r.get("match_method") or "recorded"})
    if not prev:
        return
    by_pid = {r["pid"]: r for r in bas["products"]}
    mapped_pids = {r["basalam_pid"] for r in bas["digikala_products"]
                   if r.get("basalam_pid")}
    for row in bas["digikala_products"]:
        old = prev.get(row.get("dkp") or "")
        if not old or row.get("basalam_pid"):
            continue
        pid = old["basalam_pid"]
        if pid in mapped_pids or pid not in by_pid:
            continue
        row["basalam_pid"] = pid
        row["match_method"] = old.get("match_method") or "recorded"
        mapped_pids.add(pid)
        prod = by_pid[pid]
        if prod.get("digikala_dkp") in (None, row["dkp"]):
            prod["digikala_dkp"] = row["dkp"]
            prod["digikala_status"] = ("deleted" if row.get("panel_status") == "deleted"
                                       else "duplicate" if row.get("panel_status") == "duplicate"
                                       else "published")
            prod["match_method"] = row["match_method"]


def apply_matching_updates(bas):
    """Overlay manually verified DKP<->Basalam matches.

    matching_updates.json is the durable record for matching batches:
    each entry carries the Basalam pid, method, evidence source, date and
    account. Validation is strict so a stale or conflicting entry fails
    the rebuild instead of silently overwriting another mapping.
    """
    updates = OUT.with_name("matching_updates.json")
    if not updates.exists():
        return
    data = json.loads(updates.read_text(encoding="utf-8"))
    allowed = {"recorded", "source_evidence", "model_code", "title_exact",
               "title_numeric_exact", "title_strong", "manual_bot_link",
               "photo_exact", "photo_title_unique", "photo_exact_title",
               "photo_exact_live", "model_code_numeric",
               "price_title_keeper"}
    by_dkp = {r["dkp"]: r for r in bas["digikala_products"] if r.get("dkp")}
    by_pid = {r["pid"]: r for r in bas["products"]}
    pid_owner = {r["basalam_pid"]: r["dkp"] for r in bas["digikala_products"]
                 if r.get("basalam_pid") and r.get("dkp")}
    # Explicit pid moves (matching batches 10+): an entry may carry
    # "move_from": <old DKP> when the pid's current holder is a
    # deleted/duplicate/draft identity, or a recorded canonical
    # decision names this DKP as the keeper. The old holder's mapping
    # is cleared and the move is documented in the entry's evidence;
    # any other pid conflict still fails the rebuild.
    moves = {change["move_from"]: (dkp, change["basalam_pid"])
             for dkp, change in data.items() if change.get("move_from")}
    for dkp, change in sorted(data.items()):
        row = by_dkp.get(dkp)
        if row is None:
            # Bot-registered matches for catalog-join products: the DKP is
            # absent from the panel snapshot table but verified live in the
            # seller API by the bot sync; entry carries title/status.
            if change.get("title"):
                row = dict(dkp=dkp, draft_id=None, title=change["title"],
                           panel_status=change.get("panel_status", "approved"),
                           basalam_pid=None, match_method=None,
                           fetched_at=change.get("matched_on"))
                bas["digikala_products"].append(row)
                by_dkp[dkp] = row
            else:
                raise ValueError(f"matching update for unknown DKP: {dkp}")
        pid = change["basalam_pid"]
        method = change["method"]
        if method not in allowed:
            raise ValueError(f"invalid matching method for {dkp}: {method}")
        if pid not in by_pid:
            # Live-verified Basalam product newer than the committed
            # catalog snapshot: entry carries its live title/price/stock.
            if not change.get("basalam_title"):
                raise ValueError(f"matching update for {dkp} uses unknown Basalam pid {pid}")
            orig = change.get("basalam_original_price_toman")
            prod = dict(pid=pid, title=change["basalam_title"],
                        original_price_toman=orig,
                        purchase_price_rial=(round(orig * 10 * 0.7 / 100) * 100
                                            if orig else None),
                        stock=change.get("basalam_stock"),
                        url=f"https://basalam.com/p/{pid}",
                        fetched_at=change.get("matched_on"))
            bas["products"].append(prod)
            by_pid[pid] = prod
        if dkp in moves and moves[dkp][1] == pid and moves[dkp][0] != dkp:
            continue  # superseded by an explicit move to the keeper DKP
        if row.get("basalam_pid") not in (None, pid):
            # A manually verified overlay entry (manual bot link /
            # recorded decision) is canonical over a title-derived
            # assignment from the fresh panel snapshot (e.g. onakit
            # DKP-14052042: title match picked a look-alike pid, the
            # manager's bot link names the real one). Derived methods
            # yield; recorded-vs-recorded still fails strict.
            if method == "manual_bot_link" and \
                    row.get("match_method") != "manual_bot_link":
                old_pid = row["basalam_pid"]
                if pid_owner.get(old_pid) == dkp:
                    del pid_owner[old_pid]
                row["basalam_pid"] = None
                row["match_method"] = None
            else:
                raise ValueError(f"matching update conflicts for {dkp}: "
                                 f"{row['basalam_pid']} != {pid}")
        owner = pid_owner.get(pid)
        move_from = change.get("move_from")
        if owner not in (None, dkp):
            # Title-derived holder yields to the verified overlay:
            # a duplicate listing often keeps the exact Basalam title
            # after the keeper's title was edited, so title_exact can
            # park the pid on the duplicate (e.g. pid 17320517).
            derived = {"title_exact", "title_near", "title_core",
                       "title_tokens", "title_fuzzy"}
            if by_dkp[owner].get("match_method") in derived:
                by_dkp[owner]["basalam_pid"] = None
                by_dkp[owner]["match_method"] = None
                del pid_owner[pid]
                owner = None
        if owner not in (None, dkp):
            if move_from != owner:
                raise ValueError(f"Basalam pid {pid} already mapped to {owner}, not {dkp}")
            old = by_dkp[owner]
            if old.get("panel_status") not in ("deleted", "duplicate",
                                               "incomplete_draft") \
                    and "duplicate-pids-decisions" not in change.get("evidence", "") \
                    and method != "manual_bot_link":
                raise ValueError(
                    f"pid move {pid} from {owner} ({old.get('panel_status')}) "
                    f"to {dkp} needs a deleted/duplicate/draft holder or a "
                    f"recorded canonical decision")
            old["basalam_pid"] = None
            old["match_method"] = None
            del pid_owner[pid]
        if move_from and str(move_from).startswith("draft-"):
            # Holder is a draft-only row (no DKP): clear its mapping.
            draft_id = int(str(move_from).split("-", 1)[1])
            holders = [r for r in bas["digikala_products"]
                       if r.get("draft_id") == draft_id
                       and r.get("basalam_pid") == pid]
            if len(holders) != 1 or holders[0].get("panel_status") != "incomplete_draft":
                raise ValueError(
                    f"pid move {pid} from {move_from} needs exactly one "
                    f"incomplete-draft holder row")
            holders[0]["basalam_pid"] = None
            holders[0]["match_method"] = None
        prod = by_pid[pid]
        if prod.get("digikala_dkp") not in (None, dkp, move_from) and \
                prod.get("match_method") not in (
                    "title_exact", "title_near", "title_core",
                    "title_tokens", "title_fuzzy") and \
                method != "manual_bot_link":
            raise ValueError(f"Basalam pid {pid} already mapped to "
                             f"{prod['digikala_dkp']}, not {dkp}")
        row["basalam_pid"] = pid
        row["match_method"] = method
        row["_evidence"] = change.get("evidence")
        row["_matched_on"] = change.get("matched_on")
        pid_owner[pid] = dkp
        prod["digikala_dkp"] = dkp
        if move_from and str(move_from).startswith("draft-"):
            prod["digikala_draft_id"] = None
        prod["digikala_status"] = ("deleted" if row.get("panel_status") == "deleted"
                                   else "duplicate" if row.get("panel_status") == "duplicate"
                                   else "published")
        prod["match_method"] = method


def harvest_submission_pairs(bas):
    """Record DKP<->Basalam pid pairs stated in submission/registration
    reports (accounts/*/*submission*.md, *registrations*.md): table rows
    "| DKP-... | <pid> |" and "(باسلام <pid>) = DKP-..." lines.

    Strictly one-to-one (seller rule 2026-12-20): a pair is applied only
    when the DKP row exists and is still unmatched, the pid exists in the
    Basalam snapshot, the DKP has a single pid across all reports, and no
    other DKP already holds that pid. Everything else is skipped and
    reported (duplicate listings go to the duplicate inventory, never a
    second holder). Returns (applied, skipped) lists for the build log."""
    root = OUT.parent.parent
    pairs = {}
    for path in sorted(root.glob("accounts/*/*submission*.md")) + \
            sorted(root.glob("accounts/*/*registrations*.md")):
        text = path.read_text(encoding="utf-8", errors="ignore")
        rel = str(path.relative_to(root))
        found = re.findall(r"\|\s*(DKP-\d+)\s*\|\s*(\d{6,9})\s*\|", text)
        found += [(dkp, pid) for pid, dkp in
                  re.findall(r"باسلام\s*(\d{6,9})\)?\s*=\s*(DKP-\d+)", text)]
        for dkp, pid in found:
            pairs.setdefault(dkp, {}).setdefault(int(pid), rel)
    by_dkp = {r["dkp"]: r for r in bas["digikala_products"] if r.get("dkp")}
    by_pid = {r["pid"]: r for r in bas["products"]}
    holder = {r["basalam_pid"]: r["dkp"] for r in bas["digikala_products"]
              if r.get("basalam_pid") and r.get("dkp")}
    applied, skipped = [], []
    for dkp in sorted(pairs):
        pids = pairs[dkp]
        if len(pids) != 1:
            skipped.append((dkp, sorted(pids), "conflicting pids in reports"))
            continue
        pid, rel = next(iter(pids.items()))
        row = by_dkp.get(dkp)
        if row is None:
            skipped.append((dkp, pid, "DKP not in panel snapshot"))
        elif row.get("basalam_pid") == pid:
            continue  # already recorded, same pair
        elif row.get("basalam_pid"):
            skipped.append((dkp, pid,
                            f"DKP already matched to {row['basalam_pid']}"))
        elif pid not in by_pid:
            skipped.append((dkp, pid, "pid not in Basalam snapshot"))
        elif holder.get(pid) not in (None, dkp):
            skipped.append((dkp, pid,
                            f"pid held by {holder[pid]} (duplicate listing)"))
        else:
            row["basalam_pid"] = pid
            row["match_method"] = "recorded"
            row["_evidence"] = f"submission report {rel}"
            holder[pid] = dkp
            prod = by_pid[pid]
            if prod.get("digikala_dkp") in (None, dkp):
                prod["digikala_dkp"] = dkp
                prod["digikala_status"] = (
                    "deleted" if row.get("panel_status") == "deleted"
                    else "duplicate" if row.get("panel_status") == "duplicate"
                    else "published")
                prod["match_method"] = "recorded"
            applied.append((dkp, pid, rel))
    return applied, skipped


_STATUS_RANK = {"approved": 6, "in_review": 5, "in_review_changes": 5,
                "ready_to_publish": 4, "needs_reedit": 3, "needs_edit": 2,
                "duplicate": 1, "deleted": 0, "incomplete_draft": 0}


def _title_overlap(a, b):
    tok = lambda s: set(re.findall(r"[^\s|]+", (s or "").replace("‌", " ")))
    ta, tb = tok(a), tok(b)
    return len(ta & tb) / max(1, min(len(ta), len(tb))) if ta and tb else 0.0


def resolve_duplicate_holders(bas):
    """Enforce one-to-one: when several DKP rows claim one Basalam pid,
    keep a single keeper (approved wins; otherwise best panel status,
    model code in title, closest title to the Basalam title, then the
    newer registration — seller duplicate rule 2026-12-20) and clear
    the losers' basalam_pid
    with match_method='duplicate_loser'. Losers are duplicate listings
    for the duplicate inventory / seller decision, not second holders.
    Returns the list of (pid, keeper_dkp, [loser_dkps])."""
    by_pid = {r["pid"]: r for r in bas["products"]}
    claims = {}
    for row in bas["digikala_products"]:
        if row.get("dkp") and row.get("basalam_pid"):
            claims.setdefault(row["basalam_pid"], []).append(row)
    resolved = []
    for pid, rows in sorted(claims.items()):
        if len(rows) < 2:
            continue
        bas_title = (by_pid.get(pid) or {}).get("title")
        keeper = max(rows, key=lambda r: (
            _STATUS_RANK.get(r.get("panel_status"), 0),
            1 if model_code(r.get("title")) else 0,
            round(_title_overlap(r.get("title"), bas_title), 3),
            int(r["dkp"].split("-")[1])))
        losers = []
        for row in rows:
            if row is keeper:
                continue
            row["basalam_pid"] = None
            row["match_method"] = "duplicate_loser"
            row["_evidence"] = (f"duplicate listing for Basalam pid {pid}; "
                                f"keeper {keeper['dkp']}")
            losers.append(row["dkp"])
        prod = by_pid.get(pid)
        if prod is not None:
            prod["digikala_dkp"] = keeper["dkp"]
            prod["digikala_status"] = (
                "deleted" if keeper.get("panel_status") == "deleted"
                else "duplicate" if keeper.get("panel_status") == "duplicate"
                else "published")
            prod["match_method"] = keeper.get("match_method")
        resolved.append((pid, keeper["dkp"], losers))
    return resolved


def add_orphan_basalam_stubs(bas):
    """Recorded counterparts whose pid is absent from the Basalam snapshot
    (listing removed from the shop since recording) get a stub
    basalam_products row with the product URL, so the foreign keys hold
    and the pair is never silently dropped. Returns stub pids."""
    by_pid = {r["pid"]: r for r in bas["products"]}
    stubs = []
    for row in bas["digikala_products"]:
        pid = row.get("basalam_pid")
        if pid and pid not in by_pid:
            stub = {"pid": pid, "title": None,
                    "url": f"https://basalam.com/p/{pid}",
                    "basalam_status": "not_in_snapshot",
                    "digikala_dkp": row.get("dkp"),
                    "digikala_status": "published" if row.get("dkp") else None,
                    "match_method": row.get("match_method")}
            bas["products"].append(stub)
            by_pid[pid] = stub
            stubs.append(pid)
    return stubs


def build_match_rows(bas):
    """digikala_basalam_matches rows: one per matched DKP, with both
    links. Validates one-to-one and non-empty links; fails the build on
    any orphan or duplicate instead of emitting a broken database."""
    by_pid = {r["pid"]: r for r in bas["products"]}
    rows, seen_pid = [], {}
    for row in bas["digikala_products"]:
        dkp, pid = row.get("dkp"), row.get("basalam_pid")
        row["digikala_url"] = (
            f"https://www.digikala.com/product/dkp-{dkp.split('-')[1]}/"
            if dkp else None)
        if not dkp or not pid:
            continue
        if pid not in by_pid:
            raise ValueError(f"match orphan: {dkp} -> unknown Basalam pid {pid}")
        if pid in seen_pid:
            raise ValueError(
                f"one-to-one violation: Basalam pid {pid} claimed by "
                f"{seen_pid[pid]} and {dkp}")
        seen_pid[pid] = dkp
        bas_url = by_pid[pid].get("url") or f"https://basalam.com/p/{pid}"
        rows.append({"dkp": dkp, "basalam_pid": pid, "basalam_url": bas_url,
                     "digikala_url": row["digikala_url"],
                     "match_method": row.get("match_method"),
                     "evidence": row.get("_evidence"),
                     "matched_on": row.get("_matched_on")})
    # Canonical holder sync: basalam_products.digikala_dkp names the keeper.
    for m in rows:
        prod = by_pid[m["basalam_pid"]]
        prod["digikala_dkp"] = m["dkp"]
    return sorted(rows, key=lambda r: r["dkp"])


def apply_panel_review_updates(products, digikala_products=None):
    """Overlay verified follow-up checks without rewriting original submission history."""
    updates = OUT.with_name("panel_review_updates.json")
    if not updates.exists():
        return
    by_dkp = {p["dkp"]: p for p in products if p["dkp"]}
    panel_by_dkp = {r["dkp"]: r for r in (digikala_products or []) if r.get("dkp")}
    for dkp, change in json.loads(updates.read_text(encoding="utf-8")).items():
        checked_at = dt.date.fromisoformat(change["review_checked_at"]).isoformat()
        status = change["review_status"]
        if status not in {"in_review", "needs_edit", "approved"}:
            raise ValueError(f"invalid panel review status for {dkp}: {status}")
        row = by_dkp.get(dkp)
        panel_row = panel_by_dkp.get(dkp)
        if row is None and panel_row is None:
            raise ValueError(f"panel review update needs a known product: {dkp}")
        if row is not None:
            if row["status"] != "completed":
                raise ValueError(f"panel review update needs a completed product: {dkp}")
            if (row["review_checked_at"] or "") <= checked_at:
                row.update(review_status=status, review_checked_at=checked_at)
                if "rejection_reason" in change:
                    row["rejection_reason"] = change["rejection_reason"]
                note = change.get("note")
                if note and note not in (row.get("notes") or ""):
                    row["notes"] = " | ".join(v for v in (row.get("notes"), note) if v)
        if panel_row is not None and (panel_row.get("fetched_at") or "") <= checked_at:
            panel_row.update(panel_status=status, fetched_at=checked_at)
            if change.get("title"):
                panel_row["title"] = change["title"]


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if "--refresh-basalam" in argv:
        try:
            basalam.pull_catalog()
        except basalam.Blocked as e:
            print(f"STOPPED (rate limit): {e}. Checkpoint kept; rerun to resume.",
                  file=sys.stderr)
            return 2
    today = dt.date.today().isoformat()
    products = build_products(basalam_export_titles())
    batches = build_batches(products)
    catalog = build_catalog_joins()
    approved = build_approved_titles()
    dictionary = dictionary_rows()
    # Basalam catalog from the committed snapshot. find_snapshot() fails
    # loudly when the snapshot is missing, so the basalam_* tables can never
    # be silently dropped by a regeneration.
    snapshot = basalam.load_snapshot(basalam.find_snapshot())
    bas = basalam.basalam_rows(snapshot, products, catalog, approved)
    apply_panel_review_updates(products, bas["digikala_products"])
    apply_muse_thomas_overlays(products, bas["digikala_products"])
    preserve_recorded_pairs(bas)
    apply_matching_updates(bas)
    harvested, harvest_skipped = harvest_submission_pairs(bas)
    duplicates_resolved = resolve_duplicate_holders(bas)
    orphan_stubs = add_orphan_basalam_stubs(bas)
    match_rows = build_match_rows(bas)
    # purchase_price_rial on digikala_products: 70% of the matched Basalam
    # product's undiscounted price (see basalam.purchase_price_rial);
    # NULL when unmapped or the Basalam price is unknown.
    purchase_by_pid = {r["pid"]: r.get("purchase_price_rial")
                       for r in bas["products"]}
    for row in bas["digikala_products"]:
        pid = row.get("basalam_pid")
        row["purchase_price_rial"] = (purchase_by_pid.get(int(pid))
                                      if pid else None)

    batch_numbers = [b["batch_no"] for b in batches]
    expected_products = sum(b["drafts_total"] for b in batches)
    if len(products) != expected_products:
        raise ValueError(f"products: expected {expected_products}, got {len(products)}")
    if len({p['draft_id'] for p in products}) != len(products):
        raise ValueError("duplicate draft_id in products")
    unmatched = [p for p in products if p["status"] == "unmatched"]
    if batch_numbers == list(range(1, 13)) and len(unmatched) != 15:
        raise ValueError(f"unmatched: expected 15, got {len(unmatched)}")
    for p in products:
        if p["status"] == "completed" and not p["dkp"]:
            raise ValueError(f"completed without DKP: {p['draft_id']}")
        if p["status"] != "completed" and p["dkp"]:
            raise ValueError(f"non-completed with DKP: {p['draft_id']}")
        p.pop("_close_title", None)

    meta = [
        dict(key="store_digikala", value="سنگستوون (Sangestoon)"),
        dict(key="seller_code", value="1948836"),
        dict(key="shop_basalam", value="javaheri_masih"),
        dict(key="schema_version", value="3"),
        dict(key="generated_at", value=today),
        dict(key="source", value=f"closing reports batch1-{batch_numbers[-1]} + work JSONs"
                                 " + Basalam catalog snapshot (basalam_snapshot/)"),
        dict(key="basalam_snapshot_at", value=bas["snapshot_at"]),
        dict(key="basalam_product_count", value=str(len(bas["products"]))),
    ]

    lines = [
        "-- Sangestoon (سنگستوون) Digikala product-import database",
        "-- All product-import work data: batches, processed drafts/products,",
        "-- duplicate catalog joins, approved titles read from the panel, and",
        "-- the full Basalam catalog with the Basalam<->Digikala code mapping",
        "-- (basalam_* tables + basalam_digikala_mapping view).",
        f"-- Generated: {today} by build_products_sql.py",
        "-- Load into SQLite with:  sqlite3 sangstone.db < products.sql",
        "-- Rebuild after a new batch closes:  python3 build_products_sql.py",
        "PRAGMA foreign_keys = ON;",
        "BEGIN TRANSACTION;",
        "DROP VIEW IF EXISTS basalam_digikala_mapping;",
        "DROP TABLE IF EXISTS digikala_basalam_matches;",
        "DROP TABLE IF EXISTS digikala_products;",
        "DROP TABLE IF EXISTS basalam_options;",
        "DROP TABLE IF EXISTS basalam_attributes;",
        "DROP TABLE IF EXISTS basalam_photos;",
        "DROP TABLE IF EXISTS basalam_products;",
        "DROP TABLE IF EXISTS basalam_shop;",
        "DROP TABLE IF EXISTS products;",
        "DROP TABLE IF EXISTS data_dictionary;",
        "DROP TABLE IF EXISTS catalog_joins;",
        "DROP TABLE IF EXISTS approved_titles;",
        "DROP TABLE IF EXISTS batches;",
        "DROP TABLE IF EXISTS meta;",
        SCHEMA,
        basalam.SCHEMA,
    ]
    lines += insert("meta", ["key", "value"], meta)
    lines += insert("batches", BATCH_COLS, batches)
    lines += insert("products", PRODUCT_COLS, products)
    lines += insert("catalog_joins", CATALOG_COLS, catalog)
    lines += insert("approved_titles", APPROVED_COLS, approved)
    lines += insert("basalam_shop", basalam.SHOP_COLS, bas["shop"])
    lines += insert("basalam_products", basalam.PRODUCT_COLS, bas["products"])
    lines += insert("basalam_photos", basalam.PHOTO_COLS, bas["photos"])
    lines += insert("basalam_attributes", basalam.ATTR_COLS, bas["attributes"])
    lines += insert("basalam_options", basalam.OPTION_COLS, bas["options"])
    lines += insert("digikala_products", basalam.DIGIKALA_PRODUCT_COLS,
                    bas["digikala_products"])
    lines += insert("digikala_basalam_matches", basalam.MATCH_COLS, match_rows)
    lines += insert("data_dictionary", DICTIONARY_COLS, dictionary)
    lines.append("COMMIT;")
    text = "\n".join(lines) + "\n"

    # Self-check in memory before writing anything.
    con = sqlite3.connect(":memory:")
    con.executescript(text)
    counts = {t: con.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
              for t in ("meta", "batches", "products", "catalog_joins",
                        "approved_titles", "data_dictionary", "basalam_shop",
                        "basalam_products", "basalam_photos",
                        "basalam_attributes", "basalam_options",
                        "digikala_products", "digikala_basalam_matches",
                        "basalam_digikala_mapping")}
    fk = con.execute("PRAGMA foreign_key_check").fetchall()
    # Dictionary must cover every table and column exactly: no missing
    # column, no phantom row.
    tables = [r[0] for r in con.execute(
        "SELECT name FROM sqlite_master WHERE type IN ('table', 'view')"
        " AND name NOT LIKE 'sqlite_%'")]
    expected_dict = set()
    for t in tables:
        expected_dict.add((t, ""))
        for col in con.execute(f"PRAGMA table_info({t})"):
            expected_dict.add((t, col[1]))
    actual_dict = set(con.execute(
        "SELECT table_name, column_name FROM data_dictionary").fetchall())
    integrity = con.execute("PRAGMA integrity_check").fetchone()[0]
    matched_dkp_rows = con.execute(
        "SELECT COUNT(*) FROM digikala_products"
        " WHERE dkp IS NOT NULL AND basalam_pid IS NOT NULL").fetchone()[0]
    bad_links = con.execute(
        "SELECT COUNT(*) FROM digikala_basalam_matches"
        " WHERE basalam_url IS NULL OR basalam_url = ''"
        " OR digikala_url IS NULL OR digikala_url = ''").fetchone()[0]
    con.close()
    expected = {"meta": 8, "batches": len(batch_numbers),
                "products": expected_products,
                "catalog_joins": 16, "approved_titles": 59,
                "data_dictionary": len(expected_dict),
                "basalam_shop": 1,
                "basalam_products": len(bas["products"]),
                "basalam_photos": len(bas["photos"]),
                "basalam_attributes": len(bas["attributes"]),
                "basalam_options": len(bas["options"]),
                "digikala_products": len(bas["digikala_products"]),
                "digikala_basalam_matches": len(match_rows),
                "basalam_digikala_mapping": len(bas["products"])}
    if (counts != expected or fk or actual_dict != expected_dict
            or integrity != "ok" or bad_links
            or matched_dkp_rows != len(match_rows)):
        raise ValueError(
            f"self-check failed: counts={counts} fk={fk} "
            f"dict_missing={sorted(expected_dict - actual_dict)} "
            f"dict_phantom={sorted(actual_dict - expected_dict)}")

    OUT.write_text(text, encoding="utf-8")
    print(f"wrote {OUT} ({len(text.encode('utf-8'))} bytes) counts={counts}")
    print("status counts:", dict(Counter(p["status"] for p in products)))
    print("park reasons:", dict(Counter(p["park_reason"] for p in products if p["park_reason"])))
    print("basalam mapping by method:", bas["mapping_report"]["by_method"])
    print("basalam mapping by status:", bas["mapping_report"]["by_status"])
    print("basalam ambiguous titles left unmatched:",
          len(bas["mapping_report"]["ambiguous_titles"]))
    print(f"one-to-one matches: {len(match_rows)} rows in"
          " digikala_basalam_matches (UNIQUE basalam_pid, FKs, links)")
    print(f"submission-report harvest applied: {len(harvested)} {harvested}")
    print(f"submission-report harvest skipped: {len(harvest_skipped)}")
    for item in harvest_skipped:
        print("  harvest skip:", item)
    print(f"duplicate holders resolved: {duplicates_resolved}")
    print(f"orphan Basalam stub rows: {len(orphan_stubs)} {orphan_stubs}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
