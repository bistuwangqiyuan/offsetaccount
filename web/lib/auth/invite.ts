import { cookies } from "next/headers";
import { hasClerk, inviteToken } from "../config";

export const INVITE_COOKIE = "oa_invite";

/** Phase 1 auth: Clerk when configured; otherwise shared INVITE_TOKEN cookie. */
export async function isInviteAuthenticated(): Promise<boolean> {
  if (hasClerk()) {
    try {
      const { auth } = await import("@clerk/nextjs/server");
      const session = await auth();
      if (session.userId) return true;
    } catch {
      // Clerk misconfigured — fall through to invite cookie.
    }
  }
  const jar = await cookies();
  return jar.get(INVITE_COOKIE)?.value === expectedInviteToken();
}

export function expectedInviteToken(): string {
  return inviteToken() ?? "dev-invite-offset-assurance";
}
