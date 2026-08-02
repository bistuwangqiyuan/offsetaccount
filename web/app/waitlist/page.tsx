import type { Metadata } from "next";
import { WaitlistForm } from "./WaitlistForm";

export const metadata: Metadata = {
  title: "Broker waitlist",
};

export default function WaitlistPage() {
  return (
    <div className="space-y-6">
      <header className="space-y-2 max-w-2xl">
        <h1 className="font-serif text-4xl">Broker waitlist</h1>
        <p className="text-stone-600">
          Invite-only access for Australian licensed mortgage brokers. The
          product produces verification checklists — not advice. No consumer
          sign-ups. No paid plans until compliance gates pass.
        </p>
      </header>
      <WaitlistForm />
    </div>
  );
}
