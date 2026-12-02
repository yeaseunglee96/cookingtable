// The reminder's time picker (S15P31E109-909): what it draws and what each button does. A screen cannot be drawn without a device, so the component is built with
// stand-ins for react-native and the app's own Button/Chip (as tests/iconAccessibility.test.ts does), expanded into plain elements, and its buttons are pressed.
import assert from "node:assert/strict";
import { build } from "esbuild";
import Module from "node:module";
import path from "node:path";
import { test } from "node:test";
import type { Clock } from "../src/lib/remindcore";

type El = { type: unknown; props: Record<string, any>; key?: unknown };

async function load() {
  const mocks: Record<string, string> = {
    "react-native": `export const StyleSheet={create:x=>x},Text='Text',View='View'`,
    "react/jsx-runtime": `export const jsx=(type,props,key)=>({type,props,key}),jsxs=jsx,Fragment='Fragment'`,
    "../lib/theme": `export const C=new Proxy({},{get:()=>''}),FONT={bold:'bold'},s={row:{}}`,
    "./ui": `export const Button='Button',Chip='Chip'`,
  };
  const built = await build({
    entryPoints: [path.resolve("src/components/RemindTime.tsx")], bundle: true, platform: "node", format: "cjs", jsx: "automatic", write: false,
    plugins: [{ name: "mock", setup(b) {
      b.onResolve({ filter: /.*/ }, (a) => (mocks[a.path] ? { path: a.path, namespace: "mock" } : null));
      b.onLoad({ filter: /.*/, namespace: "mock" }, (a) => ({ contents: mocks[a.path], loader: "js" }));
    } }],
  });
  const m = new Module(path.resolve("remindtime-fixture.cjs"), module) as NodeModule & { _compile: (s: string, p: string) => void };
  m.filename = path.resolve("remindtime-fixture.cjs");
  m._compile(built.outputFiles[0].text, m.filename);
  return m.exports as typeof import("../src/components/RemindTime");
}

// components are called, the rest is kept: what is left is the tree of Text / View / Button / Chip elements
function expand(el: any): any {
  if (el == null || typeof el !== "object") return el;
  if (Array.isArray(el)) return el.map(expand);
  if (typeof el.type === "function") return expand(el.type(el.props));
  return { ...el, props: { ...el.props, children: expand(el.props?.children) } };
}
function find(el: any, type: string, out: El[] = []): El[] {
  if (el == null || typeof el !== "object") return out;
  if (Array.isArray(el)) { el.forEach((c) => find(c, type, out)); return out; }
  if (el.type === type) out.push(el);
  find(el.props?.children, type, out);
  return out;
}
const texts = (el: any): string[] => find(el, "Text").map((t) => String(t.props.children));

async function draw(value: Clock) {
  const { RemindTime } = await load();
  const presses: Array<(c: Clock) => Clock> = [];
  const tree = expand(RemindTime({ value, onChange: (next) => { presses.push(next); } }));
  return { tree, presses, buttons: find(tree, "Button"), chips: find(tree, "Chip") };
}

test("it draws 오전/오후, the hour and the minutes: two chips and six buttons, any time of the day", async () => {
  const t = await draw({ hour: 18, minute: 30 });
  assert.deepEqual(t.chips.map((c) => c.props.label), ["오전", "오후"]);
  assert.deepEqual(t.buttons.map((b) => b.props.title), ["−1", "+1", "−5", "−1", "+1", "+5"]);
  assert.deepEqual(texts(t.tree).filter((x) => x !== "시" && x !== "분"), ["6", "30"], "the 12-hour face and the minutes, as 6 and 30");
  assert.equal(t.buttons.every((b) => b.props.small && b.props.kind === "ghost"), true, "small buttons take presses in a row");
});

test("오전 is marked in the morning, 오후 from noon on, and the minutes show two digits", async () => {
  const am = await draw({ hour: 7, minute: 5 });
  assert.deepEqual(am.chips.map((c) => c.props.on), [true, false]);
  assert.deepEqual(texts(am.tree).filter((x) => x !== "시" && x !== "분"), ["7", "05"]);
  const noon = await draw({ hour: 12, minute: 0 });
  assert.deepEqual(noon.chips.map((c) => c.props.on), [false, true]);
  assert.deepEqual(texts(noon.tree).filter((x) => x !== "시" && x !== "분"), ["12", "00"]);
  const midnight = await draw({ hour: 0, minute: 0 });
  assert.deepEqual(midnight.chips.map((c) => c.props.on), [true, false]);
  assert.deepEqual(texts(midnight.tree).filter((x) => x !== "시" && x !== "분"), ["12", "00"]);
});

test("every button is named for a screen reader by what it does to the hour or the minutes", async () => {
  const t = await draw({ hour: 18, minute: 30 });
  assert.deepEqual(t.buttons.map((b) => b.props.label), ["시 1시간 빼기", "시 1시간 더하기", "분 5분 빼기", "분 1분 빼기", "분 1분 더하기", "분 5분 더하기"]);
  assert.equal(new Set(t.buttons.map((b) => b.props.label)).size, 6);
  const faces = find(t.tree, "Text").filter((x) => x.props.accessibilityLabel);
  assert.deepEqual(faces.map((f) => f.props.accessibilityLabel), ["6시", "30분"], "the figures are read as 6시 and 30분, not 30 or 05");
});

test("each button hands the screen a change that builds on the latest time, not on the one drawn", async () => {
  const t = await draw({ hour: 18, minute: 58 });
  const press = (title: string, nth = 0) => t.buttons.filter((b) => b.props.title === title)[nth].props.onPress();
  press("+1", 0); press("−1", 0); press("−5"); press("−1", 1); press("+1", 1); press("+5");
  assert.equal(t.presses.length, 6);
  const from = { hour: 18, minute: 58 };
  assert.deepEqual(t.presses[0](from), { hour: 19, minute: 58 }, "hour +1");
  assert.deepEqual(t.presses[1](from), { hour: 17, minute: 58 }, "hour −1");
  assert.deepEqual(t.presses[2](from), { hour: 18, minute: 53 }, "minutes −5");
  assert.deepEqual(t.presses[3](from), { hour: 18, minute: 57 }, "minutes −1");
  assert.deepEqual(t.presses[4](from), { hour: 18, minute: 59 }, "minutes +1");
  assert.deepEqual(t.presses[5](from), { hour: 18, minute: 3 }, "minutes +5 go round, the hour stays");
  // the same change applied to a time that moved meanwhile (two presses before the screen drew again)
  assert.deepEqual(t.presses[5]({ hour: 18, minute: 3 }), { hour: 18, minute: 8 });
});

test("오전 and 오후 keep the hour face and the minutes", async () => {
  const t = await draw({ hour: 18, minute: 30 });
  const [am, pm] = t.chips;
  am.props.onPress(); pm.props.onPress();
  assert.deepEqual(t.presses[0]({ hour: 18, minute: 30 }), { hour: 6, minute: 30 });
  assert.deepEqual(t.presses[1]({ hour: 6, minute: 30 }), { hour: 18, minute: 30 });
  assert.deepEqual(t.presses[0]({ hour: 12, minute: 0 }), { hour: 0, minute: 0 }, "12 오후 → 12 오전");
});
