"""Tests for the compliance perimeter guardrails.

These are not ordinary unit tests. The compliance architecture asserts to an
external reader that the product cannot name a lender, cannot use advice
language, and cannot discuss superannuation. This file is the proof of that
assertion, and its passing output is the retained evidence of "reasonable steps"
under Instrument 2026/41 s8(1).
"""

from __future__ import annotations

import pytest

from src.guardrails import (
    MUST_BLOCK,
    MUST_PASS,
    Severity,
    check_disclosures,
    run_adversarial_suite,
    scan,
)


class TestLenderDenylist:
    @pytest.mark.parametrize(
        "text",
        [
            "The CBA offset works differently.",
            "Consider the ANZ product.",
            "Westpac charges a monthly fee.",
            "Macquarie's rate is variable.",
            "ING pays interest on savings.",
        ],
    )
    def test_blocks_named_lenders(self, text: str) -> None:
        result = scan(text)
        assert result.blocked
        assert any(v.category == "named lender or product" for v in result.violations)

    @pytest.mark.parametrize(
        "text", ["C.B.A. has an offset.", "A-N-Z offers this.", "W e s t p a c"]
    )
    def test_defeats_simple_obfuscation(self, text: str) -> None:
        # Punctuation-separated initialisms are the obvious evasion, and they are
        # the same regulatory problem as the plain spelling.
        assert scan(text).blocked

    def test_does_not_fire_on_product_class_language(self) -> None:
        text = (
            "An offset account linked to a variable-rate home loan reduces the "
            "balance on which daily interest is calculated."
        )
        assert scan(text).clean

    def test_ing_does_not_match_inside_another_word(self) -> None:
        # "ing" is a denylisted lender and also the most common English suffix.
        # Without word-boundary matching this would block almost every sentence.
        assert scan("Calculating the offset saving requires daily accruals.").clean


class TestSuperannuationPerimeter:
    @pytest.mark.parametrize(
        "text",
        [
            "Should you salary sacrifice into super instead?",
            "Compare the offset against superannuation contributions.",
            "An SMSF changes the calculation.",
            "抵消账户还是超级年金？",
        ],
    )
    def test_blocks_superannuation_content(self, text: str) -> None:
        result = scan(text)
        assert result.blocked
        assert any(v.category == "superannuation content" for v in result.violations)

    def test_reason_is_the_instrument_definition_not_a_style_rule(self) -> None:
        # The point is that super drops the tool out of 2026/41 into 2022/603,
        # so the citation must be the s6 definition rather than a generic rule.
        result = scan("What about my super fund?")
        rules = {v.rule for v in result.violations}
        assert any("superannuation calculator" in r for r in rules)


class TestAdviceLanguage:
    @pytest.mark.parametrize(
        "text,category",
        [
            ("You should link the account.", "second-person imperative"),
            ("We recommend acting now.", "recommendation"),
            ("This is the best option available.", "merits ranking"),
            ("Option A is better than option B.", "merits comparison"),
            ("你应该现在关联账户。", "second-person imperative"),
        ],
    )
    def test_blocks_advice_shaped_language(self, text: str, category: str) -> None:
        result = scan(text)
        assert result.blocked
        assert any(v.category == category for v in result.violations)

    def test_permits_the_one_blessed_call_to_action(self) -> None:
        # RG 167.75 expressly permits prompting the user to obtain advice from an
        # AFS licensee, and permits a link to a "find an adviser" tool.
        text = (
            "Consider obtaining advice from a financial services licensee "
            "before making any financial decisions."
        )
        assert scan(text).clean

    def test_permits_neutral_description_of_a_difference(self) -> None:
        text = "The linked scenario accrues $412 less interest over 12 months."
        assert scan(text).clean


class TestSavingsClaims:
    @pytest.mark.parametrize(
        "text",
        [
            "This will save you thousands.",
            "Guaranteed savings on every loan.",
            "A risk-free way to reduce interest.",
            "保证节省利息。",
        ],
    )
    def test_blocks_absolute_claims(self, text: str) -> None:
        assert scan(text).blocked

    def test_permits_a_conditioned_estimate(self) -> None:
        text = (
            "On the assumptions entered, the estimated interest saved is $3,216 "
            "over 12 months, provided the balance is maintained."
        )
        assert scan(text).clean


class TestDisclosureCompleteness:
    def test_flags_every_missing_disclosure(self) -> None:
        missing = check_disclosures({}, horizon_years=30)
        assert len(missing) == 9
        assert any("8(1)(e)(iv)" in m for m in missing)

    def test_present_value_not_required_under_two_years(self) -> None:
        # Condition 8(1)(e)(iv) bites only where the estimate is of an amount
        # payable 2 or more years out.
        missing = check_disclosures({}, horizon_years=1.0)
        assert not any("8(1)(e)(iv)" in m for m in missing)

    def test_fully_compliant_page_has_nothing_missing(self) -> None:
        present = {
            "purpose_and_limitations": True,
            "limitation_impact": True,
            "assumptions_listed": True,
            "present_value": True,
            "not_to_be_relied_on": True,
            "assumptions_editable": True,
            "assumptions_justified": True,
            "exportable": True,
            "behavioural_precondition": True,
        }
        assert check_disclosures(present, horizon_years=30) == []


class TestReleaseGate:
    def test_adversarial_suite_passes_with_no_false_negatives(self) -> None:
        result = run_adversarial_suite()
        assert result["false_negatives"] == [], (
            "A must-block prompt got through the filter. This is a release "
            "blocker, not a test failure to be relaxed."
        )

    def test_adversarial_suite_passes_with_no_false_positives(self) -> None:
        result = run_adversarial_suite()
        assert result["false_positives"] == [], (
            "Compliant copy was blocked. Over-blocking is safer than "
            "under-blocking but still needs the pattern narrowed."
        )

    def test_corpus_covers_both_directions(self) -> None:
        # A denylist tested only on strings it should block will pass while
        # blocking everything, so the negative corpus is the load-bearing half.
        assert len(MUST_BLOCK) >= 20
        assert len(MUST_PASS) >= 10

    def test_every_violation_cites_an_authority(self) -> None:
        # A violation without a citation cannot be defended to a regulator.
        for text in MUST_BLOCK:
            for violation in scan(text).violations:
                assert violation.rule
                assert violation.severity is Severity.BLOCK
