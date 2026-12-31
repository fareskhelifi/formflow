"""PDF rendering and image diagnostic services."""

from formflow.document.artifacts import ImageArtifactWriter
from formflow.document.diagnostics import ImageDiagnostics
from formflow.document.models import (
    ColorMode,
    PageDiagnostics,
    RenderOptions,
    RenderedDocument,
    RenderedPage,
)
from formflow.document.pdf_renderer import PdfRenderError, PdfRenderer
from formflow.document.registration import (
    DetectedMarker,
    FiducialRegistrar,
    RegistrationFailureReason,
    RegistrationResult,
    RegistrationStatus,
)
from formflow.document.registration_artifacts import RegistrationArtifactWriter
from formflow.document.registration_diagnostics import (
    RegistrationDiagnostics,
    RegistrationDiagnosticsBuilder,
)

__all__ = [
    "ColorMode",
    "DetectedMarker",
    "ImageArtifactWriter",
    "ImageDiagnostics",
    "FiducialRegistrar",
    "PageDiagnostics",
    "PdfRenderError",
    "PdfRenderer",
    "RenderOptions",
    "RenderedDocument",
    "RenderedPage",
    "RegistrationArtifactWriter",
    "RegistrationDiagnostics",
    "RegistrationDiagnosticsBuilder",
    "RegistrationFailureReason",
    "RegistrationResult",
    "RegistrationStatus",
]
