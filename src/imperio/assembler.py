"""Ensamblador de video FFmpeg: movimiento de cámara, transiciones, subtítulos y audio."""

from __future__ import annotations

import shutil
import subprocess
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path

from .exporters import render_srt
from .models import ProductionPackage
from .subtitles import burn_subtitles_ffmpeg, render_ass
from .tts import probe_media_duration, synthesize_scene_audio
from .visual_gen import generate_scene_image, resolution_for_format

FPS = 30


@dataclass
class RenderArtifact:
    """Resultado del renderizado completo."""

    video_path: Path
    srt_path: Path
    ass_path: Path
    durations: list[float]


def _build_motion_filter(camera_motion: str, duration: float, width: int, height: int) -> str:
    frames = max(1, int(round(duration * FPS)))
    if camera_motion == "static":
        return (
            f"scale={width}:{height}:force_original_aspect_ratio=increase,"
            f"crop={width}:{height},fps={FPS},setsar=1,format=yuv420p"
        )

    up_w, up_h = width * 2, height * 2
    denom = max(1, frames - 1)
    if camera_motion == "zoom_in":
        zp = f"z='1+0.12*(on/{denom})':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)'"
    elif camera_motion == "zoom_out":
        zp = f"z='1.12-0.12*(on/{denom})':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)'"
    elif camera_motion == "pan_left":
        zp = f"z='1.12':x='(iw-iw/zoom)*(1-on/{denom})':y='ih/2-(ih/zoom/2)'"
    elif camera_motion == "pan_right":
        zp = f"z='1.12':x='(iw-iw/zoom)*(on/{denom})':y='ih/2-(ih/zoom/2)'"
    else:
        zp = f"z='1+0.08*(on/{denom})':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)'"

    return (
        f"scale={up_w}:{up_h}:force_original_aspect_ratio=increase,"
        f"crop={up_w}:{up_h},"
        f"zoompan={zp}:d={frames}:s={width}x{height}:fps={FPS},"
        f"setsar=1,format=yuv420p"
    )


def calibrate_scene_durations(
    audio_durs: list[float],
    target_minutes: int | None = None,
    base_pad: float = 0.25,
) -> list[float]:
    """Calibra los segundos de pausa por escena para acercar la duración final a target_minutes."""
    if not audio_durs:
        return []
    if target_minutes is None or target_minutes <= 0:
        return [base_pad] * len(audio_durs)
    target_sec = float(target_minutes) * 60.0
    total_audio = sum(audio_durs)
    if total_audio < target_sec * 0.45:
        return [base_pad] * len(audio_durs)
    needed_pad = (target_sec - total_audio) / len(audio_durs)
    clamped_pad = round(max(0.15, min(3.0, needed_pad)), 3)
    return [clamped_pad] * len(audio_durs)


def _render_scene_clip(
    image_path: Path,
    audio_path: Path,
    duration: float,
    camera_motion: str,
    width: int,
    height: int,
    clip_path: Path,
    preset: str = "veryfast",
) -> Path:
    vf = _build_motion_filter(camera_motion, duration, width, height)
    cmd = [
        "ffmpeg",
        "-y",
        "-i",
        str(image_path),
        "-i",
        str(audio_path),
        "-vf",
        vf,
        "-af",
        f"apad=whole_dur={duration:.3f},aresample=44100",
        "-t",
        f"{duration:.3f}",
        "-c:v",
        "libx264",
        "-preset",
        preset,
        "-pix_fmt",
        "yuv420p",
        "-c:a",
        "aac",
        "-b:a",
        "192k",
        "-ac",
        "2",
        "-ar",
        "44100",
        str(clip_path),
    ]
    subprocess.run(cmd, capture_output=True, text=True, check=True)
    return clip_path


def _join_clips_with_transitions(
    clips: list[Path],
    durations: list[float],
    transitions: list[str],
    output_mp4: Path,
    music_path: Path | None = None,
) -> Path:
    if len(clips) == 1:
        if music_path is None:
            output_mp4.write_bytes(clips[0].read_bytes())
            return output_mp4
        cmd = [
            "ffmpeg",
            "-y",
            "-i",
            str(clips[0]),
            "-stream_loop",
            "-1",
            "-i",
            str(music_path),
            "-filter_complex",
            "[1:a]volume=0.14[bg];[0:a][bg]amix=inputs=2:duration=first:normalize=0[aout]",
            "-map",
            "0:v",
            "-map",
            "[aout]",
            "-c:v",
            "copy",
            "-c:a",
            "aac",
            "-b:a",
            "192k",
            str(output_mp4),
        ]
        subprocess.run(cmd, capture_output=True, text=True, check=True)
        return output_mp4

    # Para videos largos (20-60+ min / >20 escenas), ensamblar por bloques y concatenar sin re-codificar video
    chunk_size = 20
    if len(clips) > chunk_size:
        chunk_dir = output_mp4.parent / "_chunks"
        chunk_dir.mkdir(parents=True, exist_ok=True)
        chunk_files: list[Path] = []
        for start in range(0, len(clips), chunk_size):
            end = min(start + chunk_size, len(clips))
            chunk_mp4 = chunk_dir / f"chunk_{start:04d}.mp4"
            _join_clips_with_transitions(
                clips=clips[start:end],
                durations=durations[start:end],
                transitions=transitions[start:end],
                output_mp4=chunk_mp4,
                music_path=None,
            )
            chunk_files.append(chunk_mp4)
        concat_txt = chunk_dir / "concat.txt"
        concat_txt.write_text(
            "\n".join(f"file '{cf.resolve().as_posix()}'" for cf in chunk_files),
            encoding="utf-8",
        )
        if music_path is None:
            concat_cmd = [
                "ffmpeg",
                "-y",
                "-f",
                "concat",
                "-safe",
                "0",
                "-i",
                str(concat_txt),
                "-c",
                "copy",
                "-movflags",
                "+faststart",
                str(output_mp4),
            ]
        else:
            concat_cmd = [
                "ffmpeg",
                "-y",
                "-f",
                "concat",
                "-safe",
                "0",
                "-i",
                str(concat_txt),
                "-stream_loop",
                "-1",
                "-i",
                str(music_path),
                "-filter_complex",
                "[1:a]volume=0.14[bg];[0:a][bg]amix=inputs=2:duration=first:normalize=0[afinal]",
                "-map",
                "0:v",
                "-map",
                "[afinal]",
                "-c:v",
                "copy",
                "-c:a",
                "aac",
                "-b:a",
                "192k",
                "-movflags",
                "+faststart",
                str(output_mp4),
            ]
        subprocess.run(concat_cmd, capture_output=True, text=True, check=True)
        shutil.rmtree(chunk_dir, ignore_errors=True)
        return output_mp4

    inputs: list[str] = []
    for clip in clips:
        inputs.extend(["-i", str(clip)])
    if music_path is not None:
        inputs.extend(["-stream_loop", "-1", "-i", str(music_path)])

    filter_parts: list[str] = []
    for i in range(len(clips)):
        filter_parts.append(f"[{i}:v]fps={FPS},settb=AVTB,setsar=1,setpts=PTS-STARTPTS[vin{i}]")
        filter_parts.append(f"[{i}:a]aresample=44100,aformat=sample_fmts=fltp:channel_layouts=stereo,asetpts=PTS-STARTPTS[ain{i}]")

    v_curr = "vin0"
    a_curr = "ain0"
    curr_dur = durations[0]

    for idx in range(1, len(clips)):
        trans = transitions[idx - 1]
        d_next = durations[idx]
        v_out = f"v{idx}"
        a_out = f"a{idx}"

        if trans == "cut":
            filter_parts.append(f"[{v_curr}][vin{idx}]concat=n=2:v=1:a=0,settb=AVTB[{v_out}]")
            filter_parts.append(f"[{a_curr}][ain{idx}]concat=n=2:v=0:a=1[{a_out}]")
            curr_dur += d_next
        else:
            xfade_mode = "fadeblack" if trans == "dip_to_black" else "fade"
            base_ov = 0.5 if trans == "dip_to_black" else 0.4
            ov = min(base_ov, curr_dur * 0.35, d_next * 0.35)
            offset = max(0.0, curr_dur - ov)
            filter_parts.append(
                f"[{v_curr}][vin{idx}]xfade=transition={xfade_mode}:duration={ov:.3f}:offset={offset:.3f},settb=AVTB[{v_out}]"
            )
            filter_parts.append(f"[{a_curr}][ain{idx}]acrossfade=d={ov:.3f}:c1=tri:c2=tri[{a_out}]")
            curr_dur = curr_dur + d_next - ov

        v_curr = v_out
        a_curr = a_out

    if music_path is not None:
        music_idx = len(clips)
        filter_parts.append(f"[{music_idx}:a]volume=0.14[bgmusic]")
        filter_parts.append(
            f"[{a_curr}][bgmusic]amix=inputs=2:duration=first:normalize=0[afinal]"
        )
        a_curr = "afinal"

    cmd = [
        "ffmpeg",
        "-y",
        *inputs,
        "-filter_complex",
        ";".join(filter_parts),
        "-map",
        f"[{v_curr}]",
        "-map",
        f"[{a_curr}]",
        "-c:v",
        "libx264",
        "-preset",
        "veryfast",
        "-pix_fmt",
        "yuv420p",
        "-c:a",
        "aac",
        "-b:a",
        "192k",
        "-movflags",
        "+faststart",
        str(output_mp4),
    ]
    subprocess.run(cmd, capture_output=True, text=True, check=True)
    return output_mp4


def assemble_video(
    package: ProductionPackage,
    out_dir: str | Path,
    tts_provider: str = "edge",
    visual_provider: str = "procedural",
    voice: str | None = None,
    music_path: str | Path | None = None,
    pad_sec: float = 0.25,
    scene_audio_paths: list[Path] | None = None,
    burn_subtitles: bool = False,
    subtitle_style: str = "bold_yellow",
    animate_hook_only: bool = False,
    target_minutes: int | None = None,
) -> RenderArtifact:
    """Genera o usa audio existente, genera visuales, anima clips y exporta MP4 + SRT/ASS."""
    work_dir = Path(out_dir)
    audio_dir = work_dir / "audio"
    images_dir = work_dir / "images"
    clips_dir = work_dir / "clips"
    work_dir.mkdir(parents=True, exist_ok=True)
    clips_dir.mkdir(parents=True, exist_ok=True)

    width, height = resolution_for_format(package.format)
    clip_paths: list[Path] = []
    measured_durations: list[float] = []
    transitions: list[str] = []

    # Paso paralelo: genera audio (max 4 hilos) e imágenes (max 6 hilos)
    n_scenes = max(1, len(package.scenes))
    wav_paths: list[Path | None] = [None] * len(package.scenes)
    audio_durs: list[float] = [0.0] * len(package.scenes)
    effective_pads: list[float] = [0.0] * len(package.scenes)

    pending_tts: list[tuple[int, object]] = []
    for idx, scene in enumerate(package.scenes):
        if scene_audio_paths and idx < len(scene_audio_paths):
            wav_path = Path(scene_audio_paths[idx])
            wav_paths[idx] = wav_path
            audio_durs[idx] = probe_media_duration(wav_path)
            effective_pads[idx] = 0.0
        else:
            pending_tts.append((idx, scene))

    if pending_tts:
        tts_workers = 1 if tts_provider == "piper" else min(4, len(pending_tts))
        with ThreadPoolExecutor(max_workers=tts_workers) as tts_pool:
            tts_futures = {
                tts_pool.submit(
                    synthesize_scene_audio,
                    scene=sc,
                    out_dir=audio_dir,
                    provider=tts_provider,
                    voice=voice,
                ): idx
                for idx, sc in pending_tts
            }
            for fut, idx in tts_futures.items():
                wav_path, audio_dur = fut.result()
                wav_paths[idx] = wav_path
                audio_durs[idx] = audio_dur
                effective_pads[idx] = pad_sec

    if pending_tts and target_minutes:
        calibrated = calibrate_scene_durations(audio_durs, target_minutes=target_minutes, base_pad=pad_sec)
        for idx, _ in pending_tts:
            effective_pads[idx] = calibrated[idx]

    workers = 1 if visual_provider == "procedural" else min(6, n_scenes)
    img_paths: list[Path | None] = [None] * len(package.scenes)
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = {
            pool.submit(
                generate_scene_image,
                scene=scene,
                video_format=package.format,
                out_dir=images_dir,
                provider=visual_provider,
            ): idx
            for idx, scene in enumerate(package.scenes)
        }
        for fut, idx in futures.items():
            img_paths[idx] = fut.result()

    elapsed_offsets: list[float] = []
    acc = 0.0
    for idx in range(len(package.scenes)):
        elapsed_offsets.append(acc)
        acc += max(1.0, audio_durs[idx] + effective_pads[idx])

    clip_preset = "ultrafast" if len(package.scenes) > 40 else "veryfast"
    clip_workers = min(3, n_scenes)
    ordered_clips: list[Path | None] = [None] * len(package.scenes)
    ordered_durs: list[float] = [0.0] * len(package.scenes)
    ordered_trans: list[str] = [""] * len(package.scenes)

    def _build_one_clip(idx: int) -> tuple[Path, float, str]:
        scene = package.scenes[idx]
        img_path = img_paths[idx]
        wav_path = wav_paths[idx]
        assert img_path is not None and wav_path is not None
        clip_dur = round(max(1.0, audio_durs[idx] + effective_pads[idx]), 3)
        clip_path = clips_dir / f"clip_{scene.scene_id:03d}.mp4"
        motion = "static" if (animate_hook_only and elapsed_offsets[idx] >= 60.0) else scene.camera_motion
        _render_scene_clip(
            image_path=img_path,
            audio_path=wav_path,
            duration=clip_dur,
            camera_motion=motion,
            width=width,
            height=height,
            clip_path=clip_path,
            preset=clip_preset,
        )
        return clip_path, probe_media_duration(clip_path), scene.transition

    with ThreadPoolExecutor(max_workers=clip_workers) as clip_pool:
        clip_futs = {clip_pool.submit(_build_one_clip, idx): idx for idx in range(len(package.scenes))}
        for fut, idx in clip_futs.items():
            cpath, cdur, ctrans = fut.result()
            ordered_clips[idx] = cpath
            ordered_durs[idx] = cdur
            ordered_trans[idx] = ctrans

    clip_paths = [c for c in ordered_clips if c is not None]
    measured_durations = ordered_durs
    transitions = ordered_trans

    final_mp4 = work_dir / "final.mp4"
    music_file = Path(music_path) if music_path else None
    _join_clips_with_transitions(
        clips=clip_paths,
        durations=measured_durations,
        transitions=transitions,
        output_mp4=final_mp4,
        music_path=music_file,
    )

    srt_path = work_dir / "subtitles.srt"
    srt_path.write_text(render_srt(package, durations=measured_durations), encoding="utf-8")

    ass_path = work_dir / "subtitles.ass"
    ass_path.write_text(
        render_ass(package, durations=measured_durations, style_name=subtitle_style),
        encoding="utf-8",
    )

    if burn_subtitles:
        burn_subtitles_ffmpeg(final_mp4, ass_path, final_mp4)

    return RenderArtifact(
        video_path=final_mp4,
        srt_path=srt_path,
        ass_path=ass_path,
        durations=measured_durations,
    )
