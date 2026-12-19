"""Proveedores de síntesis de voz (Edge, ElevenLabs, OpenAI, Piper, Mock) + Auto-QA."""

from __future__ import annotations

import asyncio
import json
import os
import re
import subprocess
import urllib.error
import urllib.request
from pathlib import Path

from .models import Scene


def probe_media_duration(media_path: str | Path) -> float:
    """Mide la duración exacta en segundos de un archivo multimedia usando ffprobe."""
    cmd = [
        "ffprobe",
        "-v",
        "error",
        "-show_entries",
        "format=duration",
        "-of",
        "default=noprint_wrappers=1:nokey=1",
        str(media_path),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, check=True)
    return float(proc.stdout.strip())


def verify_audio_qa(wav_path: Path, min_duration_sec: float = 0.4) -> bool:
    """Auto-QA de audio: verifica duración mínima y que no sea silencio/corrupto."""
    if not wav_path.exists() or wav_path.stat().st_size < 1024:
        return False
    dur = probe_media_duration(wav_path)
    if dur < min_duration_sec:
        return False
    proc = subprocess.run(
        ["ffmpeg", "-i", str(wav_path), "-af", "volumedetect", "-f", "null", "-"],
        capture_output=True,
        text=True,
        check=False,
    )
    m = re.search(r"max_volume:\s*(-?[0-9.]+)\s*dB", proc.stderr or "")
    if m and float(m.group(1)) < -55.0:
        return False
    return True


def _normalize_to_wav(src_path: Path, wav_path: Path) -> Path:
    cmd = [
        "ffmpeg",
        "-y",
        "-i",
        str(src_path),
        "-ac",
        "2",
        "-ar",
        "44100",
        "-c:a",
        "pcm_s16le",
        str(wav_path),
    ]
    subprocess.run(cmd, capture_output=True, text=True, check=True)
    return wav_path


def _generate_mock_wav(duration_sec: float, out_wav: Path) -> Path:
    """Genera un WAV estéreo limpio sin conexión (útil para pruebas offline)."""
    dur = max(0.5, float(duration_sec))
    cmd = [
        "ffmpeg",
        "-y",
        "-f",
        "lavfi",
        "-i",
        "sine=frequency=240:sample_rate=44100:duration=0.14",
        "-f",
        "lavfi",
        "-i",
        f"anullsrc=r=44100:cl=stereo:d={dur:.3f}",
        "-filter_complex",
        "[0:a]volume=0.05,afade=t=out:st=0.04:d=0.10,"
        "aformat=sample_fmts=s16:channel_layouts=stereo[chime];"
        "[chime][1:a]amix=inputs=2:duration=longest:normalize=0[out]",
        "-map",
        "[out]",
        "-t",
        f"{dur:.3f}",
        "-ac",
        "2",
        "-ar",
        "44100",
        "-c:a",
        "pcm_s16le",
        str(out_wav),
    ]
    subprocess.run(cmd, capture_output=True, text=True, check=True)
    return out_wav


async def _edge_tts_save(text: str, voice: str, out_mp3: Path) -> None:
    import edge_tts  # type: ignore

    communicate = edge_tts.Communicate(text=text, voice=voice)
    await communicate.save(str(out_mp3))


def _generate_edge_tts(text: str, out_wav: Path, voice: str) -> Path:
    tmp_mp3 = out_wav.with_suffix(".mp3")
    asyncio.run(_edge_tts_save(text, voice, tmp_mp3))
    _normalize_to_wav(tmp_mp3, out_wav)
    tmp_mp3.unlink(missing_ok=True)
    return out_wav


def _generate_piper_tts(text: str, out_wav: Path) -> Path:
    piper_bin = os.getenv("IMPERIO_PIPER_BIN", "piper")
    piper_model = os.getenv("IMPERIO_PIPER_MODEL", "")
    if not piper_model:
        raise ValueError("IMPERIO_PIPER_MODEL es obligatorio para usar el proveedor 'piper'.")
    raw_wav = out_wav.with_suffix(".raw.wav")
    subprocess.run(
        [piper_bin, "--model", piper_model, "--output_file", str(raw_wav)],
        input=text,
        capture_output=True,
        text=True,
        check=True,
    )
    _normalize_to_wav(raw_wav, out_wav)
    raw_wav.unlink(missing_ok=True)
    return out_wav


def _generate_openai_tts(text: str, out_wav: Path, voice: str) -> Path:
    base_url = os.getenv("IMPERIO_TTS_BASE_URL", "https://api.openai.com/v1").rstrip("/")
    api_key = os.getenv("IMPERIO_TTS_API_KEY") or os.getenv("OPENAI_API_KEY") or os.getenv("IMPERIO_LLM_API_KEY", "")
    model = os.getenv("IMPERIO_TTS_MODEL", "tts-1")
    if not api_key:
        raise ValueError("IMPERIO_TTS_API_KEY / OPENAI_API_KEY no está configurada.")

    openai_voice = voice if voice in ("alloy", "ash", "coral", "echo", "fable", "onyx", "nova", "sage", "shimmer") else "onyx"
    body = json.dumps({"model": model, "input": text, "voice": openai_voice}).encode("utf-8")
    req = urllib.request.Request(
        f"{base_url}/audio/speech",
        data=body,
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {api_key}"},
        method="POST",
    )
    tmp_mp3 = out_wav.with_suffix(".mp3")
    try:
        with urllib.request.urlopen(req, timeout=90) as resp:
            tmp_mp3.write_bytes(resp.read())
    except urllib.error.URLError as exc:
        raise RuntimeError(f"Error llamando a TTS OpenAI-compatible: {exc}") from exc

    _normalize_to_wav(tmp_mp3, out_wav)
    tmp_mp3.unlink(missing_ok=True)
    return out_wav


def _generate_elevenlabs_tts(text: str, out_wav: Path, voice: str) -> Path:
    api_key = os.getenv("ELEVENLABS_API_KEY", "").strip()
    if not api_key:
        raise ValueError("ELEVENLABS_API_KEY no está configurada.")
    voice_id = (
        os.getenv("ELEVENLABS_VOICE_ID", "").strip()
        or os.getenv("IMPERIO_ELEVENLABS_VOICE_ID", "").strip()
        or (voice if re.match(r"^[A-Za-z0-9]{15,32}$", voice) else "JBFqnCBsd6RMkjVDRZzb")
    )
    model_id = os.getenv("IMPERIO_ELEVENLABS_MODEL", "eleven_flash_v2_5")
    body = json.dumps(
        {
            "text": text,
            "model_id": model_id,
            "voice_settings": {"stability": 0.5, "similarity_boost": 0.78},
        }
    ).encode("utf-8")
    req = urllib.request.Request(
        f"https://api.elevenlabs.io/v1/text-to-speech/{voice_id}",
        data=body,
        headers={
            "Content-Type": "application/json",
            "Accept": "audio/mpeg",
            "xi-api-key": api_key,
        },
        method="POST",
    )
    tmp_mp3 = out_wav.with_suffix(".mp3")
    try:
        with urllib.request.urlopen(req, timeout=90) as resp:
            tmp_mp3.write_bytes(resp.read())
    except urllib.error.URLError as exc:
        raise RuntimeError(f"Error en ElevenLabs TTS: {exc}") from exc

    _normalize_to_wav(tmp_mp3, out_wav)
    tmp_mp3.unlink(missing_ok=True)
    return out_wav


def _generate_dubvoice_tts(text: str, out_wav: Path, voice: str) -> Path:
    """Genera voz humana vía DubVoice / Dubverse REST API (POST https://audio.dubverse.ai/api/tts)."""
    api_key = os.getenv("DUBVOICE_API_KEY", "").strip()
    if not api_key:
        raise ValueError("DUBVOICE_API_KEY no está configurada.")
    endpoint = os.getenv("IMPERIO_DUBVOICE_URL", "https://audio.dubverse.ai/api/tts").strip()
    speaker_no = int(voice) if str(voice).isdigit() else int(os.getenv("IMPERIO_DUBVOICE_SPEAKER", "1195"))
    body = json.dumps(
        {
            "text": text,
            "speaker_no": speaker_no,
            "config": {"use_streaming_response": False},
        }
    ).encode("utf-8")
    req = urllib.request.Request(
        endpoint,
        data=body,
        headers={
            "Content-Type": "application/json",
            "X-API-Key": api_key,
            "Authorization": f"Bearer {api_key}",
        },
        method="POST",
    )
    tmp_audio = out_wav.with_suffix(".dub.bin")
    try:
        with urllib.request.urlopen(req, timeout=90) as resp:
            raw = resp.read()
            ctype = str(resp.headers.get("Content-Type", "")).lower()
    except urllib.error.URLError as exc:
        raise RuntimeError(f"Error en DubVoice TTS: {exc}") from exc

    if "application/json" in ctype or raw.lstrip().startswith(b"{"):
        data = json.loads(raw.decode("utf-8"))
        audio_url = data.get("audio_url") or data.get("url") or (data.get("data") or {}).get("url")
        if not audio_url:
            raise RuntimeError(f"DubVoice no devolvió URL de audio: {data}")
        with urllib.request.urlopen(str(audio_url), timeout=60) as dl:
            raw = dl.read()
    tmp_audio.write_bytes(raw)
    try:
        _normalize_to_wav(tmp_audio, out_wav)
    finally:
        tmp_audio.unlink(missing_ok=True)
    return out_wav


def _generate_ai33_tts(text: str, out_wav: Path, voice: str) -> Path:
    """Conector opcional para ai33.pro si se proporciona AI33_API_KEY + endpoint compatible ElevenLabs."""
    api_key = os.getenv("AI33_API_KEY", "").strip()
    if not api_key:
        raise ValueError("AI33_API_KEY no está configurada.")
    base_url = os.getenv("IMPERIO_AI33_URL", "").strip().rstrip("/")
    if not base_url:
        raise ValueError("ai33.pro no tiene API pública estándar; configura IMPERIO_AI33_URL o usa ElevenLabs/DubVoice/Edge.")
    voice_id = voice or os.getenv("ELEVENLABS_VOICE_ID", "JBFqnCBsd6RMkjVDRZzb")
    body = json.dumps({"text": text, "model_id": "eleven_multilingual_v2"}).encode("utf-8")
    req = urllib.request.Request(
        f"{base_url}/v1/text-to-speech/{voice_id}",
        data=body,
        headers={"Content-Type": "application/json", "xi-api-key": api_key, "Authorization": f"Bearer {api_key}"},
        method="POST",
    )
    tmp_mp3 = out_wav.with_suffix(".ai33.mp3")
    try:
        with urllib.request.urlopen(req, timeout=90) as resp:
            tmp_mp3.write_bytes(resp.read())
        _normalize_to_wav(tmp_mp3, out_wav)
    finally:
        tmp_mp3.unlink(missing_ok=True)
    return out_wav


def synthesize_scene_audio(
    scene: Scene,
    out_dir: str | Path,
    provider: str = "edge",
    voice: str | None = None,
    enable_qa: bool = True,
) -> tuple[Path, float]:
    """Genera el WAV normalizado de una escena con Auto-QA de audio."""
    target_dir = Path(out_dir)
    target_dir.mkdir(parents=True, exist_ok=True)
    out_wav = target_dir / f"scene_{scene.scene_id:03d}.wav"
    selected_voice = voice or os.getenv("IMPERIO_TTS_VOICE", "es-ES-AlvaroNeural")

    max_attempts = 2 if (enable_qa and provider != "mock") else 1
    for attempt in range(max_attempts):
        if provider == "mock":
            _generate_mock_wav(scene.duration_sec, out_wav)
        elif provider == "edge":
            _generate_edge_tts(scene.narration_text, out_wav, selected_voice)
        elif provider == "piper":
            _generate_piper_tts(scene.narration_text, out_wav)
        elif provider == "openai":
            _generate_openai_tts(scene.narration_text, out_wav, selected_voice)
        elif provider == "elevenlabs":
            _generate_elevenlabs_tts(scene.narration_text, out_wav, selected_voice)
        elif provider == "dubvoice":
            _generate_dubvoice_tts(scene.narration_text, out_wav, selected_voice)
        elif provider == "ai33":
            _generate_ai33_tts(scene.narration_text, out_wav, selected_voice)
        else:
            raise ValueError(f"Proveedor TTS no soportado: '{provider}'.")

        if not enable_qa or provider == "mock" or verify_audio_qa(out_wav):
            break
        if attempt == max_attempts - 1:
            break

    actual_duration = probe_media_duration(out_wav)
    return out_wav, actual_duration
