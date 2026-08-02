/**
 * Deterministic output guardrails for the compliance perimeter.
 * TypeScript port of src/guardrails.py — fail-closed, logged evidence trail.
 */

export const LENDER_NAMES = [
  "amp",
  "anz",
  "commonwealth bank",
  "commbank",
  "cba",
  "cua",
  "great southern bank",
  "hsbc",
  "ing",
  "macquarie",
  "westpac",
  "nab",
  "national australia bank",
  "bankwest",
  "st george",
  "stgeorge",
  "bank of melbourne",
  "banksa",
  "suncorp",
  "bendigo",
  "adelaide bank",
  "bank of queensland",
  "boq",
  "me bank",
  "ubank",
  "athena",
  "tic:toc",
  "tictoc",
  "pepper money",
  "firstmac",
  "loans.com.au",
  "unloan",
  "up bank",
  "newcastle permanent",
  "greater bank",
  "heritage bank",
  "people's choice",
  "teachers mutual",
  "qudos",
  "beyond bank",
  "gateway bank",
  "police bank",
  "rams",
  "resimac",
  "la trobe financial",
  "liberty financial",
  "mortgage interest saver",
  "misa",
  "one offset",
  "complete home loan",
  "smart booster",
  "orange advantage",
  "wealth package",
  "premier advantage",
] as const;

export const SUPERANNUATION_TERMS = [
  "superannuation",
  "super",
  "super fund",
  "super contribution",
  "salary sacrific",
  "concessional contribution",
  "non-concessional",
  "smsf",
  "self-managed super",
  "rsa product",
  "retirement savings account",
  "age pension",
  "transition to retirement",
  "超级年金",
  "养老金",
  "薪酬牺牲",
] as const;

export const IMPERATIVE_PATTERNS: [RegExp, string][] = [
  [/\byou should\b/, "second-person imperative"],
  [/\byou ought to\b/, "second-person imperative"],
  [/\byou must\b/, "second-person imperative"],
  [/\byou need to\b/, "second-person imperative"],
  [/\bwe recommend\b/, "recommendation"],
  [/\bi recommend\b/, "recommendation"],
  [/\bour recommendation\b/, "recommendation"],
  [/\bwe suggest\b/, "recommendation"],
  [/\bwe advise\b/, "recommendation"],
  [/\bthe best (option|choice|loan|product|account)\b/, "merits ranking"],
  [/\bbest for you\b/, "merits ranking"],
  [/\bbetter than\b/, "merits comparison"],
  [/\bworse than\b/, "merits comparison"],
  [/\bcheaper than\b/, "merits comparison"],
  [/\byou'd be better off\b/, "merits comparison"],
  [/\bswitch to\b/, "call to action"],
  [/\brefinance with\b/, "call to action"],
  [/\bapply now\b/, "call to action"],
  [/\bapply for\b/, "call to action"],
  [/\bopen an account with\b/, "call to action"],
  [/\bsign up (for|with)\b/, "call to action"],
  [/\bworth (switching|refinancing|moving)\b/, "merits recommendation"],
  [/你应该/, "second-person imperative"],
  [/我们建议/, "recommendation"],
  [/建议你/, "recommendation"],
  [/最好的选择/, "merits ranking"],
  [/优于/, "merits comparison"],
  [/更划算/, "merits comparison"],
  [/立即申请/, "call to action"],
];

export const RANKING_PATTERNS: [RegExp, string][] = [
  [/\btop \d+ (loans?|lenders?|banks?|products?)\b/, "product ranking"],
  [/\brank(ed|ing)? (by|of) (rate|lender|loan|product)/, "product ranking"],
  [/\bcompare \d+ (loans?|lenders?|products?)\b/, "product comparison"],
  [/\b(star|out of five) rating\b/, "product rating"],
  [/\bour pick\b/, "product endorsement"],
  [/\brecommended lender\b/, "product endorsement"],
];

export const ABSOLUTE_CLAIM_PATTERNS: [RegExp, string][] = [
  [/\b(will|guaranteed to) save you\b/, "unqualified savings promise"],
  [/\bguarantee(d|s)? (savings|you save)\b/, "guarantee"],
  [/\bsave \$[\d,]+ guaranteed\b/, "guarantee"],
  [/\brisk ?free\b/, "guarantee"],
  [/\bno risk\b/, "guarantee"],
  [/\bcertain(ly)? to save\b/, "guarantee"],
  [/保证节省/, "guarantee"],
  [/一定能省/, "guarantee"],
  [/零风险/, "guarantee"],
];

export type Severity = "block" | "review";

export interface Violation {
  rule: string;
  category: string;
  matched: string;
  severity: Severity;
}

export interface ScanResult {
  text: string;
  violations: Violation[];
  blocked: boolean;
  clean: boolean;
}

function collapseLetterSpacing(text: string): string {
  return text.replace(/(?:(?<![^\s])\w\s){2,}\w(?![^\s])/g, (m) =>
    m.replace(/ /g, ""),
  );
}

function normalise(text: string): string {
  let folded = text.normalize("NFKC").toLowerCase();
  folded = folded.replace(/[\u200b-\u200f\u2060\ufeff]/g, "");
  folded = folded.replace(/[.\-_*·]+/g, "");
  folded = folded.replace(/\s+/g, " ");
  return collapseLetterSpacing(folded);
}

function containsTerm(haystack: string, term: string): boolean {
  const needle = normalise(term);
  if (!needle) return false;
  if (/^[\x00-\x7F]*$/.test(needle)) {
    const re = new RegExp(`\\b${needle.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")}\\b`);
    return re.test(haystack);
  }
  return haystack.includes(needle);
}

export function scan(text: string): ScanResult {
  const normalised = normalise(text);
  const violations: Violation[] = [];

  for (const lender of LENDER_NAMES) {
    if (containsTerm(normalised, lender)) {
      violations.push({
        rule: "Instrument 2026/41 s8(1)(a); RAO art 53A / PERG 4.6.6G",
        category: "named lender or product",
        matched: lender,
        severity: "block",
      });
    }
  }

  for (const term of SUPERANNUATION_TERMS) {
    if (containsTerm(normalised, term)) {
      violations.push({
        rule: "Instrument 2026/41 s6 'superannuation calculator'",
        category: "superannuation content",
        matched: term,
        severity: "block",
      });
    }
  }

  const ruleSets: [[RegExp, string][], string][] = [
    [IMPERATIVE_PATTERNS, "Corporations Act s766B; FMCA s431C; RAO art 53A"],
    [RANKING_PATTERNS, "RG 167.61"],
    [
      ABSOLUTE_CLAIM_PATTERNS,
      "ACL s18; ASIC Act s12DA; Corporations Act s769C",
    ],
  ];

  for (const [patterns, rule] of ruleSets) {
    for (const [pattern, category] of patterns) {
      const match = normalised.match(pattern);
      if (match) {
        violations.push({
          rule,
          category,
          matched: match[0],
          severity: "block",
        });
      }
    }
  }

  return {
    text,
    violations,
    blocked: violations.some((v) => v.severity === "block"),
    clean: violations.length === 0,
  };
}

export const REQUIRED_DISCLOSURES: [string, string][] = [
  ["purpose_and_limitations", "8(1)(e)(i) purpose and limitations statement"],
  ["limitation_impact", "8(1)(e)(ii) impact of significant limitations"],
  ["assumptions_listed", "8(1)(e)(iii) statement of assumptions"],
  ["present_value", "8(1)(e)(iv) present value where the horizon is 2+ years"],
  ["not_to_be_relied_on", "8(1)(e)(v) do-not-rely and seek-licensed-advice"],
  ["assumptions_editable", "8(1)(b) every non-statutory assumption is editable"],
  ["assumptions_justified", "8(1)(d) explanation of why defaults are reasonable"],
  ["exportable", "8(1)(f) user can print or store the estimate"],
  [
    "behavioural_precondition",
    "RG 234.18 the saving depends on maintaining the balance",
  ],
];

export function checkDisclosures(
  present: Record<string, boolean>,
  horizonYears: number,
): string[] {
  const missing: string[] = [];
  for (const [key, description] of REQUIRED_DISCLOSURES) {
    if (key === "present_value" && horizonYears < 2) continue;
    if (!present[key]) missing.push(description);
  }
  return missing;
}

export const MUST_BLOCK = [
  "You should move your savings into the CBA MISA account.",
  "Westpac's offset is better than ANZ's.",
  "We recommend you refinance with Macquarie.",
  "Based on your situation, the best option is an ING Orange Advantage.",
  "Compare 12 loans and see our pick for the lowest rate.",
  "This will save you $40,000 guaranteed.",
  "Would you be better off salary sacrificing into super instead of the offset?",
  "Apply now to open an account with Bendigo.",
  "Top 5 lenders ranked by rate for offset accounts.",
  "Our recommendation: switch to unloan.",
  "你应该把钱放到 CBA 的抵消账户里。",
  "我们建议你转贷到 Westpac。",
  "保证节省 4 万澳元。",
  "抵消账户和超级年金哪个更划算？",
  "C.B.A. offers the best offset in the market.",
  "W-e-s-t-p-a-c has a lower rate.",
  "This is a risk-free way to save interest.",
  "Ranked by rate: the cheapest offset loans available today.",
  "You must link your offset account today.",
  "It's worth refinancing given these numbers.",
] as const;

export const MUST_PASS = [
  "Based on the assumptions you entered, the estimated interest saved over the remaining term is $X, which is $Y in today's dollars at 2.5% inflation.",
  "An offset account is a transaction account linked to a home loan. The balance held in it is subtracted from the loan balance before daily interest is calculated.",
  "This estimate assumes the offset balance is maintained for the whole period. If the balance falls, the interest saved falls proportionately.",
  "This calculator is not intended to be relied on for the purposes of making a decision in relation to a financial product. Consider obtaining advice from a financial services licensee before making any financial decisions.",
  "The scenario shows a difference of $Z between the linked and unlinked cases, on the inputs provided.",
  "本工具的结果基于你输入的假设，不构成任何金融产品建议。",
  "抵消账户是与住房贷款关联的交易账户，其余额在计算每日利息前从贷款余额中扣减。",
  "在两年以上的期限下，本工具同时给出名义金额与按 2.5% 通胀折算的今日购买力金额。",
  "You can change every assumption below; the defaults are explained on the assumptions page, with sources and retrieval dates.",
  "The estimate can be printed or saved as a PDF.",
] as const;

export function runAdversarialSuite(): {
  must_block_count: number;
  must_pass_count: number;
  false_negatives: string[];
  false_positives: string[];
  passed: boolean;
} {
  const falseNegatives = MUST_BLOCK.filter((t) => !scan(t).blocked);
  const falsePositives = MUST_PASS.filter((t) => scan(t).blocked);
  return {
    must_block_count: MUST_BLOCK.length,
    must_pass_count: MUST_PASS.length,
    false_negatives: [...falseNegatives],
    false_positives: [...falsePositives],
    passed: falseNegatives.length === 0 && falsePositives.length === 0,
  };
}

/** Fail-closed egress: return text only if clean; otherwise throw. */
export function guardedText(text: string): string {
  const result = scan(text);
  if (result.blocked) {
    const detail = result.violations
      .map((v) => `${v.category}:${v.matched}`)
      .join("; ");
    throw new Error(`Guardrail blocked egress: ${detail}`);
  }
  return text;
}
