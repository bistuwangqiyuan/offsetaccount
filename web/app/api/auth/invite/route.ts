import { NextResponse } from "next/server";
import { cookies } from "next/headers";
import { INVITE_COOKIE, expectedInviteToken } from "@/lib/auth/invite";

export async function POST(req: Request) {
  const body = await req.json();
  const token = String(body.token ?? "");
  if (token !== expectedInviteToken()) {
    return NextResponse.json({ error: "Invalid" }, { status: 401 });
  }
  const jar = await cookies();
  jar.set(INVITE_COOKIE, token, {
    httpOnly: true,
    sameSite: "lax",
    secure: process.env.NODE_ENV === "production",
    path: "/",
    maxAge: 60 * 60 * 24 * 30,
  });
  return NextResponse.json({ ok: true });
}
