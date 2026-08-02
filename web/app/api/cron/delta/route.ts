import { NextResponse } from "next/server";
import { writeAudit, writeHeartbeat } from "@/lib/db/client";
import { SEED_RULES, isRuleStale } from "@/lib/rules/seed";

export const dynamic = "force-dynamic";

/**
 * Monthly rules freshness + delta reminder job.
 * Full per-customer email digests require waitlist→invite mapping in Phase 1.5;
 * this job logs stale rules and emits an audit event for unmanned ops.
 */
export async function GET(req: Request) {
  const auth = req.headers.get("authorization");
  const secret = process.env.CRON_SECRET;
  if (secret && auth !== `Bearer ${secret}`) {
    return NextResponse.json({ error: "Unauthorized" }, { status: 401 });
  }

  const stale = SEED_RULES.filter((r) => isRuleStale(r)).map((r) => r.id);
  const detail = {
    stale_rule_ids: stale,
    total_rules: SEED_RULES.length,
    at: new Date().toISOString(),
    note: "Stale rules degrade checklist items to manual_review_required.",
  };
  const ok = true;
  await writeHeartbeat("delta", ok, detail);
  await writeAudit("cron.delta", detail);
  return NextResponse.json({ ok, ...detail });
}
