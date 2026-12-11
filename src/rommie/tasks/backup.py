"""Scheduled pg_dump database backups."""

import gzip
import os
import shutil
import subprocess
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import unquote, urlparse

from rommie.celery_app import celery_app
from rommie.config import Settings, get_settings
from rommie.utils.logging import get_logger

logger = get_logger(__name__)


def _run_pg_backup(settings: Settings) -> dict:
    """Dump the configured database to <backup.directory>/rommie-<ts>.sql.gz.

    Keeps only the newest ``backup.keep`` dumps. Returns a result dict;
    failures delete the partial file and report success=False.
    """
    if not settings.backup.enabled:
        return {"success": False, "skipped": True, "error": "backups disabled"}

    pg_dump = shutil.which("pg_dump") or "/usr/local/bin/pg_dump"
    if not Path(pg_dump).exists():
        logger.error("pg_dump binary not found; skipping backup")
        return {"success": False, "error": "pg_dump binary not found"}

    parsed = urlparse(settings.database.url)
    database = parsed.path.lstrip("/")
    if not database:
        return {"success": False, "error": "database name missing from database.url"}

    backup_dir = Path(settings.backup.directory)
    backup_dir.mkdir(parents=True, exist_ok=True)

    timestamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    out_path = backup_dir / f"rommie-{timestamp}.sql.gz"

    env = {**os.environ, "PGPASSWORD": unquote(parsed.password or "")}
    cmd = [
        pg_dump,
        "-h",
        parsed.hostname or "localhost",
        "-p",
        str(parsed.port or 5432),
        "-U",
        unquote(parsed.username or "postgres"),
        "-d",
        database,
        "--no-owner",
        "--no-privileges",
    ]

    try:
        # Stream pg_dump stdout through the gzip layer in this process
        # (passing the GzipFile itself as subprocess stdout would let the
        # child write raw bytes to the fd, bypassing compression).
        with open(out_path, "wb") as fh, gzip.GzipFile(fileobj=fh, mode="wb") as gz:
            proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env)
            assert proc.stdout is not None  # noqa: S101 - pipe requested above
            shutil.copyfileobj(proc.stdout, gz)
            stderr = (
                proc.stderr.read().decode(errors="replace").strip()[-500:] if proc.stderr else ""
            )
            returncode = proc.wait(timeout=3600)
        if returncode != 0:
            raise RuntimeError(f"pg_dump exited {returncode}: {stderr}")
    except Exception as e:
        out_path.unlink(missing_ok=True)
        logger.error("Database backup failed", error=str(e))
        return {"success": False, "error": str(e)}

    dumps = sorted(backup_dir.glob("rommie-*.sql.gz"), key=lambda p: p.name)
    pruned = 0
    for old in dumps[: max(0, len(dumps) - settings.backup.keep)]:
        old.unlink(missing_ok=True)
        pruned += 1

    logger.info("Database backup complete", path=str(out_path), pruned=pruned)
    return {"success": True, "path": str(out_path), "pruned": pruned}


@celery_app.task
def pg_backup_task() -> dict:
    """Scheduled database backup (see [backup] config + celery beat schedule)."""
    return _run_pg_backup(get_settings())
