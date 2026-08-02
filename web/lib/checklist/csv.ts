import type { TrailLoan } from "./engine";

const CATEGORIES = new Set([
  "variable_owner_occupied",
  "fixed_owner_occupied",
  "variable_investment",
  "fixed_investment",
]);

const BANDS = new Set([
  "none",
  "under_10k",
  "10k_50k",
  "50k_100k",
  "over_100k",
]);

/**
 * Parse trail-book CSV.
 * Columns: lender_code,product_category,start_date,declared_offset,offset_balance_band,last_change_date[,loan_balance_band,annual_rate]
 */
export function parseTrailCsv(text: string): {
  loans: TrailLoan[];
  errors: string[];
} {
  const lines = text
    .split(/\r?\n/)
    .map((l) => l.trim())
    .filter(Boolean);
  if (lines.length < 2) {
    return { loans: [], errors: ["CSV needs a header row and at least one data row."] };
  }

  const header = lines[0].split(",").map((h) => h.trim().toLowerCase());
  const required = [
    "lender_code",
    "product_category",
    "start_date",
    "declared_offset",
    "offset_balance_band",
    "last_change_date",
  ];
  for (const col of required) {
    if (!header.includes(col)) {
      return { loans: [], errors: [`Missing column: ${col}`] };
    }
  }

  const idx = (name: string) => header.indexOf(name);
  const loans: TrailLoan[] = [];
  const errors: string[] = [];

  for (let i = 1; i < lines.length; i++) {
    const cols = lines[i].split(",").map((c) => c.trim());
    const rowIndex = i;
    const lender_code = cols[idx("lender_code")]?.toUpperCase() ?? "";
    const product_category = cols[idx("product_category")] ?? "";
    const start_date = cols[idx("start_date")] ?? "";
    const declaredRaw = (cols[idx("declared_offset")] ?? "").toLowerCase();
    const offset_balance_band = cols[idx("offset_balance_band")] ?? "";
    const last_change_date = cols[idx("last_change_date")] || null;
    const loan_balance_band =
      idx("loan_balance_band") >= 0
        ? cols[idx("loan_balance_band")] || undefined
        : undefined;
    const annual_rate =
      idx("annual_rate") >= 0 && cols[idx("annual_rate")]
        ? Number(cols[idx("annual_rate")])
        : undefined;

    if (!lender_code) {
      errors.push(`Row ${rowIndex}: lender_code required`);
      continue;
    }
    if (!CATEGORIES.has(product_category)) {
      errors.push(
        `Row ${rowIndex}: product_category must be one of ${[...CATEGORIES].join("|")}`,
      );
      continue;
    }
    if (!BANDS.has(offset_balance_band)) {
      errors.push(`Row ${rowIndex}: invalid offset_balance_band`);
      continue;
    }

    loans.push({
      row_index: rowIndex,
      lender_code,
      product_category,
      start_date,
      declared_offset: ["1", "true", "yes", "y"].includes(declaredRaw),
      offset_balance_band: offset_balance_band as TrailLoan["offset_balance_band"],
      last_change_date,
      loan_balance_band: loan_balance_band as TrailLoan["loan_balance_band"],
      annual_rate: Number.isFinite(annual_rate) ? annual_rate : undefined,
    });
  }

  return { loans, errors };
}

export const SAMPLE_CSV = `lender_code,product_category,start_date,declared_offset,offset_balance_band,last_change_date,loan_balance_band,annual_rate
MAJOR_BANK_A,variable_owner_occupied,2022-03-15,true,50k_100k,2025-11-01,500k_750k,0.0625
MAJOR_BANK_A,fixed_owner_occupied,2023-06-01,true,10k_50k,2024-06-01,500k_750k,0.055
MUTUAL_B,variable_owner_occupied,2021-01-10,true,10k_50k,,250k_500k,0.061
NONBANK_C,variable_investment,2020-09-01,true,under_10k,2026-01-15,750k_1m,0.065
MAJOR_BANK_A,variable_owner_occupied,2019-05-20,false,none,,500k_750k,0.06
`;
