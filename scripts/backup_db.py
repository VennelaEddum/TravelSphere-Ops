"""
TRAVELSPHERE OPS - Online SQLite Database Backup Utility
Uses SQLite's built-in online backup API (`sqlite3.Connection.backup`) so backups
stay transactionally consistent even when the backend is active.
"""

import argparse
import hashlib
import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path


BASE_DIR = Path(__file__).resolve().parent.parent
DEFAULT_DB = Path(os.getenv("TRAVELSPHERE_DB_PATH") or (BASE_DIR / "database" / "travelspere.db"))
DEFAULT_BACKUP_DIR = BASE_DIR / "backups"


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def create_backup(source_db: Path, dest_file: Path) -> dict:
    source_db = Path(source_db).resolve()
    dest_file = Path(dest_file).resolve()

    if not source_db.exists():
        raise FileNotFoundError(f"Source database not found: {source_db}")

    dest_file.parent.mkdir(parents=True, exist_ok=True)
    if dest_file == source_db:
        raise ValueError("Destination backup file cannot be the same as the source database.")

    tmp_dest = dest_file.with_suffix(dest_file.suffix + ".tmp")
    if tmp_dest.exists():
        tmp_dest.unlink()

    src_conn = sqlite3.connect(str(source_db), timeout=30.0)
    dst_conn = sqlite3.connect(str(tmp_dest), timeout=30.0)
    try:
        src_conn.backup(dst_conn)
        dst_conn.commit()
        integrity = dst_conn.execute("PRAGMA integrity_check").fetchone()[0]
        if integrity != "ok":
            raise RuntimeError(f"Backup integrity check failed: {integrity}")
    except Exception:
        dst_conn.close()
        src_conn.close()
        if tmp_dest.exists():
            tmp_dest.unlink()
        raise
    else:
        dst_conn.close()
        src_conn.close()

    if dest_file.exists():
        dest_file.unlink()
    tmp_dest.replace(dest_file)

    digest = _sha256_file(dest_file)
    checksum_file = Path(str(dest_file) + ".sha256")
    checksum_file.write_text(f"{digest}  {dest_file.name}\n", encoding="utf-8")

    return {
        "source": str(source_db),
        "backup_file": str(dest_file),
        "checksum_file": str(checksum_file),
        "sha256": digest,
        "size_bytes": dest_file.stat().st_size,
        "integrity": "ok",
    }


def main():
    parser = argparse.ArgumentParser(description="Create a verified SQLite backup for TravelSphere Ops.")
    parser.add_argument("--source", default=str(DEFAULT_DB), help="Path to source SQLite database.")
    parser.add_argument("--output-dir", default=str(DEFAULT_BACKUP_DIR), help="Directory to store backup files.")
    parser.add_argument("--output-file", default=None, help="Explicit output backup file path.")
    args = parser.parse_args()

    if args.output_file:
        dest = Path(args.output_file)
    else:
        ts = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%SZ")
        dest = Path(args.output_dir) / f"travelsphere_backup_{ts}.db"

    result = create_backup(Path(args.source), dest)
    print(f"[BACKUP OK] {result['backup_file']} ({result['size_bytes']} bytes, sha256={result['sha256']})")


if __name__ == "__main__":
    main()
