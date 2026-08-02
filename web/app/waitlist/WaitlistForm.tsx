"use client";

import { useState } from "react";

export function WaitlistForm() {
  const [status, setStatus] = useState<"idle" | "loading" | "ok" | "err">("idle");
  const [message, setMessage] = useState("");

  async function onSubmit(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setStatus("loading");
    const fd = new FormData(e.currentTarget);
    const res = await fetch("/api/waitlist", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        email: fd.get("email"),
        license_type: fd.get("license_type"),
        organisation: fd.get("organisation"),
        notes: fd.get("notes"),
      }),
    });
    const data = await res.json();
    if (!res.ok) {
      setStatus("err");
      setMessage(data.error ?? "Something went wrong");
      return;
    }
    setStatus("ok");
    setMessage(
      "Waitlist recorded. A confirmation was sent (or logged if email is not configured). Billing remains disabled.",
    );
    e.currentTarget.reset();
  }

  return (
    <form
      onSubmit={onSubmit}
      className="space-y-4 rounded-sm border border-stone-200 bg-white/70 p-5 max-w-lg"
    >
      <label className="block text-sm">
        <span className="text-stone-600">Work email</span>
        <input
          required
          type="email"
          name="email"
          className="mt-1 w-full rounded-sm border border-stone-300 px-3 py-2"
        />
      </label>
      <label className="block text-sm">
        <span className="text-stone-600">Licence type</span>
        <select
          required
          name="license_type"
          className="mt-1 w-full rounded-sm border border-stone-300 px-3 py-2"
          defaultValue="ACL_broker"
        >
          <option value="ACL_broker">Australian credit licensee / broker</option>
          <option value="ACL_rep">Credit representative</option>
          <option value="aggregator">Aggregator / group compliance</option>
          <option value="other_licensed">Other AU licensed intermediary</option>
        </select>
      </label>
      <label className="block text-sm">
        <span className="text-stone-600">Organisation (optional)</span>
        <input
          name="organisation"
          className="mt-1 w-full rounded-sm border border-stone-300 px-3 py-2"
        />
      </label>
      <label className="block text-sm">
        <span className="text-stone-600">Notes (optional)</span>
        <textarea
          name="notes"
          rows={3}
          className="mt-1 w-full rounded-sm border border-stone-300 px-3 py-2"
        />
      </label>
      <button
        type="submit"
        disabled={status === "loading"}
        className="rounded-sm bg-teal-800 px-4 py-2 text-sm font-medium text-white disabled:opacity-60"
      >
        {status === "loading" ? "Submitting…" : "Join waitlist"}
      </button>
      {message && (
        <p
          className={`text-sm ${status === "err" ? "text-red-700" : "text-teal-900"}`}
        >
          {message}
        </p>
      )}
    </form>
  );
}
