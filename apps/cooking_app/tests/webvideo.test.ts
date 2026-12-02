// A large video picked on the web is held as the picked File and kept for its record in this page only (webvideo.ts),
// so the iPhone tab is not killed by copying a 333 MB video whole.
import assert from "node:assert/strict";
import { test } from "node:test";
import { WEB_KEEP_MAX_BYTES, fitsWebStore, forgetInPage, keepInPage, keptInPage, pickedBlob, rememberPicked } from "../src/lib/webvideo";

test("the picked File is found again by its blob URL, and nothing is remembered without a File", () => {
  const f = new Blob([new Uint8Array(10)]);
  rememberPicked("blob:a", f);
  rememberPicked("blob:b", undefined);
  assert.equal(pickedBlob("blob:a"), f);
  assert.equal(pickedBlob("blob:b"), null);
  assert.equal(pickedBlob("blob:unknown"), null);
});

test("a 333 MB video does not fit the web store; a short clip does", () => {
  assert.equal(fitsWebStore(333 * 1024 * 1024), false);
  assert.equal(fitsWebStore(WEB_KEEP_MAX_BYTES + 1), false);
  assert.equal(fitsWebStore(WEB_KEEP_MAX_BYTES), true);
  assert.equal(fitsWebStore(5 * 1024 * 1024), true);
});

test("a video kept in the page is found by record id until it is forgotten", () => {
  const f = new Blob([new Uint8Array(3)]);
  keepInPage("r1", f);
  assert.equal(keptInPage("r1"), f);
  assert.equal(keptInPage("r2"), null);
  forgetInPage("r1");
  assert.equal(keptInPage("r1"), null);
});
