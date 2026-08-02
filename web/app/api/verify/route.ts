import { NextResponse } from "next/server";
import { cookies } from "next/headers";
import { INVITE_COOKIE, expectedInviteToken } from "@/lib/auth/invite";
import { parseTrailCsv } from "@/lib/checklist/csv";
import { buildChecklist } from "@/lib/checklist/engine";
import {
  saveTrailBook,
  saveVerificationRun,
  writeAudit,
} from "@/lib/db/client";
import { hasClerk } from "@/lib/config";

async function authorized(): Promise<boolean> {
  if (hasClerk()) {
    try {
      const { auth } = await import("@clerk/nextjs/server");
      const session = await auth();
      if (session.userId) return true;
    } catch {
      /* fall through */
    }
  }
  const jar = await cookies();
  return jar.get(INVITE_COOKIE)?.value === expectedInviteToken();
}

export async function POST(req: Request) {
  if (!(await authorized())) {
    return NextResponse.json({ error: "Unauthorized" }, { status: 401 });
  }

  const body = await req.json();
  const csv = String(body.csv ?? "");
  const label = String(body.label ?? "Trail book");
  const { loans, errors } = parseTrailCsv(csv);
  if (errors.length) {
    return NextResponse.json({ error: "CSV_INVALID", errors }, { status: 400 });
  }

  const { items, blocked_count } = buildChecklist(loans);
  const book = await saveTrailBook({
    owner_key: "invite-session",
    label,
    rows: loans,
  });
  const runId = await saveVerificationRun({
    trail_book_id: book.id,
    items,
    summary: {
      loan_count: loans.length,
      item_count: items.length,
      blocked_count,
    },
  });
  await writeAudit("verify.run", {
    runId,
    trail_book_id: book.id,
    item_count: items.length,
  });

  return NextResponse.json({
    run_id: runId,
    trail_book_id: book.id,
    items,
    summary: {
      loan_count: loans.length,
      item_count: items.length,
      blocked_count,
    },
  });
}
