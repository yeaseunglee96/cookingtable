// Joining the team server (S15P31E109-690, QA C-06). Kept free of React Native so the test can run it.
// POST /users answers 409 in two cases since the server tells them apart:
//   already_registered  this login already has an account: go on to /me (its nickname stays as it was)
//   nickname_taken      this login has no account yet and the nickname belongs to someone else. On a phone that changed
//                       accounts this is usually the previous login's nickname left behind: try a new temporary nickname.
// An older server sends 409 without a code; that keeps the old meaning (go on).

export const tempNickname = (rand: () => number = Math.random) => `요리사${Math.floor(1000 + rand() * 9000)}`;

type Refused = { status?: number; code?: string };

/** "created" when this call made the account, "registered" when the login already had one. Other errors are thrown. */
export async function signUp(post: (nickname: string) => Promise<unknown>, nickname: string, fresh: () => string = () => tempNickname(), tries = 3): Promise<"created" | "registered"> {
  let name = nickname;
  for (let attempt = 0; ; attempt++) {
    try {
      await post(name);
      return "created";
    } catch (e) {
      const { status, code } = e as Refused;
      if (status !== 409) throw e;
      if (code !== "nickname_taken") return "registered";
      if (attempt >= tries) throw e;                   // three new nicknames all taken: say so rather than loop
      name = fresh();
    }
  }
}

/** a refused fetch Response as the same {status, code} error call() throws */
export async function refusal(r: { status: number; json: () => Promise<any> }): Promise<Error & Refused> {
  let code: string | undefined;
  try { code = (await r.json())?.error; } catch { /* not JSON */ }
  return Object.assign(new Error(`앱 서비스 오류(${r.status})`), { status: r.status, code: typeof code === "string" ? code : undefined });
}
