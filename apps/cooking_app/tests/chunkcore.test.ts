// Numbered-piece upload loop against a fake server that drops connections and sometimes keeps a piece anyway.
import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { test } from "node:test";
import { uploadResumable, type ChunkTransport, type Source } from "../src/lib/chunkcore";
import { Sha256, sha256hex } from "../src/lib/sha256";

const data = new Uint8Array(1_000_003).map((_, i) => (i * 31 + 7) & 255);
const src: Source = { size: data.length, read: async (o, l) => data.slice(o, o + l) };
const sha = (b: Uint8Array) => createHash("sha256").update(b).digest("hex");
const noWait = async () => {};

// a server that keeps pieces by number; `faults(n)` decides what happens to the n-th put
// ("kept": the server stored the piece but the answer was lost)
function fakeServer(faults: (n: number) => "ok" | "drop" | "kept", chunk = 100_000) {
  const store = new Map<number, Uint8Array>();
  let puts = 0, declared = "";
  const t: ChunkTransport = {
    create: async (_size, sha256) => { declared = sha256; return { id: "s1", chunk, parts: [] }; },
    status: async () => [...store.keys()],
    put: async (_id, i, bytes, sha256) => {
      if (sha256 !== sha(bytes)) throw Object.assign(new Error("422 part hash"), { status: 422 });
      const f = faults(++puts);
      if (f === "drop") throw new Error("network");
      store.set(i, bytes);
      if (f === "kept") throw new Error("connection reset after the piece was stored");
    },
    finalize: async () => {
      const all = Buffer.concat([...store.keys()].sort((a, b) => a - b).map((i) => store.get(i)!));
      if (sha(all) !== declared) throw new Error("whole-file hash mismatch");
      return { sha256: sha(all), size: all.length };
    },
  };
  return { t, store, puts: () => puts };
}

test("streaming sha256 matches node:crypto for any piece boundaries", () => {
  for (const n of [0, 1, 55, 56, 63, 64, 65, 119, 120, 1000]) {
    const b = data.slice(0, n);
    const h = new Sha256();
    for (let o = 0; o < n; o += 7) h.update(b.slice(o, o + 7));
    assert.equal(h.hex(), sha(b), `length ${n}`);
    assert.equal(sha256hex(b), sha(b));
  }
});

test("uploads every numbered piece once and finalizes with the declared hash", async () => {
  const s = fakeServer(() => "ok");
  const r = await uploadResumable(src, s.t, { chunk: 16 * 1024 * 1024, wait: noWait });
  assert.equal(s.puts(), 11);                                           // server chunk 100 000 wins over 16 MiB
  assert.deepEqual(r.result, { sha256: sha(data), size: data.length });
});

test("resends only missing pieces after drops and lost answers", async () => {
  const s = fakeServer((n) => (n === 3 ? "drop" : n === 5 ? "kept" : n === 6 ? "drop" : "ok"));
  const seen: number[] = [];
  const r = await uploadResumable(src, s.t, { wait: noWait, onProgress: (p) => seen.push(p.sent) });
  assert.equal((r.result as { sha256: string }).sha256, sha(data));
  assert.equal(r.retries, 3);
  assert.equal(s.puts(), 13);                                           // 11 pieces + 2 drops; the kept piece is not sent again
  assert.ok(seen.every((x, i) => i === 0 || x >= seen[i - 1]), "progress never goes back");
  assert.equal(seen.at(-1), data.length);
});

test("resumes an earlier session and sends only the pieces the server lacks", async () => {
  const s = fakeServer(() => "ok");
  await s.t.create(data.length, sha(data));
  for (const i of [0, 2, 5]) s.store.set(i, data.slice(i * 100_000, (i + 1) * 100_000));
  const r = await uploadResumable(src, s.t, { chunk: 100_000, wait: noWait, resumeId: "s1" });
  assert.equal(s.puts(), 8);
  assert.equal((r.result as { sha256: string }).sha256, sha(data));
});

test("gives up after too many failures in a row", async () => {
  const s = fakeServer(() => "drop");
  await assert.rejects(uploadResumable(src, s.t, { wait: noWait, maxRetries: 2 }), /network/);
});

test("backs off 1 s, 2 s, 4 s between consecutive failures", async () => {
  const waits: number[] = [];
  const s = fakeServer((n) => (n <= 3 ? "drop" : "ok"), 500_000);
  await uploadResumable(src, s.t, { wait: async (ms) => { waits.push(ms); } });
  assert.deepEqual(waits, [1000, 2000, 4000]);
});

// ---- S15P31E109-882: hashing without holding the screen, the phone's own digest, progress with the pace ----
import { BUDGET_MS, hashSource, makePacer, nextTurn, sha256Sliced, SLICE } from "../src/lib/chunkcore";

const reads = (s: Source) => { let n = 0; return { src: { ...s, read: async (o: number, l: number) => { n++; return s.read(o, l); } } as Source, count: () => n }; };

test("the whole-file hash comes from the phone's own digest when there is one, without reading the file through JS", async () => {
  const r = reads({ ...src, digest: async () => sha(data) });
  const seen: [number, number][] = [];
  assert.equal(await hashSource(r.src, 100_000, (d, n) => seen.push([d, n])), sha(data));
  assert.equal(r.count(), 0, "no piece was read");
  assert.deepEqual(seen, [[0, data.length], [data.length, data.length]], "said once at the start (no number known) and once when done");
});

test("a digest that throws or answers something that is not a sha256 falls back to hashing in JS, with the same result", async () => {
  for (const digest of [async () => { throw new Error("native module missing"); }, async () => "not a hash", async () => sha(data).toUpperCase().slice(0, 10)]) {
    const r = reads({ ...src, digest });
    assert.equal(await hashSource(r.src, 400_000, undefined, makePacer(async () => {})), sha(data));
    assert.equal(r.count(), 3, "read in three pieces instead");
  }
  // an upper-case hex from the phone is taken as it is (lower-cased)
  assert.equal(await hashSource({ ...src, digest: async () => sha(data).toUpperCase() }), sha(data));
  // an empty file has nothing to say about progress
  const none: number[] = [];
  await hashSource({ size: 0, read: async () => new Uint8Array(0), digest: async () => sha(new Uint8Array(0)) }, 100, (d) => none.push(d));
  assert.deepEqual(none, []);
});

test("hashing in JS gives the screen a turn once the budget is used up, and says how far it is whenever the whole percent changes", async () => {
  const big = new Uint8Array(1_000_003).map((_, i) => (i * 7 + 1) & 255);
  const slices = Math.ceil(big.length / SLICE);
  const run = async (clock: () => number) => {
    let turns = 0;
    const seen: number[] = [];
    const hex = await hashSource({ size: big.length, read: async (o, l) => big.slice(o, o + l) }, 1024 * 1024, (d) => seen.push(d), makePacer(async () => { turns++; }, clock));
    return { hex, turns, seen };
  };
  // a slow engine: every check finds the budget used up, so there is a turn after every slice but the last
  let t = 0;
  const slow = await run(() => (t += BUDGET_MS));
  assert.equal(slow.hex, sha(big));
  assert.equal(slow.turns, slices - 1);
  assert.equal(slow.seen[0], 0);
  assert.equal(slow.seen.at(-1), big.length);
  assert.ok(slow.seen.every((x, i) => i === 0 || x >= slow.seen[i - 1]), "never goes back");
  assert.ok(slow.seen.length <= 102, "at most one call per whole percent");
  // a fast engine (a browser): the budget is never used up, the screen is not asked to wait
  const fast = await run(() => 0);
  assert.equal(fast.hex, sha(big));
  assert.equal(fast.turns, 0);
  let t2 = 0;
  assert.equal(await sha256Sliced(big, makePacer(nextTurn, () => (t2 += BUDGET_MS))), sha(big), "with the real timer too");
});

test("each piece's hash comes from the source's own partHash; one that throws is dropped for the rest of the upload", async () => {
  const s = fakeServer(() => "ok");
  const calls: number[] = [];
  let bad = false;
  const source: Source = { ...src, partHash: async (b) => { calls.push(b.length); if (calls.length === 3) { bad = true; throw new Error("native digest failed"); } return sha(b); } };
  const r = await uploadResumable(source, s.t, { wait: noWait });
  assert.deepEqual(r.result, { sha256: sha(data), size: data.length });
  assert.ok(bad);
  assert.equal(calls.length, 3, "not asked again after it failed; the JS hash made the other pieces (the fake server checks every one)");
  // an answer that is not a sha256 is dropped the same way
  const s2 = fakeServer(() => "ok");
  const r2 = await uploadResumable({ ...src, partHash: async () => "not a hash" }, s2.t, { wait: noWait });
  assert.deepEqual(r2.result, { sha256: sha(data), size: data.length });
});

test("progress starts at what is already on the server and carries this run's pace and the time left", async () => {
  const s = fakeServer(() => "ok");
  await s.t.create(data.length, sha(data));
  for (const i of [0, 1, 2, 3]) s.store.set(i, data.slice(i * 100_000, (i + 1) * 100_000));
  let t = 0;                                                         // the clock moves only when a piece is put: 1 s per piece
  const timed: ChunkTransport = { ...s.t, put: async (...a) => { t += 1000; return s.t.put(...a); } };
  const seen: { sent: number; size: number; retries: number; bytesPerSec?: number; etaS?: number }[] = [];
  await uploadResumable(src, timed, { chunk: 100_000, wait: noWait, resumeId: "s1", now: () => t, onProgress: (p) => seen.push(p) });
  assert.deepEqual(seen[0], { sent: 400_000, size: data.length, retries: 0 }, "the first report is the start: 4 pieces are there already, no pace yet");
  assert.equal(seen.length, 8, "the start and the seven pieces that were missing");
  assert.equal(seen[1].sent, 500_000);
  assert.equal(seen[1].bytesPerSec, 100_000, "100 000 bytes in the 1 s since this run began (the 400 000 already there are not counted)");
  assert.ok(Math.abs(seen[1].etaS! - (data.length - 500_000) / 100_000) < 1e-9);
  assert.equal(seen.at(-1)!.sent, data.length);
  assert.equal(seen.at(-1)!.etaS, 0, "nothing left");
});
