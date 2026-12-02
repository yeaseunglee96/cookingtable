import assert from "node:assert/strict";
import test from "node:test";
import { playbackVideoSource, mayPlay, PLAYBACK_BUFFER, resolveCardVideo } from "../src/lib/playerpolicy";
import { newStepClock, setStepClockRunning, stepClockAt } from "../src/lib/cookflow";
import { blocksNewVideo, createSplitJobs } from "../src/lib/splitJob";

test("pause/resume retains fractions of a second instead of resetting the next tick", () => {
  let c = setStepClockRunning(newStepClock(10), 10, 1000, true);
  c = setStepClockRunning(c, 10, 1400, false);
  assert.equal(c.leftMs, 9600);
  c = setStepClockRunning(c, 10, 9000, true);
  c = setStepClockRunning(c, 10, 9400, false);
  c = setStepClockRunning(c, 10, 12000, true);
  c = stepClockAt(c, 12400);
  assert.equal(Math.ceil(c.leftMs / 1000), 9);
  assert.equal(c.leftMs, 8800);
});

test("a delayed tick counts real playing time; background time does not count", () => {
  let c = setStepClockRunning(newStepClock(10), 10, 1000, true);
  c = stepClockAt(c, 4500);
  assert.equal(c.leftMs, 6500);
  c = setStepClockRunning(c, 10, 5000, false);
  assert.equal(stepClockAt(c, 90000).leftMs, 6000);
  c = setStepClockRunning(c, 10, 90000, true);
  c = stepClockAt(c, 97000);
  assert.equal(c.ended, true);
  assert.deepEqual(stepClockAt(c, 100000), c);
});

test("remote playback preserves signed URLs and headers without silently enabling a disk cache", () => {
  const uri = "https://example.test/video.mp4?signature=example";
  assert.deepEqual(playbackVideoSource(uri), { uri, useCaching: false });
  assert.deepEqual(playbackVideoSource({ uri, headers: { Accept: "video/mp4" } }), { uri, headers: { Accept: "video/mp4" }, useCaching: false });
  const optedOut = { uri, useCaching: false };
  assert.equal(playbackVideoSource(optedOut), optedOut);
  const optedIn = { uri, useCaching: true };
  assert.equal(playbackVideoSource(optedIn), optedIn);
  assert.equal(playbackVideoSource("file:///local/video.mp4"), "file:///local/video.mp4");
  assert.equal(playbackVideoSource(123), 123);
  assert.ok(PLAYBACK_BUFFER.maxBufferBytes <= 8 * 1024 * 1024);
});

test("a covered/background screen never restarts playback through a delayed seek or loop", () => {
  assert.equal(mayPlay(false, true), false);
  assert.equal(mayPlay(true, false), false);
  assert.equal(mayPlay(true, true, false), false);
  assert.equal(mayPlay(true, true, true), true);
});

test("Android's fullscreen Activity keeps visible playback, while covered screens and explicit pauses still win", () => {
  assert.equal(mayPlay(true, false, true, true), true);
  assert.equal(mayPlay(false, false, true, true), false);
  assert.equal(mayPlay(true, false, false, true), false);
  assert.equal(mayPlay(true, false, true, false), false);
});

test("a saved local original is chosen before a remote preview, without playing the previous record during lookup", () => {
  const remote = { uri: "https://example.test/video.mp4" };
  assert.deepEqual(resolveCardVideo(remote, "new", null), { source: null, ready: false });
  assert.deepEqual(resolveCardVideo(remote, "new", { id: "old", uri: "file:///old.mp4" }), { source: null, ready: false });
  assert.deepEqual(resolveCardVideo(remote, "new", { id: "new", uri: "file:///new.mp4" }), { source: "file:///new.mp4", ready: true });
  assert.deepEqual(resolveCardVideo(remote, "new", { id: "new", uri: null }), { source: remote, ready: true });
});

test("new input is blocked only during the active upload; server analysis does not occupy that slot", () => {
  const jobs = createSplitJobs();
  assert.equal(blocksNewVideo(jobs.get()), false);
  jobs.start({ id: "one", uri: "file:///one.mp4", dish: "first", lengthS: 100, mode: "auto", startedAt: 0, params: {} });
  assert.equal(blocksNewVideo(jobs.get()), true);
  assert.equal(jobs.start({ id: "two", uri: "file:///two.mp4", dish: "second", lengthS: 100, mode: "auto", startedAt: 1, params: {} }), false);
  assert.equal(jobs.get()?.uri, "file:///one.mp4");
  jobs.finish("one", { kind: "sent", recordId: "one" });
  assert.equal(blocksNewVideo(jobs.get()), false);
});
