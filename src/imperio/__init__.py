"""ImperioYouTube: Suite abierta de producción audiovisual automatizada."""

from .audio_input import build_package_from_audio, transcribe_audio
from .director import create_production_package, segment_script
from .exporters import export_package, render_markdown_report
from .models import ProductionPackage, Scene
from .subtitles import render_ass
from .thumbnail import generate_thumbnail_spec, render_thumbnail
from .validator import ValidationResult, validate_package

__all__ = [
    "ProductionPackage",
    "Scene",
    "ValidationResult",
    "build_package_from_audio",
    "create_production_package",
    "export_package",
    "generate_thumbnail_spec",
    "render_ass",
    "render_markdown_report",
    "render_thumbnail",
    "segment_script",
    "transcribe_audio",
    "validate_package",
]
