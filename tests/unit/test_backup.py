"""Scheduled pg_dump backups: fake pg_dump binary, retention pruning, fail-closed paths."""

import gzip
import os
import stat
from pathlib import Path

import pytest

from rommie.config import Settings
from rommie.tasks.backup import _run_pg_backup


def _settings(tmp_path: Path, **backup_overrides) -> Settings:
    payload: dict = {
        "database": {"url": "postgresql+asyncpg://rommie:secret@db:5432/rommie"},
        "backup": {"enabled": True, "keep": 7, "directory": str(tmp_path)},
    }
    payload["backup"].update(backup_overrides)
    return Settings.model_validate(payload)


@pytest.fixture
def fake_pg_dump(tmp_path, monkeypatch):
    """Install a fake pg_dump that emits known SQL, first on PATH."""
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    script = bin_dir / "pg_dump"
    script.write_text('#!/bin/sh\necho "-- fake dump"\necho "CREATE TABLE t (id int);"\n')
    script.chmod(script.stat().st_mode | stat.S_IEXEC)
    monkeypatch.setenv("PATH", f"{bin_dir}:{os.environ['PATH']}")
    return script


def test_backup_writes_gzipped_dump(tmp_path, fake_pg_dump):
    result = _run_pg_backup(_settings(tmp_path))

    assert result["success"] is True
    dumped = gzip.decompress(Path(result["path"]).read_bytes()).decode()
    assert "-- fake dump" in dumped


def test_backup_prunes_beyond_keep(tmp_path, fake_pg_dump):
    for i in range(9):
        (tmp_path / f"rommie-2026010{i}T000000Z.sql.gz").write_bytes(b"old")
    (tmp_path / "unrelated.txt").write_text("keep me")

    result = _run_pg_backup(_settings(tmp_path, keep=7))

    assert result["success"] is True
    remaining = sorted(p.name for p in tmp_path.glob("rommie-*.sql.gz"))
    assert len(remaining) == 7
    assert (tmp_path / "unrelated.txt").exists()


def test_backup_disabled_skips(tmp_path):
    result = _run_pg_backup(_settings(tmp_path, enabled=False))
    assert result == {"success": False, "skipped": True, "error": "backups disabled"}


def test_backup_missing_binary_fails_closed(tmp_path, monkeypatch):
    empty_bin = tmp_path / "empty-bin"
    empty_bin.mkdir()
    monkeypatch.setenv("PATH", str(empty_bin))
    monkeypatch.setattr("rommie.tasks.backup.shutil.which", lambda _: None)

    result = _run_pg_backup(_settings(tmp_path))
    assert result["success"] is False
    assert "pg_dump" in result["error"]
    assert list(tmp_path.glob("rommie-*.sql.gz")) == []
