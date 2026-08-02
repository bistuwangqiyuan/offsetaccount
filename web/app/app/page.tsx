import { isInviteAuthenticated } from "@/lib/auth/invite";
import { BrokerWorkbench } from "./BrokerWorkbench";
import { InviteGate } from "./InviteGate";
import { billingStatus } from "@/lib/stripe";

export default async function AppPage() {
  const authed = await isInviteAuthenticated();
  const billing = billingStatus();

  return (
    <div className="space-y-6">
      <header className="space-y-2">
        <h1 className="font-serif text-4xl">Broker workbench</h1>
        <p className="text-stone-600 max-w-2xl">
          Invite-only. Upload a trail-book CSV to generate an items-to-verify
          checklist. No bank connections. Billing:{" "}
          <strong>{billing.enabled ? "enabled" : "disabled"}</strong>.
        </p>
      </header>
      {authed ? <BrokerWorkbench billing={billing} /> : <InviteGate />}
    </div>
  );
}
