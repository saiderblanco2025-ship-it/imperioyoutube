"""Generación de subtítulos ASS estilizados y quemado opcional con FFmpeg/libass."""

from __future__ import annotations

import subprocess
from pathlib import Path

from .models import ProductionPackage
from .visual_gen import resolution_for_format

SUBTITLE_STYLES: dict[str, dict[str, str | int]] = {
    "bold_yellow": {
        "primary": "&H0000D7FF",
        "outline_colour": "&H00000000",
        "back_colour": "&H80000000",
        "outline": 4,
        "shadow": 2,
        "bold": -1,
    },
    "clean": {
        "primary": "&H00FFFFFF",
        "outline_colour": "&H00101010",
        "back_colour": "&H90000000",
        "outline": 3,
        "shadow": 1,
        "bold": -1,
    },
    "minimal": {
        "primary": "&H00F4F4F5",
        "outline_colour": "&H0018181B",
        "back_colour": "&H00000000",
        "outline": 2,
        "shadow": 2,
        "bold": 0,
    },
}


def _format_ass_time(seconds: float) -> str:
    centis_total = max(0, int(round(seconds * 100)))
    hours, rem = divmod(centis_total, 360_000)
    minutes, rem = divmod(rem, 6_000)
    secs, centis = divmod(rem, 100)
    return f"{hours}:{minutes:02d}:{secs:02d}.{centis:02d}"


def _split_caption_chunks(text: str, max_words_per_cue: int = 7) -> list[str]:
    words = text.strip().split()
    if not words:
        return []
    return [
        " ".join(words[i : i + max_words_per_cue])
        for i in range(0, len(words), max_words_per_cue)
    ]


def render_ass(
    package: ProductionPackage,
    durations: list[float] | None = None,
    style_name: str = "bold_yellow",
) -> str:
    """Construye un guion de subtítulos ASS optimizado para 16:9 o 9:16."""
    style = SUBTITLE_STYLES.get(style_name, SUBTITLE_STYLES["bold_yellow"])
    width, height = resolution_for_format(package.format)
    font_size = 64 if package.format == "9:16" else 52
    margin_v = 240 if package.format == "9:16" else 72
    margin_lr = 70 if package.format == "9:16" else 110

    header = "\n".join(
        [
            "[Script Info]",
            "ScriptType: v4.00+",
            f"PlayResX: {width}",
            f"PlayResY: {height}",
            "WrapStyle: 2",
            "ScaledBorderAndShadow: yes",
            "",
            "[V4+ Styles]",
            "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, "
            "BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, "
            "BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding",
            f"Style: Default,Arial,{font_size},{style['primary']},&H000000FF,"
            f"{style['outline_colour']},{style['back_colour']},{style['bold']},0,0,0,100,100,0,0,1,"
            f"{style['outline']},{style['shadow']},2,{margin_lr},{margin_lr},{margin_v},1",
            "",
            "[Events]",
            "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
        ]
    )

    events: list[str] = []
    cursor = 0.0
    for idx, scene in enumerate(package.scenes):
        scene_dur = durations[idx] if durations and idx < len(durations) else scene.duration_sec
        chunks = _split_caption_chunks(scene.narration_text)
        if not chunks:
            cursor += scene_dur
            continue
        total_words = max(1, sum(len(c.split()) for c in chunks))
        local_cursor = cursor
        for c_idx, chunk in enumerate(chunks):
            if c_idx == len(chunks) - 1:
                cue_end = cursor + scene_dur
            else:
                cue_dur = scene_dur * (len(chunk.split()) / total_words)
                cue_end = local_cursor + max(0.3, cue_dur)
            safe_text = chunk.replace("{", "(").replace("}", ")")
            events.append(
                f"Dialogue: 0,{_format_ass_time(local_cursor)},{_format_ass_time(cue_end)},"
                f"Default,,0,0,0,,{safe_text}"
            )
            local_cursor = cue_end
        cursor += scene_dur

    return header + "\n" + "\n".join(events) + "\n"


def burn_subtitles_ffmpeg(
    input_mp4: str | Path,
    ass_path: str | Path,
    output_mp4: str | Path,
) -> Path:
    """Quema subtítulos ASS sobre un MP4 usando libass sin problemas de escape Windows."""
    in_path = Path(input_mp4).resolve()
    sub_path = Path(ass_path).resolve()
    out_path = Path(output_mp4).resolve()
    tmp_out = out_path.with_name(f".tmp_{out_path.name}")

    cmd = [
        "ffmpeg",
        "-y",
        "-i",
        str(in_path),
        "-vf",
        f"ass={sub_path.name}",
        "-c:v",
        "libx264",
        "-preset",
        "veryfast",
        "-pix_fmt",
        "yuv420p",
        "-c:a",
        "copy",
        "-movflags",
        "+faststart",
        str(tmp_out),
    ]
    subprocess.run(cmd, cwd=str(sub_path.parent), capture_output=True, text=True, check=True)
    tmp_out.replace(out_path)
    return out_path
