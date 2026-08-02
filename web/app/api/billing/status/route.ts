import { NextResponse } from "next/server";
import { billingStatus } from "@/lib/stripe";

export async function GET() {
  return NextResponse.json(billingStatus());
}
