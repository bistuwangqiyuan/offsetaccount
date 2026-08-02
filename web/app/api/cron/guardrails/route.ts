import { NextResponse } from "next/server";
import { runAdversarialSuite } from "@/lib/guardrails";
import { writeAudit, writeHeartbeat } from "@/lib/db/client";
import { checkDisclosures } from "@/lib/guardrails";

export const dynamic = "force-dynamic";

/** Daily synthetic compliance check — Vercel Cron. */
export async function GET(req: Request) {
  const auth = req.headers.get("authorization");
  const secret = process.env.CRON_SECRET;
  if (secret && auth !== `Bearer ${secret}`) {
    return NextResponse.json({ error: "Unauthorized" }, { status: 401 });
  }

  const suite = runAdversarialSuite();
  const disclosures = checkDisclosures(
    {
      purpose_and_limitations: true,
      limitation_impact: true,
      assumptions_listed: true,
      present_value: true,
      not_to_be_relied_on: true,
      assumptions_editable: true,
      assumptions_justified: true,
      exportable: true,
      behavioural_precondition: true,
    },
    30,
  );

  const ok = suite.passed && disclosures.length === 0;
  const detail = { suite, disclosures, at: new Date().toISOString() };
  await writeHeartbeat("guardrails", ok, detail);
  await writeAudit("cron.guardrails", detail);

  return NextResponse.json({ ok, ...detail }, { status: ok ? 200 : 500 });
}
