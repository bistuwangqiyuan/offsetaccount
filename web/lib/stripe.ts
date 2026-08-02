import Stripe from "stripe";
import { isBillingEnabled, SITE } from "./config";

export function getStripe(): Stripe | null {
  if (!process.env.STRIPE_SECRET_KEY) return null;
  return new Stripe(process.env.STRIPE_SECRET_KEY);
}

export function billingStatus() {
  return {
    enabled: isBillingEnabled(),
    price_monthly_ex_gst_aud: SITE.priceMonthlyExGst,
    annual_discount: SITE.annualDiscount,
    currency: SITE.currency,
    note: isBillingEnabled()
      ? "Billing is enabled."
      : "Billing is disabled until Phase 2 gates pass (legal opinion, guardrail cron, broker trials).",
  };
}

export async function createCheckoutSession(params: {
  customerEmail: string;
  successUrl: string;
  cancelUrl: string;
}): Promise<{ url: string } | { error: string }> {
  if (!isBillingEnabled()) {
    return { error: "BILLING_DISABLED" };
  }
  const stripe = getStripe();
  if (!stripe) return { error: "STRIPE_NOT_CONFIGURED" };
  const priceId = process.env.STRIPE_PRICE_ID;
  if (!priceId) return { error: "STRIPE_PRICE_MISSING" };

  const session = await stripe.checkout.sessions.create({
    mode: "subscription",
    customer_email: params.customerEmail,
    line_items: [{ price: priceId, quantity: 1 }],
    success_url: params.successUrl,
    cancel_url: params.cancelUrl,
  });
  if (!session.url) return { error: "NO_SESSION_URL" };
  return { url: session.url };
}
