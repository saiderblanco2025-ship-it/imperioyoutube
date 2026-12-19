"""Gestor paso a paso para 'Un solo video' en ImperioPro (Audio -> Estilo -> Personaje -> Imágenes -> Montaje)."""

from __future__ import annotations

import base64
import json
import os
import re
import subprocess
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any

from .assembler import _join_clips_with_transitions, _render_scene_clip, calibrate_scene_durations
from .audio_input import build_package_from_audio
from .billing import estimate_job_cost
from .director import create_production_package, words_bounds_for_scene_seconds
from .exporters import export_package, render_srt
from .models import ProductionPackage
from .music_engine import MusicStyleStore, synthesize_music_ai_or_local
from .subtitles import burn_subtitles_ffmpeg, render_ass
from .thumbnail import render_thumbnail
from .tts import probe_media_duration, synthesize_scene_audio
from .validator import validate_package
from .video_ai import animate_image_kie_ai
from .visual_gen import generate_scene_image, pop_last_visual_warnings, resolution_for_format


def _concat_wavs_ffmpeg(wavs: list[Path], out_wav: Path) -> Path:
    out_wav.parent.mkdir(parents=True, exist_ok=True)
    if len(wavs) == 1:
        out_wav.write_bytes(wavs[0].read_bytes())
        return out_wav
    list_file = out_wav.with_suffix(".concat.txt")
    lines = [f"file '{str(w.resolve()).replace(chr(92), '/')}'" for w in wavs]
    list_file.write_text("\n".join(lines), encoding="utf-8")
    try:
        subprocess.run(
            ["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(list_file), "-c", "copy", str(out_wav)],
            capture_output=True,
            text=True,
            check=True,
        )
    finally:
        list_file.unlink(missing_ok=True)
    return out_wav


def _apply_atempo(wav_path: Path, speed: float) -> float:
    speed = max(0.75, min(1.5, float(speed)))
    if abs(speed - 1.0) < 0.02:
        return probe_media_duration(wav_path)
    tmp_wav = wav_path.with_suffix(".spd.wav")
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-i",
            str(wav_path),
            "-filter:a",
            f"atempo={speed:.3f}",
            "-ac",
            "2",
            "-ar",
            "44100",
            "-c:a",
            "pcm_s16le",
            str(tmp_wav),
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    tmp_wav.replace(wav_path)
    return probe_media_duration(wav_path)


class SingleVideoManager:
    """Ejecuta y persiste los 5 pasos interactivos de 'Un solo video' sin timeouts HTTP."""

    def __init__(
        self,
        output_root: Path,
        ledger: Any = None,
        queue: Any = None,
        music_store: MusicStyleStore | None = None,
    ) -> None:
        self.output_root = output_root
        self.ledger = ledger
        self.queue = queue
        self.music_store = music_store or MusicStyleStore(output_root / "_music_styles.json")
        self._lock = threading.Lock()
        self._states: dict[str, dict[str, Any]] = {}

    def _state_path(self, job_id: str) -> Path:
        return self.output_root / job_id / "single_state.json"

    def _save_state(self, state: dict[str, Any]) -> None:
        job_id = state["job_id"]
        with self._lock:
            self._states[job_id] = dict(state)
        sp = self._state_path(job_id)
        sp.parent.mkdir(parents=True, exist_ok=True)
        sp.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")

    def get_state(self, job_id: str) -> dict[str, Any] | None:
        with self._lock:
            if job_id in self._states:
                return dict(self._states[job_id])
        sp = self._state_path(job_id)
        if sp.exists():
            data = json.loads(sp.read_text(encoding="utf-8"))
            with self._lock:
                self._states[job_id] = data
            return dict(data)
        return None

    def start_audio_step(
        self,
        *,
        script: str,
        title: str,
        video_format: str = "16:9",
        tts_provider: str = "edge",
        voice_id: str = "es-ES-AlvaroNeural",
        speed: float = 1.0,
        seconds_per_scene: int = 5,
        style_id: str = "",
        style_lock: str = "",
        character_sheet: str = "",
        mode: str = "auto",
        audio_base64: str | None = None,
        audio_filename: str = "input.wav",
    ) -> dict[str, Any]:
        job_id = f"single_{int(time.time() * 1000)}"
        job_dir = self.output_root / job_id
        job_dir.mkdir(parents=True, exist_ok=True)
        clean_title = (title or "Video ImperioPro").strip()[:96]
        state: dict[str, Any] = {
            "job_id": job_id,
            "title": clean_title,
            "stage": "audio_running",
            "progress_pct": 10,
            "format": video_format,
            "seconds_per_scene": int(seconds_per_scene),
            "style_id": style_id,
            "style_lock": style_lock,
            "character_sheet": character_sheet,
            "tts_provider": tts_provider,
            "voice_id": voice_id,
            "speed": float(speed),
            "audio_durs": [],
            "total_audio_sec": 0.0,
            "narration_url": "",
            "scenes_total": 0,
            "images_done": 0,
            "image_urls": [],
            "warnings": [],
            "video_url": "",
            "thumbnail_url": "",
            "report_url": "",
            "payload_url": "",
            "final_duration_sec": 0.0,
            "error": "",
        }
        self._save_state(state)

        def _worker() -> None:
            try:
                audio_dir = job_dir / "audio"
                audio_dir.mkdir(parents=True, exist_ok=True)

                if audio_base64:
                    raw_b64 = audio_base64.split(",", 1)[1] if "," in audio_base64 else audio_base64
                    suffix = Path(audio_filename or "input.wav").suffix or ".wav"
                    in_path = job_dir / f"uploaded{suffix}"
                    in_path.write_bytes(base64.b64decode(raw_b64))
                    package, scene_wavs, _tr = build_package_from_audio(
                        audio_path=in_path,
                        out_audio_dir=audio_dir,
                        video_format=video_format,
                        director_mode=mode,
                        fallback_script=script or None,
                        style_override=style_lock or None,
                    )
                    scene_durs = [probe_media_duration(w) for w in scene_wavs]
                else:
                    min_w, max_w = words_bounds_for_scene_seconds(seconds_per_scene)
                    package = create_production_package(
                        script=script,
                        video_format=video_format,
                        mode=mode,
                        style_override=style_lock or None,
                        seconds_per_scene=seconds_per_scene,
                        character_sheet_override=character_sheet or None,
                    )
                    val = validate_package(package, min_words=min_w, max_words=max_w)
                    if not val.is_valid:
                        raise ValueError("; ".join(val.errors))

                    total = max(1, len(package.scenes))
                    wav_ordered: list[Path | None] = [None] * len(package.scenes)
                    dur_ordered: list[float] = [0.0] * len(package.scenes)
                    tts_workers = 1 if tts_provider == "piper" else min(4, total)
                    done = 0
                    with ThreadPoolExecutor(max_workers=tts_workers) as pool:
                        futs = {
                            pool.submit(
                                synthesize_scene_audio,
                                sc,
                                audio_dir,
                                provider=tts_provider,
                                voice=voice_id,
                            ): idx
                            for idx, sc in enumerate(package.scenes)
                        }
                        for fut in as_completed(futs):
                            idx = futs[fut]
                            wav, dur = fut.result()
                            if abs(float(speed) - 1.0) >= 0.02:
                                dur = _apply_atempo(wav, float(speed))
                            wav_ordered[idx] = wav
                            dur_ordered[idx] = dur
                            done += 1
                            state["progress_pct"] = 15 + int(75 * (done / total))
                            self._save_state(state)
                    scene_wavs = [p for p in wav_ordered if p is not None]
                    scene_durs = dur_ordered

                export_package(package, job_dir)
                full_wav = audio_dir / "narration_full.wav"
                _concat_wavs_ffmpeg(scene_wavs, full_wav)

                state["scenes_total"] = len(package.scenes)
                state["audio_durs"] = scene_durs
                state["total_audio_sec"] = round(sum(scene_durs), 2)
                state["narration_url"] = f"/files/{job_id}/audio/{full_wav.name}"
                state["report_url"] = f"/files/{job_id}/report.md"
                state["payload_url"] = f"/files/{job_id}/automation_payload.json"
                state["style_lock"] = package.style_lock
                state["character_sheet"] = package.character_sheet
                state["progress_pct"] = 100
                state["stage"] = "audio_ready"
                self._save_state(state)
            except Exception as exc:
                state["stage"] = "error"
                state["error"] = str(exc)
                self._save_state(state)

        threading.Thread(target=_worker, daemon=True).start()
        return state

    def start_images_step(
        self,
        *,
        job_id: str,
        style_id: str = "",
        style_lock: str = "",
        character_sheet: str = "",
        video_format: str = "16:9",
        visual_provider: str = "auto",
        scene_id: int | None = None,
    ) -> dict[str, Any]:
        state = self.get_state(job_id)
        if state is None:
            raise ValueError("Primero genera el audio en el Paso 1.")
        job_dir = self.output_root / job_id
        pkg_path = job_dir / "package.json"
        if not pkg_path.exists():
            raise ValueError("No se encontró package.json del paso anterior.")

        package = ProductionPackage.from_dict(json.loads(pkg_path.read_text(encoding="utf-8")))
        clean_style = (style_lock or "").strip()
        clean_char = (character_sheet or "").strip()
        changed_meta = False
        if clean_style and clean_style != package.style_lock:
            package.style_lock = clean_style
            changed_meta = True
        if clean_char and clean_char != package.character_sheet:
            package.character_sheet = clean_char
            changed_meta = True
        if video_format and video_format != package.format:
            package.format = video_format
            changed_meta = True

        if changed_meta:
            for sc in package.scenes:
                subject = sc.image_prompt.split(",")[0].strip() or "clean editorial scene matching narration"
                parts = [subject]
                if package.character_sheet and package.character_sheet != "N/A":
                    parts.append(package.character_sheet)
                parts.append(package.style_lock)
                parts.append(f"aspect ratio {package.format}")
                sc.image_prompt = ", ".join(parts)
            export_package(package, job_dir)

        state["style_id"] = style_id or state.get("style_id", "")
        state["style_lock"] = package.style_lock
        state["character_sheet"] = package.character_sheet
        state["format"] = package.format
        state["visual_provider"] = visual_provider
        state["stage"] = "images_running"
        state["error"] = ""
        state["warnings"] = []
        if scene_id is None:
            state["images_done"] = 0
            state["progress_pct"] = 5
        self._save_state(state)

        def _worker() -> None:
            try:
                pop_last_visual_warnings()
                images_dir = job_dir / "images"
                images_dir.mkdir(parents=True, exist_ok=True)
                target_scenes = (
                    [s for s in package.scenes if s.scene_id == int(scene_id)]
                    if scene_id is not None
                    else list(package.scenes)
                )
                if not target_scenes:
                    raise ValueError("Escena no encontrada para regenerar.")

                total = max(1, len(package.scenes))
                workers = 1 if visual_provider == "procedural" else min(6, len(target_scenes))
                done = state["images_done"] if scene_id is not None else 0

                def _refresh_urls() -> list[str]:
                    urls = []
                    for s in package.scenes:
                        p = images_dir / f"scene_{s.scene_id:03d}.png"
                        if p.exists():
                            urls.append(f"/files/{job_id}/images/{p.name}")
                    return urls

                with ThreadPoolExecutor(max_workers=workers) as pool:
                    futs = {
                        pool.submit(
                            generate_scene_image,
                            sc,
                            package.format,
                            images_dir,
                            provider=visual_provider,
                        ): sc.scene_id
                        for sc in target_scenes
                    }
                    for fut in as_completed(futs):
                        fut.result()
                        if scene_id is None:
                            done += 1
                            state["images_done"] = done
                            state["progress_pct"] = min(98, 5 + int(92 * (done / total)))
                        state["image_urls"] = _refresh_urls()
                        state["warnings"] = pop_last_visual_warnings() or state.get("warnings", [])
                        self._save_state(state)

                state["images_done"] = len(_refresh_urls())
                state["image_urls"] = _refresh_urls()
                state["warnings"] = pop_last_visual_warnings() or state.get("warnings", [])
                state["progress_pct"] = 100
                state["stage"] = "images_ready"
                self._save_state(state)
            except Exception as exc:
                state["stage"] = "error"
                state["error"] = str(exc)
                self._save_state(state)

        threading.Thread(target=_worker, daemon=True).start()
        return state

    def start_assemble_step(
        self,
        *,
        job_id: str,
        animate_hook_only: bool = True,
        bg_music_style: str = "auto",
        burn_subtitles: bool = True,
        generate_thumbnail: bool = True,
        title: str = "",
    ) -> dict[str, Any]:
        state = self.get_state(job_id)
        if state is None:
            raise ValueError("Proyecto no encontrado.")
        job_dir = self.output_root / job_id
        pkg_path = job_dir / "package.json"
        if not pkg_path.exists():
            raise ValueError("Falta package.json del proyecto.")
        package = ProductionPackage.from_dict(json.loads(pkg_path.read_text(encoding="utf-8")))

        if title.strip():
            state["title"] = title.strip()[:96]
        state["stage"] = "assembly_running"
        state["progress_pct"] = 10
        state["error"] = ""
        self._save_state(state)

        def _worker() -> None:
            try:
                audio_dir = job_dir / "audio"
                images_dir = job_dir / "images"
                clips_dir = job_dir / "clips"
                clips_dir.mkdir(parents=True, exist_ok=True)

                wav_paths = [audio_dir / f"scene_{s.scene_id:03d}.wav" for s in package.scenes]
                img_paths = [images_dir / f"scene_{s.scene_id:03d}.png" for s in package.scenes]
                for idx, ip in enumerate(img_paths):
                    if not ip.exists():
                        generate_scene_image(package.scenes[idx], package.format, images_dir, provider="stock")

                audio_durs = [probe_media_duration(w) for w in wav_paths]
                pads = calibrate_scene_durations(audio_durs, target_minutes=None, base_pad=0.25)
                width, height = resolution_for_format(package.format)

                offsets: list[float] = []
                acc = 0.0
                for idx in range(len(package.scenes)):
                    offsets.append(acc)
                    acc += max(1.0, audio_durs[idx] + pads[idx])

                clip_preset = "ultrafast" if len(package.scenes) > 40 else "veryfast"
                total = max(1, len(package.scenes))
                clips_ordered: list[Path | None] = [None] * len(package.scenes)
                measured_durs: list[float] = [0.0] * len(package.scenes)
                transitions = [s.transition for s in package.scenes]

                def _render(idx: int) -> tuple[Path, float]:
                    sc = package.scenes[idx]
                    cdur = round(max(1.0, audio_durs[idx] + pads[idx]), 3)
                    cpath = clips_dir / f"clip_{sc.scene_id:03d}.mp4"
                    mot = "static" if (animate_hook_only and offsets[idx] >= 60.0) else sc.camera_motion
                    if os.getenv("KIE_API_KEY") and offsets[idx] < 60.0 and mot != "static":
                        try:
                            animate_image_kie_ai(
                                image_path=img_paths[idx],
                                audio_path=wav_paths[idx],
                                prompt=sc.image_prompt,
                                target_duration=cdur,
                                width=width,
                                height=height,
                                out_mp4=cpath,
                            )
                            return cpath, probe_media_duration(cpath)
                        except Exception:
                            pass
                    _render_scene_clip(
                        image_path=img_paths[idx],
                        audio_path=wav_paths[idx],
                        duration=cdur,
                        camera_motion=mot,
                        width=width,
                        height=height,
                        clip_path=cpath,
                        preset=clip_preset,
                    )
                    return cpath, probe_media_duration(cpath)

                done = 0
                with ThreadPoolExecutor(max_workers=min(3, total)) as pool:
                    futs = {pool.submit(_render, idx): idx for idx in range(len(package.scenes))}
                    for fut in as_completed(futs):
                        idx = futs[fut]
                        cpath, cdur = fut.result()
                        clips_ordered[idx] = cpath
                        measured_durs[idx] = cdur
                        done += 1
                        state["progress_pct"] = 10 + int(70 * (done / total))
                        self._save_state(state)

                clip_paths = [c for c in clips_ordered if c is not None]
                bg_music_wav: Path | None = None
                style_key = (bg_music_style or "none").strip()
                if style_key and style_key != "none":
                    if style_key == "auto":
                        style_key = {
                            "documental_misterio_tech": "ambient-meditacion",
                            "finanzas_negocios": "lofi-hip-hop",
                            "ciencia_historia": "cuerdas-contemplativas",
                        }.get(package.niche, "lofi-hip-hop")
                    mstyle = self.music_store.get_style(style_key)
                    bg_music_wav = job_dir / "bg_music.wav"
                    synthesize_music_ai_or_local(mstyle, duration_sec=20, out_wav=bg_music_wav, prefer_ai=bool(os.getenv("EVOLINK_API_KEY")))

                final_mp4 = job_dir / "final.mp4"
                _join_clips_with_transitions(
                    clip_paths,
                    measured_durs,
                    transitions,
                    final_mp4,
                    music_path=bg_music_wav,
                )
                (job_dir / "subtitles.srt").write_text(render_srt(package, measured_durs), encoding="utf-8")
                ass_path = job_dir / "subtitles.ass"
                ass_path.write_text(render_ass(package, measured_durs), encoding="utf-8")
                if burn_subtitles:
                    burn_subtitles_ffmpeg(final_mp4, ass_path, final_mp4)

                if generate_thumbnail:
                    render_thumbnail(
                        package,
                        job_dir,
                        provider=str(state.get("visual_provider") or "procedural"),
                        headline=re.sub(r"\s+", " ", state["title"])[:28],
                    )
                    state["thumbnail_url"] = f"/files/{job_id}/thumbnail.png"

                state["final_duration_sec"] = round(sum(measured_durs), 1)
                state["video_url"] = f"/files/{job_id}/final.mp4"
                state["progress_pct"] = 100
                state["stage"] = "done"
                self._save_state(state)

                if self.ledger is not None:
                    est = estimate_job_cost(
                        "imperio",
                        {
                            "script": package.source_script,
                            "tts": state.get("tts_provider", "edge"),
                            "visuals": state.get("visual_provider", "auto"),
                            "seconds_per_scene": state.get("seconds_per_scene", 5),
                            "mode": "auto",
                        },
                    )
                    self.ledger.record_settlement(job_id, est)
                if self.queue is not None:
                    self.queue.register_assets_from_result(
                        job_id,
                        "imperio",
                        {
                            "urls": {
                                "video": state["video_url"],
                                "thumbnail": state["thumbnail_url"],
                                "report": state["report_url"],
                                "payload": state["payload_url"],
                            }
                        },
                    )
            except Exception as exc:
                state["stage"] = "error"
                state["error"] = str(exc)
                self._save_state(state)

        threading.Thread(target=_worker, daemon=True).start()
        return state
