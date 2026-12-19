"""Entrada de audio: transcripción STT y segmentación temporal sincronizada."""

from __future__ import annotations

import json
import mimetypes
import os
import re
import shutil
import subprocess
import urllib.error
import urllib.parse
import urllib.request
import uuid
from dataclasses import dataclass
from pathlib import Path

from .director import create_production_package
from .models import ProductionPackage
from .tts import probe_media_duration


@dataclass
class TranscriptionSegment:
    """Segmento transcrito con marca de tiempo real en el audio origen."""

    start_sec: float
    end_sec: float
    text: str


@dataclass
class TranscriptionResult:
    """Resultado completo de transcripción de audio."""

    text: str
    segments: list[TranscriptionSegment]
    provider_used: str
    duration_sec: float


def _detect_speech_boundaries(audio_path: Path, total_duration: float) -> list[tuple[float, float]]:
    """Usa FFmpeg silencedetect para dividir audio en intervalos aproximados."""
    cmd = [
        "ffmpeg",
        "-i",
        str(audio_path),
        "-af",
        "silencedetect=noise=-35dB:d=0.35",
        "-f",
        "null",
        "-",
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    stderr = proc.stderr or ""
    starts = [float(m) for m in re.findall(r"silence_start:\s*([0-9.]+)", stderr)]
    ends = [float(m) for m in re.findall(r"silence_end:\s*([0-9.]+)", stderr)]

    cut_points = [0.0]
    for s, e in zip(starts, ends):
        mid = round((s + e) / 2.0, 2)
        if mid - cut_points[-1] >= 3.5 and total_duration - mid >= 2.5:
            cut_points.append(mid)
    cut_points.append(round(total_duration, 2))
    return [(cut_points[i], cut_points[i + 1]) for i in range(len(cut_points) - 1)]


def _resolve_whisper_model() -> Path | None:
    env_val = os.getenv("IMPERIO_WHISPER_MODEL", "").strip()
    candidates = []
    if env_val:
        p = Path(env_val)
        if not p.is_absolute():
            p = Path(__file__).resolve().parents[2] / p
        candidates.append(p)
    candidates.append(Path(__file__).resolve().parents[2] / "models" / "ggml-tiny.bin")
    for cand in candidates:
        if cand.exists() and cand.is_file():
            return cand
    return None


def _transcribe_ffmpeg_whisper(audio_path: Path, language: str) -> TranscriptionResult:
    """Transcribe localmente usando el filtro whisper.cpp integrado en FFmpeg 9.1."""
    model_path = _resolve_whisper_model()
    if model_path is None:
        raise FileNotFoundError("No se encontró el modelo whisper.cpp (models/ggml-tiny.bin).")

    out_json = model_path.parent / f".tmp_stt_{uuid.uuid4().hex}.json"
    lang_code = (language or "es").split("-")[0].lower()
    cmd = [
        "ffmpeg",
        "-y",
        "-i",
        str(audio_path.resolve()),
        "-af",
        f"whisper=model={model_path.name}:language={lang_code}:format=json:destination={out_json.name}",
        "-f",
        "null",
        "-",
    ]
    try:
        subprocess.run(cmd, cwd=str(model_path.parent), capture_output=True, text=True, check=True)
        raw_lines = out_json.read_text(encoding="utf-8").splitlines() if out_json.exists() else []
    finally:
        out_json.unlink(missing_ok=True)

    segments: list[TranscriptionSegment] = []
    for line in raw_lines:
        line = line.strip()
        if not line:
            continue
        item = json.loads(line)
        txt = re.sub(r"\[[^\]]+\]", "", str(item.get("text", ""))).strip()
        if not txt:
            continue
        start_s = round(float(item.get("start", 0)) / 1000.0, 2)
        end_s = round(float(item.get("end", 0)) / 1000.0, 2)
        segments.append(TranscriptionSegment(start_s, max(start_s + 0.1, end_s), txt))

    full_text = " ".join(s.text for s in segments).strip()
    if not full_text:
        raise RuntimeError("El audio no produjo texto reconocible con whisper.cpp.")
    duration = probe_media_duration(audio_path)
    return TranscriptionResult(full_text, segments, "ffmpeg_whisper", duration)


def _transcribe_faster_whisper(audio_path: Path, language: str, model_size: str) -> TranscriptionResult:
    from faster_whisper import WhisperModel  # type: ignore

    model = WhisperModel(model_size, device="cpu", compute_type="int8")
    raw_segments, _info = model.transcribe(str(audio_path), language=language)
    segments = [
        TranscriptionSegment(round(seg.start, 2), round(seg.end, 2), seg.text.strip())
        for seg in raw_segments
        if seg.text.strip()
    ]
    full_text = " ".join(seg.text for seg in segments).strip()
    duration = probe_media_duration(audio_path)
    return TranscriptionResult(full_text, segments, "faster_whisper", duration)


def _transcribe_openai_stt(audio_path: Path, language: str) -> TranscriptionResult:
    base_url = os.getenv("IMPERIO_STT_BASE_URL", "https://api.openai.com/v1").rstrip("/")
    api_key = os.getenv("IMPERIO_STT_API_KEY", os.getenv("IMPERIO_LLM_API_KEY", ""))
    model = os.getenv("IMPERIO_STT_MODEL", "whisper-1")
    if not api_key:
        raise ValueError("IMPERIO_STT_API_KEY no está configurada.")

    boundary = f"----ImperioBoundary{uuid.uuid4().hex}"
    file_bytes = audio_path.read_bytes()
    parts: list[bytes] = []
    for name, val in (
        ("model", model),
        ("language", language),
        ("response_format", "verbose_json"),
    ):
        parts.append(
            f"--{boundary}\r\nContent-Disposition: form-data; name=\"{name}\"\r\n\r\n{val}\r\n".encode("utf-8")
        )
    parts.append(
        (
            f"--{boundary}\r\n"
            f"Content-Disposition: form-data; name=\"file\"; filename=\"{audio_path.name}\"\r\n"
            f"Content-Type: application/octet-stream\r\n\r\n"
        ).encode("utf-8")
        + file_bytes
        + f"\r\n--{boundary}--\r\n".encode("utf-8")
    )
    body = b"".join(parts)
    req = urllib.request.Request(
        f"{base_url}/audio/transcriptions",
        data=body,
        headers={
            "Content-Type": f"multipart/form-data; boundary={boundary}",
            "Authorization": f"Bearer {api_key}",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=120) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
    except urllib.error.URLError as exc:
        raise RuntimeError(f"Error en STT OpenAI-compatible: {exc}") from exc

    segments = [
        TranscriptionSegment(round(float(s["start"]), 2), round(float(s["end"]), 2), str(s["text"]).strip())
        for s in payload.get("segments", [])
        if str(s.get("text", "")).strip()
    ]
    full_text = str(payload.get("text", "")).strip() or " ".join(s.text for s in segments)
    duration = probe_media_duration(audio_path)
    return TranscriptionResult(full_text, segments, "openai", duration)


def _transcribe_deepgram_stt(audio_path: Path, language: str) -> TranscriptionResult:
    """Transcripción palabra a palabra usando Deepgram Nova-2/3."""
    api_key = os.getenv("DEEPGRAM_API_KEY", "").strip()
    if not api_key:
        raise ValueError("DEEPGRAM_API_KEY no está configurada.")
    model = os.getenv("IMPERIO_DEEPGRAM_MODEL", "nova-2").strip() or "nova-2"
    lang_code = (language or "es").split("-")[0].lower()
    qs = urllib.parse.urlencode(
        {
            "model": model,
            "language": lang_code,
            "smart_format": "true",
            "punctuate": "true",
            "utterances": "true",
        }
    )
    ctype = mimetypes.guess_type(str(audio_path))[0] or "audio/wav"
    req = urllib.request.Request(
        f"https://api.deepgram.com/v1/listen?{qs}",
        data=audio_path.read_bytes(),
        headers={
            "Authorization": f"Token {api_key}",
            "Content-Type": ctype,
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=120) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
    except urllib.error.URLError as exc:
        raise RuntimeError(f"Error en Deepgram STT: {exc}") from exc

    results = payload.get("results") or {}
    utterances = results.get("utterances") or []
    segments: list[TranscriptionSegment] = []
    for utt in utterances:
        txt = str(utt.get("transcript", "")).strip()
        if txt:
            segments.append(
                TranscriptionSegment(
                    round(float(utt.get("start", 0.0)), 2),
                    round(float(utt.get("end", 0.0)), 2),
                    txt,
                )
            )
    full_text = ""
    channels_res = results.get("channels") or []
    if channels_res:
        alts = channels_res[0].get("alternatives") or []
        if alts:
            full_text = str(alts[0].get("transcript", "")).strip()
    if not full_text:
        full_text = " ".join(s.text for s in segments).strip()
    if not segments and full_text:
        duration = probe_media_duration(audio_path)
        segments = [TranscriptionSegment(0.0, round(duration, 2), full_text)]
    else:
        duration = probe_media_duration(audio_path)
    return TranscriptionResult(full_text, segments, "deepgram", duration)


def _transcribe_fallback(
    audio_path: Path,
    fallback_script: str | None = None,
) -> TranscriptionResult:
    """Respaldo offline basado en duración real y silencios FFmpeg."""
    duration = probe_media_duration(audio_path)
    if fallback_script and fallback_script.strip():
        text = fallback_script.strip()
        words = text.split()
        intervals = _detect_speech_boundaries(audio_path, duration)
        if len(intervals) == 1 and duration > 7.5:
            count = max(1, round(duration / 5.5))
            step = duration / count
            intervals = [(round(i * step, 2), round((i + 1) * step, 2)) for i in range(count)]
        total_dur = max(0.1, duration)
        segments: list[TranscriptionSegment] = []
        cursor = 0
        for idx, (start, end) in enumerate(intervals):
            if idx == len(intervals) - 1:
                chunk_words = words[cursor:]
            else:
                share = max(1, int(round(len(words) * ((end - start) / total_dur))))
                chunk_words = words[cursor : cursor + share]
                cursor += share
            if chunk_words:
                segments.append(TranscriptionSegment(start, end, " ".join(chunk_words)))
        return TranscriptionResult(text, segments, "fallback_aligned", duration)

    raise RuntimeError(
        "No hay proveedor STT disponible (instala 'faster-whisper' o configura IMPERIO_STT_API_KEY), "
        "o proporciona --script junto con --audio para alinear el texto al audio."
    )


def transcribe_audio(
    audio_path: str | Path,
    provider: str = "auto",
    language: str = "es",
    model_size: str = "base",
    fallback_script: str | None = None,
) -> TranscriptionResult:
    """Transcribe un archivo de audio usando faster-whisper, API compatible o respaldo."""
    path = Path(audio_path)
    if not path.exists():
        raise FileNotFoundError(f"Archivo de audio no encontrado: {path}")

    if provider == "faster_whisper":
        return _transcribe_faster_whisper(path, language, model_size)
    if provider == "ffmpeg_whisper":
        return _transcribe_ffmpeg_whisper(path, language)
    if provider == "deepgram":
        return _transcribe_deepgram_stt(path, language)
    if provider == "openai":
        return _transcribe_openai_stt(path, language)
    if provider == "fallback":
        return _transcribe_fallback(path, fallback_script=fallback_script)
    if provider != "auto":
        raise ValueError(f"Proveedor STT no soportado: '{provider}'.")

    if os.getenv("DEEPGRAM_API_KEY"):
        try:
            return _transcribe_deepgram_stt(path, language)
        except Exception:
            pass
    try:
        return _transcribe_faster_whisper(path, language, model_size)
    except ImportError:
        pass
    if _resolve_whisper_model() is not None:
        try:
            return _transcribe_ffmpeg_whisper(path, language)
        except Exception:
            pass
    if os.getenv("IMPERIO_STT_API_KEY") or os.getenv("IMPERIO_LLM_API_KEY"):
        try:
            return _transcribe_openai_stt(path, language)
        except Exception:
            pass
    return _transcribe_fallback(path, fallback_script=fallback_script)


def slice_audio_for_package(
    source_audio: str | Path,
    package: ProductionPackage,
    out_dir: str | Path,
) -> list[Path]:
    """Recorta el audio original en WAVs normalizados alineados proporcionalmente por escena."""
    src = Path(source_audio)
    target_dir = Path(out_dir)
    target_dir.mkdir(parents=True, exist_ok=True)
    total_audio_dur = probe_media_duration(src)
    total_words = max(1, sum(len(s.narration_text.split()) for s in package.scenes))

    sliced_paths: list[Path] = []
    cursor = 0.0
    for idx, scene in enumerate(package.scenes):
        if idx == len(package.scenes) - 1:
            seg_dur = max(0.6, total_audio_dur - cursor)
        else:
            ratio = len(scene.narration_text.split()) / total_words
            seg_dur = max(0.6, round(total_audio_dur * ratio, 3))
        out_wav = target_dir / f"scene_{scene.scene_id:03d}.wav"
        cmd = [
            "ffmpeg",
            "-y",
            "-ss",
            f"{cursor:.3f}",
            "-t",
            f"{seg_dur:.3f}",
            "-i",
            str(src),
            "-ac",
            "2",
            "-ar",
            "44100",
            "-c:a",
            "pcm_s16le",
            str(out_wav),
        ]
        subprocess.run(cmd, capture_output=True, text=True, check=True)
        scene.duration_sec = round(probe_media_duration(out_wav), 2)
        sliced_paths.append(out_wav)
        cursor += seg_dur
    return sliced_paths


def build_package_from_audio(
    audio_path: str | Path,
    out_audio_dir: str | Path,
    video_format: str = "16:9",
    stt_provider: str = "auto",
    director_mode: str = "auto",
    language: str = "es",
    fallback_script: str | None = None,
    style_override: str | None = None,
) -> tuple[ProductionPackage, list[Path], TranscriptionResult]:
    """Transcribe un audio, genera el ProductionPackage y recorta WAVs por escena."""
    transcription = transcribe_audio(
        audio_path=audio_path,
        provider=stt_provider,
        language=language,
        fallback_script=fallback_script,
    )
    package = create_production_package(
        script=transcription.text,
        video_format=video_format,
        mode=director_mode,
        style_override=style_override,
    )
    scene_wavs = slice_audio_for_package(audio_path, package, out_audio_dir)
    _ = shutil.which("ffmpeg")
    return package, scene_wavs, transcription
