"""Consistent SQLite online backup; restore only while all writers are stopped."""
import argparse
import os
import sqlite3
from pathlib import Path

p = argparse.ArgumentParser()
p.add_argument("source", type=Path)
p.add_argument("destination", type=Path)
a = p.parse_args()
if not a.source.is_file() or a.destination.exists():
    p.error("Source must exist and destination must not exist")
fd = os.open(a.destination, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
os.close(fd)
try:
    with sqlite3.connect(a.source.resolve().as_uri()+"?mode=ro", uri=True) as source, sqlite3.connect(a.destination) as target:
        source.backup(target)
        if target.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
            raise RuntimeError("Backup integrity check failed")
except BaseException:
    a.destination.unlink(missing_ok=True)
    raise
print("Backup integrity verified")
