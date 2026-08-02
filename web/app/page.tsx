import Link from "next/link";
import { ASIC_FACTS, SITE, isBillingEnabled } from "@/lib/config";

function aud(n: number) {
  return new Intl.NumberFormat("en-AU", {
    style: "currency",
    currency: "AUD",
    maximumFractionDigits: 0,
  }).format(n);
}

export default function HomePage() {
  return (
    <div className="space-y-16">
      <section className="min-h-[70vh] flex flex-col justify-center gap-8">
        <p className="animate-rise text-xs uppercase tracking-[0.2em] text-teal-800">
          For Australian licensed mortgage brokers
        </p>
        <h1 className="animate-rise-delay font-serif text-5xl md:text-6xl leading-[1.05] tracking-tight text-stone-900 max-w-3xl">
          {SITE.name}
        </h1>
        <p className="animate-rise-delay-2 max-w-2xl text-lg text-stone-600 leading-relaxed">
          Cross-lender public offset rules meet your trail book. You get a ranked{" "}
          <strong className="font-medium text-stone-800">
            items-to-verify checklist with evidence links
          </strong>
          — not conclusions, not advice.
        </p>
        <div className="animate-rise-delay-2 flex flex-wrap gap-3 no-print">
          <Link
            href="/waitlist"
            className="rounded-sm bg-teal-800 px-5 py-3 text-sm font-medium text-white hover:bg-teal-900"
          >
            Join broker waitlist
          </Link>
          <Link
            href="/calculator"
            className="rounded-sm border border-stone-300 bg-white/70 px-5 py-3 text-sm font-medium text-stone-800 hover:border-teal-700"
          >
            Open public calculator
          </Link>
          <Link
            href="/methodology"
            className="rounded-sm px-5 py-3 text-sm font-medium text-stone-600 underline-offset-4 hover:underline"
          >
            Methodology & ASIC anchor
          </Link>
        </div>
        {!isBillingEnabled() && (
          <p className="text-sm text-stone-500">
            Path A soft launch: public layer live; billing disabled until
            compliance gates pass.
          </p>
        )}
      </section>

      <section className="grid gap-6 md:grid-cols-3">
        <Fact
          label={`${ASIC_FACTS.report} offset balances`}
          value={aud(ASIC_FACTS.offsetBalancesAud)}
          note="Published 29 July 2026"
        />
        <Fact
          label="Failures: opened but not linked"
          value={`${ASIC_FACTS.failureModeOpenedNotLinkedPct}%`}
          note="Dominant failure mode in ASIC sample"
        />
        <Fact
          label="Compensation cited"
          value={`${aud(ASIC_FACTS.compensationAud)}+`}
          note="Regulator-reported industry remediation"
        />
      </section>

      <section className="space-y-4 max-w-3xl">
        <h2 className="font-serif text-3xl text-stone-900">What this is</h2>
        <p className="text-stone-600 leading-relaxed">
          ASIC REP 837 found widespread offset-account operational failures.
          Brokers already hold a cross-lender view of their trail books; banks
          do not. Offset Assurance turns public lender rules plus your CSV into
          a verification worklist you can action under your existing duties.
        </p>
        <p className="text-stone-600 leading-relaxed">
          We never connect to bank feeds (no CDR, no screen scraping). We never
          name lenders in calculator output. We never say “you should”. The
          product shape follows Instrument 2026/41 and the B2B perimeter in our
          compliance architecture.
        </p>
        <p className="text-sm text-stone-500">
          Source:{" "}
          <a
            className="underline underline-offset-2"
            href={ASIC_FACTS.pdfUrl}
            target="_blank"
            rel="noreferrer"
          >
            {ASIC_FACTS.report} PDF
          </a>
        </p>
      </section>

      <section className="rounded-sm border border-stone-200 bg-white/70 p-6 space-y-3">
        <h2 className="font-serif text-2xl">Pricing (when gates pass)</h2>
        <p className="text-stone-600">
          AUD {SITE.priceMonthlyExGst}/seat/month ex GST (Quickli solo anchor).
          Annual plan ~{Math.round(SITE.annualDiscount * 100)}% discount.
          Billing remains off until legal opinion, guardrail cron, and broker
          trials clear.
        </p>
      </section>
    </div>
  );
}

function Fact({
  label,
  value,
  note,
}: {
  label: string;
  value: string;
  note: string;
}) {
  return (
    <div className="rounded-sm border border-stone-200 bg-white/60 p-5">
      <p className="text-xs uppercase tracking-wider text-stone-500">{label}</p>
      <p className="mt-2 font-serif text-3xl text-stone-900">{value}</p>
      <p className="mt-1 text-sm text-stone-500">{note}</p>
    </div>
  );
}
