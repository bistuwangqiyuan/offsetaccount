import Link from "next/link";
import { SITE } from "@/lib/config";

const links = [
  { href: "/calculator", label: "Calculator" },
  { href: "/methodology", label: "Methodology" },
  { href: "/waitlist", label: "Broker waitlist" },
  { href: "/legal", label: "Legal" },
  { href: "/app", label: "Broker app" },
];

export function SiteHeader() {
  return (
    <header className="border-b border-stone-200/80 bg-[#f7f4ef]/90 backdrop-blur">
      <div className="mx-auto flex max-w-5xl items-center justify-between gap-4 px-4 py-4">
        <Link href="/" className="group">
          <span className="block font-serif text-xl tracking-tight text-stone-900 group-hover:text-teal-900">
            {SITE.name}
          </span>
          <span className="block text-[11px] uppercase tracking-[0.14em] text-stone-500">
            Verification tool
          </span>
        </Link>
        <nav className="flex flex-wrap items-center justify-end gap-x-4 gap-y-1 text-sm text-stone-700">
          {links.map((l) => (
            <Link
              key={l.href}
              href={l.href}
              className="hover:text-teal-800 underline-offset-4 hover:underline"
            >
              {l.label}
            </Link>
          ))}
        </nav>
      </div>
    </header>
  );
}
