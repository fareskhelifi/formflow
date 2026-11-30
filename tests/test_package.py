"""Smoke tests for the Phase 0 package foundation."""

import formflow


def test_package_imports_with_project_version() -> None:
    """The src-layout package is importable and exposes its project version."""
    assert formflow.__version__ == "0.1.0"
