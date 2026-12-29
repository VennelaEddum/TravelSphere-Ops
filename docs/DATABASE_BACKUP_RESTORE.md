# TravelSphere Ops – Database Backup, Restore & Local SMTP Testing

## 1. SQLite Backup
Creates an online transactionally consistent SQLite backup using `sqlite3.Connection.backup`, verifies `PRAGMA integrity_check`, and writes a `.sha256` checksum file.

```bash
python scripts/backup_db.py
```

Custom paths:
```bash
python scripts/backup_db.py --source database/travelspere.db --output-dir backups
```

## 2. SQLite Restore
Verifies checksum (`.sha256`) and `PRAGMA integrity_check` on the backup file before touching the target DB, and captures a pre-restore snapshot when `--yes` overwrites an existing DB.

```bash
python scripts/restore_db.py backups/travelsphere_backup_YYYYMMDD_HHMMSSZ.db --target database/travelspere.db --yes
```

## 3. Local Development SMTP Testing (OTP & Invitations)
In development only, you can run the included local SMTP capture server and point `.env` to it:

```bash
python scripts/dev_smtp_server.py
```

Configure `.env`:
```env
ENVIRONMENT=development
SMTP_HOST=127.0.0.1
SMTP_PORT=1025
SMTP_USERNAME=
SMTP_PASSWORD=
SMTP_FROM_EMAIL=noreply@travelsphere.local
SMTP_FROM_NAME=TravelSphere Ops
SMTP_USE_TLS=false
```

Received emails are saved as `.eml` files under `logs/dev_emails/` for inspection. In production, configure your real SMTP provider credentials and set `ENVIRONMENT=production` and `SMTP_USE_TLS=true`.
