"""
conftest.py — pytest configuration for investment insights tests.
Ensures the warehouse is built before tests run.
"""

from __future__ import annotations

import sys
import os
from pathlib import Path

# Project root on sys.path
PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))
sys.path.insert(0, str(PROJECT_ROOT.parents[2]))  # repo root root for shared/


def pytest_configure(config):
    """Auto-build warehouse if it doesn't exist before tests run."""
    db_path = PROJECT_ROOT / "data" / "warehouse.duckdb"
    if not db_path.exists():
        print("\n[conftest] Warehouse not found — building now...")
        import scripts.build_warehouse as bw
        bw.build_warehouse()
        print("[conftest] Warehouse built.\n")
