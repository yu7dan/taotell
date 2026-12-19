"""Test defaults: live-network tests are opt-in via TAOTELL_LIVE=1."""

from __future__ import annotations

import os

import pytest


def pytest_collection_modifyitems(config, items):
    if os.environ.get("TAOTELL_LIVE") == "1":
        return
    skip = pytest.mark.skip(reason="live test; set TAOTELL_LIVE=1 to opt in")
    for item in items:
        if "live" in item.keywords:
            item.add_marker(skip)
