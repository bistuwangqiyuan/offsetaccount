import { NextResponse } from "next/server";
import { z } from "zod";
import { insertWaitlist, writeAudit } from "@/lib/db/client";
import { sendWaitlistConfirmation } from "@/lib/email";
import { scan } from "@/lib/guardrails";

const schema = z.object({
  email: z.string().email(),
  license_type: z.enum([
    "ACL_broker",
    "ACL_rep",
    "aggregator",
    "other_licensed",
  ]),
  organisation: z.string().max(200).optional(),
  notes: z.string().max(2000).optional(),
});

export async function POST(req: Request) {
  try {
    const body = schema.parse(await req.json());
    for (const field of [body.organisation, body.notes]) {
      if (field && scan(field).blocked) {
        return NextResponse.json(
          { error: "Input failed compliance scan" },
          { status: 400 },
        );
      }
    }
    const row = await insertWaitlist(body);
    await writeAudit("waitlist.join", { id: row.id, email: row.email });
    const emailResult = await sendWaitlistConfirmation(row.email);
    return NextResponse.json({ ok: true, id: row.id, email: emailResult });
  } catch (e: unknown) {
    if (e instanceof z.ZodError) {
      return NextResponse.json({ error: "Invalid input" }, { status: 400 });
    }
    if (e instanceof Error && e.message === "EMAIL_EXISTS") {
      return NextResponse.json(
        { error: "Email already on waitlist" },
        { status: 409 },
      );
    }
    console.error(e);
    return NextResponse.json({ error: "Server error" }, { status: 500 });
  }
}
