// S15P31E109-863: the QR code drawn in the PC notice (and on the recruiting page) must say exactly the page address.
// The pinned fingerprints were checked once against an independent Python encoder (data, Reed–Solomon codewords, block
// interleaving, format bits) and decoded by OpenCV; if the encoder changes they must be checked again the same way.
import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { test } from "node:test";
import { runInNewContext } from "node:vm";
import { qrMatrix, qrPath, utf8 } from "../src/lib/qrcode";

const fingerprint = (m: boolean[][]) => createHash("sha256").update(m.map((r) => r.map((c) => (c ? "1" : "0")).join("")).join("\n")).digest("hex").slice(0, 16);
const APP = "https://k15e109.p.ssafy.io/app/";

test("the size grows with the address: version 1 is 21 modules, each version adds 4", () => {
  assert.equal(qrMatrix("A")!.length, 21);
  assert.equal(qrMatrix(APP)!.length, 29);            // 32 bytes → version 3
  assert.equal(qrMatrix(APP + "explore")!.length, 29);
  assert.equal(qrMatrix("z".repeat(213))!.length, 57); // the longest that fits (version 10)
  assert.equal(qrMatrix("z".repeat(214)), null);       // too long: no code rather than a wrong one
});

test("the three finder squares sit in the corners", () => {
  const m = qrMatrix(APP)!, n = m.length;
  for (const [x, y] of [[0, 0], [n - 7, 0], [0, n - 7]]) {
    for (let i = 0; i < 7; i++) assert.ok(m[y][x + i] && m[y + 6][x + i] && m[y + i][x] && m[y + i][x + 6], `edge of the square at ${x},${y}`);
    assert.ok(!m[y + 1][x + 1] && m[y + 3][x + 3], "light ring, dark centre");
  }
});

test("the codes for real addresses stay exactly as independently verified", () => {
  assert.equal(fingerprint(qrMatrix(APP)!), "9911cc35c12552b6");
  assert.equal(fingerprint(qrMatrix(APP + "explore")!), "bb7c3f0538a89210");
  assert.equal(fingerprint(qrMatrix("https://k15e109.p.ssafy.io/participate/")!), "76691829691a6602");
});

test("Korean text is encoded as UTF-8 bytes", () => {
  assert.deepEqual(utf8("가"), [0xea, 0xb0, 0x80]);
  assert.deepEqual(utf8("a/"), [0x61, 0x2f]);
});

test("the path draws one unit square per dark module, inside a 4-module quiet zone", () => {
  const m = qrMatrix("A")!;
  const dark = m.flat().filter(Boolean).length;
  const d = qrPath(m);
  assert.equal(d.split("M").length - 1, dark);
  assert.ok(d.startsWith("M4 4h1v1h-1z"), "the top-left module is drawn at the quiet-zone offset");
});

test("the recruiting page's qr.js is this encoder built to plain JS and draws the same codes", () => {
  const src = readFileSync(join(__dirname, "../../participant-guide-preview/qr.js"), "utf8");
  const ctx: { RobotableQR?: { qrMatrix: typeof qrMatrix } } = {};
  runInNewContext(src + "\nthis.RobotableQR = RobotableQR;", ctx);
  for (const t of [APP, "https://k15e109.p.ssafy.io/participate/", "A", "z".repeat(150)]) {
    assert.equal(JSON.stringify(ctx.RobotableQR!.qrMatrix(t)), JSON.stringify(qrMatrix(t)), t.slice(0, 40));
  }
});
