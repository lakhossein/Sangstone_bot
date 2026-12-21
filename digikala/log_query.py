#!/usr/bin/env python3
"""Query structured monitoring events (canonical monitoring_events)."""
import argparse, sqlite3
from pathlib import Path
ap = argparse.ArgumentParser()
ap.add_argument("--entity"); ap.add_argument("--subsystem")
ap.add_argument("--level"); ap.add_argument("--correlation")
ap.add_argument("--red", action="store_true"); ap.add_argument("--limit", type=int, default=50)
ap.add_argument("--db", default=str(Path.home() /
                "workspace/sangstonebot/data/canonical.db"))
a = ap.parse_args()
con = sqlite3.connect(f"file:{a.db}?mode=ro", uri=True)
sql, args = "SELECT ts_tehran,level,subsystem,event_type,actor,entity,outcome,detail FROM monitoring_events WHERE 1=1", []
for col, val in (("entity", a.entity), ("subsystem", a.subsystem), ("level", a.level)):
    if val: sql += f" AND {col}=?"; args.append(val)
for r in con.execute(sql + " ORDER BY id DESC LIMIT ?", args + [a.limit]):
    print(" | ".join(str(x or "") for x in r))
