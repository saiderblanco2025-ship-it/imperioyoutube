"""Conectores de Video IA: Animación Image-to-Video con Kie.ai y Avatar Presentador con HeyGen."""

from __future__ import annotations

import base64
import json
import os
import subprocess
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any


def _download_bytes(url: str, timeout: int = 90) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 ImperioStudio/2.0"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


def animate_image_kie_ai(
    image_path: Path,
    audio_path: Path,
    prompt: str,
    target_duration: float,
    width: int,
    height: int,
    out_mp4: Path,
) -> Path:
    """Anima una escena estática vía Kie.ai Image-to-Video y la sincroniza con su narración."""
    api_key = os.getenv("KIE_API_KEY", "").strip()
    if not api_key:
        raise ValueError("KIE_API_KEY no está configurada.")

    base_url = os.getenv("IMPERIO_KIE_URL", "https://api.kie.ai/api/v1").rstrip("/")
    model = os.getenv("IMPERIO_KIE_MODEL", "kling-2.6/image-to-video").strip() or "kling-2.6/image-to-video"
    img_b64 = base64.b64encode(image_path.read_bytes()).decode("ascii")
    data_uri = f"data:image/png;base64,{img_b64}"

    body = json.dumps(
        {
            "model": model,
            "input": {
                "prompt": f"{prompt[:320]}, subtle cinematic natural motion, smooth camera drift",
                "image_urls": [data_uri],
            },
        }
    ).encode("utf-8")
    req = urllib.request.Request(
        f"{base_url}/jobs/createTask",
        data=body,
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=45) as resp:
            created = json.loads(resp.read().decode("utf-8"))
    except urllib.error.URLError as exc:
        raise RuntimeError(f"Error llamando a Kie.ai: {exc}") from exc

    task_id = created.get("taskId") or created.get("id") or (created.get("data") or {}).get("taskId")
    if not task_id:
        raise RuntimeError(f"Kie.ai no devolvió taskId: {created}")

    video_url = ""
    deadline = time.time() + 240
    while time.time() < deadline:
        qreq = urllib.request.Request(
            f"{base_url}/jobs/recordInfo?taskId={urllib.parse.quote(str(task_id))}",
            headers={"Authorization": f"Bearer {api_key}"},
        )
        with urllib.request.urlopen(qreq, timeout=30) as qresp:
            info = json.loads(qresp.read().decode("utf-8"))
        data = info.get("data") or info
        state = str(data.get("state") or data.get("status") or "").lower()
        if state in ("success", "completed"):
            res_json = data.get("resultJson")
            if isinstance(res_json, str):
                try:
                    res_json = json.loads(res_json)
                except Exception:
                    res_json = {}
            urls = (res_json or {}).get("resultUrls") or data.get("results") or []
            if urls:
                video_url = str(urls[0].get("url") if isinstance(urls[0], dict) else urls[0])
                break
            raise RuntimeError(f"Kie.ai completó sin URL de video: {info}")
        if state in ("fail", "failed", "error"):
            raise RuntimeError(f"Kie.ai falló: {data.get('failMsg') or data}")
        time.sleep(3.0)

    if not video_url:
        raise TimeoutError("Kie.ai excedió el tiempo de espera.")

    raw_mp4 = out_mp4.with_suffix(".kie_raw.mp4")
    raw_mp4.write_bytes(_download_bytes(video_url))
    try:
        out_mp4.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(
            [
                "ffmpeg",
                "-y",
                "-stream_loop",
                "-1",
                "-i",
                str(raw_mp4),
                "-i",
                str(audio_path),
                "-t",
                f"{max(1.0, float(target_duration)):.3f}",
                "-vf",
                f"scale={width}:{height}:force_original_aspect_ratio=increase,crop={width}:{height},fps=30,format=yuv420p",
                "-map",
                "0:v:0",
                "-map",
                "1:a:0",
                "-c:v",
                "libx264",
                "-preset",
                "veryfast",
                "-c:a",
                "aac",
                "-b:a",
                "192k",
                "-shortest",
                str(out_mp4),
            ],
            capture_output=True,
            text=True,
            check=True,
        )
    finally:
        raw_mp4.unlink(missing_ok=True)
    return out_mp4


def generate_heygen_avatar_video(
    script: str,
    out_mp4: Path,
    video_format: str = "16:9",
    avatar_id: str = "",
    voice_id: str = "",
) -> dict[str, Any]:
    """Genera un video con avatar presentador IA vía HeyGen API v2."""
    api_key = os.getenv("HEYGEN_API_KEY", "").strip()
    if not api_key:
        raise ValueError("HEYGEN_API_KEY no está configurada.")

    clean_script = script.strip()
    if not clean_script:
        raise ValueError("El guion para el avatar HeyGen está vacío.")

    chosen_avatar = avatar_id.strip() or os.getenv("IMPERIO_HEYGEN_AVATAR_ID", "Adriana_Nurse_Front_public")
    chosen_voice = voice_id.strip() or os.getenv("IMPERIO_HEYGEN_VOICE_ID", "1bd001e7e50f421d891986aad5158bc8")
    dim = {"width": 720, "height": 1280} if video_format == "9:16" else {"width": 1280, "height": 720}

    body = json.dumps(
        {
            "video_inputs": [
                {
                    "character": {
                        "type": "avatar",
                        "avatar_id": chosen_avatar,
                        "avatar_style": "normal",
                    },
                    "voice": {
                        "type": "text",
                        "input_text": clean_script[:4500],
                        "voice_id": chosen_voice,
                    },
                }
            ],
            "dimension": dim,
        }
    ).encode("utf-8")
    req = urllib.request.Request(
        "https://api.heygen.com/v2/video/generate",
        data=body,
        headers={
            "X-Api-Key": api_key,
            "Content-Type": "application/json",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=45) as resp:
            created = json.loads(resp.read().decode("utf-8"))
    except urllib.error.URLError as exc:
        raise RuntimeError(f"Error llamando a HeyGen API: {exc}") from exc

    video_id = (created.get("data") or {}).get("video_id")
    if not video_id:
        raise RuntimeError(f"HeyGen no devolvió video_id: {created}")

    deadline = time.time() + 300
    video_url = ""
    while time.time() < deadline:
        sreq = urllib.request.Request(
            f"https://api.heygen.com/v1/video_status.get?video_id={urllib.parse.quote(str(video_id))}",
            headers={"X-Api-Key": api_key},
        )
        with urllib.request.urlopen(sreq, timeout=30) as sresp:
            st = json.loads(sresp.read().decode("utf-8"))
        data = st.get("data") or {}
        status = str(data.get("status", "")).lower()
        if status == "completed" and data.get("video_url"):
            video_url = str(data["video_url"])
            break
        if status == "failed":
            raise RuntimeError(f"HeyGen falló: {data.get('error') or st}")
        time.sleep(4.0)

    if not video_url:
        raise TimeoutError("HeyGen excedió el tiempo límite de renderizado.")

    out_mp4.parent.mkdir(parents=True, exist_ok=True)
    out_mp4.write_bytes(_download_bytes(video_url, timeout=120))
    return {
        "video_id": video_id,
        "avatar_id": chosen_avatar,
        "voice_id": chosen_voice,
        "video_path": str(out_mp4),
    }
