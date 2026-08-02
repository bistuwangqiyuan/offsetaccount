/**
 * SQL schema (Postgres / Neon). Applied via /api/admin/migrate or drizzle-kit.
 * When DATABASE_URL is absent, file-backed stores are used (dev / soft launch).
 */

export const SCHEMA_SQL = `
CREATE TABLE IF NOT EXISTS waitlist (
  id TEXT PRIMARY KEY,
  email TEXT NOT NULL UNIQUE,
  license_type TEXT NOT NULL,
  organisation TEXT,
  notes TEXT,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  confirmed_at TIMESTAMPTZ
);

CREATE TABLE IF NOT EXISTS audit_log (
  id TEXT PRIMARY KEY,
  kind TEXT NOT NULL,
  detail JSONB NOT NULL,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS trail_books (
  id TEXT PRIMARY KEY,
  owner_key TEXT NOT NULL,
  label TEXT NOT NULL,
  rows JSONB NOT NULL,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS verification_runs (
  id TEXT PRIMARY KEY,
  trail_book_id TEXT NOT NULL REFERENCES trail_books(id) ON DELETE CASCADE,
  items JSONB NOT NULL,
  summary JSONB NOT NULL,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS cron_heartbeats (
  id TEXT PRIMARY KEY,
  job TEXT NOT NULL,
  ok BOOLEAN NOT NULL,
  detail JSONB NOT NULL,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS offset_rules (
  id TEXT PRIMARY KEY,
  lender_code TEXT NOT NULL,
  product_category TEXT NOT NULL,
  rule_key TEXT NOT NULL,
  rule_text TEXT NOT NULL,
  source_url TEXT NOT NULL,
  scraped_at DATE NOT NULL,
  stale_after_days INT NOT NULL DEFAULT 90,
  UNIQUE (lender_code, product_category, rule_key)
);
`;
