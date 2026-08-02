export function DisclosurePanel() {
  return (
    <aside className="rounded-sm border border-amber-200/80 bg-amber-50/70 p-4 text-sm text-stone-700 space-y-2">
      <p className="font-medium text-stone-900">Purpose and limitations</p>
      <ul className="list-disc pl-5 space-y-1">
        <li>
          Illustrates interest differences between linked and unlinked offset
          scenarios on user-entered assumptions only.
        </li>
        <li>
          Does not name lenders or products, does not rank options, and does not
          tell anyone what to do.
        </li>
        <li>
          Significant limitations: constant repayment, constant offset balance,
          no fees unless entered, no tax effects, no refinance modelling.
        </li>
        <li>
          If the offset balance is not maintained, estimated interest saved falls
          proportionately (RG 234 behavioural precondition).
        </li>
        <li>
          For horizons of two or more years, nominal and present-value figures
          are both shown (2.5% inflation default, editable).
        </li>
      </ul>
      <p>
        This calculator is not intended to be relied on for the purposes of
        making a decision in relation to a financial product. Consider obtaining
        advice from a financial services licensee before making any financial
        decisions.
      </p>
    </aside>
  );
}
