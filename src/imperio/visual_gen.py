"""Generadores visuales: ComfyUI, Together, fal.ai, Gemini Imagen, OpenAI, Pollinations, Stock HD y Fondo Editorial."""

from __future__ import annotations

import base64
import json
import os
import re
import subprocess
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

from .models import Scene

_SCENE_PALETTES = (
    ("0x0F172A", "0x1E3A5F", "0x38BDF8"),
    ("0x18181B", "0x312E81", "0xA855F7"),
    ("0x141A18", "0x134E4A", "0x10B981"),
    ("0x1C1410", "0x7C2D12", "0xF59E0B"),
)

_LAST_PROVIDER_WARNINGS: list[str] = []


def pop_last_visual_warnings() -> list[str]:
    """Devuelve y limpia advertencias recientes de proveedores de imagen."""
    global _LAST_PROVIDER_WARNINGS
    warnings = list(_LAST_PROVIDER_WARNINGS)
    _LAST_PROVIDER_WARNINGS = []
    return warnings


def _record_warning(msg: str) -> None:
    if msg and msg not in _LAST_PROVIDER_WARNINGS and len(_LAST_PROVIDER_WARNINGS) < 10:
        _LAST_PROVIDER_WARNINGS.append(msg)


def _read_http_error(exc: urllib.error.URLError) -> str:
    if isinstance(exc, urllib.error.HTTPError):
        try:
            body = exc.read().decode("utf-8", errors="ignore")[:240]
            return f"HTTP {exc.code}: {body or exc.reason}"
        except Exception:
            return f"HTTP {exc.code}: {exc.reason}"
    return str(exc)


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
    """Genera un fotograma atmosférico limpio con luz cinematográfica (sin cajas debug ni texto)."""
    width, height = resolution_for_format(video_format)
    lw, lh = (270, 480) if video_format == "9:16" else (480, 270)
    bg, mid, accent = _SCENE_PALETTES[(scene.scene_id - 1) % len(_SCENE_PALETTES)]
    cx = int(lw * (0.28 + ((scene.scene_id * 17) % 45) / 100.0))
    cy = int(lh * (0.32 + ((scene.scene_id * 23) % 36) / 100.0))
    orb = int(min(lw, lh) * 0.44)

    filter_expr = (
        f"[0:v][1:v]overlay=x={cx - orb // 2}:y={cy - orb // 2}:format=auto,"
        f"gblur=sigma=22,scale={width}:{height}:flags=bilinear,vignette=PI/4[out]"
    )
    cmd = [
        "ffmpeg",
        "-y",
        "-f",
        "lavfi",
        "-i",
        f"color=c={bg}:s={lw}x{lh}:d=1",
        "-f",
        "lavfi",
        "-i",
        f"color=c={accent}@0.55:s={orb}x{orb}:d=1,format=rgba,drawbox=x=0:y=0:w={orb}:h={orb}:color={mid}@0.45:t=fill",
        "-filter_complex",
        filter_expr,
        "-map",
        "[out]",
        "-frames:v",
        "1",
        str(out_png),
    ]
    subprocess.run(cmd, capture_output=True, text=True, check=True)
    return out_png


def _extract_stock_query(scene: Scene) -> str:
    """Extrae palabras clave visuales en inglés/español para buscar fotografía o ilustración libre."""
    stop = {
        "the", "and", "with", "from", "into", "over", "soft", "warm", "clean", "lens", "style",
        "text", "watermarks", "aspect", "ratio", "studio", "lighting", "illustration", "vector",
        "flat", "pastel", "cinematic", "photorealistic", "depth", "field", "para", "como", "cuando",
        "sobre", "entre", "una", "unos", "este", "esta", "pero", "donde", "porque", "todo",
    }
    raw = f"{scene.image_prompt.split(',')[0]} {scene.narration_text}"
    tokens = re.findall(r"[A-Za-zÁÉÍÓÚáéíóúñÑ]{4,}", raw)
    cleaned: list[str] = []
    for tok in tokens:
        low = tok.lower()
        if low in stop or low in cleaned:
            continue
        cleaned.append(low)
        if len(cleaned) >= 4:
            break
    return " ".join(cleaned) or "science laboratory health"


def _search_pexels_image(query: str, video_format: str, scene_id: int) -> bytes | None:
    api_key = os.getenv("PEXELS_API_KEY", "").strip()
    if not api_key:
        return None
    orient = "portrait" if video_format == "9:16" else "landscape"
    qs = urllib.parse.urlencode({"query": query, "per_page": 8, "orientation": orient})
    req = urllib.request.Request(
        f"https://api.pexels.com/v1/search?{qs}",
        headers={"Authorization": api_key, "User-Agent": "ImperioYouTube/1.0"},
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    photos = data.get("photos") or []
    if not photos:
        return None
    chosen = photos[(scene_id - 1) % len(photos)]
    url = (chosen.get("src") or {}).get("large2x") or (chosen.get("src") or {}).get("large")
    return _download_url_bytes(url, timeout=30) if url else None


def _search_pixabay_image(query: str, video_format: str, scene_id: int) -> bytes | None:
    api_key = os.getenv("PIXABAY_API_KEY", "").strip()
    if not api_key:
        return None
    orient = "vertical" if video_format == "9:16" else "horizontal"
    qs = urllib.parse.urlencode(
        {"key": api_key, "q": query, "image_type": "all", "orientation": orient, "safesearch": "true", "per_page": 10}
    )
    req = urllib.request.Request(
        f"https://pixabay.com/api/?{qs}",
        headers={"User-Agent": "ImperioYouTube/1.0"},
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    hits = data.get("hits") or []
    if not hits:
        return None
    chosen = hits[(scene_id - 1) % len(hits)]
    url = chosen.get("largeImageURL") or chosen.get("webformatURL")
    return _download_url_bytes(url, timeout=30) if url else None


def _search_wikimedia_image(query: str, scene_id: int) -> bytes | None:
    ua = "ImperioStudio/2.0 (https://github.com/saiderblanco2025-ship-it/imperioyoutube)"
    short_q = " ".join(query.split()[:2]) or "technology"
    qs = urllib.parse.urlencode(
        {
            "action": "query",
            "list": "search",
            "srnamespace": 6,
            "srsearch": short_q,
            "srlimit": 10,
            "format": "json",
        }
    )
    req = urllib.request.Request(f"https://commons.wikimedia.org/w/api.php?{qs}", headers={"User-Agent": ua})
    with urllib.request.urlopen(req, timeout=20) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    hits = [
        h["title"]
        for h in (data.get("query") or {}).get("search", [])
        if str(h.get("title", "")).lower().endswith((".jpg", ".jpeg", ".png", ".webp"))
    ]
    if not hits:
        return None
    picked = hits[(scene_id - 1) % len(hits)]
    qs2 = urllib.parse.urlencode(
        {
            "action": "query",
            "titles": picked,
            "prop": "imageinfo",
            "iiprop": "url|size|mime",
            "format": "json",
        }
    )
    req2 = urllib.request.Request(f"https://commons.wikimedia.org/w/api.php?{qs2}", headers={"User-Agent": ua})
    with urllib.request.urlopen(req2, timeout=20) as resp2:
        d2 = json.loads(resp2.read().decode("utf-8"))
    for pg in ((d2.get("query") or {}).get("pages") or {}).values():
        info = (pg.get("imageinfo") or [None])[0]
        if not info or int(info.get("width") or 0) < 400 or int(info.get("size") or 0) > 12_000_000:
            continue
        url = info.get("url")
        if url:
            req3 = urllib.request.Request(str(url), headers={"User-Agent": ua})
            with urllib.request.urlopen(req3, timeout=25) as r3:
                return r3.read()
    return None


def _generate_stock_image(scene: Scene, video_format: str, out_png: Path) -> Path:
    """Busca imagen HD gratuita (Pexels -> Pixabay -> Wikimedia Commons) acorde a la escena."""
    query = _extract_stock_query(scene)
    for fn in (
        lambda: _search_pexels_image(query, video_format, scene.scene_id),
        lambda: _search_pixabay_image(query, video_format, scene.scene_id),
        lambda: _search_wikimedia_image(query, scene.scene_id),
    ):
        try:
            raw = fn()
            if raw:
                return _normalize_image_bytes(raw, video_format, out_png)
        except Exception:
            continue
    # Segundo intento amplio si las palabras fueron demasiado específicas
    try:
        raw = _search_wikimedia_image("modern lifestyle technology", scene.scene_id)
        if raw:
            return _normalize_image_bytes(raw, video_format, out_png)
    except Exception:
        pass
    raise RuntimeError(f"No se encontró imagen stock HD para: '{query}'.")


def _generate_pollinations_image(scene: Scene, video_format: str, out_png: Path) -> Path:
    """Genera imagen IA gratuita vía Pollinations (con o sin API key)."""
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
        raise RuntimeError(f"Pollinations {_read_http_error(exc)}") from exc
    return _normalize_image_bytes(raw_bytes, video_format, out_png)


def _download_url_bytes(url: str, timeout: int = 60) -> bytes:
    """Descarga bytes desde CDN con User-Agent explícito para evitar HTTP 403."""
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 ImperioYouTube/1.0"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


def _generate_together_image(scene: Scene, video_format: str, out_png: Path) -> Path:
    """Genera imagen vía Together AI serverless (Qwen/Qwen-Image-2.0 o FLUX)."""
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
    try:
        with urllib.request.urlopen(req, timeout=90) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
    except urllib.error.URLError as exc:
        raise RuntimeError(f"Together AI {_read_http_error(exc)}") from exc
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
    try:
        with urllib.request.urlopen(req, timeout=90) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
    except urllib.error.URLError as exc:
        raise RuntimeError(f"fal.ai {_read_http_error(exc)}") from exc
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
        try:
            with urllib.request.urlopen(req, timeout=90) as resp:
                payload = json.loads(resp.read().decode("utf-8"))
        except urllib.error.URLError as exc:
            raise RuntimeError(f"Gemini Imagen {_read_http_error(exc)}") from exc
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
    try:
        with urllib.request.urlopen(req, timeout=90) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
    except urllib.error.URLError as exc:
        raise RuntimeError(f"Gemini Image {_read_http_error(exc)}") from exc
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

    if model.startswith("gpt-image"):
        size = "1024x1536" if video_format == "9:16" else "1536x1024"
        payload_dict: dict[str, Any] = {"model": model, "prompt": scene.image_prompt, "size": size}
    else:
        size = "1024x1792" if video_format == "9:16" else "1792x1024"
        payload_dict = {
            "model": model,
            "prompt": scene.image_prompt,
            "size": size,
            "response_format": "b64_json",
        }
    req = urllib.request.Request(
        endpoint,
        data=json.dumps(payload_dict).encode("utf-8"),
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
        raise RuntimeError(f"OpenAI {_read_http_error(exc)}") from exc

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


def _generate_evolink_image(scene: Scene, video_format: str, out_png: Path) -> Path:
    """Genera imagen fotorrealista/editorial vía EvoLink (gpt-image-2 asíncrono)."""
    api_key = os.getenv("EVOLINK_API_KEY", "").strip()
    if not api_key:
        raise ValueError("EVOLINK_API_KEY no está configurada.")
    base_url = os.getenv("IMPERIO_EVOLINK_URL", "https://api.evolink.ai/v1").rstrip("/")
    model = os.getenv("IMPERIO_EVOLINK_IMAGE_MODEL", "gpt-image-2").strip() or "gpt-image-2"
    size = "9:16" if video_format == "9:16" else "16:9"
    body = json.dumps(
        {
            "model": model,
            "prompt": scene.image_prompt,
            "size": size,
            "quality": "high",
            "n": 1,
        }
    ).encode("utf-8")
    req = urllib.request.Request(
        f"{base_url}/images/generations",
        data=body,
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {api_key}",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=45) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
    except urllib.error.URLError as exc:
        raise RuntimeError(f"EvoLink {_read_http_error(exc)}") from exc

    # Respuesta directa o polling de tarea asíncrona /v1/tasks/{task_id}
    if payload.get("data"):
        item = payload["data"][0]
        if "b64_json" in item:
            return _normalize_image_bytes(base64.b64decode(item["b64_json"]), video_format, out_png)
        if "url" in item:
            return _normalize_image_bytes(_download_url_bytes(item["url"]), video_format, out_png)

    task_id = payload.get("id") or (payload.get("data") or {}).get("id")
    if not task_id:
        raise RuntimeError(f"EvoLink no devolvió task id ni imagen: {payload}")

    deadline = time.time() + 180
    while time.time() < deadline:
        treq = urllib.request.Request(
            f"{base_url}/tasks/{task_id}",
            headers={"Authorization": f"Bearer {api_key}"},
        )
        with urllib.request.urlopen(treq, timeout=30) as tresp:
            tstat = json.loads(tresp.read().decode("utf-8"))
        status = str(tstat.get("status", "")).lower()
        if status == "completed":
            results = tstat.get("results") or []
            first = results[0] if results else None
            url = first.get("url") if isinstance(first, dict) else first
            if not url:
                raise RuntimeError(f"EvoLink tarea completada sin URL: {tstat}")
            return _normalize_image_bytes(_download_url_bytes(str(url)), video_format, out_png)
        if status == "failed":
            raise RuntimeError(f"EvoLink falló: {tstat.get('error') or tstat}")
        time.sleep(2.5)
    raise TimeoutError(f"EvoLink no completó la escena {scene.scene_id} dentro del tiempo límite.")


def _generate_auto_image(scene: Scene, video_format: str, out_png: Path) -> Path:
    """Cadena inteligente: ComfyUI -> Evolink -> fal.ai -> Together -> Gemini -> OpenAI -> Pollinations -> Stock HD -> Atmosférico."""
    attempts: list[tuple[str, bool, object]] = [
        ("ComfyUI", bool(os.getenv("IMPERIO_COMFYUI_URL")), _generate_comfyui_image),
        ("Evolink", bool(os.getenv("EVOLINK_API_KEY")), _generate_evolink_image),
        ("fal.ai", bool(os.getenv("FAL_KEY")), _generate_fal_image),
        ("Together AI", bool(os.getenv("TOGETHER_API_KEY")), _generate_together_image),
        ("Gemini", bool(os.getenv("GEMINI_API_KEY")), _generate_gemini_image),
        ("OpenAI", bool(os.getenv("IMPERIO_IMAGE_API_KEY") or os.getenv("OPENAI_API_KEY")), _generate_openai_image),
        ("Pollinations", True, _generate_pollinations_image),
        ("Stock HD", True, _generate_stock_image),
    ]
    for label, enabled, fn in attempts:
        if not enabled:
            continue
        try:
            return fn(scene, video_format, out_png)  # type: ignore[operator]
        except Exception as exc:
            _record_warning(f"{label}: {str(exc)[:140]}")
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
        "stock": _generate_stock_image,
        "pollinations": _generate_pollinations_image,
        "together": _generate_together_image,
        "fal": _generate_fal_image,
        "evolink": _generate_evolink_image,
        "gemini": _generate_gemini_image,
        "openai": _generate_openai_image,
        "comfyui": _generate_comfyui_image,
        "auto": _generate_auto_image,
    }
    fn = dispatch.get(provider)
    if fn is None:
        raise ValueError(f"Proveedor visual no soportado: '{provider}'.")
    return fn(scene, video_format, out_png)
