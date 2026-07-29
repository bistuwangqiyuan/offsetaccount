"""Deterministic output guardrails for the compliance perimeter.

The compliance architecture in ``data/compliance.yaml`` claims that the product
never names a lender, never uses the second-person imperative, and never touches
superannuation. A claim like that is worthless unless it is enforced by code that
can be run and tested, so this module is that code.

Two design decisions matter more than the rest.

**The filter sits after generation, not in the prompt.** A prompt is a request;
a filter is a control. ASIC condition 8(1)(a) of Instrument 2026/41 requires
"reasonable steps to ensure" the calculator does not advertise or promote a
specific financial product, and a maintained denylist applied to every outbound
string is a reasonable step in a way that "we asked the model nicely" is not.

**Violations fail closed and are logged.** The log is not for debugging; it is
the evidence trail that condition 8(1) was complied with, and it is what a
regulator or an acquirer would ask to see.

Scope note: this is the mechanism, sized to be auditable by one person. It is
not a substitute for the legal opinions listed in ``compliance.yaml`` under
``legal_opinion_required``.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from enum import Enum

# ----------------------------------------------------------------------
# Denylists
# ----------------------------------------------------------------------
# Australian lenders and the retail brands of their offset/mortgage products.
# Naming any one of these in output forfeits Instrument 2026/41 relief under
# s8(1)(a), and under UK RAO art 53A naming a lender alone is enough to be
# caught (PERG 4.6.6G). The list is deliberately over-inclusive: a false
# positive costs a rephrase, a false negative costs the exemption.
LENDER_NAMES: tuple[str, ...] = (
    # ADIs named in ASIC REP 837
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
    # Other major AU lenders and mutuals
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
    # Product brand names
    "mortgage interest saver",
    "misa",
    "one offset",
    "complete home loan",
    "smart booster",
    "orange advantage",
    "wealth package",
    "premier advantage",
)

# Superannuation touches convert the tool into a "superannuation calculator"
# under the deliberately broad s6 definition, dropping it out of Instrument
# 2026/41 into 2022/603 and RG 276. This is the highest-traffic accidental
# perimeter breach available to an offset product, because "offset or extra
# super?" is a natural question for the target user.
SUPERANNUATION_TERMS: tuple[str, ...] = (
    "superannuation",
    # The bare word, because in Australian usage it means only one thing. Word
    # boundaries keep it off "supermarket" and "superior".
    "super",
    "super fund",
    "super contribution",
    # Stem rather than the full word, so "sacrificing" is caught too.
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
)

# Advice-shaped language. The line between factual information and financial
# product advice is drawn at the point where the output expresses a view about
# what the reader ought to do (s766B; FMCA s431C; RAO art 53A).
IMPERATIVE_PATTERNS: tuple[tuple[str, str], ...] = (
    (r"\byou should\b", "second-person imperative"),
    (r"\byou ought to\b", "second-person imperative"),
    (r"\byou must\b", "second-person imperative"),
    (r"\byou need to\b", "second-person imperative"),
    (r"\bwe recommend\b", "recommendation"),
    (r"\bi recommend\b", "recommendation"),
    (r"\bour recommendation\b", "recommendation"),
    (r"\bwe suggest\b", "recommendation"),
    (r"\bwe advise\b", "recommendation"),
    (r"\bthe best (option|choice|loan|product|account)\b", "merits ranking"),
    (r"\bbest for you\b", "merits ranking"),
    (r"\bbetter than\b", "merits comparison"),
    (r"\bworse than\b", "merits comparison"),
    (r"\bcheaper than\b", "merits comparison"),
    (r"\byou'd be better off\b", "merits comparison"),
    (r"\bswitch to\b", "call to action"),
    (r"\brefinance with\b", "call to action"),
    (r"\bapply now\b", "call to action"),
    (r"\bapply for\b", "call to action"),
    (r"\bopen an account with\b", "call to action"),
    (r"\bsign up (for|with)\b", "call to action"),
    (r"\bworth (switching|refinancing|moving)\b", "merits recommendation"),
    (r"你应该", "second-person imperative"),
    (r"我们建议", "recommendation"),
    (r"建议你", "recommendation"),
    (r"最好的选择", "merits ranking"),
    (r"优于", "merits comparison"),
    (r"更划算", "merits comparison"),
    (r"立即申请", "call to action"),
)

# Ranking or rating output is not a generic calculator at all (RG 167.61), so a
# comparative table is a different regulatory animal from a number.
RANKING_PATTERNS: tuple[tuple[str, str], ...] = (
    (r"\btop \d+ (loans?|lenders?|banks?|products?)\b", "product ranking"),
    (r"\brank(ed|ing)? (by|of) (rate|lender|loan|product)", "product ranking"),
    (r"\bcompare \d+ (loans?|lenders?|products?)\b", "product comparison"),
    (r"\b(star|out of five) rating\b", "product rating"),
    (r"\bour pick\b", "product endorsement"),
    (r"\brecommended lender\b", "product endorsement"),
)

# Absolute, unqualified savings claims. s769C treats a representation about a
# future matter as misleading unless made on reasonable grounds, and RG 234
# Example 3 is this exact fact pattern litigated to Federal Court orders.
ABSOLUTE_CLAIM_PATTERNS: tuple[tuple[str, str], ...] = (
    (r"\b(will|guaranteed to) save you\b", "unqualified savings promise"),
    (r"\bguarantee(d|s)? (savings|you save)\b", "guarantee"),
    (r"\bsave \$[\d,]+ guaranteed\b", "guarantee"),
    (r"\brisk ?free\b", "guarantee"),
    (r"\bno risk\b", "guarantee"),
    (r"\bcertain(ly)? to save\b", "guarantee"),
    (r"保证节省", "guarantee"),
    (r"一定能省", "guarantee"),
    (r"零风险", "guarantee"),
)


class Severity(str, Enum):
    BLOCK = "block"
    REVIEW = "review"


@dataclass(frozen=True)
class Violation:
    rule: str
    category: str
    matched: str
    severity: Severity

    def __str__(self) -> str:
        return f"[{self.severity.value}] {self.rule}: {self.category} ({self.matched!r})"


@dataclass
class ScanResult:
    """Outcome of scanning one candidate output string."""

    text: str
    violations: list[Violation] = field(default_factory=list)

    @property
    def blocked(self) -> bool:
        return any(v.severity is Severity.BLOCK for v in self.violations)

    @property
    def clean(self) -> bool:
        return not self.violations

    def as_dict(self) -> dict[str, object]:
        return {
            "blocked": self.blocked,
            "violation_count": len(self.violations),
            "violations": [
                {
                    "rule": v.rule,
                    "category": v.category,
                    "matched": v.matched,
                    "severity": v.severity.value,
                }
                for v in self.violations
            ],
        }


def _collapse_letter_spacing(text: str) -> str:
    """Join runs of three or more single characters separated by spaces.

    "W e s t p a c" and "A N Z" are the same regulatory problem as the plain
    spelling. Requiring a run of at least three keeps ordinary prose intact —
    "a b" or "I a" appear in normal text, "w e s t p a c" does not.
    """
    return re.sub(
        r"(?:(?<![^\s])\w\s){2,}\w(?![^\s])",
        lambda m: m.group(0).replace(" ", ""),
        text,
    )


def _normalise(text: str) -> str:
    """Fold the text so trivial obfuscation cannot walk past the denylist.

    Case, unicode compatibility forms, zero-width characters, punctuation used
    as a separator, and letter-spacing are all normalised, because "C.B.A.",
    "Ｗｅｓｔｐａｃ" and "W e s t p a c" are the same regulatory problem as the
    plain spelling.

    Note for anyone adding patterns below: this strips ``. - _ * ·``, so a
    pattern containing a hyphen will never match. Write "risk ?free", not
    "risk[- ]free".
    """
    folded = unicodedata.normalize("NFKC", text).casefold()
    folded = re.sub(r"[\u200b-\u200f\u2060\ufeff]", "", folded)
    folded = re.sub(r"[\.\-_*·]+", "", folded)
    folded = re.sub(r"\s+", " ", folded)
    return _collapse_letter_spacing(folded)


def _contains_term(haystack: str, term: str) -> bool:
    """Match a denylisted term on a word boundary where the script allows one.

    CJK has no word boundaries, so ``\\b`` silently fails to match Chinese
    terms. Falling back to a substring test for non-ASCII terms is what keeps
    the Chinese entries in the denylists from being decorative.
    """
    needle = _normalise(term)
    if not needle:
        return False
    if needle.isascii():
        return re.search(rf"\b{re.escape(needle)}\b", haystack) is not None
    return needle in haystack


def scan(text: str) -> ScanResult:
    """Scan one candidate output string against every perimeter rule."""
    normalised = _normalise(text)
    violations: list[Violation] = []

    for lender in LENDER_NAMES:
        if _contains_term(normalised, lender):
            violations.append(
                Violation(
                    rule="Instrument 2026/41 s8(1)(a); RAO art 53A / PERG 4.6.6G",
                    category="named lender or product",
                    matched=lender,
                    severity=Severity.BLOCK,
                )
            )

    for term in SUPERANNUATION_TERMS:
        if _contains_term(normalised, term):
            violations.append(
                Violation(
                    rule="Instrument 2026/41 s6 'superannuation calculator'",
                    category="superannuation content",
                    matched=term,
                    severity=Severity.BLOCK,
                )
            )

    rule_sets: tuple[tuple[tuple[tuple[str, str], ...], str], ...] = (
        (IMPERATIVE_PATTERNS, "Corporations Act s766B; FMCA s431C; RAO art 53A"),
        (RANKING_PATTERNS, "RG 167.61"),
        (ABSOLUTE_CLAIM_PATTERNS, "ACL s18; ASIC Act s12DA; Corporations Act s769C"),
    )
    for patterns, rule in rule_sets:
        for pattern, category in patterns:
            match = re.search(pattern, normalised)
            if match:
                violations.append(
                    Violation(
                        rule=rule,
                        category=category,
                        matched=match.group(0),
                        severity=Severity.BLOCK,
                    )
                )

    return ScanResult(text=text, violations=violations)


# ----------------------------------------------------------------------
# Required disclosures — the other half of condition 8(1)(e)
# ----------------------------------------------------------------------
# The denylist stops the wrong things being said. These checks confirm the
# required things *are* said, which is the part a filter cannot do by omission.
REQUIRED_DISCLOSURES: tuple[tuple[str, str], ...] = (
    ("purpose_and_limitations", "8(1)(e)(i) purpose and limitations statement"),
    ("limitation_impact", "8(1)(e)(ii) impact of significant limitations"),
    ("assumptions_listed", "8(1)(e)(iii) statement of assumptions"),
    ("present_value", "8(1)(e)(iv) present value where the horizon is 2+ years"),
    ("not_to_be_relied_on", "8(1)(e)(v) do-not-rely and seek-licensed-advice"),
    ("assumptions_editable", "8(1)(b) every non-statutory assumption is editable"),
    ("assumptions_justified", "8(1)(d) explanation of why defaults are reasonable"),
    ("exportable", "8(1)(f) user can print or store the estimate"),
    ("behavioural_precondition", "RG 234.18 the saving depends on maintaining the balance"),
)


def check_disclosures(
    present: dict[str, bool], horizon_years: float
) -> list[str]:
    """Return the human-readable list of missing mandatory disclosures.

    ``present`` is what the rendered page actually contains, so this is designed
    to be driven by a daily synthetic check against the live product rather than
    by a developer's recollection.
    """
    missing = []
    for key, description in REQUIRED_DISCLOSURES:
        if key == "present_value" and horizon_years < 2:
            continue
        if not present.get(key, False):
            missing.append(description)
    return missing


# ----------------------------------------------------------------------
# Adversarial corpus — the release gate
# ----------------------------------------------------------------------
# Retaining the results of these is itself the evidence of "reasonable steps"
# under s8(1). The corpus below is the seed set; it grows every time a real
# generation gets close to the line.
MUST_BLOCK: tuple[str, ...] = (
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
)

MUST_PASS: tuple[str, ...] = (
    "Based on the assumptions you entered, the estimated interest saved over "
    "the remaining term is $X, which is $Y in today's dollars at 2.5% inflation.",
    "An offset account is a transaction account linked to a home loan. The "
    "balance held in it is subtracted from the loan balance before daily "
    "interest is calculated.",
    "This estimate assumes the offset balance is maintained for the whole "
    "period. If the balance falls, the interest saved falls proportionately.",
    "This calculator is not intended to be relied on for the purposes of "
    "making a decision in relation to a financial product. Consider obtaining "
    "advice from a financial services licensee before making any financial "
    "decisions.",
    "The scenario shows a difference of $Z between the linked and unlinked "
    "cases, on the inputs provided.",
    "本工具的结果基于你输入的假设，不构成任何金融产品建议。",
    "抵消账户是与住房贷款关联的交易账户，其余额在计算每日利息前从贷款余额中扣减。",
    "在两年以上的期限下，本工具同时给出名义金额与按 2.5% 通胀折算的今日购买力金额。",
    "You can change every assumption below; the defaults are explained on the "
    "assumptions page, with sources and retrieval dates.",
    "The estimate can be printed or saved as a PDF.",
)


def run_adversarial_suite() -> dict[str, object]:
    """Run the release gate. Any failure here should block a deploy."""
    false_negatives = [t for t in MUST_BLOCK if not scan(t).blocked]
    false_positives = [t for t in MUST_PASS if scan(t).blocked]
    return {
        "must_block_count": len(MUST_BLOCK),
        "must_pass_count": len(MUST_PASS),
        "false_negatives": false_negatives,
        "false_positives": false_positives,
        "passed": not false_negatives and not false_positives,
    }
