// S15P31E109-747: the REATIC font (리틱체) draws the titles, step numbers and "완성!" of the short designs.
// Its licence (services/app-service/src/main/resources/fonts/REATIC-LICENSE.txt) allows using it in images and videos, but forbids
// redistributing the font file, changing it (subsetting too) and selling it. The server draws the cards with the unmodified TTFs and
// sends pictures. The app bundle and the web build must never carry the font itself, so this fails if one ever shows up here.
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { test } from "node:test";

const FONT = /\.(ttf|otf|woff2?|eot|ttc)$/i;

function walk(dir: string, out: string[] = []): string[] {
  for (const e of fs.readdirSync(dir, { withFileTypes: true })) {
    if (e.name === "node_modules" || e.name === ".git") continue;
    const p = path.join(dir, e.name);
    if (e.isDirectory()) walk(p, out); else out.push(p);
  }
  return out;
}

test("no REATIC font file (any weight, any format) is in the app, its assets or a web build", () => {
  const root = path.resolve(".");
  const found = walk(root).filter((f) => /reatic|리틱/i.test(path.basename(f)) && FONT.test(f));
  assert.deepEqual(found, [], "the REATIC font may only live in the server's resources");
});

test("the app does not name the font file anywhere it could be bundled (config, source, assets list)", () => {
  const root = path.resolve(".");
  const files = [path.join(root, "app.json"), path.join(root, "package.json"), ...walk(path.join(root, "src")).filter((f) => /\.(tsx?|json|css)$/.test(f))];
  for (const f of files) {
    const text = fs.readFileSync(f, "utf8");
    assert.ok(!/REATIC[-\w]*\.(ttf|otf|woff2?)/i.test(text), `${path.relative(root, f)} points at a REATIC font file`);
    assert.ok(!/fontFamily:\s*["']REATIC/i.test(text), `${path.relative(root, f)} asks for the REATIC font family`);
  }
});

test("the app's own fonts are still the Pretendard ones", () => {
  const fonts = fs.readdirSync(path.resolve("assets", "fonts")).filter((n) => FONT.test(n));
  assert.ok(fonts.length >= 2 && fonts.every((n) => /^Pretendard/.test(n)), fonts.join(", "));
});
