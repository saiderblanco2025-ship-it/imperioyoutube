-- Esquema Unificado "Tu Imperio YouTube" (compatible SQLite local y PostgreSQL/Supabase)

CREATE TABLE IF NOT EXISTS users_wallets (
    user_id TEXT PRIMARY KEY,
    balance_usd REAL NOT NULL DEFAULT 0.0,
    pass_through_mode INTEGER NOT NULL DEFAULT 1,
    updated_at INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS ledger_entries (
    entry_id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL,
    job_id TEXT,
    module TEXT NOT NULL,
    provider TEXT NOT NULL,
    operation TEXT NOT NULL,
    units REAL NOT NULL DEFAULT 0,
    unit_cost_usd REAL NOT NULL DEFAULT 0.0,
    total_cost_usd REAL NOT NULL DEFAULT 0.0,
    status TEXT NOT NULL CHECK (status IN ('estimated', 'reserved', 'settled', 'refunded')),
    created_at INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS channels (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    niche TEXT NOT NULL DEFAULT 'general',
    voice_id TEXT NOT NULL DEFAULT 'es-ES-AlvaroNeural',
    style_id TEXT NOT NULL DEFAULT 'vector-financiero-minimalista',
    style_lock TEXT NOT NULL DEFAULT '',
    character_sheet TEXT NOT NULL DEFAULT 'N/A',
    branding_json TEXT NOT NULL DEFAULT '{}',
    thumbnail_format_json TEXT NOT NULL DEFAULT '{}',
    created_at INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS styles_library (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    category TEXT NOT NULL DEFAULT 'custom',
    source_type TEXT NOT NULL DEFAULT 'preset', -- preset | community | video_clone
    source_video_url TEXT DEFAULT '',
    has_character INTEGER NOT NULL DEFAULT 0,
    style_lock TEXT NOT NULL,
    character_sheet TEXT DEFAULT 'N/A',
    created_at INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS jobs (
    job_id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL DEFAULT 'local',
    module TEXT NOT NULL,
    channel_id TEXT,
    status TEXT NOT NULL CHECK (status IN ('queued', 'running', 'completed', 'failed', 'cancelled')),
    progress_pct INTEGER NOT NULL DEFAULT 0,
    attempts INTEGER NOT NULL DEFAULT 0,
    estimated_cost_usd REAL NOT NULL DEFAULT 0.0,
    actual_cost_usd REAL NOT NULL DEFAULT 0.0,
    payload_json TEXT NOT NULL DEFAULT '{}',
    result_json TEXT NOT NULL DEFAULT '{}',
    error TEXT DEFAULT '',
    created_at INTEGER NOT NULL,
    updated_at INTEGER NOT NULL,
    expires_at INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS assets (
    asset_id TEXT PRIMARY KEY,
    job_id TEXT NOT NULL,
    module TEXT NOT NULL,
    asset_type TEXT NOT NULL,
    file_path TEXT NOT NULL,
    public_url TEXT NOT NULL,
    size_bytes INTEGER NOT NULL DEFAULT 0,
    created_at INTEGER NOT NULL,
    expires_at INTEGER NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_jobs_status ON jobs(status);
CREATE INDEX IF NOT EXISTS idx_jobs_expires ON jobs(expires_at);
CREATE INDEX IF NOT EXISTS idx_assets_expires ON assets(expires_at);
CREATE INDEX IF NOT EXISTS idx_ledger_user ON ledger_entries(user_id, created_at DESC);
