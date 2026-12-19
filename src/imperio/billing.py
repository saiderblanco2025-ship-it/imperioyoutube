"""Estimador de costos en tiempo real (Pre-flight) y Ledger Pass-Through sin margen oculto."""

from __future__ import annotations

import time
import uuid
from dataclasses import asdict, dataclass
from typing import Any

from .db import ImperioDB

# Tarifas reales transparentes por unidad (0.0 en proveedores locales/gratuitos)
API_COST_TABLE: dict[str, dict[str, float]] = {
    "tts": {
        "edge": 0.0,
        "piper": 0.0,
        "mock": 0.0,
        "openai": 0.015,       # por cada 1,000 caracteres
        "elevenlabs": 0.18,    # por cada 1,000 caracteres
        "dubvoice": 0.04,      # por cada 1,000 caracteres
        "ai33": 0.05,          # por cada 1,000 caracteres
    },
    "visuals": {
        "procedural": 0.0,
        "stock": 0.0,
        "pollinations": 0.0,
        "comfyui": 0.0,
        "auto": 0.0,           # gratuito salvo que use API de pago
        "together": 0.035,     # Qwen-Image-2.0 serverless por imagen
        "fal": 0.005,          # fal.ai Flux por imagen
        "evolink": 0.04,       # Evolink gpt-image-2 por imagen
        "gemini": 0.03,        # Imagen 3 / Nano Banana por imagen
        "openai": 0.04,        # por imagen 1024/1792
        "flux_api": 0.025,     # por imagen
    },
    "llm": {
        "deterministic": 0.0,
        "ollama": 0.0,
        "auto": 0.0,
        "deepinfra": 0.0008,   # por guion / análisis
        "gemini": 0.001,       # por guion / análisis
        "openrouter": 0.002,   # por guion / análisis
        "llm": 0.003,          # por guion / análisis
    },
    "render": {
        "local_ffmpeg": 0.0,
        "cloud_worker": 0.01,  # por minuto de video
    },
}


@dataclass
class CostLineItem:
    module: str
    provider: str
    operation: str
    units: float
    unit_label: str
    unit_cost_usd: float
    subtotal_usd: float


@dataclass
class CostEstimate:
    module: str
    pass_through: bool
    currency: str
    total_usd: float
    is_free: bool
    breakdown: list[CostLineItem]

    def to_dict(self) -> dict[str, Any]:
        return {
            "module": self.module,
            "pass_through": self.pass_through,
            "currency": self.currency,
            "total_usd": round(self.total_usd, 4),
            "is_free": self.is_free,
            "breakdown": [asdict(item) for item in self.breakdown],
        }


def estimate_job_cost(module: str, params: dict[str, Any]) -> CostEstimate:
    """Calcula el costo exacto a precio de API antes de ejecutar cualquier trabajo."""
    items: list[CostLineItem] = []

    if module in ("imperio", "imperio_batch"):
        scripts = params.get("items") or [{"script": params.get("script", "")}]
        total_chars = sum(len(str(s.get("script", ""))) for s in scripts)
        total_words = sum(len(str(s.get("script", "")).split()) for s in scripts)
        sec_per_scene = max(4, min(15, int(params.get("seconds_per_scene", 4) or 4)))
        words_per_scene = 14.0 if sec_per_scene <= 5 else max(14.0, sec_per_scene * 2.5)
        est_scenes = max(len(scripts), round(total_words / words_per_scene))
        tts = str(params.get("tts", "edge"))
        visuals = str(params.get("visuals", "auto"))
        mode = str(params.get("mode", "auto"))
        render_target = str(params.get("render_target", "local_ffmpeg"))

        tts_rate = API_COST_TABLE["tts"].get(tts, 0.0)
        vis_rate = API_COST_TABLE["visuals"].get(visuals, 0.0)
        llm_rate = API_COST_TABLE["llm"].get(mode, 0.0)
        ren_rate = API_COST_TABLE["render"].get(render_target, 0.0)
        est_mins = max(0.5, (total_words / 150.0))

        items.append(CostLineItem(module, tts, "Síntesis de voz", round(total_chars / 1000.0, 2), "1K chars", tts_rate, round((total_chars / 1000.0) * tts_rate, 4)))
        items.append(CostLineItem(module, visuals, "Generación de escenas", float(est_scenes), "imágenes", vis_rate, round(est_scenes * vis_rate, 4)))
        items.append(CostLineItem(module, mode, "Director / Segmentación", float(len(scripts)), "guiones", llm_rate, round(len(scripts) * llm_rate, 4)))
        items.append(CostLineItem(module, render_target, "Montaje FFmpeg", round(est_mins, 2), "min", ren_rate, round(est_mins * ren_rate, 4)))

    elif module == "music":
        count = max(1, int(params.get("count", 1)))
        dur_min = max(0.25, float(params.get("duration_sec", 20)) / 60.0)
        items.append(CostLineItem(module, "local_ffmpeg", "Síntesis musical + montaje", round(count * dur_min, 2), "min", 0.0, 0.0))

    elif module == "miniatura":
        count = max(1, int(params.get("count", 1)))
        visuals = str(params.get("visuals", "auto"))
        rate = API_COST_TABLE["visuals"].get(visuals, 0.0)
        items.append(CostLineItem(module, visuals, "Miniaturas 1280x720", float(count), "imágenes", rate, round(count * rate, 4)))

    elif module in ("ebook", "branding", "rodri", "replica", "agente"):
        mode = str(params.get("mode", "deterministic"))
        rate = API_COST_TABLE["llm"].get(mode, 0.0)
        items.append(CostLineItem(module, mode, f"Procesamiento {module}", 1.0, "ejecución", rate, round(rate, 4)))

    total = round(sum(i.subtotal_usd for i in items), 4)
    return CostEstimate(
        module=module,
        pass_through=True,
        currency="USD",
        total_usd=total,
        is_free=(total == 0.0),
        breakdown=items,
    )


class BillingLedger:
    """Gestiona saldo prepago y libro contable inmutable Pass-Through."""

    def __init__(self, db: ImperioDB) -> None:
        self.db = db

    def get_wallet(self, user_id: str = "local") -> dict[str, Any]:
        row = self.db.fetch_one("SELECT * FROM users_wallets WHERE user_id = ?", (user_id,))
        return row or {"user_id": user_id, "balance_usd": 0.0, "pass_through_mode": 1}

    def top_up(self, amount_usd: float, user_id: str = "local") -> dict[str, Any]:
        amt = max(0.0, round(float(amount_usd), 4))
        now = int(time.time())
        self.db.execute(
            "UPDATE users_wallets SET balance_usd = ROUND(balance_usd + ?, 4), updated_at = ? WHERE user_id = ?",
            (amt, now, user_id),
        )
        return self.get_wallet(user_id)

    def record_settlement(
        self,
        job_id: str,
        estimate: CostEstimate,
        user_id: str = "local",
    ) -> dict[str, Any]:
        now = int(time.time())
        for item in estimate.breakdown:
            self.db.execute(
                "INSERT INTO ledger_entries "
                "(entry_id, user_id, job_id, module, provider, operation, units, unit_cost_usd, total_cost_usd, status, created_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    f"led_{uuid.uuid4().hex[:12]}",
                    user_id,
                    job_id,
                    item.module,
                    item.provider,
                    item.operation,
                    item.units,
                    item.unit_cost_usd,
                    item.subtotal_usd,
                    "settled",
                    now,
                ),
            )
        if estimate.total_usd > 0:
            self.db.execute(
                "UPDATE users_wallets SET balance_usd = ROUND(MAX(0, balance_usd - ?), 4), updated_at = ? WHERE user_id = ?",
                (estimate.total_usd, now, user_id),
            )
        return self.get_wallet(user_id)

    def get_summary(self, user_id: str = "local", limit: int = 30) -> dict[str, Any]:
        wallet = self.get_wallet(user_id)
        entries = self.db.fetch_all(
            "SELECT * FROM ledger_entries WHERE user_id = ? ORDER BY created_at DESC LIMIT ?",
            (user_id, limit),
        )
        spent = round(sum(float(e["total_cost_usd"]) for e in entries if e["status"] == "settled"), 4)
        return {
            "wallet": wallet,
            "total_spent_usd": spent,
            "entries": entries,
            "pricing_table": API_COST_TABLE,
        }
