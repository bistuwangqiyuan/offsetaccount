import { Resend } from "resend";
import { hasResend, SITE } from "./config";
import { scan } from "./guardrails";

export async function sendWaitlistConfirmation(email: string): Promise<{
  sent: boolean;
  mode: "resend" | "log";
}> {
  const subject = `${SITE.name}: waitlist received`;
  const body = [
    `Thanks for joining the ${SITE.name} broker waitlist.`,
    "",
    "Offset Assurance is a verification tool for Australian licensed mortgage brokers.",
    "It produces items-to-verify checklists with evidence links — not financial product advice.",
    "",
    "We will email when invite-only access opens. Billing remains disabled until compliance gates pass.",
    "",
    `This message is not intended to be relied on for a decision about a financial product.`,
    `Consider obtaining advice from a financial services licensee where needed.`,
  ].join("\n");

  if (scan(body).blocked || scan(subject).blocked) {
    throw new Error("Waitlist email failed guardrail scan");
  }

  if (!hasResend()) {
    console.info("[email:log]", { to: email, subject, body });
    return { sent: true, mode: "log" };
  }

  const resend = new Resend(process.env.RESEND_API_KEY);
  await resend.emails.send({
    from: process.env.RESEND_FROM ?? "Offset Assurance <onboarding@resend.dev>",
    to: email,
    subject,
    text: body,
  });
  return { sent: true, mode: "resend" };
}
