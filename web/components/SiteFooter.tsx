import Link from "next/link";
import { SITE } from "@/lib/config";

export function SiteFooter() {
  return (
    <footer className="mt-20 border-t border-stone-200 bg-stone-100/80">
      <div className="mx-auto max-w-5xl px-4 py-10 text-sm text-stone-600 space-y-3">
        <p className="font-serif text-stone-800">{SITE.name}</p>
        <p>
          A verification tool for Australian licensed mortgage brokers. Not
          financial product advice. Not credit assistance. Outputs are
          items-to-verify checklists with evidence links — brokers confirm
          before contacting clients.
        </p>
        <p>
          This calculator is not intended to be relied on for the purposes of
          making a decision in relation to a financial product. Consider
          obtaining advice from a financial services licensee before making any
          financial decisions.
        </p>
        <p className="text-stone-500">
          Billing is disabled until compliance gates pass.{" "}
          <Link href="/legal" className="underline underline-offset-2">
            Terms & privacy
          </Link>
          {" · "}
          <Link href="/legal/opinion-pack" className="underline underline-offset-2">
            Legal opinion pack
          </Link>
        </p>
      </div>
    </footer>
  );
}
