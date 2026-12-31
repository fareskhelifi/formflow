"""Safe creation and explicitly authorized replacement of template files."""

import hashlib
from pathlib import Path
from tempfile import TemporaryDirectory

from formflow._files import publish_new
from formflow.config.loader import TemplateSnapshot, open_template
from formflow.config.models import CalibrationStatus, Template
from formflow.config.readiness import validate_extraction_readiness
from formflow.config.serializer import serialize_template
from formflow.config.validator import TemplateValidationError


class TemplateConflictError(FileExistsError):
    """The target no longer matches the revision opened for editing."""


def save_template(
    template: Template,
    path: str | Path,
    *,
    overwrite: bool = False,
    original: TemplateSnapshot | None = None,
) -> TemplateSnapshot:
    """Stage and reload YAML before publishing. Replacement requires the original snapshot."""
    target = Path(path)
    if overwrite:
        if original is None:
            raise ValueError("Replacing a template requires the original snapshot from open_template()")
        _check_revision(target, original)
    elif target.exists() or target.is_symlink():
        raise FileExistsError(f"Refusing to overwrite an existing template: {target}")

    content = serialize_template(template)
    target.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix=".formflow-template-", dir=target.parent) as directory:
        staged = Path(directory) / "template.yaml"
        staged.write_text(content, encoding="utf-8", newline="\n")
        checked = open_template(staged)
        if checked.template != template:
            raise TemplateValidationError("Serialized template changed during the YAML round trip")
        calibration = checked.template.calibration
        if calibration is not None and calibration.status is CalibrationStatus.CONFIRMED:
            validate_extraction_readiness(checked.template)

        if overwrite and original is not None:
            _check_revision(target, original)
            staged.replace(target)
        else:
            publish_new(staged, target)
    return TemplateSnapshot(checked.template, target.resolve(), checked.digest)


def _check_revision(target: Path, original: TemplateSnapshot) -> None:
    if target.is_symlink() or target.resolve() != original.path:
        raise TemplateConflictError(f"Replacement target differs from the opened file: {target}")
    if not target.is_file() or hashlib.sha256(target.read_bytes()).hexdigest() != original.digest:
        raise TemplateConflictError(f"Template changed since opening. Reopen before saving: {target}")
