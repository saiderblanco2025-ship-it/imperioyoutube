"""Pruebas unitarias y de integración end-to-end para ImperioYouTube."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import threading
import unittest
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from imperio.assembler import _join_clips_with_transitions, _render_scene_clip, assemble_video, calibrate_scene_durations  # noqa: E402
from imperio.audio_input import build_package_from_audio, transcribe_audio  # noqa: E402
from imperio.batch_runner import BatchManager  # noqa: E402
from imperio.billing import API_COST_TABLE, BillingLedger, estimate_job_cost  # noqa: E402
from imperio.db import ImperioDB  # noqa: E402
from imperio.director import (  # noqa: E402
    _resolve_llm_config,
    create_production_package,
    expand_long_script,
    segment_script,
    words_bounds_for_scene_seconds,
)
from imperio.env_loader import load_dotenv  # noqa: E402
from imperio.exporters import export_package, render_markdown_report  # noqa: E402
from imperio.job_queue import JobQueueManager  # noqa: E402
from imperio.thumbnail import render_thumbnail  # noqa: E402
from imperio.tts import synthesize_scene_audio, verify_audio_qa  # noqa: E402
from imperio.models import Scene  # noqa: E402
from imperio.validator import count_words, normalize_text, validate_package  # noqa: E402
from imperio.visual_gen import generate_scene_image  # noqa: E402
from imperio.web.server import create_server  # noqa: E402

SAMPLE_SCRIPT = (ROOT / "examples" / "guion_ejemplo.txt").read_text(encoding="utf-8")


class TestImperioPipeline(unittest.TestCase):
    def test_segment_script_preserves_every_word_and_bounds(self) -> None:
        chunks = segment_script(SAMPLE_SCRIPT, min_words=10, max_words=22)
        self.assertGreaterEqual(len(chunks), 4)
        for chunk in chunks:
            words = count_words(chunk)
            self.assertGreaterEqual(words, 10, f"Escena demasiado corta: {chunk}")
            self.assertLessEqual(words, 22, f"Escena demasiado larga: {chunk}")
        self.assertEqual(normalize_text(" ".join(chunks)), normalize_text(SAMPLE_SCRIPT))

    def test_package_validation_and_exports(self) -> None:
        package = create_production_package(SAMPLE_SCRIPT, video_format="16:9", mode="deterministic")
        result = validate_package(package)
        self.assertTrue(result.is_valid, f"Errores inesperados: {result.errors}")
        self.assertTrue(result.continuity_exact)
        self.assertEqual(result.warnings, [])

        md = render_markdown_report(package)
        self.assertIn("## 1. Biblia de Estilo y Configuración", md)
        self.assertIn("## 2. Guion Técnico Visual (Tabla)", md)
        self.assertIn("## 3. Payload JSON para Automatización (n8n / Python)", md)

        payload = package.to_automation_payload()
        expected_keys = {
            "scene_id",
            "duration_sec",
            "narration_text",
            "image_prompt",
            "camera_motion",
            "transition",
            "sfx",
        }
        for scene in payload["scenes"]:
            self.assertEqual(set(scene.keys()), expected_keys)

    def test_validator_catches_missing_text_and_vague_words(self) -> None:
        package = create_production_package(SAMPLE_SCRIPT, video_format="9:16", mode="deterministic")
        package.scenes[0].narration_text = "Texto modificado"
        package.scenes[0].image_prompt = "A very epic and amazing scene with nice lighting"
        result = validate_package(package)
        self.assertFalse(result.is_valid)
        self.assertFalse(result.continuity_exact)
        self.assertTrue(any("adjetivos vagos" in w for w in result.warnings))

    def test_end_to_end_render_with_burned_subtitles_and_thumbnail(self) -> None:
        # 4+ escenas para ejercitar cut -> cut -> crossfade -> dip_to_black juntos
        package = create_production_package(SAMPLE_SCRIPT, video_format="16:9", mode="deterministic")
        self.assertGreaterEqual(len(package.scenes), 4)
        with tempfile.TemporaryDirectory() as tmpdir:
            out_dir = Path(tmpdir)
            export_package(package, out_dir)
            artifact = assemble_video(
                package=package,
                out_dir=out_dir,
                tts_provider="mock",
                visual_provider="procedural",
                burn_subtitles=True,
                subtitle_style="bold_yellow",
            )
            thumb_path, spec = render_thumbnail(
                package=package,
                out_dir=out_dir,
                provider="procedural",
                headline="EL FALLO OCULTO",
            )
            self.assertTrue(artifact.video_path.exists())
            self.assertTrue(artifact.srt_path.exists())
            self.assertTrue(artifact.ass_path.exists())
            self.assertTrue(thumb_path.exists())
            self.assertEqual(spec.headline, "EL FALLO OCULTO")

            probe_vid = subprocess.run(
                [
                    "ffprobe",
                    "-v",
                    "error",
                    "-show_entries",
                    "stream=codec_type,width,height:format=duration",
                    "-of",
                    "json",
                    str(artifact.video_path),
                ],
                capture_output=True,
                text=True,
                check=True,
            )
            meta = json.loads(probe_vid.stdout)
            codec_types = {s["codec_type"] for s in meta["streams"]}
            self.assertEqual(codec_types, {"video", "audio"})
            video_stream = next(s for s in meta["streams"] if s["codec_type"] == "video")
            self.assertEqual((video_stream["width"], video_stream["height"]), (1920, 1080))
            self.assertGreater(float(meta["format"]["duration"]), 4.0)

            probe_thumb = subprocess.run(
                [
                    "ffprobe",
                    "-v",
                    "error",
                    "-show_entries",
                    "stream=width,height",
                    "-of",
                    "json",
                    str(thumb_path),
                ],
                capture_output=True,
                text=True,
                check=True,
            )
            tmeta = json.loads(probe_thumb.stdout)
            self.assertEqual((tmeta["streams"][0]["width"], tmeta["streams"][0]["height"]), (1280, 720))

    def test_audio_input_pipeline_and_slice_render(self) -> None:
        short_script = (
            "En mil novecientos noventa y nueve un ingeniero descubrió un fallo oculto en servidores bancarios. "
            "Trabajó setenta y dos horas seguidas bajo monitores parpadeantes para evitar un apagón financiero irreversible."
        )
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            mock_scene = Scene(1, 6.0, short_script, "dummy visual prompt long enough", "static", "cut", "hum")
            source_wav, _dur = synthesize_scene_audio(mock_scene, root / "src_audio", provider="mock")

            package, scene_wavs, tr = build_package_from_audio(
                audio_path=source_wav,
                out_audio_dir=root / "sliced",
                video_format="9:16",
                stt_provider="fallback",
                director_mode="deterministic",
                fallback_script=short_script,
            )
            self.assertEqual(tr.provider_used, "fallback_aligned")
            self.assertEqual(len(scene_wavs), len(package.scenes))
            artifact = assemble_video(
                package=package,
                out_dir=root / "out",
                visual_provider="procedural",
                scene_audio_paths=scene_wavs,
                burn_subtitles=True,
            )
            self.assertTrue(artifact.video_path.exists())

    def test_web_studio_api_plan_and_serve_files(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            server = create_server(host="127.0.0.1", port=0, output_root=tmpdir)
            port = server.server_address[1]
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                base = f"http://127.0.0.1:{port}"
                with urllib.request.urlopen(f"{base}/api/health", timeout=10) as resp:
                    health = json.loads(resp.read().decode("utf-8"))
                self.assertTrue(health["ok"])
                self.assertTrue(health["ffmpeg"])

                with urllib.request.urlopen(f"{base}/", timeout=10) as resp:
                    html = resp.read().decode("utf-8")
                self.assertIn("Suite Tu Imperio YouTube", html)

                req = urllib.request.Request(
                    f"{base}/api/plan",
                    data=json.dumps({"script": SAMPLE_SCRIPT, "format": "16:9", "mode": "deterministic"}).encode("utf-8"),
                    headers={"Content-Type": "application/json"},
                    method="POST",
                )
                with urllib.request.urlopen(req, timeout=20) as resp:
                    planned = json.loads(resp.read().decode("utf-8"))
                self.assertTrue(planned["valid"])
                self.assertTrue(planned["continuity_exact"])
                report_url = planned["urls"]["report"]
                with urllib.request.urlopen(f"{base}{report_url}", timeout=10) as resp:
                    report_md = resp.read().decode("utf-8")
                self.assertIn("## 1. Biblia de Estilo y Configuración", report_md)

                # Verifica las 6 herramientas complementarias de la suite
                for ep, body in (
                    ("/api/rodri", {"topic": "banca", "language": "es", "min_rpm": 5}),
                    ("/api/replica", {"channel": "@Test", "niche": "tech"}),
                    ("/api/agente", {"channel": "Test", "summary": "Canal tech"}),
                    ("/api/ebook", {"topic": "YouTube IA", "audience": "Creadores", "price_usd": 19}),
                    ("/api/thumbnail", {"headline": "EL FALLO", "topic": "fallo servidor", "visuals": "procedural"}),
                    ("/api/music", {"mood": "lofi chill", "duration_sec": 10, "format": "16:9"}),
                ):
                    r = urllib.request.Request(
                        f"{base}{ep}",
                        data=json.dumps(body).encode("utf-8"),
                        headers={"Content-Type": "application/json"},
                        method="POST",
                    )
                    with urllib.request.urlopen(r, timeout=30) as resp:
                        res_json = json.loads(resp.read().decode("utf-8"))
                    self.assertNotIn("error", res_json)

                # Verifica canales y tanda en vivo de ImperioPro
                with urllib.request.urlopen(f"{base}/api/imperio/channels", timeout=10) as resp:
                    ch_data = json.loads(resp.read().decode("utf-8"))
                self.assertGreaterEqual(len(ch_data["channels"]), 20)

                batch_req = urllib.request.Request(
                    f"{base}/api/imperio/batch",
                    data=json.dumps(
                        {
                            "channel_id": "vector-financiero-minimalista",
                            "format": "16:9",
                            "tts": "mock",
                            "visuals": "procedural",
                            "items": [
                                {
                                    "title": "Presupuesto rápido",
                                    "script": (
                                        "En mil novecientos noventa y nueve un ingeniero descubrió un fallo oculto. "
                                        "Trabajó setenta y dos horas seguidas para evitar un apagón digital irreversible."
                                    ),
                                }
                            ],
                        }
                    ).encode("utf-8"),
                    headers={"Content-Type": "application/json"},
                    method="POST",
                )
                with urllib.request.urlopen(batch_req, timeout=15) as resp:
                    batch_started = json.loads(resp.read().decode("utf-8"))
                batch_id = batch_started["batch_id"]

                import time as _time
                final_batch = batch_started
                for _ in range(60):
                    with urllib.request.urlopen(f"{base}/api/imperio/batch/{batch_id}", timeout=10) as resp:
                        final_batch = json.loads(resp.read().decode("utf-8"))
                    if final_batch["status"] != "running":
                        break
                    _time.sleep(0.5)
                self.assertEqual(final_batch["status"], "done")
                self.assertEqual(final_batch["done_count"], 1)
                v0 = final_batch["videos"][0]
                self.assertTrue(all(v0["stages_done"].values()))
                self.assertTrue(v0["video_url"].endswith("final.mp4"))
                self.assertGreaterEqual(len(v0["image_urls"]), 1)

                # Verifica RodriPro 8 pasos en vivo (modo offline en test unitario)
                rodri_req = urllib.request.Request(
                    f"{base}/api/rodri/run",
                    data=json.dumps({"mode": "niche", "query": "psicología", "live_lookup": False}).encode("utf-8"),
                    headers={"Content-Type": "application/json"},
                    method="POST",
                )
                with urllib.request.urlopen(rodri_req, timeout=10) as resp:
                    rodri_start = json.loads(resp.read().decode("utf-8"))
                rodri_id = rodri_start["run_id"]
                rodri_done = rodri_start
                for _ in range(30):
                    with urllib.request.urlopen(f"{base}/api/rodri/run/{rodri_id}", timeout=10) as resp:
                        rodri_done = json.loads(resp.read().decode("utf-8"))
                    if rodri_done["status"] != "running":
                        break
                    _time.sleep(0.2)
                self.assertEqual(rodri_done["status"], "done")
                self.assertEqual(len(rodri_done["steps"]), 8)
                self.assertTrue(all(s["done"] for s in rodri_done["steps"]))
                self.assertGreaterEqual(len(rodri_done["channels"]), 3)

                # Verifica ReplicaPro analyze 4 pasos (Canal, Estilo y voz, Branding, 7 Videos)
                rep_req = urllib.request.Request(
                    f"{base}/api/replica/analyze",
                    data=json.dumps({"channel_url": "https://www.youtube.com/@CasuallyFinance", "live_lookup": False}).encode("utf-8"),
                    headers={"Content-Type": "application/json"},
                    method="POST",
                )
                with urllib.request.urlopen(rep_req, timeout=10) as resp:
                    rep_res = json.loads(resp.read().decode("utf-8"))
                self.assertEqual(rep_res["channel_name"], "Casual Finance")
                self.assertEqual(len(rep_res["top_videos"]), 7)
                self.assertIn("style_lock", rep_res["recommended_style"])
                self.assertIn("banner_prompt", rep_res["branding"])

                # Verifica AgentePro read 4 pasos
                ag_req = urllib.request.Request(
                    f"{base}/api/agente/read",
                    data=json.dumps({"channel_url": "Nuestra FE", "live_lookup": False}).encode("utf-8"),
                    headers={"Content-Type": "application/json"},
                    method="POST",
                )
                with urllib.request.urlopen(ag_req, timeout=10) as resp:
                    ag_res = json.loads(resp.read().decode("utf-8"))
                self.assertEqual(ag_res["channel_name"], "Nuestra FE")
                self.assertEqual(ag_res["kpis"]["total_views_fmt"], "125 k")
                self.assertEqual(len(ag_res["top_videos"]), 5)
                self.assertGreaterEqual(len(ag_res["what_to_do"]), 3)
                self.assertGreaterEqual(len(ag_res["what_to_publish"]), 3)

                # Verifica MusicPro 5 pasos (catálogo, pre-escucha WAV y producción MP4)
                with urllib.request.urlopen(f"{base}/api/music/styles", timeout=10) as resp:
                    mus_cat = json.loads(resp.read().decode("utf-8"))
                self.assertEqual(len(mus_cat["categories"]), 10)
                self.assertGreaterEqual(len(mus_cat["styles"]), 14)

                with urllib.request.urlopen(f"{base}/api/music/preview?style=lofi-hip-hop", timeout=15) as resp:
                    wav_bytes = resp.read()
                self.assertTrue(wav_bytes.startswith(b"RIFF"))

                mus_req = urllib.request.Request(
                    f"{base}/api/music/produce",
                    data=json.dumps(
                        {
                            "style_id": "lofi-hip-hop",
                            "visual_style_id": "cozy-chibi-anime",
                            "duration_sec": 6,
                            "format": "16:9",
                            "effect": "vinilo",
                        }
                    ).encode("utf-8"),
                    headers={"Content-Type": "application/json"},
                    method="POST",
                )
                with urllib.request.urlopen(mus_req, timeout=30) as resp:
                    mus_res = json.loads(resp.read().decode("utf-8"))
                self.assertTrue(mus_res["urls"]["video"].endswith("music_video.mp4"))

                # Verifica EbookPro (5 nichos, creador y Mis ebooks)
                with urllib.request.urlopen(f"{base}/api/ebook/presets", timeout=10) as resp:
                    eb_pre = json.loads(resp.read().decode("utf-8"))
                self.assertEqual(len(eb_pre["presets"]), 5)

                eb_req = urllib.request.Request(
                    f"{base}/api/ebook/build",
                    data=json.dumps({"preset_id": "finanzas"}).encode("utf-8"),
                    headers={"Content-Type": "application/json"},
                    method="POST",
                )
                with urllib.request.urlopen(eb_req, timeout=15) as resp:
                    eb_res = json.loads(resp.read().decode("utf-8"))
                self.assertEqual(len(eb_res["chapters"]), 5)
                self.assertTrue(eb_res["urls"]["ebook"].endswith("ebook.html"))
                self.assertTrue(eb_res["urls"]["sales_page"].endswith("sales_page.html"))

                with urllib.request.urlopen(f"{base}/api/ebook/list", timeout=10) as resp:
                    eb_list = json.loads(resp.read().decode("utf-8"))
                self.assertGreaterEqual(len(eb_list["ebooks"]), 1)

                # Verifica MiniaturaPro (6 canales ejemplo, carga, guardar formato, generar 1280x720)
                with urllib.request.urlopen(f"{base}/api/miniatura/state", timeout=10) as resp:
                    min_state = json.loads(resp.read().decode("utf-8"))
                self.assertEqual(len(min_state["sample_channels"]), 6)

                ch_load_req = urllib.request.Request(
                    f"{base}/api/miniatura/load-channel",
                    data=json.dumps({"channel_ref": "wealthverse"}).encode("utf-8"),
                    headers={"Content-Type": "application/json"},
                    method="POST",
                )
                with urllib.request.urlopen(ch_load_req, timeout=10) as resp:
                    ch_loaded = json.loads(resp.read().decode("utf-8"))
                self.assertEqual(len(ch_loaded["thumbs"]), 6)

                save_fmt_req = urllib.request.Request(
                    f"{base}/api/miniatura/save-format",
                    data=json.dumps({"format": ch_loaded["format"]}).encode("utf-8"),
                    headers={"Content-Type": "application/json"},
                    method="POST",
                )
                with urllib.request.urlopen(save_fmt_req, timeout=10) as resp:
                    saved_fmts = json.loads(resp.read().decode("utf-8"))
                self.assertGreaterEqual(len(saved_fmts["formats"]), 1)

                gen_min_req = urllib.request.Request(
                    f"{base}/api/miniatura/generate",
                    data=json.dumps(
                        {
                            "phrase": "6 PAYMENTS, 1 TRAP",
                            "scene_desc": "character at desk",
                            "style_recipe": ch_loaded["format"]["ai_recipe_en"],
                            "format_name": ch_loaded["format"]["name"],
                        }
                    ).encode("utf-8"),
                    headers={"Content-Type": "application/json"},
                    method="POST",
                )
                with urllib.request.urlopen(gen_min_req, timeout=15) as resp:
                    gen_min = json.loads(resp.read().decode("utf-8"))
                self.assertTrue(gen_min["thumbnail"]["urls"]["thumbnail"].endswith("thumbnail.png"))

                # Verifica Fase 1 SaaS Core: Cost Estimator, Branding, Async Job Queue, Biblioteca 7d y PWA
                est_req = urllib.request.Request(
                    f"{base}/api/billing/estimate",
                    data=json.dumps({
                        "module": "imperio_batch",
                        "params": {"items": [{"script": SAMPLE_SCRIPT}], "tts": "openai", "visuals": "openai"}
                    }).encode("utf-8"),
                    headers={"Content-Type": "application/json"},
                    method="POST",
                )
                with urllib.request.urlopen(est_req, timeout=10) as resp:
                    est_res = json.loads(resp.read().decode("utf-8"))
                self.assertGreater(est_res["total_usd"], 0.0)
                self.assertTrue(est_res["pass_through"])

                q_req = urllib.request.Request(
                    f"{base}/api/jobs/enqueue",
                    data=json.dumps({
                        "module": "branding",
                        "payload": {"channel_name": "Imperio Test", "topic": "finanzas y tecnología"}
                    }).encode("utf-8"),
                    headers={"Content-Type": "application/json"},
                    method="POST",
                )
                with urllib.request.urlopen(q_req, timeout=10) as resp:
                    q_job = json.loads(resp.read().decode("utf-8"))
                jid = q_job["job_id"]
                for _ in range(30):
                    with urllib.request.urlopen(f"{base}/api/jobs/{jid}", timeout=10) as resp:
                        q_state = json.loads(resp.read().decode("utf-8"))
                    if q_state["status"] in ("completed", "failed"):
                        break
                    _time.sleep(0.2)
                self.assertEqual(q_state["status"], "completed")
                self.assertEqual(len(q_state["result"]["logos"]), 3)
                self.assertEqual(len(q_state["result"]["banners"]), 3)

                with urllib.request.urlopen(f"{base}/api/library", timeout=10) as resp:
                    lib_res = json.loads(resp.read().decode("utf-8"))
                self.assertGreaterEqual(len(lib_res["assets"]), 6)

                with urllib.request.urlopen(f"{base}/api/billing/summary", timeout=10) as resp:
                    bill_res = json.loads(resp.read().decode("utf-8"))
                self.assertEqual(bill_res["wallet"]["pass_through_mode"], 1)

                with urllib.request.urlopen(f"{base}/manifest.json", timeout=10) as resp:
                    man = json.loads(resp.read().decode("utf-8"))
                self.assertEqual(man["display"], "standalone")
            finally:
                server.shutdown()
                server.server_close()

    def test_dotenv_loader_and_auto_visual_and_whisper_model(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            env_file = Path(tmpdir) / ".env"
            env_file.write_text("IMPERIO_TEST_KEY=valor_ok\n", encoding="utf-8")
            load_dotenv(env_file)
            import os
            self.assertEqual(os.environ.get("IMPERIO_TEST_KEY"), "valor_ok")

            scene = Scene(1, 4.0, "Prueba visual", "minimalist dark server room, 35mm lens, no text", "static", "cut", "hum")
            png = generate_scene_image(scene, "16:9", Path(tmpdir) / "vis", provider="auto")
            self.assertTrue(png.exists())
            self.assertGreater(png.stat().st_size, 5000)

        sample_wav = ROOT / "output" / "batch_1797309556305_v01" / "audio" / "scene_001.wav"
        if (ROOT / "models" / "ggml-tiny.bin").exists() and sample_wav.exists():
            tr = transcribe_audio(sample_wav, provider="ffmpeg_whisper", language="es")
            self.assertEqual(tr.provider_used, "ffmpeg_whisper")
            self.assertGreater(len(tr.text), 10)

    def test_professional_providers_billing_qa_and_config_api(self) -> None:
        import os

        # 1. Verifica tarifas Pass-Through de proveedores profesionales
        self.assertEqual(API_COST_TABLE["visuals"]["together"], 0.035)
        self.assertEqual(API_COST_TABLE["visuals"]["fal"], 0.005)
        self.assertEqual(API_COST_TABLE["visuals"]["gemini"], 0.03)
        self.assertEqual(API_COST_TABLE["tts"]["elevenlabs"], 0.18)
        est = estimate_job_cost(
            "imperio",
            {"script": SAMPLE_SCRIPT, "tts": "elevenlabs", "visuals": "together", "mode": "gemini"},
        )
        self.assertGreater(est.total_usd, 0.0)
        self.assertFalse(est.is_free)

        # 2. Verifica Auto-QA de audio
        with tempfile.TemporaryDirectory() as tmpdir:
            scene = Scene(1, 2.0, "Prueba QA audio", "dark studio lighting", "static", "cut", "hum")
            wav_ok, _ = synthesize_scene_audio(scene, Path(tmpdir), provider="mock", enable_qa=True)
            self.assertTrue(verify_audio_qa(wav_ok))
            bad_wav = Path(tmpdir) / "corrupt.wav"
            bad_wav.write_bytes(b"bad")
            self.assertFalse(verify_audio_qa(bad_wav))

        # 3. Verifica _resolve_llm_config + GET/POST /api/config/providers (aislado y enmascarado)
        tracked = [
            "GEMINI_API_KEY",
            "OPENROUTER_API_KEY",
            "OPENAI_API_KEY",
            "TOGETHER_API_KEY",
            "IMPERIO_LLM_BASE_URL",
            "IMPERIO_LLM_MODEL",
        ]
        saved_env = {k: os.environ.get(k) for k in tracked}
        try:
            for k in tracked:
                os.environ.pop(k, None)

            os.environ["GEMINI_API_KEY"] = "AIzaTestGemini123456"
            url, key, model = _resolve_llm_config()
            self.assertIn("generativelanguage.googleapis.com", url)
            self.assertEqual(key, "AIzaTestGemini123456")
            self.assertEqual(model, "gemini-3.5-flash-lite")

            os.environ.pop("GEMINI_API_KEY", None)
            os.environ["OPENROUTER_API_KEY"] = "sk-or-v1-test9999"
            url2, _, model2 = _resolve_llm_config()
            self.assertEqual(url2, "https://openrouter.ai/api/v1")
            self.assertEqual(model2, "google/gemini-2.5-flash")

            with tempfile.TemporaryDirectory() as tmpdir:
                env_file = Path(tmpdir) / ".env"
                server = create_server(host="127.0.0.1", port=0, output_root=Path(tmpdir) / "out", env_path=env_file)
                port = server.server_address[1]
                thread = threading.Thread(target=server.serve_forever, daemon=True)
                thread.start()
                try:
                    base = f"http://127.0.0.1:{port}"
                    post_req = urllib.request.Request(
                        f"{base}/api/config/providers",
                        data=json.dumps({
                            "providers": {
                                "TOGETHER_API_KEY": "tog_secret_value_9876",
                                "IMPERIO_LLM_MODEL": "gemini-2.5-pro",
                            }
                        }).encode("utf-8"),
                        headers={"Content-Type": "application/json"},
                        method="POST",
                    )
                    with urllib.request.urlopen(post_req, timeout=10) as resp:
                        saved = json.loads(resp.read().decode("utf-8"))
                    self.assertTrue(saved["secrets"]["TOGETHER_API_KEY"]["configured"])
                    self.assertNotIn("tog_secret_value_9876", saved["secrets"]["TOGETHER_API_KEY"]["masked"])
                    self.assertIn("TOGETHER_API_KEY=tog_secret_value_9876", env_file.read_text(encoding="utf-8"))

                    with urllib.request.urlopen(f"{base}/api/config/providers", timeout=10) as resp:
                        fetched = json.loads(resp.read().decode("utf-8"))
                    self.assertNotIn("tog_secret_value_9876", json.dumps(fetched))
                    self.assertEqual(fetched["preferences"]["IMPERIO_LLM_MODEL"], "gemini-2.5-pro")
                finally:
                    server.shutdown()
                    server.server_close()
        finally:
            for k, v in saved_env.items():
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v

    def test_long_video_20min_script_segmentation_and_chunk_join(self) -> None:
        # 1. Generación de guion largo ~20 min (3,000 palabras) y validación a 8s/escena
        script_res = expand_long_script(
            topic="El sistema oculto detrás de las crisis bancarias",
            target_minutes=20,
            mode="deterministic",
        )
        self.assertGreaterEqual(script_res["word_count"], 2900)
        self.assertGreaterEqual(script_res["estimated_minutes"], 19.0)

        min_w, max_w = words_bounds_for_scene_seconds(8)
        pkg = create_production_package(
            script=script_res["script"],
            video_format="16:9",
            mode="deterministic",
            seconds_per_scene=8,
        )
        val = validate_package(pkg, min_words=min_w, max_words=max_w)
        self.assertTrue(val.is_valid, msg=f"Errors: {val.errors}")
        self.assertTrue(val.continuity_exact)
        self.assertGreater(len(pkg.scenes), 100)

        # 2. Estimador de costo con seconds_per_scene=8 reduce escenas frente a 4s
        est_4s = estimate_job_cost("imperio", {"script": script_res["script"], "visuals": "together", "seconds_per_scene": 4})
        est_8s = estimate_job_cost("imperio", {"script": script_res["script"], "visuals": "together", "seconds_per_scene": 8})
        self.assertLess(est_8s.total_usd, est_4s.total_usd)

        # 3. Ensamblado por bloques >20 clips (concat demuxer)
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            sc = Scene(1, 1.0, "Clip base prueba larga", "dark minimalist studio room, 35mm lens, no text", "static", "cut", "hum")
            img = generate_scene_image(sc, "16:9", tmp / "img", provider="procedural")
            wav, _ = synthesize_scene_audio(sc, tmp / "aud", provider="mock")
            base_clip = tmp / "base.mp4"
            _render_scene_clip(img, wav, 1.0, "static", 1280, 720, base_clip)
            clips = []
            for i in range(22):
                c = tmp / f"c_{i:02d}.mp4"
                c.write_bytes(base_clip.read_bytes())
                clips.append(c)
            merged = _join_clips_with_transitions(
                clips=clips,
                durations=[1.0] * 22,
                transitions=["cut"] * 22,
                output_mp4=tmp / "merged_long.mp4",
            )
            self.assertTrue(merged.exists())
            self.assertGreater(merged.stat().st_size, 10000)

            # 4. Endpoint /api/imperio/generate-script
            env_file = tmp / ".env"
            server = create_server(host="127.0.0.1", port=0, output_root=tmp / "out", env_path=env_file)
            port = server.server_address[1]
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                req = urllib.request.Request(
                    f"http://127.0.0.1:{port}/api/imperio/generate-script",
                    data=json.dumps({"topic": "Historia del oro", "target_minutes": 20, "mode": "deterministic"}).encode("utf-8"),
                    headers={"Content-Type": "application/json"},
                    method="POST",
                )
                with urllib.request.urlopen(req, timeout=15) as resp:
                    api_res = json.loads(resp.read().decode("utf-8"))
                self.assertGreaterEqual(api_res["word_count"], 2900)
                self.assertGreaterEqual(api_res["estimated_minutes"], 19.0)
            finally:
                server.shutdown()
                server.server_close()

    def test_download_streaming_and_duration_calibration_and_auto_expand(self) -> None:
        # 1. Calibración exacta de duración post-TTS
        # Audio un poco más rápido (~18 min en 150 escenas -> ~1080s) para meta de 20 min (1200s)
        fast_durs = [7.2] * 150
        pads = calibrate_scene_durations(fast_durs, target_minutes=20, base_pad=0.25)
        calibrated_total = sum(fast_durs) + sum(pads)
        self.assertAlmostEqual(calibrated_total, 1200.0, delta=5.0)

        # 2. Streaming por bloques + Content-Disposition attachment (?download=1) + Range requests
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            out_root = tmp / "out"
            job_dir = out_root / "job_dl_test"
            job_dir.mkdir(parents=True, exist_ok=True)
            payload_bytes = b"MP4DATA_" * 200000  # ~1.6 MB (>1 MB chunk)
            (job_dir / "final.mp4").write_bytes(payload_bytes)

            server = create_server(host="127.0.0.1", port=0, output_root=out_root, env_path=tmp / ".env")
            port = server.server_address[1]
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                with urllib.request.urlopen(
                    f"http://127.0.0.1:{port}/files/job_dl_test/final.mp4?download=1&name=Mi_Documental_20m.mp4",
                    timeout=15,
                ) as resp:
                    cd = resp.headers.get("Content-Disposition", "")
                    body = resp.read()
                self.assertIn("attachment;", cd)
                self.assertIn('filename="Mi_Documental_20m.mp4"', cd)
                self.assertEqual(len(body), len(payload_bytes))

                rng_req = urllib.request.Request(
                    f"http://127.0.0.1:{port}/files/job_dl_test/final.mp4",
                    headers={"Range": "bytes=0-15"},
                )
                with urllib.request.urlopen(rng_req, timeout=15) as resp:
                    self.assertEqual(resp.status, 206)
                    self.assertEqual(resp.read(), payload_bytes[:16])
            finally:
                server.shutdown()
                server.server_close()

        # 3. Auto-expansión dentro de BatchManager + animate_hook_only + final_duration_sec
        with tempfile.TemporaryDirectory() as tmpdir:
            bm = BatchManager(Path(tmpdir) / "out")
            st = bm.start_batch(
                items=[{"title": "Historia del Bitcoin", "script": "Idea corta inicial"}],
                channel_id="vector-financiero-minimalista",
                channel_name="Finanzas",
                style_lock="clean flat editorial vector illustration, soft teal palette, no text",
                voice_id="es-ES-AlvaroNeural",
                seconds_per_scene=12,
                tts_provider="mock",
                visual_provider="procedural",
                burn_subtitles=False,
                generate_thumbnail=False,
                director_mode="deterministic",
                target_minutes=1,
                auto_expand_script=True,
                animate_hook_only=True,
            )
            import time as _t
            try:
                for _ in range(280):
                    cur = bm.get_batch(st.batch_id)
                    if cur and cur["status"] != "running":
                        break
                    _t.sleep(0.25)
                cur = bm.get_batch(st.batch_id)
                self.assertEqual(cur["status"], "done", msg=f"Batch failed: {cur}")
                vid = cur["videos"][0]
                self.assertTrue(vid["video_url"].endswith("/final.mp4"))
                self.assertGreaterEqual(vid["final_duration_sec"], 40.0)
            finally:
                bm.stop_batch(st.batch_id)

    def test_batch_persistence_music_ledger_and_library(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            out_root = tmp / "out"
            db = ImperioDB(out_root / "_imperio.db")
            ledger = BillingLedger(db)
            queue = JobQueueManager(db, out_root, max_workers=2)
            bm = BatchManager(out_root, db=db, ledger=ledger, queue=queue)

            st = bm.start_batch(
                items=[{"title": "Prueba Música y Persistencia", "script": SAMPLE_SCRIPT}],
                channel_id="vector-financiero-minimalista",
                channel_name="Finanzas",
                style_lock="clean flat editorial vector illustration, soft teal palette, no text",
                voice_id="es-ES-AlvaroNeural",
                seconds_per_scene=8,
                tts_provider="mock",
                visual_provider="procedural",
                burn_subtitles=False,
                generate_thumbnail=True,
                director_mode="deterministic",
                target_minutes=0,
                auto_expand_script=False,
                animate_hook_only=True,
                bg_music_style="auto",
            )
            import time as _t
            try:
                for _ in range(280):
                    cur = bm.get_batch(st.batch_id)
                    if cur and cur["status"] != "running":
                        break
                    _t.sleep(0.25)
                cur = bm.get_batch(st.batch_id)
                self.assertEqual(cur["status"], "done", msg=f"Batch failed: {cur}")
                vid = cur["videos"][0]
                self.assertTrue((out_root / vid["job_id"] / "bg_music.wav").exists())
                self.assertGreaterEqual(len(ledger.get_summary()["entries"]), 1)
                lib_urls = {a["public_url"] for a in queue.list_library_assets()}
                self.assertIn(vid["video_url"], lib_urls)

                # Simula reinicio del servidor: nueva instancia BatchManager lee la tanda desde SQLite
                # y reconcilia cualquier tanda huérfana en estado 'running'
                db.execute(
                    "INSERT OR REPLACE INTO imperio_batches (batch_id, state_json, updated_at) VALUES (?, ?, ?)",
                    (
                        "batch_stale_test",
                        json.dumps({
                            "batch_id": "batch_stale_test",
                            "channel_id": "finanzas",
                            "channel_name": "Finanzas",
                            "status": "running",
                            "total": 1,
                            "done_count": 0,
                            "videos": [{"index": 1, "job_id": "stale_v01", "title": "Stale", "stage": "queued", "progress_pct": 0, "stages_done": {}, "images_done": 0, "images_total": 0, "image_urls": [], "video_url": "", "thumbnail_url": "", "report_url": "", "payload_url": "", "final_duration_sec": 0.0, "error": ""}],
                        }),
                        1.0,
                    ),
                )
                bm_restarted = BatchManager(out_root, db=db)
                self.assertIsNotNone(bm_restarted.get_batch(st.batch_id))
                self.assertEqual(bm_restarted.list_batches()[0]["batch_id"], st.batch_id)
                reconciled = bm_restarted.get_batch("batch_stale_test")
                self.assertEqual(reconciled["status"], "stopped")
                self.assertEqual(reconciled["videos"][0]["stage"], "error")

                # Verifica GET /api/imperio/batches en servidor HTTP
                server = create_server(host="127.0.0.1", port=0, output_root=out_root, env_path=tmp / ".env")
                port = server.server_address[1]
                thread = threading.Thread(target=server.serve_forever, daemon=True)
                thread.start()
                try:
                    with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/imperio/batches", timeout=10) as resp:
                        batches_res = json.loads(resp.read().decode("utf-8"))
                    self.assertTrue(any(b["batch_id"] == st.batch_id for b in batches_res["batches"]))
                finally:
                    server.shutdown()
                    server.server_close()
            finally:
                bm.stop_batch(st.batch_id)

    def test_single_video_five_step_flow_and_style_previews(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            out_root = tmp / "out"
            server = create_server(host="127.0.0.1", port=0, output_root=out_root, env_path=tmp / ".env")
            port = server.server_address[1]
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            base = f"http://127.0.0.1:{port}"
            try:
                # 1. Nichos + voces + previsualización SVG de estilo
                with urllib.request.urlopen(f"{base}/api/imperio/niches", timeout=10) as resp:
                    niches_res = json.loads(resp.read().decode("utf-8"))
                self.assertEqual(len(niches_res["niches"]), 10)
                self.assertGreaterEqual(len(niches_res["voices"]), 12)

                with urllib.request.urlopen(f"{base}/api/imperio/style-preview/pildora-cientifica-pastel.jpg", timeout=10) as resp:
                    jpg_bytes = resp.read()
                self.assertTrue(jpg_bytes.startswith(b"\xff\xd8\xff"))
                self.assertGreater(len(jpg_bytes), 5000)

                # 2. Paso 1: Audio individual (mock offline rápido)
                req_a = urllib.request.Request(
                    f"{base}/api/imperio/single/audio",
                    data=json.dumps({
                        "title": "Prueba Paso a Paso",
                        "script": SAMPLE_SCRIPT,
                        "format": "16:9",
                        "tts": "mock",
                        "voice": "es-ES-AlvaroNeural",
                        "seconds_per_scene": 5,
                        "style_id": "pildora-cientifica-pastel",
                        "mode": "deterministic",
                    }).encode("utf-8"),
                    headers={"Content-Type": "application/json"},
                    method="POST",
                )
                with urllib.request.urlopen(req_a, timeout=10) as resp:
                    st = json.loads(resp.read().decode("utf-8"))
                job_id = st["job_id"]

                import time as _t
                for _ in range(80):
                    with urllib.request.urlopen(f"{base}/api/imperio/single/{job_id}", timeout=10) as resp:
                        st = json.loads(resp.read().decode("utf-8"))
                    if st["stage"] in ("audio_ready", "error"):
                        break
                    _t.sleep(0.2)
                self.assertEqual(st["stage"], "audio_ready", msg=f"Audio step failed: {st}")
                self.assertTrue(st["narration_url"].endswith("/narration_full.wav"))

                # 3. Paso 4: Generación de imágenes de escenas
                req_i = urllib.request.Request(
                    f"{base}/api/imperio/single/images",
                    data=json.dumps({
                        "job_id": job_id,
                        "style_id": "pildora-cientifica-pastel",
                        "format": "16:9",
                        "visuals": "procedural",
                    }).encode("utf-8"),
                    headers={"Content-Type": "application/json"},
                    method="POST",
                )
                with urllib.request.urlopen(req_i, timeout=10) as resp:
                    st = json.loads(resp.read().decode("utf-8"))
                for _ in range(100):
                    with urllib.request.urlopen(f"{base}/api/imperio/single/{job_id}", timeout=10) as resp:
                        st = json.loads(resp.read().decode("utf-8"))
                    if st["stage"] in ("images_ready", "error"):
                        break
                    _t.sleep(0.25)
                self.assertEqual(st["stage"], "images_ready", msg=f"Images step failed: {st}")
                self.assertGreaterEqual(len(st["image_urls"]), 4)

                # 4. Paso 5: Montaje MP4 final
                req_m = urllib.request.Request(
                    f"{base}/api/imperio/single/assemble",
                    data=json.dumps({
                        "job_id": job_id,
                        "title": "Video Paso a Paso",
                        "animate_hook_only": True,
                        "bg_music_style": "none",
                        "burn_subtitles": False,
                        "generate_thumbnail": False,
                    }).encode("utf-8"),
                    headers={"Content-Type": "application/json"},
                    method="POST",
                )
                with urllib.request.urlopen(req_m, timeout=10) as resp:
                    st = json.loads(resp.read().decode("utf-8"))
                for _ in range(150):
                    with urllib.request.urlopen(f"{base}/api/imperio/single/{job_id}", timeout=10) as resp:
                        st = json.loads(resp.read().decode("utf-8"))
                    if st["stage"] in ("done", "error"):
                        break
                    _t.sleep(0.3)
                self.assertEqual(st["stage"], "done", msg=f"Assemble failed: {st}")
                self.assertTrue((out_root / job_id / "final.mp4").exists())
            finally:
                server.shutdown()
                server.server_close()

    def test_multi_provider_suite_keys_deepinfra_and_billing(self) -> None:
        import os

        watched_keys = (
            "DEEPINFRA_API_KEY", "DEEPGRAM_API_KEY", "EVOLINK_API_KEY",
            "DUBVOICE_API_KEY", "KIE_API_KEY", "HEYGEN_API_KEY",
        )
        saved_env = {k: os.environ.get(k) for k in watched_keys}
        try:
            with tempfile.TemporaryDirectory() as tmpdir:
                tmp = Path(tmpdir)
                server = create_server(host="127.0.0.1", port=0, output_root=tmp / "out", env_path=tmp / ".env")
                port = server.server_address[1]
                thread = threading.Thread(target=server.serve_forever, daemon=True)
                thread.start()
                base = f"http://127.0.0.1:{port}"
                try:
                    req = urllib.request.Request(
                        f"{base}/api/config/providers",
                        data=json.dumps({
                            "providers": {
                                "DEEPINFRA_API_KEY": "di_test_12345678",
                                "DEEPGRAM_API_KEY": "dg_test_12345678",
                                "EVOLINK_API_KEY": "ev_test_12345678",
                                "DUBVOICE_API_KEY": "dv_test_12345678",
                                "KIE_API_KEY": "kie_test_12345678",
                                "HEYGEN_API_KEY": "hg_test_12345678",
                            }
                        }).encode("utf-8"),
                        headers={"Content-Type": "application/json"},
                        method="POST",
                    )
                    with urllib.request.urlopen(req, timeout=10) as resp:
                        cfg_res = json.loads(resp.read().decode("utf-8"))
                    self.assertEqual(cfg_res["active_llm"], "deepinfra")
                    for k in watched_keys:
                        self.assertTrue(cfg_res["secrets"][k]["configured"])

                    endpoint, api_key, model = _resolve_llm_config()
                    self.assertEqual(endpoint, "https://api.deepinfra.com/v1/openai")
                    self.assertEqual(api_key, "di_test_12345678")
                    self.assertIn("Qwen", model)

                    est = estimate_job_cost(
                        "imperio",
                        {"script": SAMPLE_SCRIPT, "tts": "dubvoice", "visuals": "evolink", "seconds_per_scene": 5},
                    )
                    self.assertGreater(est.total_usd, 0.0)
                finally:
                    server.shutdown()
                    server.server_close()
        finally:
            for k, old in saved_env.items():
                if old is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = old


if __name__ == "__main__":
    unittest.main(verbosity=2)
