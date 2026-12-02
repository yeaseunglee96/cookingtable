// Whose 요리 점수 is on this phone (S15P31E109-744, QA C-09). Kept free of React Native so the test can run it.
// Points, badges and missions build up on the phone and meet the server's in restore(), where the larger side used to win
// (Math.max). Nothing said which account they belonged to, so after deleting the account (the server's points are gone) or
// logging in with another account (0 on the server), the last account's 290 or 410 points stayed on screen.
// Now the phone keeps the server user the score belongs to (pointsOf) and a different account takes its own score.

export type Score = { points: number; badges: string[]; badgeAt?: Record<string, string>; missions: string[]; pointsOf?: string };
export type ServerScore = { user?: string; points: number; badges: string[] };

/** this phone's score after meeting the logged-in account's score on the server.
 *  switched (-765, QA C-13): the phone held records of another account (ownercore.sortByAccount), so the account on this phone changed
 *  even when there is no owner yet: a phone from before -744 used by account X, now logged in as Y, kept X's points as a guest's. */
export function meetServer(phone: Score, server: ServerScore, switched = false): Score {
  // the server's /me did not answer with a user (an older server, or the call failed): keep the old rule, change no owner
  if (!server.user) return { ...phone, points: Math.max(phone.points, server.points), badges: union(phone.badges, server.badges) };
  // another account than the one this score belongs to: that account's own score, nothing carried over
  if (switched || (phone.pointsOf && phone.pointsOf !== server.user)) {
    return { points: server.points, badges: [...server.badges], badgeAt: {}, missions: [], pointsOf: server.user };
  }
  // the same account, or the first login after using the app without one (the guest's points are kept, as before):
  // points never go down, badges add up, and the score now belongs to this account
  return { ...phone, points: Math.max(phone.points, server.points), badges: union(phone.badges, server.badges), pointsOf: server.user };
}

/** the account was deleted: its points, badges and missions go from this phone too (the records stay, as the sheet says) */
export function forgetScore(): Score {
  return { points: 0, badges: [], badgeAt: {}, missions: [], pointsOf: undefined };
}

/** whether meetServer changed anything worth saving */
export function sameScore(a: Score, b: Score): boolean {
  return a.points === b.points && a.pointsOf === b.pointsOf && a.badges.length === b.badges.length && a.badges.every((x, i) => x === b.badges[i])
    && a.missions.length === b.missions.length;
}

const union = (a: string[], b: string[]) => [...a, ...b.filter((x) => !a.includes(x))];
