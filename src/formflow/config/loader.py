"""Load YAML template files and validate them into typed models."""

import hashlib
from dataclasses import dataclass
from pathlib import Path

import yaml
from yaml import YAMLError

from formflow.config.models import Template
from formflow.config.validator import TemplateValidationError, parse_template


@dataclass(frozen=True)
class TemplateSnapshot:
    """The validated template and exact file revision seen when opening it."""

    template: Template
    path: Path
    digest: str


def open_template(path: str | Path) -> TemplateSnapshot:
    """Open a regular file for editing, taking validation and revision from one read."""
    source = Path(path)
    if source.is_symlink() or not source.is_file():
        raise ValueError(f"Editing requires a regular template file: {source}")
    source = source.resolve(strict=True)
    content = source.read_bytes()
    return TemplateSnapshot(_parse_yaml(content, source), source, hashlib.sha256(content).hexdigest())


def load_template(path: str | Path) -> Template:
    """Read a YAML file and return a validated template.

    Args:
        path: Path to a UTF-8 YAML template file.

    Raises:
        TemplateValidationError: If YAML is malformed or violates the schema.
        OSError: If the file cannot be read.
    """
    template_path = Path(path)
    return _parse_yaml(template_path.read_bytes(), template_path)


def _parse_yaml(content: bytes, template_path: Path) -> Template:
    try:
        data = yaml.safe_load(content.decode("utf-8"))
    except (YAMLError, UnicodeDecodeError) as error:
        raise TemplateValidationError(f"{template_path}: invalid YAML: {error}") from error
    return parse_template(data)
