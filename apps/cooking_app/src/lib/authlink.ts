// The login return link when it arrives as an ordinary app link instead of through the in-app browser (S15P31E109-333).
let link: string | null = null;
const waiting = new Set<(url: string) => void>();

export function authReturned(url: string) {
  link = url;
  waiting.forEach((f) => f(url));
}
// the link that came back, waiting up to ms for it; each link is used once
export function takeAuthLink(ms: number): Promise<string | null> {
  return new Promise((done) => {
    const finish = (url: string | null) => { clearTimeout(t); waiting.delete(got); if (url) link = null; done(url); };
    const got = (url: string) => finish(url);
    const t = setTimeout(() => finish(null), ms);
    if (link) finish(link); else waiting.add(got);
  });
}
export const clearAuthLink = () => { link = null; };
