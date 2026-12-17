"""Interfaz de línea de comandos para ImperioYouTube."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .assembler import assemble_video
from .audio_input import build_package_from_audio
from .director import create_production_package
from .env_loader import load_dotenv
from .exporters import export_package
from .models import ProductionPackage
from .thumbnail import render_thumbnail
from .validator import validate_package
from .web.server import run_server


def _read_script(path: str) -> str:
    return Path(path).read_text(encoding="utf-8")


def _cmd_plan(args: argparse.Namespace) -> int:
    if args.audio:
        fallback = _read_script(args.script) if args.script else None
        package, _wavs, transcription = build_package_from_audio(
            audio_path=args.audio,
            out_audio_dir=Path(args.out) / "audio",
            video_format=args.format,
            stt_provider=args.stt,
            director_mode=args.mode,
            language=args.lang,
            fallback_script=fallback,
            style_override=args.style,
        )
        stt_used = transcription.provider_used
    elif args.script:
        package = create_production_package(
            script=_read_script(args.script),
            video_format=args.format,
            mode=args.mode,
            style_override=args.style,
        )
        stt_used = None
    else:
        raise ValueError("Debes indicar --script o --audio.")

    validation = validate_package(package)
    outputs = export_package(package, args.out)
    print(
        json.dumps(
            {
                "valid": validation.is_valid,
                "continuity_exact": validation.continuity_exact,
                "stt_provider": stt_used,
                "scenes": len(package.scenes),
                "total_duration_sec": validation.total_duration_sec,
                "warnings": validation.warnings,
                "errors": validation.errors,
                "files": {k: str(v) for k, v in outputs.items()},
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0 if validation.is_valid else 1


def _cmd_validate(args: argparse.Namespace) -> int:
    raw = json.loads(Path(args.package).read_text(encoding="utf-8"))
    package = ProductionPackage.from_dict(raw)
    result = validate_package(package)
    print(
        json.dumps(
            {
                "valid": result.is_valid,
                "continuity_exact": result.continuity_exact,
                "total_duration_sec": result.total_duration_sec,
                "warnings": result.warnings,
                "errors": result.errors,
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0 if result.is_valid else 1


def _cmd_render(args: argparse.Namespace) -> int:
    raw = json.loads(Path(args.package).read_text(encoding="utf-8"))
    package = ProductionPackage.from_dict(raw)
    artifact = assemble_video(
        package=package,
        out_dir=args.out,
        tts_provider=args.tts,
        visual_provider=args.visuals,
        voice=args.voice,
        music_path=args.music,
        burn_subtitles=args.burn_subs,
        subtitle_style=args.sub_style,
    )
    thumb_path = None
    if args.thumbnail:
        t_path, _spec = render_thumbnail(
            package=package,
            out_dir=args.out,
            provider=args.visuals,
            headline=args.headline,
        )
        thumb_path = str(t_path)

    print(
        json.dumps(
            {
                "video_path": str(artifact.video_path),
                "srt_path": str(artifact.srt_path),
                "ass_path": str(artifact.ass_path),
                "thumbnail_path": thumb_path,
                "total_rendered_sec": round(sum(artifact.durations), 2),
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


def _cmd_build(args: argparse.Namespace) -> int:
    scene_wavs = None
    if args.audio:
        fallback = _read_script(args.script) if args.script else None
        package, scene_wavs, _tr = build_package_from_audio(
            audio_path=args.audio,
            out_audio_dir=Path(args.out) / "audio",
            video_format=args.format,
            stt_provider=args.stt,
            director_mode=args.mode,
            language=args.lang,
            fallback_script=fallback,
            style_override=args.style,
        )
    elif args.script:
        package = create_production_package(
            script=_read_script(args.script),
            video_format=args.format,
            mode=args.mode,
            style_override=args.style,
        )
    else:
        raise ValueError("Debes indicar --script o --audio.")

    validation = validate_package(package)
    if not validation.is_valid:
        print(json.dumps({"errors": validation.errors}, ensure_ascii=False, indent=2), file=sys.stderr)
        return 1

    outputs = export_package(package, args.out)
    artifact = assemble_video(
        package=package,
        out_dir=args.out,
        tts_provider=args.tts,
        visual_provider=args.visuals,
        voice=args.voice,
        music_path=args.music,
        scene_audio_paths=scene_wavs,
        burn_subtitles=args.burn_subs,
        subtitle_style=args.sub_style,
    )
    thumb_path = None
    if args.thumbnail:
        t_path, _spec = render_thumbnail(
            package=package,
            out_dir=args.out,
            provider=args.visuals,
            headline=args.headline,
        )
        thumb_path = str(t_path)

    print(
        json.dumps(
            {
                "files": {k: str(v) for k, v in outputs.items()},
                "video_path": str(artifact.video_path),
                "srt_path": str(artifact.srt_path),
                "ass_path": str(artifact.ass_path),
                "thumbnail_path": thumb_path,
                "total_rendered_sec": round(sum(artifact.durations), 2),
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


def _cmd_thumbnail(args: argparse.Namespace) -> int:
    raw = json.loads(Path(args.package).read_text(encoding="utf-8"))
    package = ProductionPackage.from_dict(raw)
    out_png, spec = render_thumbnail(
        package=package,
        out_dir=args.out,
        provider=args.visuals,
        headline=args.headline,
    )
    print(
        json.dumps(
            {
                "thumbnail_path": str(out_png),
                "headline": spec.headline,
                "image_prompt": spec.image_prompt,
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


def _cmd_ui(args: argparse.Namespace) -> int:
    run_server(host=args.host, port=args.port, output_root=args.out)
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="imperio", description="Suite abierta de producción audiovisual.")
    sub = parser.add_subparsers(dest="command", required=True)

    p_plan = sub.add_parser("plan", help="Genera Biblia de Estilo, Tabla Markdown y Payload JSON.")
    p_plan.add_argument("--script", default=None, help="Ruta al archivo de texto con el guion.")
    p_plan.add_argument("--audio", default=None, help="Ruta a archivo de audio (.mp3/.wav) para transcribir.")
    p_plan.add_argument("--stt", default="auto", choices=["auto", "ffmpeg_whisper", "faster_whisper", "openai", "fallback"])
    p_plan.add_argument("--lang", default="es", help="Idioma para STT.")
    p_plan.add_argument("--format", default="16:9", choices=["16:9", "9:16"])
    p_plan.add_argument("--mode", default="auto", choices=["auto", "deterministic", "llm"])
    p_plan.add_argument("--style", default=None, help="Override opcional del Style Lock.")
    p_plan.add_argument("--out", default="output", help="Carpeta de salida.")
    p_plan.set_defaults(func=_cmd_plan)

    p_val = sub.add_parser("validate", help="Valida continuidad y esquema de un package.json.")
    p_val.add_argument("--package", required=True, help="Ruta a package.json.")
    p_val.set_defaults(func=_cmd_validate)

    p_render = sub.add_parser("render", help="Renderiza audio, imágenes y MP4 desde package.json.")
    p_render.add_argument("--package", required=True, help="Ruta a package.json.")
    p_render.add_argument("--tts", default="edge", choices=["edge", "elevenlabs", "piper", "openai", "mock"])
    p_render.add_argument("--visuals", default="auto", choices=["auto", "pollinations", "together", "fal", "gemini", "procedural", "comfyui", "openai"])
    p_render.add_argument("--voice", default=None, help="ID de voz TTS.")
    p_render.add_argument("--music", default=None, help="Archivo de música de fondo opcional.")
    p_render.add_argument("--burn-subs", action="store_true", help="Quema subtítulos ASS en el MP4.")
    p_render.add_argument("--sub-style", default="bold_yellow", choices=["bold_yellow", "clean", "minimal"])
    p_render.add_argument("--thumbnail", action="store_true", help="Genera miniatura 1280x720.")
    p_render.add_argument("--headline", default=None, help="Texto corto de miniatura.")
    p_render.add_argument("--out", default="output", help="Carpeta de salida.")
    p_render.set_defaults(func=_cmd_render)

    p_build = sub.add_parser("build", help="Ejecuta plan + render completo en un solo paso.")
    p_build.add_argument("--script", default=None, help="Ruta al archivo de texto con el guion.")
    p_build.add_argument("--audio", default=None, help="Ruta a audio (.mp3/.wav) para usar tu propia voz.")
    p_build.add_argument("--stt", default="auto", choices=["auto", "ffmpeg_whisper", "faster_whisper", "openai", "fallback"])
    p_build.add_argument("--lang", default="es", help="Idioma para STT.")
    p_build.add_argument("--format", default="16:9", choices=["16:9", "9:16"])
    p_build.add_argument("--mode", default="auto", choices=["auto", "deterministic", "llm"])
    p_build.add_argument("--style", default=None, help="Override opcional del Style Lock.")
    p_build.add_argument("--tts", default="edge", choices=["edge", "elevenlabs", "piper", "openai", "mock"])
    p_build.add_argument("--visuals", default="auto", choices=["auto", "pollinations", "together", "fal", "gemini", "procedural", "comfyui", "openai"])
    p_build.add_argument("--voice", default=None, help="ID de voz TTS.")
    p_build.add_argument("--music", default=None, help="Archivo de música de fondo opcional.")
    p_build.add_argument("--burn-subs", action="store_true", help="Quema subtítulos ASS en el MP4.")
    p_build.add_argument("--sub-style", default="bold_yellow", choices=["bold_yellow", "clean", "minimal"])
    p_build.add_argument("--thumbnail", action="store_true", help="Genera miniatura 1280x720.")
    p_build.add_argument("--headline", default=None, help="Texto corto de miniatura.")
    p_build.add_argument("--out", default="output", help="Carpeta de salida.")
    p_build.set_defaults(func=_cmd_build)

    p_thumb = sub.add_parser("thumbnail", help="Genera una miniatura 1280x720 desde package.json.")
    p_thumb.add_argument("--package", required=True, help="Ruta a package.json.")
    p_thumb.add_argument("--visuals", default="auto", choices=["auto", "pollinations", "together", "fal", "gemini", "procedural", "comfyui", "openai"])
    p_thumb.add_argument("--headline", default=None, help="Título corto en miniatura.")
    p_thumb.add_argument("--out", default="output", help="Carpeta de salida.")
    p_thumb.set_defaults(func=_cmd_thumbnail)

    p_ui = sub.add_parser("ui", help="Inicia la interfaz Web Studio local en el navegador.")
    p_ui.add_argument("--host", default="127.0.0.1")
    p_ui.add_argument("--port", type=int, default=8765)
    p_ui.add_argument("--out", default="output", help="Carpeta raíz de trabajos.")
    p_ui.set_defaults(func=_cmd_ui)

    return parser


def main(argv: list[str] | None = None) -> int:
    load_dotenv()
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args))
