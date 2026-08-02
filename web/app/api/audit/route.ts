import { NextResponse } from "next/server";
import { cookies } from "next/headers";
import { INVITE_COOKIE, expectedInviteToken } from "@/lib/auth/invite";
import { listAudit } from "@/lib/db/client";

export async function GET() {
  const jar = await cookies();
  if (jar.get(INVITE_COOKIE)?.value !== expectedInviteToken()) {
    return NextResponse.json({ error: "Unauthorized" }, { status: 401 });
  }
  const rows = await listAudit(200);
  return NextResponse.json({ rows });
}
