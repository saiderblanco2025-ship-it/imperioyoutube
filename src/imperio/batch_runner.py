"""Ejecutor de tandas (Batch Runner) hasta 30 videos con progreso en vivo por etapa."""

from __future__ import annotations

import json
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .assembler import _join_clips_with_transitions, _render_scene_clip, calibrate_scene_durations
from .billing import estimate_job_cost
from .director import create_production_package, expand_long_script, words_bounds_for_scene_seconds
from .exporters import export_package, render_srt
from .models import ProductionPackage
from .music_engine import MusicStyleStore, synthesize_music_wav
from .subtitles import burn_subtitles_ffmpeg, render_ass
from .thumbnail import render_thumbnail
from .tts import probe_media_duration, synthesize_scene_audio
from .validator import validate_package
from .visual_gen import generate_scene_image, resolution_for_format

MAX_BATCH_VIDEOS = 30


@dataclass
class BatchVideoState:
    """Estado granular de un video dentro de una tanda."""

    index: int
    job_id: str
    title: str
    script: str
    stage: str = "queued"  # queued | narration | verification | scenes | images | assembly | done | error | stopped
    progress_pct: int = 0
    stages_done: dict[str, bool] = field(
        default_factory=lambda: {
            "narration": False,
            "verification": False,
            "scenes": False,
            "images": False,
            "assembly": False,
        }
    )
    images_done: int = 0
    images_total: int = 0
    image_urls: list[str] = field(default_factory=list)
    video_url: str = ""
    thumbnail_url: str = ""
    report_url: str = ""
    payload_url: str = ""
    final_duration_sec: float = 0.0
    error: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "index": self.index,
            "job_id": self.job_id,
            "title": self.title,
            "stage": self.stage,
            "progress_pct": self.progress_pct,
            "stages_done": dict(self.stages_done),
            "images_done": self.images_done,
            "images_total": self.images_total,
            "image_urls": list(self.image_urls),
            "video_url": self.video_url,
            "thumbnail_url": self.thumbnail_url,
            "report_url": self.report_url,
            "payload_url": self.payload_url,
            "final_duration_sec": self.final_duration_sec,
            "error": self.error,
        }


@dataclass
class BatchState:
    """Estado de toda la tanda (1 a 30 videos)."""

    batch_id: str
    channel_id: str
    channel_name: str
    status: str = "running"  # running | done | stopped | error
    videos: list[BatchVideoState] = field(default_factory=list)
    stop_event: threading.Event = field(default_factory=threading.Event)

    def to_dict(self) -> dict[str, Any]:
        done_count = sum(1 for v in self.videos if v.stage == "done")
        return {
            "batch_id": self.batch_id,
            "channel_id": self.channel_id,
            "channel_name": self.channel_name,
            "status": self.status,
            "total": len(self.videos),
            "done_count": done_count,
            "videos": [v.to_dict() for v in self.videos],
        }


class BatchManager:
    """Gestiona ejecuciones en paralelo/cola con seguimiento, música contextual, Ledger y persistencia SQLite."""

    def __init__(
        self,
        output_root: Path,
        db: Any = None,
        ledger: Any = None,
        queue: Any = None,
        music_store: MusicStyleStore | None = None,
    ) -> None:
        self.output_root = output_root
        self.db = db
        self.ledger = ledger
        self.queue = queue
        self.music_store = music_store or MusicStyleStore(output_root / "_music_styles.json")
        self._batches: dict[str, BatchState] = {}
        self._lock = threading.Lock()
        if self.db is not None:
            self.db.execute(
                "CREATE TABLE IF NOT EXISTS imperio_batches ("
                "batch_id TEXT PRIMARY KEY, "
                "state_json TEXT NOT NULL, "
                "updated_at REAL NOT NULL)"
            )
            self._reconcile_interrupted_batches()

    def _reconcile_interrupted_batches(self) -> None:
        if self.db is None:
            return
        rows = self.db.fetch_all("SELECT batch_id, state_json FROM imperio_batches")
        for row in rows:
            try:
                data = json.loads(row["state_json"])
            except Exception:
                continue
            if data.get("status") != "running":
                continue
            for v in data.get("videos", []):
                if v.get("stage") not in ("done", "error", "stopped"):
                    v["stage"] = "error"
                    v["error"] = "Interrumpido por reinicio del servidor; vuelve a procesar."
            data["status"] = "stopped"
            self.db.execute(
                "UPDATE imperio_batches SET state_json = ? WHERE batch_id = ?",
                (json.dumps(data, ensure_ascii=False), row["batch_id"]),
            )

    def _persist_state(self, state: BatchState) -> None:
        if self.db is None:
            return
        try:
            self.db.execute(
                "INSERT OR REPLACE INTO imperio_batches (batch_id, state_json, updated_at) VALUES (?, ?, ?)",
                (state.batch_id, json.dumps(state.to_dict(), ensure_ascii=False), time.time()),
            )
        except Exception:
            pass

    def start_batch(
        self,
        items: list[dict[str, str]],
        channel_id: str,
        channel_name: str,
        style_lock: str,
        voice_id: str,
        seconds_per_scene: int = 4,
        video_format: str = "16:9",
        tts_provider: str = "edge",
        visual_provider: str = "procedural",
        burn_subtitles: bool = True,
        generate_thumbnail: bool = True,
        director_mode: str = "auto",
        target_minutes: int = 20,
        auto_expand_script: bool = False,
        animate_hook_only: bool = False,
        bg_music_style: str = "none",
    ) -> BatchState:
        if not items or len(items) > MAX_BATCH_VIDEOS:
            raise ValueError(f"La tanda debe tener entre 1 y {MAX_BATCH_VIDEOS} guiones.")

        batch_id = f"batch_{int(time.time() * 1000)}"
        videos: list[BatchVideoState] = []
        for idx, item in enumerate(items, start=1):
            script_text = str(item.get("script", "")).strip()
            if not script_text:
                raise ValueError(f"El Guion {idx} está vacío.")
            title = str(item.get("title", "")).strip() or f"Video {idx}"
            videos.append(
                BatchVideoState(
                    index=idx,
                    job_id=f"{batch_id}_v{idx:02d}",
                    title=title,
                    script=script_text,
                )
            )

        state = BatchState(
            batch_id=batch_id,
            channel_id=channel_id,
            channel_name=channel_name,
            videos=videos,
        )
        with self._lock:
            self._batches[batch_id] = state
        self._persist_state(state)

        worker = threading.Thread(
            target=self._run_batch_worker,
            args=(
                state,
                style_lock,
                voice_id,
                seconds_per_scene,
                video_format,
                tts_provider,
                visual_provider,
                burn_subtitles,
                generate_thumbnail,
                director_mode,
                target_minutes,
                auto_expand_script,
                animate_hook_only,
                bg_music_style,
            ),
            daemon=True,
        )
        worker.start()
        return state

    def get_batch(self, batch_id: str) -> dict[str, Any] | None:
        with self._lock:
            state = self._batches.get(batch_id)
            if state is not None:
                return state.to_dict()
        if self.db is not None:
            row = self.db.fetch_one("SELECT state_json FROM imperio_batches WHERE batch_id = ?", (batch_id,))
            if row:
                return json.loads(row["state_json"])
        return None

    def list_batches(self, limit: int = 10) -> list[dict[str, Any]]:
        if self.db is not None:
            rows = self.db.fetch_all(
                "SELECT state_json FROM imperio_batches ORDER BY updated_at DESC LIMIT ?",
                (limit,),
            )
            if rows:
                return [json.loads(r["state_json"]) for r in rows]
        with self._lock:
            return [s.to_dict() for s in list(self._batches.values())[-limit:][::-1]]

    def stop_batch(self, batch_id: str) -> bool:
        with self._lock:
            state = self._batches.get(batch_id)
            if not state:
                return False
            state.stop_event.set()
            state.status = "stopped"
        self._persist_state(state)
        return True

    def _run_batch_worker(
        self,
        state: BatchState,
        style_lock: str,
        voice_id: str,
        seconds_per_scene: int,
        video_format: str,
        tts_provider: str,
        visual_provider: str,
        burn_subtitles: bool,
        generate_thumbnail: bool,
        director_mode: str,
        target_minutes: int = 20,
        auto_expand_script: bool = False,
        animate_hook_only: bool = False,
        bg_music_style: str = "none",
    ) -> None:
        for vstate in state.videos:
            if state.stop_event.is_set():
                vstate.stage = "stopped"
                self._persist_state(state)
                continue
            try:
                self._process_single_video(
                    state=state,
                    vstate=vstate,
                    style_lock=style_lock,
                    voice_id=voice_id,
                    seconds_per_scene=seconds_per_scene,
                    video_format=video_format,
                    tts_provider=tts_provider,
                    visual_provider=visual_provider,
                    burn_subtitles=burn_subtitles,
                    generate_thumbnail=generate_thumbnail,
                    director_mode=director_mode,
                    target_minutes=target_minutes,
                    auto_expand_script=auto_expand_script,
                    animate_hook_only=animate_hook_only,
                    bg_music_style=bg_music_style,
                )
            except Exception as exc:
                vstate.stage = "error"
                vstate.error = str(exc)
            self._persist_state(state)

        if not state.stop_event.is_set():
            state.status = "done"
        self._persist_state(state)

    def _resolve_bg_music(self, bg_music_style: str, niche: str, job_dir: Path) -> Path | None:
        style_key = (bg_music_style or "none").strip()
        if not style_key or style_key == "none":
            return None
        if style_key == "auto":
            niche_map = {
                "documental_misterio_tech": "ambient-meditacion",
                "finanzas_negocios": "lofi-hip-hop",
                "ciencia_historia": "cuerdas-contemplativas",
            }
            style_key = niche_map.get(niche, "lofi-hip-hop")
        style = self.music_store.get_style(style_key)
        music_wav = job_dir / "bg_music.wav"
        synthesize_music_wav(style, duration_sec=15, out_wav=music_wav)
        return music_wav

    def _process_single_video(
        self,
        state: BatchState,
        vstate: BatchVideoState,
        style_lock: str,
        voice_id: str,
        seconds_per_scene: int,
        video_format: str,
        tts_provider: str,
        visual_provider: str,
        burn_subtitles: bool,
        generate_thumbnail: bool,
        director_mode: str,
        target_minutes: int = 20,
        auto_expand_script: bool = False,
        animate_hook_only: bool = False,
        bg_music_style: str = "none",
    ) -> None:
        job_dir = self.output_root / vstate.job_id
        audio_dir = job_dir / "audio"
        images_dir = job_dir / "images"
        clips_dir = job_dir / "clips"
        clips_dir.mkdir(parents=True, exist_ok=True)

        # Auto-expansión al tiempo programado si el guion ingresado es solo un tema o borrador corto
        vstate.stage = "verification"
        vstate.progress_pct = 8
        min_auto_words = max(120, int(max(1, target_minutes) * 150 * 0.45))
        if auto_expand_script and target_minutes > 0 and len(vstate.script.split()) < min_auto_words:
            topic_seed = vstate.title if len(vstate.script.split()) < 25 else f"{vstate.title}. {vstate.script[:260]}"
            expanded = expand_long_script(
                topic=topic_seed,
                target_minutes=target_minutes,
                language="es",
                style_hint=state.channel_name,
                mode=director_mode,
            )
            vstate.script = str(expanded["script"])
            if expanded.get("title") and vstate.title.startswith("Video "):
                vstate.title = str(expanded["title"])

        # Ajuste rítmico por segundos por escena (ej. 8s -> ~16-25 palabras; ideal para 20+ min)
        min_w, max_w = words_bounds_for_scene_seconds(seconds_per_scene)

        # Paso 1 + 2 + 3: Escenas y Verificación
        vstate.progress_pct = 15
        package: ProductionPackage = create_production_package(
            script=vstate.script,
            video_format=video_format,
            mode=director_mode,
            style_override=style_lock,
            seconds_per_scene=seconds_per_scene,
        )
        validation = validate_package(package, min_words=min_w, max_words=max_w)
        if not validation.is_valid:
            raise ValueError("; ".join(validation.errors))
        export_package(package, job_dir)
        vstate.report_url = f"/files/{vstate.job_id}/report.md"
        vstate.payload_url = f"/files/{vstate.job_id}/automation_payload.json"
        vstate.stages_done["verification"] = True
        vstate.stages_done["scenes"] = True
        vstate.images_total = len(package.scenes)

        # Paso 1b: Narración paralela por escena (hasta 4 hilos)
        vstate.stage = "narration"
        vstate.progress_pct = 24
        total_scenes = max(1, len(package.scenes))
        wav_ordered: list[Path | None] = [None] * len(package.scenes)
        dur_ordered: list[float] = [0.0] * len(package.scenes)
        tts_workers = 1 if tts_provider == "piper" else min(4, total_scenes)
        done_tts = 0
        with ThreadPoolExecutor(max_workers=tts_workers) as tts_pool:
            tts_futures = {
                tts_pool.submit(
                    synthesize_scene_audio,
                    scene,
                    audio_dir,
                    provider=tts_provider,
                    voice=voice_id,
                ): idx
                for idx, scene in enumerate(package.scenes)
            }
            for fut in as_completed(tts_futures):
                if state.stop_event.is_set():
                    tts_pool.shutdown(wait=False, cancel_futures=True)
                    vstate.stage = "stopped"
                    return
                idx = tts_futures[fut]
                wav, dur = fut.result()
                wav_ordered[idx] = wav
                dur_ordered[idx] = dur
                done_tts += 1
                vstate.progress_pct = 24 + int(12 * (done_tts / total_scenes))
        wav_paths: list[Path] = [p for p in wav_ordered if p is not None]
        audio_durs = dur_ordered
        vstate.stages_done["narration"] = True

        # Paso 4: Generación paralela de imágenes (hasta 6 hilos, actualizando galería en vivo)
        vstate.stage = "images"
        img_paths_ordered: list[Path | None] = [None] * len(package.scenes)
        workers = 1 if visual_provider == "procedural" else min(6, total_scenes)
        completed_imgs = 0
        with ThreadPoolExecutor(max_workers=workers) as pool:
            future_map = {
                pool.submit(
                    generate_scene_image,
                    scene,
                    video_format,
                    images_dir,
                    provider=visual_provider,
                ): idx
                for idx, scene in enumerate(package.scenes)
            }
            for fut in as_completed(future_map):
                if state.stop_event.is_set():
                    pool.shutdown(wait=False, cancel_futures=True)
                    vstate.stage = "stopped"
                    return
                idx = future_map[fut]
                img = fut.result()
                img_paths_ordered[idx] = img
                completed_imgs += 1
                vstate.images_done = completed_imgs
                vstate.image_urls = [
                    f"/files/{vstate.job_id}/images/{p.name}"
                    for p in img_paths_ordered
                    if p is not None
                ]
                vstate.progress_pct = 36 + int(42 * (completed_imgs / total_scenes))
        img_paths: list[Path] = [p for p in img_paths_ordered if p is not None]
        vstate.stages_done["images"] = True

        # Paso 5: Montaje FFmpeg paralelo por escena + calibración exacta de duración + concatenación por bloques
        vstate.stage = "assembly"
        vstate.progress_pct = 80
        width, height = resolution_for_format(package.format)
        pads = calibrate_scene_durations(audio_durs, target_minutes=target_minutes if target_minutes > 0 else None, base_pad=0.25)
        elapsed_offsets: list[float] = []
        acc_dur = 0.0
        for idx in range(len(package.scenes)):
            elapsed_offsets.append(acc_dur)
            acc_dur += max(1.0, audio_durs[idx] + pads[idx])

        clip_preset = "ultrafast" if len(package.scenes) > 40 else "veryfast"
        clips_ordered: list[Path | None] = [None] * len(package.scenes)
        measured_durs: list[float] = [0.0] * len(package.scenes)
        transitions: list[str] = [s.transition for s in package.scenes]
        clip_workers = min(3, total_scenes)
        done_clips = 0

        def _render_idx(idx: int) -> tuple[Path, float]:
            scene = package.scenes[idx]
            clip_dur = round(max(1.0, audio_durs[idx] + pads[idx]), 3)
            clip_path = clips_dir / f"clip_{scene.scene_id:03d}.mp4"
            motion = "static" if (animate_hook_only and elapsed_offsets[idx] >= 60.0) else scene.camera_motion
            _render_scene_clip(
                image_path=img_paths[idx],
                audio_path=wav_paths[idx],
                duration=clip_dur,
                camera_motion=motion,
                width=width,
                height=height,
                clip_path=clip_path,
                preset=clip_preset,
            )
            return clip_path, probe_media_duration(clip_path)

        with ThreadPoolExecutor(max_workers=clip_workers) as clip_pool:
            clip_futures = {clip_pool.submit(_render_idx, idx): idx for idx in range(len(package.scenes))}
            for fut in as_completed(clip_futures):
                if state.stop_event.is_set():
                    clip_pool.shutdown(wait=False, cancel_futures=True)
                    vstate.stage = "stopped"
                    return
                idx = clip_futures[fut]
                cpath, cdur = fut.result()
                clips_ordered[idx] = cpath
                measured_durs[idx] = cdur
                done_clips += 1
                vstate.progress_pct = 80 + int(16 * (done_clips / total_scenes))

        clip_paths = [c for c in clips_ordered if c is not None]

        final_mp4 = job_dir / "final.mp4"
        bg_music_wav = self._resolve_bg_music(bg_music_style, package.niche, job_dir)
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
            render_thumbnail(package, job_dir, provider=visual_provider, headline=vstate.title[:28])
            vstate.thumbnail_url = f"/files/{vstate.job_id}/thumbnail.png"

        vstate.stages_done["assembly"] = True
        vstate.final_duration_sec = round(sum(measured_durs), 1)
        vstate.video_url = f"/files/{vstate.job_id}/final.mp4"
        vstate.progress_pct = 100
        vstate.stage = "done"

        if self.ledger is not None:
            est = estimate_job_cost(
                "imperio",
                {
                    "script": vstate.script,
                    "tts": tts_provider,
                    "visuals": visual_provider,
                    "seconds_per_scene": seconds_per_scene,
                    "mode": director_mode,
                },
            )
            self.ledger.record_settlement(vstate.job_id, est)
        if self.queue is not None:
            self.queue.register_assets_from_result(
                vstate.job_id,
                "imperio",
                {
                    "urls": {
                        "video": vstate.video_url,
                        "thumbnail": vstate.thumbnail_url,
                        "report": vstate.report_url,
                        "payload": vstate.payload_url,
                    }
                },
            )
