// S15P31E109-893: forms and sheets follow the keyboard frame by frame instead of jumping up once it is fully shown. How it moves needs a phone;
// what can be run without one is run here. components/KeyboardSafe.tsx is built with react-native and react-native-keyboard-controller replaced
// by stand-ins (the way tests/accountswitch.test.ts builds appsvc.ts) and drawn with react-dom/server, once for each situation: the web, the phone
// without the provider, the phone below KeyboardRoot, and a phone where the library cannot be loaded. The wiring (src/app/_layout.tsx,
// components/Sheet.tsx) and the dependency (package.json, package-lock.json) are checked as text and data, the way tests/editscreen883.test.ts does.
import assert from "node:assert/strict";
import { readdirSync, readFileSync, statSync } from "node:fs";
import { join } from "node:path";
import { after, test } from "node:test";
import { createElement, type ComponentType, type ReactNode } from "react";

const appDir = join(__dirname, "..");
after(() => { delete (globalThis as Record<string, unknown>).__keyboardFixture; });
const read = (...p: string[]) => readFileSync(join(appDir, ...p), "utf8").replace(/\r\n/g, "\n");
const src = (...p: string[]) => read("src", ...p);

type Scene = { os: "web" | "android"; library: "ok" | "throws" };
type Children = { children?: ReactNode };
type Loaded = {
  KeyboardRoot: ComponentType<Children>;
  KeyboardSafe: ComponentType<Children>;
  KeyboardAvoiding: ComponentType<Children & { style?: { flex: number }; pointerEvents?: string }>;
  loads: () => number;
};

// KeyboardSafe.tsx as it is in src, with the two native modules swapped for views that say which one was drawn. `loads` counts how many times
// the stand-in library was evaluated, i.e. how many times the app asked for it.
async function load(scene: Scene): Promise<Loaded> {
  const { build } = await import("esbuild");
  const { createRequire } = await import("node:module");
  const req = createRequire(join(appDir, "package.json"));
  const fixture = { os: scene.os, loads: 0, React: req("react") as typeof import("react") };
  (globalThis as Record<string, unknown>).__keyboardFixture = fixture;
  const view = (name: string) => `(p) => h("div", { "data-view": "${name}", "data-behavior": p.behavior ?? "none", "data-flex": String(p.style && p.style.flex), "data-pointer": p.pointerEvents ?? "" }, p.children)`;
  const mocks: Record<string, string> = {
    "react-native": `const f = globalThis.__keyboardFixture, h = f.React.createElement;
      module.exports = { Platform: { get OS() { return f.os; } }, StyleSheet: { create: (x) => x }, KeyboardAvoidingView: ${view("rn-kav")} };`,
    "react-native-keyboard-controller": scene.library === "throws"
      ? `throw new Error("the native module is not linked");`
      : `const f = globalThis.__keyboardFixture, h = f.React.createElement; f.loads += 1;
         module.exports = { KeyboardProvider: (p) => h("div", { "data-view": "controller-provider" }, p.children), KeyboardAvoidingView: ${view("controller-kav")} };`,
  };
  const bundle = await build({
    entryPoints: [join(appDir, "src", "components", "KeyboardSafe.tsx")], bundle: true, platform: "node", format: "cjs", write: false,
    jsx: "automatic", external: ["react", "react/jsx-runtime"],
    plugins: [{ name: "fixture", setup(b) {
      b.onResolve({ filter: /^(react-native|react-native-keyboard-controller)$/ }, (a) => ({ path: a.path, namespace: "fixture" }));
      b.onLoad({ filter: /.*/, namespace: "fixture" }, (a) => ({ contents: mocks[a.path], loader: "js" }));
    } }],
  });
  const mod = { exports: {} as Record<string, unknown> };
  new Function("require", "module", "exports", bundle.outputFiles[0].text)(req, mod, mod.exports);
  return { ...(mod.exports as Omit<Loaded, "loads">), loads: () => fixture.loads };
}

const draw = async (scene: Scene, tree: (m: Loaded) => ReactNode) => {
  const { createRequire } = await import("node:module");
  const { renderToStaticMarkup } = createRequire(join(appDir, "package.json"))("react-dom/server") as { renderToStaticMarkup: (node: ReactNode) => string };
  const m = await load(scene);
  return { html: renderToStaticMarkup(tree(m)), loads: m.loads() };
};
const views = (html: string) => [...html.matchAll(/data-view="([^"]+)"/g)].map((x) => x[1]);
const form = createElement("main", null, "form");
const screen = (m: Loaded) => createElement(m.KeyboardRoot, null, createElement(m.KeyboardSafe, null, form));

test("on the web nothing is drawn around the screen and the library is never asked for", async () => {
  const { html, loads } = await draw({ os: "web", library: "ok" }, screen);
  assert.equal(html, "<main>form</main>");
  assert.equal(loads, 0);
});

test("on the web a sheet's dock is react-native's own view without a behavior, as it was", async () => {
  const { html, loads } = await draw({ os: "web", library: "ok" }, (m) => createElement(m.KeyboardRoot, null, createElement(m.KeyboardAvoiding, { style: { flex: 1 }, pointerEvents: "box-none" }, form)));
  assert.deepEqual(views(html), ["rn-kav"]);
  assert.match(html, /data-behavior="none" data-flex="1" data-pointer="box-none"/);
  assert.equal(loads, 0);
});

test("on the phone without the provider the screen keeps the 887 behavior: react-native's view with padding, and the library is not asked for", async () => {
  const { html, loads } = await draw({ os: "android", library: "ok" }, (m) => createElement(m.KeyboardSafe, null, form));
  assert.deepEqual(views(html), ["rn-kav"]);
  assert.match(html, /data-view="rn-kav" data-behavior="padding" data-flex="1"/);
  assert.equal(loads, 0);
  const sheet = await draw({ os: "android", library: "ok" }, (m) => createElement(m.KeyboardAvoiding, { style: { flex: 1 }, pointerEvents: "box-none" }, form));
  assert.match(sheet.html, /data-view="rn-kav" data-behavior="padding" data-flex="1" data-pointer="box-none"/);
});

test("on the phone below KeyboardRoot the screen and the sheet use the library's view with padding, and the library is loaded once", async () => {
  const { html, loads } = await draw({ os: "android", library: "ok" }, (m) => createElement(m.KeyboardRoot, null,
    createElement(m.KeyboardSafe, null, form),
    createElement(m.KeyboardAvoiding, { style: { flex: 1 }, pointerEvents: "box-none" }, form)));
  assert.deepEqual(views(html), ["controller-provider", "controller-kav", "controller-kav"]);
  assert.match(html, /data-view="controller-kav" data-behavior="padding" data-flex="1" data-pointer=""/, "the screen");
  assert.match(html, /data-view="controller-kav" data-behavior="padding" data-flex="1" data-pointer="box-none"/, "the sheet keeps its box-none touches");
  assert.ok(!html.includes("rn-kav"));
  assert.equal(loads, 1);
});

test("where the library cannot be loaded the root draws only its children and the screens fall back to react-native's view", async () => {
  const { html, loads } = await draw({ os: "android", library: "throws" }, screen);
  assert.deepEqual(views(html), ["rn-kav"]);
  assert.match(html, /data-view="rn-kav" data-behavior="padding" data-flex="1"/);
  assert.equal(loads, 0);
});

// ---- the wiring ----
test("the app root mounts KeyboardRoot around everything the screens and sheets live in", () => {
  const layout = src("app", "_layout.tsx");
  assert.match(layout, /import \{ KeyboardRoot \} from "\.\.\/components\/KeyboardSafe";/);
  assert.match(layout, /<SafeAreaProvider>[\s\S]*<KeyboardRoot>\s*<PaperTestGate><AppStateProvider>[\s\S]*<\/AppStateProvider><\/PaperTestGate>\s*<\/KeyboardRoot>\s*<\/SafeAreaProvider>/);
  assert.equal([...layout.matchAll(/<KeyboardRoot>/g)].length, 1);
});

// S15P31E109-983 후속: the sheet's frame (dim, floating card, keyboard) moved into FloatSheet.tsx; Sheet asks it for the keyboard
test("the sheet draws its dock with KeyboardAvoiding, keeping the dock's style and its box-none touches", () => {
  const sheet = src("components", "Sheet.tsx");
  assert.match(sheet, /<FloatSheet open=\{open\} onClose=\{onClose\} keyboard>/);
  const frame = src("components", "FloatSheet.tsx");
  assert.match(frame, /import \{ KeyboardAvoiding \} from "\.\/KeyboardSafe";/);
  assert.match(frame, /<KeyboardAvoiding style=\{st\.wrap\} pointerEvents="box-none">\{card\}<\/KeyboardAvoiding>/);
  assert.ok(!/KeyboardAvoidingView/.test(sheet + frame), "react-native's view is no longer used here");
});

test("only KeyboardSafe.tsx knows the library: required on the phone inside try/catch, never imported, so the web bundle does not carry it", () => {
  const files = (dir: string): string[] => readdirSync(dir).flatMap((f) => { const q = join(dir, f); return statSync(q).isDirectory() ? files(q) : /\.tsx?$/.test(f) ? [q] : []; });
  const mentions = files(join(appDir, "src")).filter((f) => readFileSync(f, "utf8").includes("react-native-keyboard-controller")).map((f) => f.split(/[\\/]/).slice(-2).join("/"));
  assert.deepEqual(mentions, ["components/KeyboardSafe.tsx"]);
  const safe = src("components", "KeyboardSafe.tsx");
  assert.ok(!/^import [^\n]*from "react-native-keyboard-controller"/m.test(safe), "no static import");
  assert.match(safe, /if \(Platform\.OS !== "web"\) \{\n\s*try \{ controller = require\("react-native-keyboard-controller"\) as Controller; \} catch/);
  assert.match(safe, /export function KeyboardSafe\(\{ children \}: \{ children: ReactNode \}\) \{\n\s*if \(Platform\.OS === "web"\) return <>\{children\}<\/>;/, "the web branch is the one 887 wrote");
});

// ---- the dependency ----
test("react-native-keyboard-controller is one exact version in package.json and package-lock.json, and its peer reanimated is installed", () => {
  const pkg = JSON.parse(read("package.json")) as { dependencies: Record<string, string> };
  const lock = JSON.parse(read("package-lock.json")) as { packages: Record<string, { version?: string; integrity?: string; resolved?: string; peer?: boolean; dev?: boolean; optional?: boolean; dependencies?: Record<string, string> }> };
  const want = pkg.dependencies["react-native-keyboard-controller"];
  assert.match(want, /^\d+\.\d+\.\d+$/, "exact, like the native modules next to it");
  assert.equal(lock.packages[""].dependencies?.["react-native-keyboard-controller"], want, "npm ci stops when these two differ");
  const entry = lock.packages["node_modules/react-native-keyboard-controller"];
  assert.equal(entry.version, want);
  assert.match(entry.integrity ?? "", /^sha512-/);
  assert.match(entry.resolved ?? "", /^https:\/\/registry\.npmjs\.org\/react-native-keyboard-controller\/-\/react-native-keyboard-controller-\d+\.\d+\.\d+\.tgz$/);
  assert.ok(!entry.peer && !entry.dev && !entry.optional, "a plain dependency, so the APK build's npm ci installs and links it");
  // the library's peer is `react-native-reanimated >=3.0.0`; Reanimated 4 in turn needs react-native-worklets. Both are already in the lock (and in the APK)
  assert.ok(Number(lock.packages["node_modules/react-native-reanimated"]?.version?.split(".")[0]) >= 3);
  assert.ok(lock.packages["node_modules/react-native-worklets"]?.version);
});
