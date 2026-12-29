#!/usr/bin/env python3
"""Rebuild every number, table, figure and the draft from analysis/input/ (no other repository needed).

    uv run --group analysis python analysis/run_all.py
"""
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
for script in ("analyze.py", "make_figures.py", "write_draft.py"):
    subprocess.run([sys.executable, str(HERE / script)], check=True)
