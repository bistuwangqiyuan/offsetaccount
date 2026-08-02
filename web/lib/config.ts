/** Feature flags and runtime config. Billing stays off until Phase 2 gates pass. */

export function isBillingEnabled(): boolean {
  return process.env.BILLING_ENABLED === "true";
}

export function hasDatabase(): boolean {
  return Boolean(process.env.DATABASE_URL);
}

export function hasResend(): boolean {
  return Boolean(process.env.RESEND_API_KEY);
}

export function hasClerk(): boolean {
  return Boolean(
    process.env.NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY &&
      process.env.CLERK_SECRET_KEY,
  );
}

export function inviteToken(): string | undefined {
  return process.env.INVITE_TOKEN;
}

export const SITE = {
  name: "Offset Assurance",
  tagline:
    "Verification tool for Australian mortgage brokers — trail-book ingest, public offset rules, items-to-verify checklists.",
  url: process.env.NEXT_PUBLIC_SITE_URL ?? "http://localhost:3000",
  currency: "AUD",
  priceMonthlyExGst: 59,
  annualDiscount: 0.17,
} as const;

/** ASIC REP 837 published facts used on marketing surfaces (sourced). */
export const ASIC_FACTS = {
  report: "ASIC REP 837",
  published: "29 July 2026",
  offsetBalancesAud: 349_100_000_000,
  failureModeOpenedNotLinkedPct: 55,
  manualErrorPct: 86,
  compensationAud: 55_000_000,
  pdfUrl:
    "https://download.asic.gov.au/media/piwpapu5/rep837-published-29-july-2026.pdf",
  appendix1: {
    principal: 750_000,
    rate: 0.0625,
    termMonths: 360,
    offset: 50_000,
    publishedYear1Extra: 3_000,
    publishedLifetimeSaving: 230_000,
    publishedYearsSaved: 4,
  },
} as const;
