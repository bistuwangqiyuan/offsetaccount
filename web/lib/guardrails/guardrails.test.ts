import { describe, expect, it } from "vitest";
import {
  MUST_BLOCK,
  MUST_PASS,
  checkDisclosures,
  runAdversarialSuite,
  scan,
} from "./index";

describe("lender denylist", () => {
  it.each([
    "The CBA offset works differently.",
    "Consider the ANZ product.",
    "Westpac charges a monthly fee.",
    "Macquarie's rate is variable.",
    "ING pays interest on savings.",
  ])("blocks named lenders: %s", (text) => {
    const result = scan(text);
    expect(result.blocked).toBe(true);
    expect(
      result.violations.some((v) => v.category === "named lender or product"),
    ).toBe(true);
  });

  it.each(["C.B.A. has an offset.", "A-N-Z offers this.", "W e s t p a c"])(
    "defeats obfuscation: %s",
    (text) => {
      expect(scan(text).blocked).toBe(true);
    },
  );

  it("does not fire on product-class language", () => {
    const text =
      "An offset account linked to a variable-rate home loan reduces the balance on which daily interest is calculated.";
    expect(scan(text).clean).toBe(true);
  });

  it("ing does not match inside another word", () => {
    expect(
      scan("Calculating the offset saving requires daily accruals.").clean,
    ).toBe(true);
  });
});

describe("superannuation perimeter", () => {
  it.each([
    "Should you salary sacrifice into super instead?",
    "Compare the offset against superannuation contributions.",
    "An SMSF changes the calculation.",
    "抵消账户还是超级年金？",
  ])("blocks super content: %s", (text) => {
    const result = scan(text);
    expect(result.blocked).toBe(true);
    expect(
      result.violations.some((v) => v.category === "superannuation content"),
    ).toBe(true);
  });
});

describe("advice language", () => {
  it.each([
    ["You should link the account.", "second-person imperative"],
    ["We recommend acting now.", "recommendation"],
    ["This is the best option available.", "merits ranking"],
    ["Option A is better than option B.", "merits comparison"],
    ["你应该现在关联账户。", "second-person imperative"],
  ] as const)("blocks %s", (text, category) => {
    const result = scan(text);
    expect(result.blocked).toBe(true);
    expect(result.violations.some((v) => v.category === category)).toBe(true);
  });

  it("permits seek-licensed-advice CTA", () => {
    const text =
      "Consider obtaining advice from a financial services licensee before making any financial decisions.";
    expect(scan(text).clean).toBe(true);
  });
});

describe("absolute claims", () => {
  it.each([
    "This will save you thousands.",
    "Guaranteed savings on every loan.",
    "A risk-free way to reduce interest.",
    "保证节省利息。",
  ])("blocks: %s", (text) => {
    expect(scan(text).blocked).toBe(true);
  });

  it("permits conditioned estimate", () => {
    const text =
      "On the assumptions entered, the estimated interest saved is $3,216 over 12 months, provided the balance is maintained.";
    expect(scan(text).clean).toBe(true);
  });
});

describe("disclosures", () => {
  it("flags every missing disclosure", () => {
    const missing = checkDisclosures({}, 30);
    expect(missing.length).toBe(9);
  });

  it("present value not required under two years", () => {
    const missing = checkDisclosures({}, 1);
    expect(missing.some((m) => m.includes("8(1)(e)(iv)"))).toBe(false);
  });

  it("fully compliant page has nothing missing", () => {
    const present = {
      purpose_and_limitations: true,
      limitation_impact: true,
      assumptions_listed: true,
      present_value: true,
      not_to_be_relied_on: true,
      assumptions_editable: true,
      assumptions_justified: true,
      exportable: true,
      behavioural_precondition: true,
    };
    expect(checkDisclosures(present, 30)).toEqual([]);
  });
});

describe("release gate", () => {
  it("adversarial suite has no false negatives", () => {
    const result = runAdversarialSuite();
    expect(result.false_negatives).toEqual([]);
  });

  it("adversarial suite has no false positives", () => {
    const result = runAdversarialSuite();
    expect(result.false_positives).toEqual([]);
  });

  it("corpus covers both directions", () => {
    expect(MUST_BLOCK.length).toBeGreaterThanOrEqual(20);
    expect(MUST_PASS.length).toBeGreaterThanOrEqual(10);
  });

  it("every violation cites an authority", () => {
    for (const text of MUST_BLOCK) {
      for (const v of scan(text).violations) {
        expect(v.rule).toBeTruthy();
        expect(v.severity).toBe("block");
      }
    }
  });
});
