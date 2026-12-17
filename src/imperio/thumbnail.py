"""Generador de miniaturas (MiniaturaPro): concepto, prompt y composición 1280x720."""

from __future__ import annotations

import json
import os
import re
import subprocess
from dataclasses import asdict, dataclass
from pathlib import Path

from .models import ProductionPackage, Scene
from .visual_gen import generate_scene_image


@dataclass
class ThumbnailSpec:
    """Especificación de miniatura optimizada para YouTube (1280x720)."""

    headline: str
    image_prompt: str
    palette_accent: str
    output_path: str


def _infer_headline(package: ProductionPackage) -> str:
    text = package.source_script or (package.scenes[0].narration_text if package.scenes else "")
    lowered = text.lower()
    if any(k in lowered for k in ("fallo", "apagón", "error", "borrar")):
        return "EL FALLO OCULTO"
    if any(k in lowered for k in ("millones", "dinero", "banco", "mercado")):
        return "EL SECRETO OCULTO"
    words = [w for w in re.findall(r"[A-Za-zÁÉÍÓÚÑáéíóúñ0-9]+", text) if len(w) > 3]
    selected = words[:3] if words else ["IMPERIO", "PRO"]
    return " ".join(selected).upper()


def generate_thumbnail_spec(
    package: ProductionPackage,
    headline: str | None = None,
    output_path: str = "thumbnail.png",
) -> ThumbnailSpec:
    """Genera el concepto y prompt técnico de miniatura heredando el Style Lock."""
    chosen_headline = (headline or _infer_headline(package)).strip().upper()
    focal_subject = (
        package.character_sheet
        if package.character_sheet and package.character_sheet != "N/A"
        else "dramatic close-up focal object representing the central turning point of the story"
    )
    prompt = (
        f"YouTube thumbnail composition, rule of thirds with clean dark negative space on the left half "
        f"for bold title placement, {focal_subject} on the right third, "
        f"high separation rim light, {package.style_lock}, aspect ratio 16:9"
    )
    return ThumbnailSpec(
        headline=chosen_headline,
        image_prompt=prompt,
        palette_accent="#F59E0B",
        output_path=output_path,
    )


def _find_bold_font() -> str | None:
    candidates = (
        Path("C:/Windows/Fonts/arialbd.ttf"),
        Path("C:/Windows/Fonts/segoeuib.ttf"),
        Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
    )
    for path in candidates:
        if path.exists():
            return path.as_posix().replace(":", "\\:")
    return None


def _wrap_headline(text: str, max_chars: int = 12) -> list[str]:
    words = text.split()
    lines: list[str] = []
    current = ""
    for word in words:
        candidate = f"{current} {word}".strip()
        if len(candidate) <= max_chars or not current:
            current = candidate
        else:
            lines.append(current)
            current = word
    if current:
        lines.append(current)
    return lines[:3]


def render_thumbnail(
    package: ProductionPackage,
    out_dir: str | Path,
    provider: str = "procedural",
    headline: str | None = None,
) -> tuple[Path, ThumbnailSpec]:
    """Genera el arte base y compone la miniatura 1280x720 lista para YouTube."""
    target_dir = Path(out_dir)
    target_dir.mkdir(parents=True, exist_ok=True)
    out_png = target_dir / "thumbnail.png"
    spec = generate_thumbnail_spec(package, headline=headline, output_path=str(out_png))

    thumb_scene = Scene(
        scene_id=999,
        duration_sec=5.0,
        narration_text=spec.headline,
        image_prompt=spec.image_prompt,
        camera_motion="static",
        transition="cut",
        sfx="none",
    )
    raw_dir = target_dir / "images"
    raw_png = generate_scene_image(thumb_scene, "16:9", raw_dir, provider=provider)

    lines = _wrap_headline(spec.headline)
    font_opt = _find_bold_font()
    font_arg = f"fontfile='{font_opt}':" if font_opt else ""

    vf_parts = [
        "scale=1280:720:force_original_aspect_ratio=increase",
        "crop=1280:720",
        "drawbox=x=0:y=0:w=640:h=720:color=black@0.48:t=fill",
        "drawbox=x=44:y=44:w=12:h=632:color=0xF59E0B@0.95:t=fill",
    ]
    start_y = 220 if len(lines) == 2 else (270 if len(lines) == 1 else 170)
    for idx, line in enumerate(lines):
        escaped = line.replace("'", "\\'").replace(":", "\\:")
        color = "0xF59E0B" if idx == 0 else "white"
        y_pos = start_y + idx * 112
        vf_parts.append(
            f"drawtext={font_arg}text='{escaped}':fontcolor={color}:fontsize=86:"
            f"borderw=5:bordercolor=black:x=84:y={y_pos}"
        )

    cmd = [
        "ffmpeg",
        "-y",
        "-i",
        str(raw_png),
        "-vf",
        ",".join(vf_parts),
        "-frames:v",
        "1",
        str(out_png),
    ]
    try:
        subprocess.run(cmd, capture_output=True, text=True, check=True)
    except subprocess.CalledProcessError:
        # Fallback sin drawtext si faltase fuente en el sistema
        fallback_cmd = [
            "ffmpeg",
            "-y",
            "-i",
            str(raw_png),
            "-vf",
            "scale=1280:720:force_original_aspect_ratio=increase,crop=1280:720,vignette=PI/4",
            "-frames:v",
            "1",
            str(out_png),
        ]
        subprocess.run(fallback_cmd, capture_output=True, text=True, check=True)

    (target_dir / "thumbnail_spec.json").write_text(
        json.dumps(asdict(spec), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    _ = os.fspath(out_png)
    return out_png, spec
