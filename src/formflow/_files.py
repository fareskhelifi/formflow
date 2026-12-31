"""Filesystem operations shared by configuration and diagnostic writers."""

import os
from pathlib import Path


def publish_new(staged: Path, target: Path) -> None:
    """Publish a staged file on the same filesystem without replacing a late arrival."""
    # Windows rename refuses an existing target. POSIX rename would replace it.
    if os.name == "nt":
        os.rename(staged, target)
    else:
        os.link(staged, target)
