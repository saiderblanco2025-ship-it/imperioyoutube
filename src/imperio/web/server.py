"""Servidor HTTP local (stdlib) para operar toda la Suite ImperioYouTube desde navegador."""

from __future__ import annotations

import base64
import json
import mimetypes
import os
import re
import shutil
import time
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, unquote, urlparse

from ..agente_engine import read_channel_for_agente
from ..assembler import assemble_video
from ..audio_input import build_package_from_audio
from ..batch_runner import BatchManager
from ..billing import BillingLedger, estimate_job_cost
from ..branding_engine import generate_channel_branding
from ..db import ImperioDB
from ..director import create_production_package, expand_long_script
from ..ebook_engine import EbookLibrary, list_presets_with_covers
from ..env_loader import load_dotenv
from ..exporters import export_package, render_markdown_report
from ..job_queue import JobQueueManager
from ..miniatura_engine import MiniaturaManager
from ..music_engine import MUSIC_CATEGORIES, MusicStyleStore, produce_music_video, synthesize_music_wav
from ..replica_engine import analyze_channel_for_replica
from ..rodri_engine import RodriManager
from ..single_studio import SingleVideoManager
from ..styles_catalog import ChannelStore, NICHE_IDEAS_CATALOG, VOICE_CATALOG, render_style_preview_svg
from ..suite_tools import (
    run_agente_pro,
    run_ebook_pro,
    run_music_pro,
    run_replica_pro,
    run_rodri_pro,
)
from ..thumbnail import render_thumbnail
from ..validator import validate_package
from ..video_ai import generate_heygen_avatar_video

STATIC_DIR = Path(__file__).resolve().parent / "static"
SAFE_NAME_RE = re.compile(r"^[A-Za-z0-9._-]+$")


def _new_job_id(prefix: str = "job") -> str:
    return f"{prefix}_{int(time.time() * 1000)}"


def _job_urls(job_id: str, has_video: bool, has_thumb: bool) -> dict[str, str]:
    urls = {
        "report": f"/files/{job_id}/report.md",
        "package": f"/files/{job_id}/package.json",
        "automation_payload": f"/files/{job_id}/automation_payload.json",
        "subtitles_srt": f"/files/{job_id}/subtitles.srt",
    }
    if has_video:
        urls["video"] = f"/files/{job_id}/final.mp4"
        urls["subtitles_ass"] = f"/files/{job_id}/subtitles.ass"
    if has_thumb:
        urls["thumbnail"] = f"/files/{job_id}/thumbnail.png"
    return urls


def create_handler(output_root: Path, env_path: Path | None = None):
    output_root = output_root.resolve()
    env_override = os.getenv("IMPERIO_ENV_FILE", "").strip()
    resolved_env_path = (
        env_path
        if env_path is not None
        else (Path(env_override) if env_override else (output_root.parent / ".env"))
    ).resolve()
    load_dotenv(resolved_env_path)
    output_root.mkdir(parents=True, exist_ok=True)

    SECRET_PROVIDER_KEYS = (
        "DEEPINFRA_API_KEY",
        "FAL_KEY",
        "EVOLINK_API_KEY",
        "DEEPGRAM_API_KEY",
        "ELEVENLABS_API_KEY",
        "DUBVOICE_API_KEY",
        "AI33_API_KEY",
        "KIE_API_KEY",
        "HEYGEN_API_KEY",
        "GEMINI_API_KEY",
        "OPENROUTER_API_KEY",
        "OPENAI_API_KEY",
        "TOGETHER_API_KEY",
        "YOUTUBE_API_KEY",
        "PEXELS_API_KEY",
        "PIXABAY_API_KEY",
        "IMPERIO_IMAGE_API_KEY",
        "IMPERIO_LLM_API_KEY",
    )
    PREF_PROVIDER_KEYS = (
        "IMPERIO_TTS_PROVIDER",
        "IMPERIO_TTS_VOICE",
        "IMPERIO_VISUAL_PROVIDER",
        "IMPERIO_LLM_BASE_URL",
        "IMPERIO_LLM_MODEL",
        "ELEVENLABS_VOICE_ID",
        "IMPERIO_EVOLINK_IMAGE_MODEL",
        "IMPERIO_EVOLINK_MUSIC_MODEL",
        "IMPERIO_KIE_MODEL",
        "IMPERIO_HEYGEN_AVATAR_ID",
        "IMPERIO_DUBVOICE_SPEAKER",
        "IMPERIO_AI33_URL",
    )
    ALLOWED_PROVIDER_KEYS = set(SECRET_PROVIDER_KEYS) | set(PREF_PROVIDER_KEYS)

    def _mask_secret(val: str) -> str:
        if not val:
            return ""
        if len(val) <= 8:
            return "*" * len(val)
        return f"{val[:4]}...{val[-4:]}"

    def _provider_status_payload() -> dict[str, Any]:
        secrets: dict[str, dict[str, Any]] = {}
        for key in SECRET_PROVIDER_KEYS:
            val = os.getenv(key, "").strip()
            secrets[key] = {"configured": bool(val), "masked": _mask_secret(val)}
        prefs = {key: os.getenv(key, "").strip() for key in PREF_PROVIDER_KEYS}
        missing_core = [
            name
            for name, k in (
                ("DeepInfra", "DEEPINFRA_API_KEY"),
                ("Deepgram", "DEEPGRAM_API_KEY"),
                ("Evolink", "EVOLINK_API_KEY"),
                ("DubVoice", "DUBVOICE_API_KEY"),
                ("Fal.ai", "FAL_KEY"),
                ("ElevenLabs", "ELEVENLABS_API_KEY"),
                ("Kie.ai", "KIE_API_KEY"),
                ("HeyGen", "HEYGEN_API_KEY"),
            )
            if not secrets[k]["configured"]
        ]
        return {
            "env_file": str(resolved_env_path),
            "secrets": secrets,
            "preferences": prefs,
            "missing_suite_keys": missing_core,
            "active_llm": (
                "deepinfra" if os.getenv("DEEPINFRA_API_KEY") else
                "gemini" if os.getenv("GEMINI_API_KEY") else
                "openrouter" if os.getenv("OPENROUTER_API_KEY") else
                "openai" if os.getenv("OPENAI_API_KEY") else
                "custom_or_local" if os.getenv("IMPERIO_LLM_BASE_URL") else
                "deterministic_local"
            ),
        }

    def _upsert_env_file(updates: dict[str, str]) -> None:
        existing_lines: list[str] = []
        if resolved_env_path.exists():
            existing_lines = resolved_env_path.read_text(encoding="utf-8").splitlines()
        remaining = dict(updates)
        new_lines: list[str] = []
        for line in existing_lines:
            stripped = line.strip()
            matched_key = None
            for key in list(remaining.keys()):
                if stripped.startswith(f"{key}=") or stripped.startswith(f"# {key}="):
                    matched_key = key
                    break
            if matched_key is not None:
                new_lines.append(f"{matched_key}={remaining.pop(matched_key)}")
            else:
                new_lines.append(line)
        for key, val in remaining.items():
            new_lines.append(f"{key}={val}")
        resolved_env_path.parent.mkdir(parents=True, exist_ok=True)
        resolved_env_path.write_text("\n".join(new_lines) + "\n", encoding="utf-8")
    db = ImperioDB(output_root / "_imperio.db")
    ledger = BillingLedger(db)
    queue = JobQueueManager(db, output_root, max_workers=4)
    channel_store = ChannelStore(output_root / "_channels.json")
    music_store = MusicStyleStore(output_root / "_music_styles.json")
    ebook_lib = EbookLibrary(output_root)
    miniatura_mgr = MiniaturaManager(output_root)
    batch_manager = BatchManager(
        output_root,
        db=db,
        ledger=ledger,
        queue=queue,
        music_store=music_store,
    )
    single_manager = SingleVideoManager(
        output_root,
        ledger=ledger,
        queue=queue,
        music_store=music_store,
    )
    rodri_manager = RodriManager(output_root)

    def _job_branding(job_id: str, payload: dict[str, Any], on_progress: Any) -> dict[str, Any]:
        on_progress(25)
        res = generate_channel_branding(
            channel_name=str(payload.get("channel_name", "Tu Imperio")),
            topic=str(payload.get("topic", "historias y tecnología")),
            out_dir=output_root / job_id,
            show_safe_guides=bool(payload.get("show_safe_guides", True)),
        )
        on_progress(100)
        return res

    queue.register_handler("branding", _job_branding)

    class ImperioHandler(BaseHTTPRequestHandler):
        server_version = "ImperioSuite/2.1"

        def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
            return

        def _send_json(self, status: int, payload: dict[str, Any]) -> None:
            raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(raw)

        def _read_json(self) -> dict[str, Any]:
            length = int(self.headers.get("Content-Length", "0"))
            raw = self.rfile.read(length) if length > 0 else b"{}"
            return json.loads(raw.decode("utf-8"))

        def _serve_file(
            self,
            file_path: Path,
            force_download: bool = False,
            download_name: str | None = None,
        ) -> None:
            if not file_path.exists() or not file_path.is_file():
                self._send_json(HTTPStatus.NOT_FOUND, {"error": "Archivo no encontrado."})
                return
            mime, _ = mimetypes.guess_type(str(file_path))
            if file_path.suffix.lower() == ".svg":
                mime = "image/svg+xml"
            content_type = mime or "application/octet-stream"
            total = file_path.stat().st_size
            range_header = self.headers.get("Range")
            chunk_bytes = 1024 * 1024  # 1 MB streaming buffer para videos largos

            def _send_dl_headers() -> None:
                if force_download:
                    raw_name = (download_name or file_path.name).replace('"', "").replace("\r", "").replace("\n", "")
                    safe_dl = re.sub(r"[^A-Za-z0-9._ -]+", "_", raw_name).strip() or file_path.name
                    self.send_header("Content-Disposition", f'attachment; filename="{safe_dl}"')
                    self.send_header("X-Content-Type-Options", "nosniff")

            if range_header and range_header.startswith("bytes=") and total > 0:
                spec = range_header.split("=", 1)[1].split(",", 1)[0]
                start_str, _, end_str = spec.partition("-")
                start = int(start_str) if start_str else 0
                end = int(end_str) if end_str else total - 1
                end = min(end, total - 1)
                if start > end or start < 0:
                    self.send_response(HTTPStatus.REQUESTED_RANGE_NOT_SATISFIABLE)
                    self.end_headers()
                    return
                remaining = end - start + 1
                self.send_response(HTTPStatus.PARTIAL_CONTENT)
                self.send_header("Content-Type", content_type)
                self.send_header("Accept-Ranges", "bytes")
                self.send_header("Content-Range", f"bytes {start}-{end}/{total}")
                self.send_header("Content-Length", str(remaining))
                _send_dl_headers()
                self.end_headers()
                with file_path.open("rb") as fh:
                    fh.seek(start)
                    while remaining > 0:
                        buf = fh.read(min(chunk_bytes, remaining))
                        if not buf:
                            break
                        self.wfile.write(buf)
                        remaining -= len(buf)
                return

            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", content_type)
            self.send_header("Accept-Ranges", "bytes")
            self.send_header("Content-Length", str(total))
            _send_dl_headers()
            self.end_headers()
            with file_path.open("rb") as fh:
                while True:
                    buf = fh.read(chunk_bytes)
                    if not buf:
                        break
                    self.wfile.write(buf)

        def do_GET(self) -> None:  # noqa: N802
            parsed = urlparse(self.path)
            path = unquote(parsed.path)

            if path in (
                "/",
                "/index.html",
                "/SuitePreview",
                "/ImperioProPreview",
                "/RodriProPreview",
                "/ReplicaProPreview",
                "/AgenteProPreview",
                "/MusicProPreview",
                "/EbookProPreview",
                "/MiniaturaProPreview",
                "/BrandingPreview",
            ):
                self._serve_file(STATIC_DIR / "index.html")
                return

            if path == "/manifest.json":
                self._serve_file(STATIC_DIR / "manifest.json")
                return

            if path == "/sw.js":
                self._serve_file(STATIC_DIR / "sw.js")
                return

            if path == "/api/health":
                self._send_json(
                    HTTPStatus.OK,
                    {
                        "ok": True,
                        "ffmpeg": shutil.which("ffmpeg") is not None,
                        "output_root": str(output_root),
                    },
                )
                return

            if path == "/api/imperio/channels":
                self._send_json(HTTPStatus.OK, {"channels": channel_store.list_channels()})
                return

            if path == "/api/imperio/niches":
                self._send_json(HTTPStatus.OK, {"niches": NICHE_IDEAS_CATALOG, "voices": VOICE_CATALOG})
                return

            if path.startswith("/api/imperio/style-preview/"):
                raw_name = path[len("/api/imperio/style-preview/") :].strip("/")
                style_id = raw_name.rsplit(".", 1)[0] if "." in raw_name else raw_name
                jpg_file = STATIC_DIR / "previews" / f"{style_id}.jpg"
                if jpg_file.exists():
                    self._serve_file(jpg_file)
                    return
                preset = channel_store.get_channel(style_id)
                svg = render_style_preview_svg(preset).encode("utf-8")
                self.send_response(HTTPStatus.OK)
                self.send_header("Content-Type", "image/svg+xml; charset=utf-8")
                self.send_header("Content-Length", str(len(svg)))
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(svg)
                return

            if path == "/api/imperio/tts-sample":
                qs = parse_qs(parsed.query)
                voice_id = qs.get("voice", ["es-ES-AlvaroNeural"])[0]
                provider = qs.get("provider", ["edge"])[0]
                sample_dir = output_root / "_tts_samples"
                safe_vid = re.sub(r"[^A-Za-z0-9._-]+", "_", voice_id)
                sample_wav = sample_dir / f"{provider}_{safe_vid}.wav"
                if not sample_wav.exists():
                    from ..models import Scene
                    from ..tts import synthesize_scene_audio

                    sample_dir.mkdir(parents=True, exist_ok=True)
                    sample_scene = Scene(
                        scene_id=1,
                        duration_sec=3.0,
                        narration_text="Hola, así sonará la narración profesional de tu video con Imperio Pro.",
                        image_prompt="clean studio voice preview",
                        camera_motion="static",
                        transition="cut",
                        sfx="soft tone",
                    )
                    sub_dir = sample_dir / f"tmp_{safe_vid}"
                    sub_dir.mkdir(parents=True, exist_ok=True)
                    out_w, _ = synthesize_scene_audio(sample_scene, sub_dir, provider=provider, voice=voice_id)
                    sample_wav.write_bytes(out_w.read_bytes())
                self._serve_file(sample_wav)
                return

            if path.startswith("/api/imperio/single/"):
                job_id = path[len("/api/imperio/single/") :].strip("/")
                if not SAFE_NAME_RE.match(job_id):
                    self._send_json(HTTPStatus.BAD_REQUEST, {"error": "job_id inválido."})
                    return
                data = single_manager.get_state(job_id)
                if data is None:
                    self._send_json(HTTPStatus.NOT_FOUND, {"error": "Proyecto individual no encontrado."})
                    return
                self._send_json(HTTPStatus.OK, data)
                return

            if path == "/api/music/styles":
                self._send_json(
                    HTTPStatus.OK,
                    {"categories": MUSIC_CATEGORIES, "styles": music_store.list_styles()},
                )
                return

            if path == "/api/ebook/presets":
                self._send_json(
                    HTTPStatus.OK,
                    {"presets": list_presets_with_covers(output_root)},
                )
                return

            if path == "/api/ebook/list":
                self._send_json(HTTPStatus.OK, {"ebooks": ebook_lib.list_ebooks()})
                return

            if path == "/api/miniatura/state":
                self._send_json(
                    HTTPStatus.OK,
                    {
                        "sample_channels": miniatura_mgr.list_sample_channels(),
                        "formats": miniatura_mgr.list_formats(),
                        "gallery": miniatura_mgr.list_gallery(),
                    },
                )
                return

            if path == "/api/music/preview":
                qs = parse_qs(parsed.query)
                style_id = qs.get("style", ["lofi-hip-hop"])[0]
                style = music_store.get_style(style_id)
                preview_dir = output_root / "_music_previews"
                preview_wav = preview_dir / f"{style.id}.wav"
                if not preview_wav.exists():
                    synthesize_music_wav(style, 5, preview_wav)
                self._serve_file(preview_wav)
                return

            if path.startswith("/api/rodri/run/"):
                run_id = path[len("/api/rodri/run/") :].strip("/")
                if not SAFE_NAME_RE.match(run_id):
                    self._send_json(HTTPStatus.BAD_REQUEST, {"error": "run_id inválido."})
                    return
                data = rodri_manager.get_run(run_id)
                if data is None:
                    self._send_json(HTTPStatus.NOT_FOUND, {"error": "Búsqueda no encontrada."})
                    return
                self._send_json(HTTPStatus.OK, data)
                return

            if path == "/api/imperio/batches":
                self._send_json(HTTPStatus.OK, {"batches": batch_manager.list_batches()})
                return

            if path.startswith("/api/imperio/batch/"):
                batch_id = path[len("/api/imperio/batch/") :].strip("/")
                if not SAFE_NAME_RE.match(batch_id):
                    self._send_json(HTTPStatus.BAD_REQUEST, {"error": "batch_id inválido."})
                    return
                data = batch_manager.get_batch(batch_id)
                if data is None:
                    self._send_json(HTTPStatus.NOT_FOUND, {"error": "Tanda no encontrada."})
                    return
                self._send_json(HTTPStatus.OK, data)
                return

            if path == "/api/billing/summary":
                self._send_json(HTTPStatus.OK, ledger.get_summary())
                return

            if path == "/api/config/providers":
                self._send_json(HTTPStatus.OK, _provider_status_payload())
                return

            if path == "/api/library":
                self._send_json(HTTPStatus.OK, {"assets": queue.list_library_assets(), "ttl_days": 7})
                return

            if path == "/api/jobs/queue":
                self._send_json(HTTPStatus.OK, {"jobs": queue.list_jobs()})
                return

            if path.startswith("/api/jobs/"):
                qid = path[len("/api/jobs/") :].strip("/")
                if SAFE_NAME_RE.match(qid):
                    qjob = queue.get_job(qid)
                    if qjob is not None:
                        self._send_json(HTTPStatus.OK, qjob)
                        return

            if path == "/api/jobs":
                jobs: list[dict[str, Any]] = []
                for entry in sorted(output_root.iterdir(), reverse=True):
                    if not entry.is_dir():
                        continue
                    pkg_file = entry / "package.json"
                    if not pkg_file.exists():
                        continue
                    pkg_data = json.loads(pkg_file.read_text(encoding="utf-8"))
                    jobs.append(
                        {
                            "job_id": entry.name,
                            "format": pkg_data.get("format", "16:9"),
                            "niche": pkg_data.get("niche", "general"),
                            "scenes_count": len(pkg_data.get("scenes", [])),
                            "has_video": (entry / "final.mp4").exists(),
                            "has_thumbnail": (entry / "thumbnail.png").exists(),
                            "urls": _job_urls(
                                entry.name,
                                (entry / "final.mp4").exists(),
                                (entry / "thumbnail.png").exists(),
                            ),
                        }
                    )
                self._send_json(HTTPStatus.OK, {"jobs": jobs[:25]})
                return

            if path.startswith("/files/"):
                parts = [p for p in path[len("/files/") :].split("/") if p]
                if len(parts) not in (2, 3) or not all(SAFE_NAME_RE.match(p) for p in parts):
                    self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Ruta inválida."})
                    return
                if len(parts) == 3 and parts[1] not in ("images", "audio", "thumbs"):
                    self._send_json(HTTPStatus.FORBIDDEN, {"error": "Subcarpeta no permitida."})
                    return
                candidate = output_root.joinpath(*parts).resolve()
                if output_root not in candidate.parents:
                    self._send_json(HTTPStatus.FORBIDDEN, {"error": "Acceso denegado."})
                    return
                qs = parse_qs(parsed.query)
                force_dl = qs.get("download", ["0"])[0].lower() in ("1", "true", "yes")
                dl_name = qs.get("name", [candidate.name])[0]
                self._serve_file(candidate, force_download=force_dl, download_name=dl_name)
                return

            self._send_json(HTTPStatus.NOT_FOUND, {"error": "Ruta no encontrada."})

        def do_POST(self) -> None:  # noqa: N802
            path = urlparse(self.path).path
            try:
                body = self._read_json()
                if path.startswith("/api/imperio/batch/") and path.endswith("/stop"):
                    batch_id = path[len("/api/imperio/batch/") : -len("/stop")].strip("/")
                    stopped = batch_manager.stop_batch(batch_id)
                    if not stopped:
                        self._send_json(HTTPStatus.NOT_FOUND, {"error": "Tanda no encontrada."})
                        return
                    self._send_json(HTTPStatus.OK, {"stopped": True, "batch_id": batch_id})
                    return

                routes = {
                    "/api/plan": self._handle_plan,
                    "/api/build": self._handle_build,
                    "/api/build-audio": self._handle_build_audio,
                    "/api/imperio/channels": self._handle_create_channel,
                    "/api/imperio/channels/delete": self._handle_delete_channel,
                    "/api/imperio/generate-script": self._handle_generate_script,
                    "/api/imperio/batch": self._handle_start_batch,
                    "/api/imperio/single/audio": self._handle_single_audio,
                    "/api/imperio/single/images": self._handle_single_images,
                    "/api/imperio/single/assemble": self._handle_single_assemble,
                    "/api/imperio/heygen": self._handle_heygen_avatar,
                    "/api/rodri/run": self._handle_rodri_run,
                    "/api/rodri": self._handle_rodri,
                    "/api/replica/analyze": self._handle_replica_analyze,
                    "/api/replica": self._handle_replica,
                    "/api/agente/read": self._handle_agente_read,
                    "/api/agente": self._handle_agente,
                    "/api/music/styles": self._handle_music_create_style,
                    "/api/music/produce": self._handle_music_produce,
                    "/api/music": self._handle_music,
                    "/api/ebook/build": self._handle_ebook_build,
                    "/api/ebook": self._handle_ebook,
                    "/api/miniatura/load-channel": self._handle_miniatura_load_channel,
                    "/api/miniatura/save-format": self._handle_miniatura_save_format,
                    "/api/miniatura/generate": self._handle_miniatura_generate,
                    "/api/branding/generate": self._handle_branding_generate,
                    "/api/billing/estimate": self._handle_billing_estimate,
                    "/api/billing/topup": self._handle_billing_topup,
                    "/api/config/providers": self._handle_save_providers,
                    "/api/jobs/enqueue": self._handle_jobs_enqueue,
                    "/api/jobs/cleanup": self._handle_jobs_cleanup,
                    "/api/thumbnail": self._handle_thumbnail,
                }
                handler = routes.get(path)
                if handler is None:
                    self._send_json(HTTPStatus.NOT_FOUND, {"error": "Endpoint no encontrado."})
                    return
                handler(body)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})

        def _handle_create_channel(self, body: dict[str, Any]) -> None:
            name = str(body.get("name", "")).strip()
            style_lock = str(body.get("style_lock", "")).strip()
            if not name or not style_lock:
                raise ValueError("El nombre y el Style Lock son obligatorios.")
            created = channel_store.create_channel(
                name=name,
                style_lock=style_lock,
                voice_id=str(body.get("voice_id", "es-ES-AlvaroNeural")),
                voice_label=str(body.get("voice_label", "Narrador")),
                seconds_per_scene=int(body.get("seconds_per_scene", 5)),
                has_character=bool(body.get("has_character", False)),
                character_hint=str(body.get("character_hint", "")),
            )
            self._send_json(HTTPStatus.OK, {"channel": created, "channels": channel_store.list_channels()})

        def _handle_single_audio(self, body: dict[str, Any]) -> None:
            script = str(body.get("script", "")).strip()
            audio_b64 = body.get("audio_base64") or None
            if not script and not audio_b64:
                raise ValueError("Pega tu guion o sube un archivo de audio primero.")
            style_id = str(body.get("style_id") or "")
            preset = channel_store.get_channel(style_id) if style_id else None
            style_lock = str(body.get("style_lock") or (preset.style_lock if preset else ""))
            st = single_manager.start_audio_step(
                script=script,
                title=str(body.get("title") or "Video ImperioPro"),
                video_format=str(body.get("format", "16:9")),
                tts_provider=str(body.get("tts", "edge")),
                voice_id=str(body.get("voice") or (preset.voice_id if preset else "es-ES-AlvaroNeural")),
                speed=float(body.get("speed") or 1.0),
                seconds_per_scene=int(body.get("seconds_per_scene") or 5),
                style_id=style_id,
                style_lock=style_lock,
                character_sheet=str(body.get("character_sheet") or (preset.character_hint if preset else "")),
                mode=str(body.get("mode", "auto")),
                audio_base64=audio_b64,
                audio_filename=str(body.get("filename", "input.wav")),
            )
            self._send_json(HTTPStatus.OK, st)

        def _handle_single_images(self, body: dict[str, Any]) -> None:
            job_id = str(body.get("job_id", "")).strip()
            if not job_id:
                raise ValueError("Falta job_id del Paso 1.")
            style_id = str(body.get("style_id") or "")
            preset = channel_store.get_channel(style_id) if style_id else None
            style_lock = str(body.get("style_lock") or (preset.style_lock if preset else ""))
            scene_id_raw = body.get("scene_id")
            st = single_manager.start_images_step(
                job_id=job_id,
                style_id=style_id,
                style_lock=style_lock,
                character_sheet=str(body.get("character_sheet") or ""),
                video_format=str(body.get("format", "16:9")),
                visual_provider=str(body.get("visuals", "auto")),
                scene_id=int(scene_id_raw) if scene_id_raw is not None else None,
            )
            self._send_json(HTTPStatus.OK, st)

        def _handle_single_assemble(self, body: dict[str, Any]) -> None:
            job_id = str(body.get("job_id", "")).strip()
            if not job_id:
                raise ValueError("Falta job_id del proyecto.")
            st = single_manager.start_assemble_step(
                job_id=job_id,
                animate_hook_only=bool(body.get("animate_hook_only", True)),
                bg_music_style=str(body.get("bg_music_style", "auto")),
                burn_subtitles=bool(body.get("burn_subtitles", True)),
                generate_thumbnail=bool(body.get("generate_thumbnail", True)),
                title=str(body.get("title", "")),
            )
            self._send_json(HTTPStatus.OK, st)

        def _handle_heygen_avatar(self, body: dict[str, Any]) -> None:
            script = str(body.get("script", "")).strip()
            if not script:
                raise ValueError("Escribe el guion que hablará el avatar HeyGen.")
            job_id = _new_job_id("heygen")
            job_dir = output_root / job_id
            res = generate_heygen_avatar_video(
                script=script,
                out_mp4=job_dir / "final.mp4",
                video_format=str(body.get("format", "16:9")),
                avatar_id=str(body.get("avatar_id", "")),
                voice_id=str(body.get("voice_id", "")),
            )
            video_url = f"/files/{job_id}/final.mp4"
            queue.register_assets_from_result(job_id, "imperio", {"urls": {"video": video_url}})
            self._send_json(HTTPStatus.OK, {**res, "job_id": job_id, "video_url": video_url})

        def _handle_delete_channel(self, body: dict[str, Any]) -> None:
            cid = str(body.get("id", "")).strip()
            deleted = channel_store.delete_channel(cid)
            self._send_json(HTTPStatus.OK, {"deleted": deleted, "channels": channel_store.list_channels()})

        def _handle_start_batch(self, body: dict[str, Any]) -> None:
            channel_id = str(body.get("channel_id", "vector-financiero-minimalista"))
            preset = channel_store.get_channel(channel_id)
            items = body.get("items", [])
            state = batch_manager.start_batch(
                items=items,
                channel_id=preset.id,
                channel_name=preset.name,
                style_lock=str(body.get("style_override") or preset.style_lock),
                voice_id=str(body.get("voice") or preset.voice_id),
                seconds_per_scene=int(body.get("seconds_per_scene") or preset.seconds_per_scene),
                video_format=str(body.get("format", "16:9")),
                tts_provider=str(body.get("tts", "edge")),
                visual_provider=str(body.get("visuals", "procedural")),
                burn_subtitles=bool(body.get("burn_subtitles", True)),
                generate_thumbnail=bool(body.get("generate_thumbnail", True)),
                director_mode=str(body.get("mode", "auto")),
                target_minutes=int(body.get("target_minutes") or 20),
                auto_expand_script=bool(body.get("auto_expand_script", False)),
                animate_hook_only=bool(body.get("animate_hook_only", False)),
                bg_music_style=str(body.get("bg_music_style") or "auto"),
            )
            self._send_json(HTTPStatus.OK, state.to_dict())

        def _handle_generate_script(self, body: dict[str, Any]) -> None:
            topic = str(body.get("topic", "")).strip()
            if not topic:
                raise ValueError("Escribe un tema o título para redactar el guion.")
            target_minutes = int(body.get("target_minutes", 20) or 20)
            language = str(body.get("language", "es")).strip() or "es"
            style_hint = str(body.get("style_hint", "")).strip()
            mode = str(body.get("mode", "auto")).strip() or "auto"
            res = expand_long_script(
                topic=topic,
                target_minutes=target_minutes,
                language=language,
                style_hint=style_hint,
                mode=mode,
            )
            self._send_json(HTTPStatus.OK, res)

        def _handle_plan(self, body: dict[str, Any]) -> None:
            script = str(body.get("script", "")).strip()
            if not script:
                raise ValueError("El campo 'script' es obligatorio.")
            video_format = str(body.get("format", "16:9"))
            mode = str(body.get("mode", "auto"))
            style_override = body.get("style") or None
            seconds_per_scene = int(body.get("seconds_per_scene") or 4)

            job_id = _new_job_id("imperio")
            job_dir = output_root / job_id
            package = create_production_package(
                script=script,
                video_format=video_format,
                mode=mode,
                style_override=style_override,
                seconds_per_scene=seconds_per_scene,
            )
            validation = validate_package(package)
            export_package(package, job_dir)
            self._send_json(
                HTTPStatus.OK,
                {
                    "job_id": job_id,
                    "valid": validation.is_valid,
                    "continuity_exact": validation.continuity_exact,
                    "warnings": validation.warnings,
                    "errors": validation.errors,
                    "package": package.to_dict(),
                    "automation_payload": package.to_automation_payload(),
                    "report_md": render_markdown_report(package),
                    "urls": _job_urls(job_id, has_video=False, has_thumb=False),
                },
            )

        def _handle_build(self, body: dict[str, Any]) -> None:
            script = str(body.get("script", "")).strip()
            if not script:
                raise ValueError("El campo 'script' es obligatorio.")
            video_format = str(body.get("format", "16:9"))
            mode = str(body.get("mode", "auto"))
            style_override = body.get("style") or None
            seconds_per_scene = int(body.get("seconds_per_scene") or 4)
            tts_provider = str(body.get("tts", "edge"))
            voice = body.get("voice") or None
            visuals = str(body.get("visuals", "procedural"))
            burn_subs = bool(body.get("burn_subtitles", True))
            sub_style = str(body.get("subtitle_style", "bold_yellow"))
            gen_thumb = bool(body.get("generate_thumbnail", True))
            headline = body.get("headline") or None

            job_id = _new_job_id("imperio")
            job_dir = output_root / job_id
            package = create_production_package(
                script=script,
                video_format=video_format,
                mode=mode,
                style_override=style_override,
                seconds_per_scene=seconds_per_scene,
            )
            validation = validate_package(package)
            if not validation.is_valid:
                raise ValueError("; ".join(validation.errors))
            export_package(package, job_dir)

            artifact = assemble_video(
                package=package,
                out_dir=job_dir,
                tts_provider=tts_provider,
                visual_provider=visuals,
                voice=voice,
                burn_subtitles=burn_subs,
                subtitle_style=sub_style,
            )
            thumb_spec = None
            if gen_thumb:
                _thumb_path, spec = render_thumbnail(
                    package=package,
                    out_dir=job_dir,
                    provider=visuals,
                    headline=headline,
                )
                thumb_spec = {"headline": spec.headline, "image_prompt": spec.image_prompt}

            self._send_json(
                HTTPStatus.OK,
                {
                    "job_id": job_id,
                    "valid": validation.is_valid,
                    "continuity_exact": validation.continuity_exact,
                    "total_rendered_sec": round(sum(artifact.durations), 2),
                    "package": package.to_dict(),
                    "automation_payload": package.to_automation_payload(),
                    "report_md": render_markdown_report(package),
                    "thumbnail_spec": thumb_spec,
                    "urls": _job_urls(job_id, has_video=True, has_thumb=gen_thumb),
                },
            )

        def _handle_build_audio(self, body: dict[str, Any]) -> None:
            audio_b64 = str(body.get("audio_base64", "")).strip()
            if not audio_b64:
                raise ValueError("Falta 'audio_base64'.")
            if "," in audio_b64:
                audio_b64 = audio_b64.split(",", 1)[1]
            filename = Path(str(body.get("filename", "input.wav"))).name
            safe_ext = Path(filename).suffix or ".wav"

            job_id = _new_job_id("imperio_audio")
            job_dir = output_root / job_id
            job_dir.mkdir(parents=True, exist_ok=True)
            input_audio = job_dir / f"source_audio{safe_ext}"
            input_audio.write_bytes(base64.b64decode(audio_b64))

            package, scene_wavs, transcription = build_package_from_audio(
                audio_path=input_audio,
                out_audio_dir=job_dir / "audio",
                video_format=str(body.get("format", "16:9")),
                stt_provider=str(body.get("stt", "auto")),
                director_mode=str(body.get("mode", "auto")),
                language=str(body.get("language", "es")),
                fallback_script=body.get("script") or None,
                style_override=body.get("style") or None,
            )
            validation = validate_package(package)
            export_package(package, job_dir)

            plan_only = bool(body.get("plan_only", False))
            has_video = False
            has_thumb = False
            total_rendered = package.total_duration_sec
            thumb_spec = None
            visuals = str(body.get("visuals", "procedural"))

            if not plan_only:
                artifact = assemble_video(
                    package=package,
                    out_dir=job_dir,
                    visual_provider=visuals,
                    scene_audio_paths=scene_wavs,
                    burn_subtitles=bool(body.get("burn_subtitles", True)),
                    subtitle_style=str(body.get("subtitle_style", "bold_yellow")),
                )
                has_video = True
                total_rendered = round(sum(artifact.durations), 2)
                if bool(body.get("generate_thumbnail", True)):
                    _thumb_path, spec = render_thumbnail(
                        package=package,
                        out_dir=job_dir,
                        provider=visuals,
                        headline=body.get("headline") or None,
                    )
                    has_thumb = True
                    thumb_spec = {"headline": spec.headline, "image_prompt": spec.image_prompt}

            self._send_json(
                HTTPStatus.OK,
                {
                    "job_id": job_id,
                    "valid": validation.is_valid,
                    "continuity_exact": validation.continuity_exact,
                    "transcription_provider": transcription.provider_used,
                    "total_rendered_sec": total_rendered,
                    "package": package.to_dict(),
                    "automation_payload": package.to_automation_payload(),
                    "report_md": render_markdown_report(package),
                    "thumbnail_spec": thumb_spec,
                    "urls": _job_urls(job_id, has_video=has_video, has_thumb=has_thumb),
                },
            )

        def _handle_rodri_run(self, body: dict[str, Any]) -> None:
            state = rodri_manager.start_run(
                mode=str(body.get("mode", "recent")),
                query=str(body.get("query", "")),
                live_lookup=bool(body.get("live_lookup", True)),
            )
            self._send_json(HTTPStatus.OK, state.to_dict())

        def _handle_rodri(self, body: dict[str, Any]) -> None:
            result = run_rodri_pro(
                topic=str(body.get("topic", "")),
                language=str(body.get("language", "es")),
                min_rpm_usd=float(body.get("min_rpm", 4.0)),
            )
            self._send_json(HTTPStatus.OK, result)

        def _handle_replica_analyze(self, body: dict[str, Any]) -> None:
            job_id = _new_job_id("replica")
            job_dir = output_root / job_id
            result = analyze_channel_for_replica(
                channel_url=str(body.get("channel_url", "")),
                out_dir=job_dir,
                live_lookup=bool(body.get("live_lookup", False)),
            )
            result["job_id"] = job_id
            self._send_json(HTTPStatus.OK, result)

        def _handle_replica(self, body: dict[str, Any]) -> None:
            result = run_replica_pro(
                channel_ref=str(body.get("channel", "")),
                niche=str(body.get("niche", "")),
                video_count=int(body.get("count", 7)),
            )
            self._send_json(HTTPStatus.OK, result)

        def _handle_agente_read(self, body: dict[str, Any]) -> None:
            result = read_channel_for_agente(
                channel_url=str(body.get("channel_url", "")),
                live_lookup=bool(body.get("live_lookup", False)),
            )
            self._send_json(HTTPStatus.OK, result)

        def _handle_agente(self, body: dict[str, Any]) -> None:
            result = run_agente_pro(
                channel_name=str(body.get("channel", "")),
                summary=str(body.get("summary", "")),
                goal=str(body.get("goal", "crecer_y_monetizar")),
            )
            self._send_json(HTTPStatus.OK, result)

        def _handle_music_create_style(self, body: dict[str, Any]) -> None:
            name = str(body.get("name", "")).strip()
            if not name:
                raise ValueError("El nombre del estilo musical es obligatorio.")
            created = music_store.create_style(
                name=name,
                category=str(body.get("category", MUSIC_CATEGORIES[0])),
                tag=str(body.get("tag", "Custom")),
                source_id=body.get("source_id") or None,
            )
            self._send_json(HTTPStatus.OK, {"style": created, "styles": music_store.list_styles()})

        def _handle_music_produce(self, body: dict[str, Any]) -> None:
            job_id = _new_job_id("music")
            job_dir = output_root / job_id
            style = music_store.get_style(str(body.get("style_id", "lofi-hip-hop")))
            result = produce_music_video(
                style=style,
                visual_style_id=str(body.get("visual_style_id", "cozy-chibi-anime")),
                duration_sec=int(body.get("duration_sec", 15)),
                video_format=str(body.get("format", "16:9")),
                effect=str(body.get("effect", "ninguno")),
                out_dir=job_dir,
            )
            result["job_id"] = job_id
            result["urls"] = {
                "video": f"/files/{job_id}/music_video.mp4",
                "track": f"/files/{job_id}/music_track.wav",
                "cover": f"/files/{job_id}/music_cover.png",
            }
            self._send_json(HTTPStatus.OK, result)

        def _handle_music(self, body: dict[str, Any]) -> None:
            job_id = _new_job_id("music")
            job_dir = output_root / job_id
            result = run_music_pro(
                mood=str(body.get("mood", "lofi")),
                duration_sec=int(body.get("duration_sec", 20)),
                video_format=str(body.get("format", "16:9")),
                out_dir=job_dir,
            )
            result["job_id"] = job_id
            result["urls"] = {
                "video": f"/files/{job_id}/music_video.mp4",
                "track": f"/files/{job_id}/music_track.wav",
                "cover": f"/files/{job_id}/music_cover.png",
            }
            self._send_json(HTTPStatus.OK, result)

        def _handle_ebook_build(self, body: dict[str, Any]) -> None:
            entry = ebook_lib.build_ebook(
                preset_id=body.get("preset_id") or None,
                title=body.get("title") or None,
                audience=body.get("audience") or None,
                price_usd=float(body["price_usd"]) if body.get("price_usd") is not None else None,
            )
            self._send_json(HTTPStatus.OK, entry)

        def _handle_ebook(self, body: dict[str, Any]) -> None:
            job_id = _new_job_id("ebook")
            job_dir = output_root / job_id
            result = run_ebook_pro(
                topic=str(body.get("topic", "")),
                audience=str(body.get("audience", "")),
                price_usd=float(body.get("price_usd", 19)),
                out_dir=job_dir,
            )
            result["job_id"] = job_id
            result["urls"] = {
                "ebook": f"/files/{job_id}/ebook.html",
                "sales_page": f"/files/{job_id}/sales_page.html",
            }
            self._send_json(HTTPStatus.OK, result)

        def _handle_miniatura_load_channel(self, body: dict[str, Any]) -> None:
            data = miniatura_mgr.load_channel_thumbs(
                str(body.get("channel_ref", "")),
                live_lookup=bool(body.get("live_lookup", True)),
            )
            self._send_json(HTTPStatus.OK, data)

        def _handle_miniatura_save_format(self, body: dict[str, Any]) -> None:
            formats = miniatura_mgr.save_format(body.get("format", {}))
            self._send_json(HTTPStatus.OK, {"formats": formats})

        def _handle_miniatura_generate(self, body: dict[str, Any]) -> None:
            rec = miniatura_mgr.generate_thumbnail_item(
                phrase=str(body.get("phrase", "EL FALLO OCULTO")),
                scene_desc=str(body.get("scene_desc", "")),
                style_recipe=str(body.get("style_recipe", "")),
                visuals=str(body.get("visuals", "procedural")),
                format_name=str(body.get("format_name", "Formato")),
            )
            self._send_json(HTTPStatus.OK, {"thumbnail": rec, "gallery": miniatura_mgr.list_gallery()})

        def _handle_branding_generate(self, body: dict[str, Any]) -> None:
            job_id = _new_job_id("brand")
            res = generate_channel_branding(
                channel_name=str(body.get("channel_name", "Tu Imperio")),
                topic=str(body.get("topic", "historias y tecnología")),
                out_dir=output_root / job_id,
                show_safe_guides=bool(body.get("show_safe_guides", True)),
            )
            est = estimate_job_cost("branding", {"mode": "deterministic"})
            ledger.record_settlement(job_id, est)
            queue.register_assets_from_result(job_id, "branding", res)
            self._send_json(HTTPStatus.OK, res)

        def _handle_billing_estimate(self, body: dict[str, Any]) -> None:
            est = estimate_job_cost(str(body.get("module", "imperio")), body.get("params") or {})
            self._send_json(HTTPStatus.OK, est.to_dict())

        def _handle_billing_topup(self, body: dict[str, Any]) -> None:
            wallet = ledger.top_up(float(body.get("amount_usd", 10.0)))
            self._send_json(HTTPStatus.OK, {"wallet": wallet})

        def _handle_save_providers(self, body: dict[str, Any]) -> None:
            raw = body.get("providers") if isinstance(body.get("providers"), dict) else body
            clear_keys = set(body.get("clear_keys") or [])
            updates: dict[str, str] = {}
            for key, value in raw.items():
                if key not in ALLOWED_PROVIDER_KEYS:
                    continue
                val_str = str(value or "").strip()
                if key in clear_keys:
                    os.environ.pop(key, None)
                    updates[key] = ""
                    continue
                if key in SECRET_PROVIDER_KEYS and not val_str:
                    continue
                if key in SECRET_PROVIDER_KEYS and "..." in val_str and len(val_str) <= 15:
                    continue
                os.environ[key] = val_str
                updates[key] = val_str
            if updates:
                _upsert_env_file(updates)
            self._send_json(HTTPStatus.OK, _provider_status_payload())

        def _handle_jobs_enqueue(self, body: dict[str, Any]) -> None:
            job = queue.enqueue(
                module=str(body.get("module", "branding")),
                payload=body.get("payload") or {},
                channel_id=body.get("channel_id") or None,
            )
            self._send_json(HTTPStatus.OK, job)

        def _handle_jobs_cleanup(self, body: dict[str, Any]) -> None:
            _ = body
            res = queue.cleanup_expired()
            self._send_json(HTTPStatus.OK, res)

        def _handle_thumbnail(self, body: dict[str, Any]) -> None:
            job_id = _new_job_id("thumb")
            job_dir = output_root / job_id
            topic = str(body.get("topic", "El secreto oculto detrás del sistema"))
            style = body.get("style") or None
            package = create_production_package(
                script=topic,
                video_format="16:9",
                mode="deterministic",
                style_override=style,
            )
            _png, spec = render_thumbnail(
                package=package,
                out_dir=job_dir,
                provider=str(body.get("visuals", "procedural")),
                headline=str(body.get("headline", "EL FALLO OCULTO")),
            )
            self._send_json(
                HTTPStatus.OK,
                {
                    "job_id": job_id,
                    "headline": spec.headline,
                    "image_prompt": spec.image_prompt,
                    "urls": {
                        "thumbnail": f"/files/{job_id}/thumbnail.png",
                        "spec": f"/files/{job_id}/thumbnail_spec.json",
                    },
                },
            )

    return ImperioHandler


def create_server(
    host: str = "127.0.0.1",
    port: int = 8765,
    output_root: str | Path = "output",
    env_path: str | Path | None = None,
) -> ThreadingHTTPServer:
    """Crea la instancia ThreadingHTTPServer lista para servir la suite local."""
    handler = create_handler(Path(output_root), env_path=Path(env_path) if env_path else None)
    return ThreadingHTTPServer((host, port), handler)


def run_server(
    host: str = "127.0.0.1",
    port: int = 8765,
    output_root: str | Path = "output",
    env_path: str | Path | None = None,
) -> None:
    """Inicia el servidor Web Studio bloqueante."""
    server = create_server(host=host, port=port, output_root=output_root, env_path=env_path)
    print(f"ImperioStudio activo en http://{host}:{port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
