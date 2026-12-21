"""The code base passes ruff (the CI workflow runs the same check)."""

import importlib.util
import subprocess
import sys

import pytest
from django.conf import settings


@pytest.mark.skipif(importlib.util.find_spec('ruff') is None,
                    reason='ruff is not installed (pip install -r requirements-dev.txt)')
def test_ruff_finds_nothing():
    result = subprocess.run([sys.executable, '-m', 'ruff', 'check', '.'], cwd=settings.BASE_DIR,
                            capture_output=True, text=True)

    assert result.returncode == 0, result.stdout
