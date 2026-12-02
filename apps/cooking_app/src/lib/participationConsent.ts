export type Purpose = "testimonial_use" | "video_use";
export type Decision = "granted" | "withdrawn";
export type ConsentItem = { purpose: Purpose; policy_text: string; state: "unanswered" | "granted" | "withdrawn" | "reconfirmation_required"; last_event?: { policy_version?: string } | null };
export type ConsentPolicy = { policy_version: string; purposes: ConsentItem[] };
export type ConsentEvent = { purpose: Purpose; state: Decision; policy_version: string; client_event_id: string };

// The purpose belongs in the URL; the server accepts only these three body fields.
export function consentEventBody(event: ConsentEvent): Omit<ConsentEvent, "purpose"> {
  return { client_event_id: event.client_event_id, state: event.state, policy_version: event.policy_version };
}

// Reject incomplete or unexpected server responses instead of silently treating them as consent.
export function needsChoice(policy: ConsentPolicy): ConsentItem[] {
  if (!policy || typeof policy.policy_version !== "string" || !policy.policy_version || !Array.isArray(policy.purposes) || policy.purposes.length !== 2 || new Set(policy.purposes.map(x => x.purpose)).size !== 2 || !["testimonial_use", "video_use"].every(p => policy.purposes.some(x => x.purpose === p))) throw new Error("invalid policy");
  for (const item of policy.purposes) {
    if (!item.policy_text || !["unanswered", "granted", "withdrawn", "reconfirmation_required"].includes(item.state)) throw new Error("invalid policy");
  }
  return policy.purposes.filter(item => item.state === "unanswered" || item.state === "reconfirmation_required" || (item.state === "granted" && item.last_event?.policy_version !== policy.policy_version));
}
export function consentDestination(next?: string): string {
  return next && next.startsWith("/") && !next.startsWith("//") && !next.startsWith("/usage-consent") ? next : "/";
}
