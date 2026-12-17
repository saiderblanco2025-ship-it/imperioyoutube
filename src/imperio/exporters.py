"""Exportadores del paquete de producción a Markdown (3 secciones), JSON y SRT."""

from __future__ import annotations

import json
from pathlib import Path

from .models import ProductionPackage


def _escape_md_cell(value: str) -> str:
    return value.replace("|", "\\|").replace("\n", " ").strip()


def _format_srt_timestamp(seconds: float) -> str:
    millis_total = max(0, int(round(seconds * 1000)))
    hours, rem = divmod(millis_total, 3_600_000)
    minutes, rem = divmod(rem, 60_000)
    secs, millis = divmod(rem, 1000)
    return f"{hours:02d}:{minutes:02d}:{secs:02d},{millis:03d}"


def render_markdown_report(package: ProductionPackage) -> str:
    """Genera el documento Markdown con las tres secciones exactas del Director."""
    lines: list[str] = [
        "## 1. Biblia de Estilo y Configuración",
        f"- **Formato:** {package.format}",
        f"- **Estilo Base (Style Lock):** {package.style_lock}",
        f"- **Personajes Fijos:** {package.character_sheet}",
        f"- **Dirección de Voz:** {package.voice_direction}",
        f"- **Tono Musical Base:** {package.music_mood}",
        f"- **Duración Total Estimada:** {package.total_duration_sec:.2f} s ({len(package.scenes)} escenas)",
        "",
        "## 2. Guion Técnico Visual (Tabla)",
        "| Escena | Tiempo Est. | Texto de Narración (Exacto) | Prompt de Imagen (Inglés) | Movimiento / Animación | SFX / Transición |",
        "| :--- | :--- | :--- | :--- | :--- | :--- |",
    ]

    elapsed = 0.0
    for scene in package.scenes:
        start = elapsed
        end = elapsed + scene.duration_sec
        elapsed = end
        time_label = f"{start:.1f}s - {end:.1f}s ({scene.duration_sec:.1f}s)"
        sfx_trans = f"{scene.sfx} / `{scene.transition}`"
        lines.append(
            "| "
            + " | ".join(
                [
                    str(scene.scene_id),
                    _escape_md_cell(time_label),
                    _escape_md_cell(scene.narration_text),
                    _escape_md_cell(scene.image_prompt),
                    f"`{_escape_md_cell(scene.camera_motion)}`",
                    _escape_md_cell(sfx_trans),
                ]
            )
            + " |"
        )

    payload_json = json.dumps(package.to_automation_payload(), ensure_ascii=False, indent=2)
    lines.extend(
        [
            "",
            "## 3. Payload JSON para Automatización (n8n / Python)",
            "```json",
            payload_json,
            "```",
            "",
        ]
    )
    return "\n".join(lines)


def render_srt(package: ProductionPackage, durations: list[float] | None = None) -> str:
    """Genera subtítulos SRT alineados a las duraciones estimadas o medidas."""
    blocks: list[str] = []
    cursor = 0.0
    for idx, scene in enumerate(package.scenes):
        dur = durations[idx] if durations and idx < len(durations) else scene.duration_sec
        start_ts = _format_srt_timestamp(cursor)
        end_ts = _format_srt_timestamp(cursor + dur)
        cursor += dur
        blocks.append(f"{scene.scene_id}\n{start_ts} --> {end_ts}\n{scene.narration_text}\n")
    return "\n".join(blocks)


def export_package(package: ProductionPackage, out_dir: str | Path) -> dict[str, Path]:
    """Escribe report.md, package.json, automation_payload.json y subtitles.srt."""
    target = Path(out_dir)
    target.mkdir(parents=True, exist_ok=True)

    report_path = target / "report.md"
    full_json_path = target / "package.json"
    automation_path = target / "automation_payload.json"
    srt_path = target / "subtitles.srt"

    report_path.write_text(render_markdown_report(package), encoding="utf-8")
    full_json_path.write_text(
        json.dumps(package.to_dict(), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    automation_path.write_text(
        json.dumps(package.to_automation_payload(), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    srt_path.write_text(render_srt(package), encoding="utf-8")

    return {
        "report": report_path,
        "package": full_json_path,
        "automation_payload": automation_path,
        "subtitles": srt_path,
    }
