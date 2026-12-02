// 숏폼에서 비슷한 이웃 단계 합치기 (S15P31E109-531). A reading sometimes splits one action into two steps that read
// almost the same ("팬 달구고 기름 두르기" then "기름 달구기"), and the short showed nearly the same photo twice.
// Only the short merges them; the record keeps every step. No React, no device APIs, so it is unit tested.
import type { Step } from "./types";

// the stem of a word: drop the common verb endings so "달구기", "달구고", "달군" all become "달구"
const stem = (w: string) => w.replace(/(하기|하고|기|고|고서|는|은|을|를|에|과|와)$/u, "");
const stems = (s: string) => s.replace(/\s*\(뒤\)$/, "").split(/\s+/).map(stem).filter((w) => w.length >= 2);

// two step names say the same thing when every stem of the shorter name is in the longer one
export function similar(a: string, b: string): boolean {
  const [short, long] = stems(a).length <= stems(b).length ? [a, b] : [b, a];
  const s = stems(short);
  if (!s.length) return false;
  const l = long.replace(/\s+/g, "");
  return s.every((w) => l.includes(w));
}

// neighbours with similar names become one step: the longer name, the earlier start, the photo of the longer part
export function mergeSimilar<T extends Pick<Step, "label" | "start" | "end" | "thumb">>(steps: T[]): T[] {
  const out: T[] = [];
  for (const s of steps) {
    const prev = out[out.length - 1];
    if (prev && similar(prev.label, s.label)) {
      const longer = prev.label.length >= s.label.length ? prev.label : s.label;
      const photo = (prev.end - prev.start >= s.end - s.start ? prev.thumb : s.thumb) ?? prev.thumb ?? s.thumb;
      out[out.length - 1] = { ...prev, label: longer, end: s.end, thumb: photo };
    } else out.push(s);
  }
  return out;
}
