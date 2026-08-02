"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";

export function InviteGate() {
  const router = useRouter();
  const [error, setError] = useState("");

  async function onSubmit(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const fd = new FormData(e.currentTarget);
    const res = await fetch("/api/auth/invite", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ token: fd.get("token") }),
    });
    if (!res.ok) {
      setError("Invalid invite token");
      return;
    }
    router.refresh();
  }

  return (
    <form
      onSubmit={onSubmit}
      className="max-w-md space-y-3 rounded-sm border border-stone-200 bg-white/70 p-5"
    >
      <p className="text-sm text-stone-600">
        Enter the invite token issued after waitlist approval. (Local default:{" "}
        <code className="text-xs bg-stone-100 px-1">dev-invite-offset-assurance</code>
        when <code className="text-xs">INVITE_TOKEN</code> is unset.)
      </p>
      <input
        name="token"
        type="password"
        required
        className="w-full rounded-sm border border-stone-300 px-3 py-2"
        placeholder="Invite token"
      />
      <button
        type="submit"
        className="rounded-sm bg-teal-800 px-4 py-2 text-sm text-white"
      >
        Enter workbench
      </button>
      {error && <p className="text-sm text-red-700">{error}</p>}
    </form>
  );
}
