"""
TRAVELSPHERE OPS - Verified SQLite Database Restore Utility
Verifies backup SHA-256 checksum (if present) and `PRAGMA integrity_check` before
restoring, and saves a safety pre-restore snapshot when replacing an existing DB.
"""

import argparse
import hashlib
import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path


BASE_DIR = Path(__file__).resolve().parent.parent
DEFAULT_DB = Path(os.getenv("TRAVELSPHERE_DB_PATH") or (BASE_DIR / "database" / "travelspere.db"))


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def restore_backup(backup_file: Path, target_db: Path, *, create_pre_snapshot: bool = True) -> dict:
    backup_file = Path(backup_file).resolve()
    target_db = Path(target_db).resolve()

    if not backup_file.exists():
        raise FileNotFoundError(f"Backup file not found: {backup_file}")
    if backup_file == target_db:
        raise ValueError("Backup source and target database cannot be identical.")

    checksum_file = Path(str(backup_file) + ".sha256")
    if checksum_file.exists():
        expected = checksum_file.read_text(encoding="utf-8").strip().split()[0].lower()
        actual = _sha256_file(backup_file).lower()
        if actual != expected:
            raise RuntimeError("Backup checksum verification failed; refusing to restore.")

    # Verify backup SQLite integrity before touching target
    b_conn = sqlite3.connect(str(backup_file), timeout=30.0)
    try:
        integrity = b_conn.execute("PRAGMA integrity_check").fetchone()[0]
        if integrity != "ok":
            raise RuntimeError(f"Backup failed PRAGMA integrity_check: {integrity}")
    finally:
        b_conn.close()

    pre_snapshot = None
    target_db.parent.mkdir(parents=True, exist_ok=True)
    if target_db.exists() and create_pre_snapshot:
        ts = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%SZ")
        pre_snapshot = target_db.with_name(f"{target_db.stem}_prerestore_{ts}.db")
        t_conn = sqlite3.connect(str(target_db), timeout=30.0)
        s_conn = sqlite3.connect(str(pre_snapshot), timeout=30.0)
        try:
            t_conn.backup(s_conn)
            s_conn.commit()
        finally:
            s_conn.close()
            t_conn.close()

    src_conn = sqlite3.connect(str(backup_file), timeout=30.0)
    dst_conn = sqlite3.connect(str(target_db), timeout=30.0)
    try:
        src_conn.backup(dst_conn)
        dst_conn.commit()
        post_integrity = dst_conn.execute("PRAGMA integrity_check").fetchone()[0]
        if post_integrity != "ok":
            raise RuntimeError(f"Restored database failed PRAGMA integrity_check: {post_integrity}")
    finally:
        dst_conn.close()
        src_conn.close()

    return {
        "backup_file": str(backup_file),
        "target_db": str(target_db),
        "pre_restore_snapshot": str(pre_snapshot) if pre_snapshot else None,
        "integrity": "ok",
    }


def main():
    parser = argparse.ArgumentParser(description="Restore a verified TravelSphere Ops SQLite backup.")
    parser.add_argument("backup_file", help="Path to backup .db file.")
    parser.add_argument("--target", default=str(DEFAULT_DB), help="Destination SQLite DB path.")
    parser.add_argument("--yes", action="store_true", help="Confirm overwriting destination DB.")
    parser.add_argument("--no-snapshot", action="store_true", help="Skip pre-restore snapshot.")
    args = parser.parse_args()

    target = Path(args.target)
    if target.exists() and not args.yes:
        raise SystemExit("Refusing to overwrite existing database without --yes confirmation.")

    result = restore_backup(
        Path(args.backup_file),
        target,
        create_pre_snapshot=not args.no_snapshot,
    )
    print(f"[RESTORE OK] Restored {result['target_db']} from {result['backup_file']} (integrity=ok)")
    if result["pre_restore_snapshot"]:
        print(f"[SNAPSHOT] Previous DB saved at {result['pre_restore_snapshot']}")


if __name__ == "__main__":
    main()
