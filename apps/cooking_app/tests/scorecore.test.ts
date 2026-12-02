// S15P31E109-744 (QA C-09): the 요리 점수 on the phone belongs to one account.
import assert from "node:assert/strict";
import { test } from "node:test";
import { forgetScore, meetServer, sameScore, type Score } from "../src/lib/scorecore";

const phone = (points: number, pointsOf?: string, badges: string[] = ["first"], missions: string[] = ["2026-W46:egg"]): Score =>
  ({ points, badges, badgeAt: { first: "2026-11-12" }, missions, pointsOf });

test("another account takes its own score: the last account's 290 points do not carry over (the QA case)", () => {
  const s = meetServer(phone(290, "user-A"), { user: "user-B", points: 0, badges: [] });
  assert.equal(s.points, 0);
  assert.deepEqual(s.badges, []);
  assert.deepEqual(s.missions, []);
  assert.equal(s.pointsOf, "user-B");
});

test("another account with points on the server shows those points, even if smaller than the phone's", () => {
  const s = meetServer(phone(410, "user-A"), { user: "user-B", points: 120, badges: ["first"] });
  assert.equal(s.points, 120);
  assert.deepEqual(s.badges, ["first"]);
});

test("the same account: points never go down and badges add up (as before)", () => {
  const s = meetServer(phone(290, "user-A"), { user: "user-A", points: 170, badges: ["first", "streak3"] });
  assert.equal(s.points, 290);
  assert.deepEqual(s.badges, ["first", "streak3"]);
  assert.deepEqual(s.missions, ["2026-W46:egg"]);
  assert.equal(s.pointsOf, "user-A");
});

test("the first login after using the app without one keeps the guest's points and takes this account as the owner", () => {
  const s = meetServer(phone(150), { user: "user-A", points: 0, badges: [] });
  assert.equal(s.points, 150);
  assert.equal(s.pointsOf, "user-A");
});

test("a server that does not say who it is keeps the old rule and changes no owner", () => {
  const s = meetServer(phone(290, "user-A"), { points: 0, badges: [] });
  assert.equal(s.points, 290);
  assert.equal(s.pointsOf, "user-A");
});

test("deleting the account empties the score on the phone", () => {
  const s = forgetScore();
  assert.equal(s.points, 0);
  assert.deepEqual(s.badges, []);
  assert.deepEqual(s.missions, []);
  assert.equal(s.pointsOf, undefined);
});

test("sameScore notices an owner change even when the points are equal", () => {
  assert.ok(sameScore(phone(0, "user-A"), phone(0, "user-A")));
  assert.ok(!sameScore(phone(0, "user-A"), phone(0, "user-B")));
  assert.ok(!sameScore(phone(0, "user-A"), phone(10, "user-A")));
});

test("-765 (QA C-13): a phone from before -744 (no owner) that held another account's records takes the new account's score", () => {
  const s = meetServer(phone(290), { user: "user-Y", points: 0, badges: [] }, true);
  assert.equal(s.points, 0);
  assert.deepEqual(s.badges, []);
  assert.equal(s.pointsOf, "user-Y");
});

test("-765: without other accounts' records a first login still keeps the guest's points", () => {
  const s = meetServer(phone(150), { user: "user-Y", points: 0, badges: [] }, false);
  assert.equal(s.points, 150);
});
