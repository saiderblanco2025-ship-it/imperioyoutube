"""Generadores visuales: ComfyUI, Together, fal.ai, Gemini Imagen, OpenAI, Pollinations y Procedural."""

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

from .models import Scene

_SCENE_PALETTES = (
    ("0x0B1320", "0x1D4E68", "0xD97706"),
    ("0x111827", "0x312E81", "0x0EA5E9"),
    ("0x141619", "0x3F3F46", "0x10B981"),
    ("0x1A1215", "0x7C2D12", "0xF59E0B"),
)


def resolution_for_format(video_format: str) -> tuple[int, int]:
    """Devuelve (ancho, alto) Full HD según la relación de aspecto."""
    if video_format == "9:16":
        return 1080, 1920
    return 1920, 1080


def _normalize_image_bytes(raw_bytes: bytes, video_format: str, out_png: Path) -> Path:
    """Valida firma de imagen y normaliza resolución exacta a PNG."""
    is_image = (
        raw_bytes.startswith(b"\x89PNG")
        or raw_bytes.startswith(b"\xff\xd8\xff")
        or (raw_bytes[:4] == b"RIFF" and raw_bytes[8:12] == b"WEBP")
    )
    if not is_image or len(raw_bytes) < 2048:
        raise RuntimeError("El proveedor no devolvió un archivo de imagen válido.")

    target_w, target_h = resolution_for_format(video_format)
    tmp_raw = out_png.with_suffix(".dl.img")
    tmp_raw.write_bytes(raw_bytes)
    try:
        subprocess.run(
            [
                "ffmpeg",
                "-y",
                "-i",
                str(tmp_raw),
                "-vf",
                f"scale={target_w}:{target_h}:force_original_aspect_ratio=increase,crop={target_w}:{target_h}",
                "-frames:v",
                "1",
                str(out_png),
            ],
            capture_output=True,
            text=True,
            check=True,
        )
    finally:
        tmp_raw.unlink(missing_ok=True)
    return out_png


def _generate_procedural_png(scene: Scene, video_format: str, out_png: Path) -> Path:
    """Genera un fotograma atmosférico sin texto con FFmpeg para pruebas o fallback."""
    width, height = resolution_for_format(video_format)
    bg, mid, accent = _SCENE_PALETTES[(scene.scene_id - 1) % len(_SCENE_PALETTES)]
    box_w = int(width * 0.62)
    box_h = int(height * 0.44)
    box_x = int((width - box_w) / 2 + ((scene.scene_id % 3) - 1) * width * 0.08)
    box_y = int((height - box_h) / 2)

    filter_expr = (
        f"drawgrid=w=120:h=120:t=1:c=white@0.04,"
        f"drawbox=x={box_x}:y={box_y}:w={box_w}:h={box_h}:color={mid}@0.35:t=fill,"
        f"drawbox=x={box_x}:y={box_y}:w={box_w}:h={box_h}:color={accent}@0.65:t=3,"
        f"vignette=PI/4"
    )
    cmd = [
        "ffmpeg",
        "-y",
        "-f",
        "lavfi",
        "-i",
        f"color=c={bg}:s={width}x{height}:d=1",
        "-vf",
        filter_expr,
        "-frames:v",
        "1",
        str(out_png),
    ]
    subprocess.run(cmd, capture_output=True, text=True, check=True)
    return out_png


def _generate_pollinations_image(scene: Scene, video_format: str, out_png: Path) -> Path:
    """Genera imagen IA gratuita vía Pollinations (sin API key)."""
    width, height = (768, 1344) if video_format == "9:16" else (1280, 720)
    model = os.getenv("IMPERIO_POLLINATIONS_MODEL", "flux")
    encoded = urllib.parse.quote(scene.image_prompt[:750], safe="")
    url = (
        f"https://image.pollinations.ai/prompt/{encoded}"
        f"?width={width}&height={height}&nologo=true&seed={1000 + scene.scene_id}&model={urllib.parse.quote(model)}"
    )
    req = urllib.request.Request(url, headers={"User-Agent": "ImperioYouTube/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            raw_bytes = resp.read()
    except urllib.error.URLError as exc:
        raise RuntimeError(f"Error en Pollinations: {exc}") from exc
    return _normalize_image_bytes(raw_bytes, video_format, out_png)


def _download_url_bytes(url: str, timeout: int = 60) -> bytes:
    """Descarga bytes desde CDN con User-Agent explícito para evitar HTTP 403."""
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 ImperioYouTube/1.0"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


def _generate_together_image(scene: Scene, video_format: str, out_png: Path) -> Path:
    """Genera imagen vía Together AI serverless (Qwen/Qwen-Image-2.0)."""
    api_key = os.getenv("TOGETHER_API_KEY") or os.getenv("IMPERIO_IMAGE_API_KEY", "")
    if not api_key:
        raise ValueError("TOGETHER_API_KEY no está configurada.")
    model = os.getenv("IMPERIO_TOGETHER_IMAGE_MODEL", "Qwen/Qwen-Image-2.0")
    width, height = (768, 1344) if video_format == "9:16" else (1344, 768)
    body = json.dumps(
        {
            "model": model,
            "prompt": scene.image_prompt,
            "width": width,
            "height": height,
            "n": 1,
        }
    ).encode("utf-8")
    req = urllib.request.Request(
        "https://api.together.xyz/v1/images/generations",
        data=body,
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {api_key}",
            "User-Agent": "ImperioYouTube/1.0",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=90) as resp:
        payload = json.loads(resp.read().decode("utf-8"))
    item = payload["data"][0]
    if "b64_json" in item:
        return _normalize_image_bytes(base64.b64decode(item["b64_json"]), video_format, out_png)
    return _normalize_image_bytes(_download_url_bytes(item["url"]), video_format, out_png)


def _generate_fal_image(scene: Scene, video_format: str, out_png: Path) -> Path:
    """Genera imagen vía fal.ai (Flux Schnell/Dev/Kontext)."""
    fal_key = os.getenv("FAL_KEY", "").strip()
    if not fal_key:
        raise ValueError("FAL_KEY no está configurada.")
    model_path = os.getenv("IMPERIO_FAL_IMAGE_MODEL", "fal-ai/flux/schnell").strip("/")
    image_size = "portrait_16_9" if video_format == "9:16" else "landscape_16_9"
    body = json.dumps(
        {
            "prompt": scene.image_prompt,
            "image_size": image_size,
            "num_images": 1,
        }
    ).encode("utf-8")
    req = urllib.request.Request(
        f"https://fal.run/{model_path}",
        data=body,
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Key {fal_key}",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=90) as resp:
        payload = json.loads(resp.read().decode("utf-8"))
    img_url = payload["images"][0]["url"]
    return _normalize_image_bytes(_download_url_bytes(img_url), video_format, out_png)


def _generate_gemini_image(scene: Scene, video_format: str, out_png: Path) -> Path:
    """Genera imagen vía Google Gemini Image / Imagen API."""
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not api_key:
        raise ValueError("GEMINI_API_KEY no está configurada.")
    model = os.getenv("IMPERIO_GEMINI_IMAGE_MODEL", "gemini-2.5-flash-image")
    aspect = "9:16" if video_format == "9:16" else "16:9"
    if "imagen" in model:
        body = json.dumps(
            {
                "instances": [{"prompt": scene.image_prompt}],
                "parameters": {"sampleCount": 1, "aspectRatio": aspect},
            }
        ).encode("utf-8")
        req = urllib.request.Request(
            f"https://generativelanguage.googleapis.com/v1beta/models/{model}:predict",
            data=body,
            headers={"Content-Type": "application/json", "x-goog-api-key": api_key},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=90) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
        b64 = payload["predictions"][0]["bytesBase64Encoded"]
        return _normalize_image_bytes(base64.b64decode(b64), video_format, out_png)

    body = json.dumps(
        {
            "contents": [{"parts": [{"text": f"{scene.image_prompt}. Aspect ratio {aspect}."}]}],
            "generationConfig": {"responseModalities": ["IMAGE"]},
        }
    ).encode("utf-8")
    req = urllib.request.Request(
        f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
        data=body,
        headers={"Content-Type": "application/json", "x-goog-api-key": api_key},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=90) as resp:
        payload = json.loads(resp.read().decode("utf-8"))
    parts = payload.get("candidates", [{}])[0].get("content", {}).get("parts", [])
    for part in parts:
        inline = part.get("inlineData") or part.get("inline_data")
        if inline and inline.get("data"):
            return _normalize_image_bytes(base64.b64decode(inline["data"]), video_format, out_png)
    raise RuntimeError("Gemini Image API no devolvió imagen en inlineData.")


def _generate_openai_image(scene: Scene, video_format: str, out_png: Path) -> Path:
    endpoint = os.getenv("IMPERIO_IMAGE_API_URL", "https://api.openai.com/v1/images/generations")
    api_key = (
        os.getenv("IMPERIO_IMAGE_API_KEY")
        or os.getenv("OPENAI_API_KEY")
        or os.getenv("IMPERIO_LLM_API_KEY", "")
    )
    model = os.getenv("IMPERIO_IMAGE_MODEL", "dall-e-3")
    if not api_key:
        raise ValueError("IMPERIO_IMAGE_API_KEY / OPENAI_API_KEY no está configurada.")

    size = "1024x1792" if video_format == "9:16" else "1792x1024"
    body = json.dumps(
        {
            "model": model,
            "prompt": scene.image_prompt,
            "size": size,
            "response_format": "b64_json",
        }
    ).encode("utf-8")
    req = urllib.request.Request(
        endpoint,
        data=body,
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {api_key}",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=120) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
    except urllib.error.URLError as exc:
        raise RuntimeError(f"Error generando imagen en {endpoint}: {exc}") from exc

    item = payload["data"][0]
    if "b64_json" in item:
        return _normalize_image_bytes(base64.b64decode(item["b64_json"]), video_format, out_png)
    if "url" in item:
        return _normalize_image_bytes(_download_url_bytes(item["url"]), video_format, out_png)
    raise RuntimeError("La API de imágenes no devolvió ni b64_json ni url.")


def _generate_comfyui_image(scene: Scene, video_format: str, out_png: Path) -> Path:
    """Envía un workflow base txt2img a ComfyUI local y descarga el PNG resultante."""
    comfy_url = os.getenv("IMPERIO_COMFYUI_URL", "http://127.0.0.1:8188").rstrip("/")
    ckpt = os.getenv("IMPERIO_COMFYUI_CHECKPOINT", "flux1-dev-fp8.safetensors")
    width, height = (768, 1344) if video_format == "9:16" else (1344, 768)

    workflow = {
        "3": {
            "class_type": "KSampler",
            "inputs": {
                "cfg": 3.5,
                "denoise": 1,
                "latent_image": ["5", 0],
                "model": ["4", 0],
                "negative": ["7", 0],
                "positive": ["6", 0],
                "sampler_name": "euler",
                "scheduler": "simple",
                "seed": 1000 + scene.scene_id,
                "steps": 20,
            },
        },
        "4": {"class_type": "CheckpointLoaderSimple", "inputs": {"ckpt_name": ckpt}},
        "5": {"class_type": "EmptyLatentImage", "inputs": {"batch_size": 1, "height": height, "width": width}},
        "6": {"class_type": "CLIPTextEncode", "inputs": {"clip": ["4", 1], "text": scene.image_prompt}},
        "7": {
            "class_type": "CLIPTextEncode",
            "inputs": {"clip": ["4", 1], "text": "text, watermark, subtitle, logo, blurry, distorted anatomy"},
        },
        "8": {"class_type": "VAEDecode", "inputs": {"samples": ["3", 0], "vae": ["4", 2]}},
        "9": {"class_type": "SaveImage", "inputs": {"filename_prefix": f"imperio_scene_{scene.scene_id:03d}", "images": ["8", 0]}},
    }

    req = urllib.request.Request(
        f"{comfy_url}/prompt",
        data=json.dumps({"prompt": workflow}).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=15) as resp:
        prompt_id = json.loads(resp.read().decode("utf-8"))["prompt_id"]

    deadline = time.time() + 180
    while time.time() < deadline:
        with urllib.request.urlopen(f"{comfy_url}/history/{prompt_id}", timeout=15) as hresp:
            history = json.loads(hresp.read().decode("utf-8"))
        if prompt_id in history:
            images = history[prompt_id]["outputs"]["9"]["images"]
            meta = images[0]
            qs = urllib.parse.urlencode(
                {"filename": meta["filename"], "subfolder": meta.get("subfolder", ""), "type": meta.get("type", "output")}
            )
            with urllib.request.urlopen(f"{comfy_url}/view?{qs}", timeout=30) as iresp:
                return _normalize_image_bytes(iresp.read(), video_format, out_png)
        time.sleep(1.5)
    raise TimeoutError(f"ComfyUI no completó la escena {scene.scene_id} dentro del tiempo límite.")


def _generate_auto_image(scene: Scene, video_format: str, out_png: Path) -> Path:
    """Cadena inteligente: ComfyUI -> fal.ai -> Together -> Gemini -> OpenAI -> Pollinations -> Procedural."""
    attempts: list[tuple[bool, object]] = [
        (bool(os.getenv("IMPERIO_COMFYUI_URL")), _generate_comfyui_image),
        (bool(os.getenv("FAL_KEY")), _generate_fal_image),
        (bool(os.getenv("TOGETHER_API_KEY")), _generate_together_image),
        (bool(os.getenv("GEMINI_API_KEY")), _generate_gemini_image),
        (bool(os.getenv("IMPERIO_IMAGE_API_KEY") or os.getenv("OPENAI_API_KEY")), _generate_openai_image),
        (True, _generate_pollinations_image),
    ]
    for enabled, fn in attempts:
        if not enabled:
            continue
        try:
            return fn(scene, video_format, out_png)  # type: ignore[operator]
        except Exception:
            continue
    return _generate_procedural_png(scene, video_format, out_png)


def generate_scene_image(
    scene: Scene,
    video_format: str,
    out_dir: str | Path,
    provider: str = "procedural",
) -> Path:
    """Genera la imagen de una escena usando el proveedor configurado."""
    target_dir = Path(out_dir)
    target_dir.mkdir(parents=True, exist_ok=True)
    out_png = target_dir / f"scene_{scene.scene_id:03d}.png"

    dispatch = {
        "procedural": _generate_procedural_png,
        "pollinations": _generate_pollinations_image,
        "together": _generate_together_image,
        "fal": _generate_fal_image,
        "gemini": _generate_gemini_image,
        "openai": _generate_openai_image,
        "comfyui": _generate_comfyui_image,
        "auto": _generate_auto_image,
    }
    fn = dispatch.get(provider)
    if fn is None:
        raise ValueError(f"Proveedor visual no soportado: '{provider}'.")
    return fn(scene, video_format, out_png)
