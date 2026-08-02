import { neon } from "@neondatabase/serverless";
import { promises as fs } from "fs";
import path from "path";
import { randomUUID } from "crypto";
import { SCHEMA_SQL } from "./schema";
import { hasDatabase } from "../config";

const DATA_DIR = path.join(process.cwd(), ".data");

async function ensureDataDir() {
  await fs.mkdir(DATA_DIR, { recursive: true });
}

async function readJsonFile<T>(name: string, fallback: T): Promise<T> {
  await ensureDataDir();
  const file = path.join(DATA_DIR, name);
  try {
    const raw = await fs.readFile(file, "utf8");
    return JSON.parse(raw) as T;
  } catch {
    return fallback;
  }
}

async function writeJsonFile(name: string, data: unknown) {
  await ensureDataDir();
  await fs.writeFile(
    path.join(DATA_DIR, name),
    JSON.stringify(data, null, 2),
    "utf8",
  );
}

export type WaitlistRow = {
  id: string;
  email: string;
  license_type: string;
  organisation: string | null;
  notes: string | null;
  created_at: string;
  confirmed_at: string | null;
};

export type AuditRow = {
  id: string;
  kind: string;
  detail: unknown;
  created_at: string;
};

let migrated = false;

export async function migrate(): Promise<void> {
  if (!hasDatabase()) {
    await ensureDataDir();
    migrated = true;
    return;
  }
  const sql = neon(process.env.DATABASE_URL!);
  for (const stmt of SCHEMA_SQL.split(";")
    .map((s) => s.trim())
    .filter(Boolean)) {
    // neon HTTP driver accepts a raw query string for DDL migrations
    await (sql as unknown as (q: string) => Promise<unknown>)(stmt);
  }
  migrated = true;
}

async function ensureMigrated() {
  if (!migrated) await migrate();
}

export async function insertWaitlist(input: {
  email: string;
  license_type: string;
  organisation?: string;
  notes?: string;
}): Promise<WaitlistRow> {
  await ensureMigrated();
  const row: WaitlistRow = {
    id: randomUUID(),
    email: input.email.toLowerCase().trim(),
    license_type: input.license_type,
    organisation: input.organisation ?? null,
    notes: input.notes ?? null,
    created_at: new Date().toISOString(),
    confirmed_at: null,
  };

  if (!hasDatabase()) {
    const rows = await readJsonFile<WaitlistRow[]>("waitlist.json", []);
    if (rows.some((r) => r.email === row.email)) {
      throw new Error("EMAIL_EXISTS");
    }
    rows.push(row);
    await writeJsonFile("waitlist.json", rows);
    return row;
  }

  const sql = neon(process.env.DATABASE_URL!);
  try {
    await sql`
      INSERT INTO waitlist (id, email, license_type, organisation, notes, created_at)
      VALUES (${row.id}, ${row.email}, ${row.license_type}, ${row.organisation}, ${row.notes}, ${row.created_at})
    `;
  } catch (e: unknown) {
    const msg = e instanceof Error ? e.message : String(e);
    if (msg.toLowerCase().includes("unique") || msg.includes("23505")) {
      throw new Error("EMAIL_EXISTS");
    }
    throw e;
  }
  return row;
}

export async function writeAudit(
  kind: string,
  detail: unknown,
): Promise<void> {
  await ensureMigrated();
  const row: AuditRow = {
    id: randomUUID(),
    kind,
    detail,
    created_at: new Date().toISOString(),
  };

  if (!hasDatabase()) {
    const rows = await readJsonFile<AuditRow[]>("audit.json", []);
    rows.push(row);
    await writeJsonFile("audit.json", rows);
    return;
  }

  const sql = neon(process.env.DATABASE_URL!);
  await sql`
    INSERT INTO audit_log (id, kind, detail, created_at)
    VALUES (${row.id}, ${row.kind}, ${JSON.stringify(row.detail)}::jsonb, ${row.created_at})
  `;
}

export async function listAudit(limit = 100): Promise<AuditRow[]> {
  await ensureMigrated();
  if (!hasDatabase()) {
    const rows = await readJsonFile<AuditRow[]>("audit.json", []);
    return rows.slice(-limit).reverse();
  }
  const sql = neon(process.env.DATABASE_URL!);
  const rows = await sql`
    SELECT id, kind, detail, created_at FROM audit_log
    ORDER BY created_at DESC LIMIT ${limit}
  `;
  return rows as AuditRow[];
}

export type TrailBookRow = {
  id: string;
  owner_key: string;
  label: string;
  rows: unknown[];
  created_at: string;
};

export async function saveTrailBook(input: {
  owner_key: string;
  label: string;
  rows: unknown[];
}): Promise<TrailBookRow> {
  await ensureMigrated();
  const row: TrailBookRow = {
    id: randomUUID(),
    owner_key: input.owner_key,
    label: input.label,
    rows: input.rows,
    created_at: new Date().toISOString(),
  };

  if (!hasDatabase()) {
    const books = await readJsonFile<TrailBookRow[]>("trail_books.json", []);
    books.push(row);
    await writeJsonFile("trail_books.json", books);
    return row;
  }

  const sql = neon(process.env.DATABASE_URL!);
  await sql`
    INSERT INTO trail_books (id, owner_key, label, rows, created_at)
    VALUES (${row.id}, ${row.owner_key}, ${row.label}, ${JSON.stringify(row.rows)}::jsonb, ${row.created_at})
  `;
  return row;
}

export async function saveVerificationRun(input: {
  trail_book_id: string;
  items: unknown[];
  summary: unknown;
}): Promise<string> {
  await ensureMigrated();
  const id = randomUUID();
  const created_at = new Date().toISOString();

  if (!hasDatabase()) {
    const runs = await readJsonFile<
      { id: string; trail_book_id: string; items: unknown[]; summary: unknown; created_at: string }[]
    >("verification_runs.json", []);
    runs.push({
      id,
      trail_book_id: input.trail_book_id,
      items: input.items,
      summary: input.summary,
      created_at,
    });
    await writeJsonFile("verification_runs.json", runs);
    return id;
  }

  const sql = neon(process.env.DATABASE_URL!);
  await sql`
    INSERT INTO verification_runs (id, trail_book_id, items, summary, created_at)
    VALUES (${id}, ${input.trail_book_id}, ${JSON.stringify(input.items)}::jsonb, ${JSON.stringify(input.summary)}::jsonb, ${created_at})
  `;
  return id;
}

export async function writeHeartbeat(
  job: string,
  ok: boolean,
  detail: unknown,
): Promise<void> {
  await ensureMigrated();
  const id = randomUUID();
  const created_at = new Date().toISOString();

  if (!hasDatabase()) {
    const rows = await readJsonFile<
      { id: string; job: string; ok: boolean; detail: unknown; created_at: string }[]
    >("cron_heartbeats.json", []);
    rows.push({ id, job, ok, detail, created_at });
    await writeJsonFile("cron_heartbeats.json", rows);
    return;
  }

  const sql = neon(process.env.DATABASE_URL!);
  await sql`
    INSERT INTO cron_heartbeats (id, job, ok, detail, created_at)
    VALUES (${id}, ${job}, ${ok}, ${JSON.stringify(detail)}::jsonb, ${created_at})
  `;
}
