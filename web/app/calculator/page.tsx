import type { Metadata } from "next";
import { CalculatorClient } from "./CalculatorClient";

export const metadata: Metadata = {
  title: "Offset calculator",
  description:
    "Instrument 2026/41-shaped generic offset interest calculator. No lender names. Not financial advice.",
};

export default function CalculatorPage() {
  return (
    <div className="space-y-6">
      <header className="space-y-2 max-w-3xl">
        <h1 className="font-serif text-4xl text-stone-900">
          Generic offset interest calculator
        </h1>
        <p className="text-stone-600">
          Product-category arithmetic only. The scenario shows a difference
          between linked and unlinked cases on the inputs provided. Not a
          recommendation. Not an advertisement for any financial product.
        </p>
      </header>
      <CalculatorClient />
    </div>
  );
}
