// S15P31E109-882: keeping a copy of the video under the record id. A copy that was not waited for left records with no video ("영상은 찍은 휴대폰에만 있어요"
// on the phone it was filmed with). The copy must also never delete its own source.
import assert from "node:assert/strict";
import { test } from "node:test";
import { keepVideoCopy, type CopyIO } from "../src/lib/videocopy";

// a phone with two files; `copyAs` says what the destination looks like after a copy ("whole", "short" or a thrown error)
function phone(o: { src?: number | null; dest?: number | null; srcUri?: string; destUri?: string; copyAs?: "whole" | "short" | "empty" | "throw" } = {}) {
  const files = new Map<string, number | null>([["src", o.src === undefined ? 1000 : o.src], ["dest", o.dest === undefined ? null : o.dest]]);
  const log: string[] = [];
  const io: CopyIO = {
    srcUri: o.srcUri ?? "file:///cache/a.mp4", destUri: o.destUri ?? "file:///docs/videos/r1.mp4",
    size: (w) => files.get(w) ?? null,
    copy: async () => {
      log.push("copy");
      if (o.copyAs === "throw") { files.set("dest", 400); throw new Error("ENOSPC: no space left on device"); }   // a half file is left behind
      files.set("dest", o.copyAs === "short" ? 400 : o.copyAs === "empty" ? 0 : (files.get("src") ?? 1234));
    },
    removeDest: () => { log.push("removeDest"); files.set("dest", null); },
  };
  return { io, log, files };
}

test("a video that is not there yet is copied, and the copy is waited for", async () => {
  const p = phone();
  assert.equal(await keepVideoCopy(p.io), "copied");
  assert.deepEqual(p.log, ["copy"]);
  assert.equal(p.files.get("dest"), 1000);
});

test("a copy that is already there whole is kept as it is (saving a record again)", async () => {
  const p = phone({ dest: 1000 });
  assert.equal(await keepVideoCopy(p.io), "kept");
  assert.deepEqual(p.log, []);
});

test("the kept copy passed as its own source is never copied over itself or removed", async () => {
  const p = phone({ srcUri: "file:///docs/videos/r1.mp4", destUri: "file:///docs/videos/r1.mp4", dest: 1000 });
  assert.equal(await keepVideoCopy(p.io), "kept");
  assert.deepEqual(p.log, []);
  // even when the sizes are unknown or differ, the same address is the same file
  const q = phone({ srcUri: "file:///docs/videos/r1.mp4", destUri: "file:///docs/videos/r1.mp4", src: null, dest: 7 });
  assert.equal(await keepVideoCopy(q.io), "kept");
  assert.deepEqual(q.log, []);
});

test("a half copy left by an earlier run is replaced, not trusted", async () => {
  const p = phone({ dest: 400 });
  assert.equal(await keepVideoCopy(p.io), "copied");
  assert.deepEqual(p.log, ["copy"]);
  assert.equal(p.files.get("dest"), 1000);
});

test("a copy that fails is told as an error and the half file is removed, never the source", async () => {
  const p = phone({ copyAs: "throw" });
  await assert.rejects(keepVideoCopy(p.io), /ENOSPC/);
  assert.deepEqual(p.log, ["copy", "removeDest"]);
  assert.equal(p.files.get("src"), 1000);
  assert.equal(p.files.get("dest"), null);
});

test("a copy that arrives short or empty is an error too", async () => {
  for (const copyAs of ["short", "empty"] as const) {
    const p = phone({ copyAs });
    await assert.rejects(keepVideoCopy(p.io), /did not arrive whole/, copyAs);
    assert.deepEqual(p.log, ["copy", "removeDest"], copyAs);
    assert.equal(p.files.get("src"), 1000);
  }
});

test("when the phone cannot say the source's size (a content:// address) a copy that arrived is accepted", async () => {
  const p = phone({ src: null });
  assert.equal(await keepVideoCopy(p.io), "copied");
  assert.deepEqual(p.log, ["copy"]);
  // and a copy there already cannot be compared, so it is copied again rather than trusted
  const q = phone({ src: null, dest: 1000 });
  assert.equal(await keepVideoCopy(q.io), "copied");
});
