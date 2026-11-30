"""Shared pytest configuration for isolating SQLite history during test runs."""

from __future__ import annotations

import os
from pathlib import Path

import pytest


@pytest.fixture(scope="session", autouse=True)
def _isolate_default_history_db(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Route default DB_PATH to a temporary file so existing tests never pollute data/invoices.db."""
    db_file = tmp_path_factory.mktemp("awaaz_test_db") / "session_invoices.db"
    os.environ["DB_PATH"] = str(db_file)
    return db_file
