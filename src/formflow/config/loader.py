"""Load YAML template files and validate them into typed models."""

from pathlib import Path

import yaml
from yaml import YAMLError

from formflow.config.models import Template
from formflow.config.validator import TemplateValidationError, parse_template


def load_template(path: str | Path) -> Template:
    """Read a YAML file and return a validated template.

    Args:
        path: Path to a UTF-8 YAML template file.

    Raises:
        TemplateValidationError: If YAML is malformed or violates the schema.
        OSError: If the file cannot be read.
    """
    template_path = Path(path)
    try:
        with template_path.open("r", encoding="utf-8") as template_file:
            data = yaml.safe_load(template_file)
    except YAMLError as error:
        raise TemplateValidationError(f"{template_path}: invalid YAML: {error}") from error
    return parse_template(data)
