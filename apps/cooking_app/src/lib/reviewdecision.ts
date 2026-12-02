/** A partial check must not claim that every step was reviewed. */
export function checkedEveryStep(steps: readonly { confirmed?: boolean; wrong?: boolean }[]): boolean {
  return steps.length > 0 && steps.every((step) => step.confirmed === true && !step.wrong);
}

export function sameStepContent(a: readonly { label: string; start: number; end: number }[], b: readonly { label: string; start: number; end: number }[]): boolean {
  return a.length === b.length && a.every((step, i) => step.label === b[i].label && step.start === b[i].start && step.end === b[i].end);
}

/** When a prior session has a source identity, native recovery must wait for the current source. */
export function sourceRecovery(prior: { sha256?: string | null; size?: number | null }, current: { sha256: string; size: number } | undefined, native: boolean): "allow" | "wait" | "conflict" {
  if (!prior.sha256) return "allow";
  if (!current) return native ? "wait" : "allow";
  return prior.sha256 === current.sha256 && prior.size === current.size ? "allow" : "conflict";
}
