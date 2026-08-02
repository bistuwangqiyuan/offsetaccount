import type { Metadata } from "next";
import Link from "next/link";
import { SITE } from "@/lib/config";

export const metadata: Metadata = { title: "Legal" };

export default function LegalPage() {
  return (
    <div className="prose prose-stone max-w-3xl space-y-8">
      <h1 className="font-serif text-4xl !mb-2">Legal stubs</h1>
      <p className="text-stone-500 text-sm">
        B2B Terms of Service pending Australian counsel sign-off. These stubs
        describe current product posture; they are not a substitute for a
        lawyer-settled agreement.
      </p>

      <section className="space-y-3">
        <h2 className="font-serif text-2xl">Not financial advice</h2>
        <p className="text-stone-600">
          {SITE.name} is a verification tool. It does not provide personal
          financial product advice under the Corporations Act, and is not
          designed to provide credit assistance under the National Consumer
          Credit Protection Act when used as documented (B2B software sold to
          licensed brokers; checklist outputs; no consumer advice).
        </p>
      </section>

      <section className="space-y-3">
        <h2 className="font-serif text-2xl">Terms (draft)</h2>
        <ul className="list-disc pl-5 text-stone-600 space-y-1">
          <li>Service available to Australian licensed brokers and their organisations.</li>
          <li>Outputs are items to verify; the broker remains responsible for client communications.</li>
          <li>No CDR or bank credentials are collected.</li>
          <li>Billing is disabled until Phase 2 gates pass.</li>
          <li>Liability allocation and professional indemnity requirements will be set by counsel.</li>
        </ul>
      </section>

      <section className="space-y-3">
        <h2 className="font-serif text-2xl">Privacy (draft)</h2>
        <p className="text-stone-600">
          Waitlist collects work email, licence type, and optional organisation.
          Trail-book data in the invite app is used only to generate verification
          runs for that account. We do not sell personal information. Small
          business Privacy Act posture will be confirmed with counsel before paid
          launch.
        </p>
      </section>

      <p>
        <Link href="/legal/opinion-pack" className="text-teal-800 underline">
          Legal opinion pack (questions for AU counsel)
        </Link>
      </p>
    </div>
  );
}
