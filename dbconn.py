"""Central SQLite connection helper (v1.25.2, hardened v1.25.3).

Code-review finding: 123 aiosqlite.connect() calls in db.py, only one
set PRAGMA busy_timeout, and foreign_keys was never enabled in bot
code. aiosqlite's default timeout=5 already installs a busy handler,
so connections were never unprotected — but the policy was implicit
and uneven. Every bot SQLite connection now goes through here so
busy_timeout and foreign_keys are explicit and uniform:

- busy_timeout: 5000 ms by default; sync paths that already waited
  longer (canonical sync, event log) pass their longer value.
- foreign_keys: ON by default. A caller that legitimately needs it
  OFF must say so explicitly (foreign_keys=False) with a comment at
  the call site — never silently.
"""
from __future__ import annotations

import sqlite3
from contextlib import asynccontextmanager

import aiosqlite

DEFAULT_BUSY_TIMEOUT_MS = 5000


@asynccontextmanager
async def connect(path, *, busy_timeout_ms: int = DEFAULT_BUSY_TIMEOUT_MS,
                  foreign_keys: bool = True):
    """Async connection with explicit busy_timeout + foreign_keys."""
    async with aiosqlite.connect(
            path, timeout=busy_timeout_ms / 1000) as db:
        await db.execute(f"PRAGMA busy_timeout={int(busy_timeout_ms)}")
        await db.execute(
            "PRAGMA foreign_keys=ON" if foreign_keys
            else "PRAGMA foreign_keys=OFF")
        yield db


def connect_sync(path, *, busy_timeout_ms: int = DEFAULT_BUSY_TIMEOUT_MS,
                 foreign_keys: bool = True, uri: bool = False,
                 row_factory=None) -> sqlite3.Connection:
    """Sync connection with explicit busy_timeout + foreign_keys."""
    con = sqlite3.connect(path, timeout=busy_timeout_ms / 1000, uri=uri)
    try:
        con.execute(f"PRAGMA busy_timeout={int(busy_timeout_ms)}")
        con.execute(
            "PRAGMA foreign_keys=ON" if foreign_keys
            else "PRAGMA foreign_keys=OFF")
    except BaseException:
        con.close()
        raise
    if row_factory is not None:
        con.row_factory = row_factory
    return con
