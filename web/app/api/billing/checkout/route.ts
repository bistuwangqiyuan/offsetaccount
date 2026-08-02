import { NextResponse } from "next/server";
import { createCheckoutSession } from "@/lib/stripe";
import { SITE } from "@/lib/config";

export async function POST(req: Request) {
  const body = await req.json().catch(() => ({}));
  const email = String(body.email ?? "");
  if (!email.includes("@")) {
    return NextResponse.json({ error: "email required" }, { status: 400 });
  }
  const result = await createCheckoutSession({
    customerEmail: email,
    successUrl: `${SITE.url}/app?checkout=success`,
    cancelUrl: `${SITE.url}/app?checkout=cancel`,
  });
  if ("error" in result) {
    return NextResponse.json(result, { status: 403 });
  }
  return NextResponse.json(result);
}
