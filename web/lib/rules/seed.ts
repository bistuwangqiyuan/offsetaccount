/**
 * Seed offset rules from publicly documented product-category behaviours.
 * Each rule carries a source URL and scrape date. Stale rules degrade to
 * "manual review required" rather than continuing to assert.
 *
 * lender_code is stored for matching broker CSV internally; outbound checklist
 * copy never names the lender (guardrails enforced).
 */

export type OffsetRule = {
  id: string;
  lender_code: string;
  product_category: string;
  rule_key: string;
  rule_text: string;
  source_url: string;
  scraped_at: string; // ISO date
  stale_after_days: number;
};

export const SEED_RULES: OffsetRule[] = [
  {
    id: "r-majorbank-var-link",
    lender_code: "MAJOR_BANK_A",
    product_category: "variable_owner_occupied",
    rule_key: "requires_separate_link_request",
    rule_text:
      "Public product materials state that an offset facility must be requested and linked; opening a transaction account alone may not apply the offset.",
    source_url: "https://moneysmart.gov.au/home-loans/offset-accounts",
    scraped_at: "2026-07-29",
    stale_after_days: 90,
  },
  {
    id: "r-majorbank-var-switch",
    lender_code: "MAJOR_BANK_A",
    product_category: "variable_owner_occupied",
    rule_key: "relink_after_product_switch",
    rule_text:
      "Public guidance indicates that changing loan structure or product can require the offset link to be reconfirmed.",
    source_url:
      "https://download.asic.gov.au/media/piwpapu5/rep837-published-29-july-2026.pdf",
    scraped_at: "2026-07-29",
    stale_after_days: 90,
  },
  {
    id: "r-majorbank-fixed",
    lender_code: "MAJOR_BANK_A",
    product_category: "fixed_owner_occupied",
    rule_key: "fixed_period_unlink",
    rule_text:
      "Many lenders restrict or unlink offset during a fixed-rate period; verify whether the declared offset remains effective while fixed.",
    source_url: "https://moneysmart.gov.au/home-loans/offset-accounts",
    scraped_at: "2026-07-29",
    stale_after_days: 90,
  },
  {
    id: "r-mutual-var-link",
    lender_code: "MUTUAL_B",
    product_category: "variable_owner_occupied",
    rule_key: "requires_separate_link_request",
    rule_text:
      "Mutual/ADI public materials commonly require an explicit offset package or link step after account opening.",
    source_url: "https://moneysmart.gov.au/home-loans/offset-accounts",
    scraped_at: "2026-07-29",
    stale_after_days: 90,
  },
  {
    id: "r-mutual-split",
    lender_code: "MUTUAL_B",
    product_category: "variable_owner_occupied",
    rule_key: "split_loan_allocation",
    rule_text:
      "Where a loan is split, offset allocation across splits may be incomplete; confirm which split(s) the offset is linked to.",
    source_url:
      "https://download.asic.gov.au/media/piwpapu5/rep837-published-29-july-2026.pdf",
    scraped_at: "2026-07-29",
    stale_after_days: 90,
  },
  {
    id: "r-nonbank-var",
    lender_code: "NONBANK_C",
    product_category: "variable_owner_occupied",
    rule_key: "link_lag_days",
    rule_text:
      "Some lenders document a lag between requesting an offset link and interest calculation reflecting the link. Confirm effective date on statements.",
    source_url: "https://moneysmart.gov.au/home-loans/offset-accounts",
    scraped_at: "2026-07-29",
    stale_after_days: 90,
  },
  {
    id: "r-nonbank-investment",
    lender_code: "NONBANK_C",
    product_category: "variable_investment",
    rule_key: "requires_separate_link_request",
    rule_text:
      "Investment-loan offset packages may have different eligibility; verify the declared offset status against the current product category.",
    source_url: "https://moneysmart.gov.au/home-loans/offset-accounts",
    scraped_at: "2026-07-29",
    stale_after_days: 90,
  },
];

export function isRuleStale(rule: OffsetRule, asOf = new Date()): boolean {
  const scraped = new Date(rule.scraped_at + "T00:00:00Z");
  const ageMs = asOf.getTime() - scraped.getTime();
  const ageDays = ageMs / (1000 * 60 * 60 * 24);
  return ageDays > rule.stale_after_days;
}

export function rulesFor(
  lenderCode: string,
  productCategory: string,
): OffsetRule[] {
  return SEED_RULES.filter(
    (r) =>
      r.lender_code === lenderCode && r.product_category === productCategory,
  );
}

export function allLenderCodes(): string[] {
  return [...new Set(SEED_RULES.map((r) => r.lender_code))];
}
