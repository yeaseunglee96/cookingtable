// S15P31E109-766 (QA C-14): the real auth.native.ts, with only the phone's secure storage, network, timers and app state replaced.
// Shows that an offline logout keeps the server's part and that it is sent once the phone is online again.
import assert from "node:assert/strict";
import { test } from "node:test";

type Res = { status: number; ok: boolean; json(): Promise<unknown> };
type Call = { url: string; body?: string };
type Phone = {
  store: Map<string, string>;
  net: (url: string, body?: string) => Promise<Res>;   // what the network does now
  calls: Call[];
  active: Array<(state: string) => void>;              // AppState listeners
};
const RT = "recipick-refresh-token", PENDING = "recipick-logout-pending";
const answer = (status: number): Res => ({ status, ok: status >= 200 && status < 300, json: async () => ({}) });
const offline = async (): Promise<Res> => { throw new TypeError("Network request failed"); };
let loaded = 0;

async function phoneAuth(phone: Phone) {
  const { build } = await import("esbuild");
  const { default: Module } = await import("node:module");
  const path = await import("node:path");
  const id = `__auth766_${++loaded}`;
  const env = `globalThis.${id}`;
  const mocks: Record<string, string> = {
    "expo-secure-store": `const s=()=>${env}.store;export const getItemAsync=async k=>s().has(k)?s().get(k):null;export const setItemAsync=async(k,v)=>{s().set(k,v)};export const deleteItemAsync=async k=>{s().delete(k)};`,
    "expo-crypto": `export const getRandomBytes=n=>new Uint8Array(n);export const digestStringAsync=async()=>'';export const CryptoDigestAlgorithm={SHA256:'SHA-256'};export const CryptoEncoding={BASE64:'base64'};`,
    "expo-web-browser": `export const openAuthSessionAsync=async()=>({type:'cancel'});`,
    "react-native": `export const AppState={addEventListener:(_e,f)=>{${env}.active.push(f);return {remove(){}}}};`,
    "./authlink": `export const clearAuthLink=()=>{};export const takeAuthLink=async()=>null;`,
    "./analysisNotifications": `export const revokeAnalysisNotifications=async()=>true;export const clearAnalysisNoticeResponse=async()=>{};`,
  };
  const b = await build({
    entryPoints: [path.resolve("src/lib/auth.native.ts")], bundle: true, platform: "node", format: "cjs", write: false,
    plugins: [{ name: "mock", setup(x) {
      x.onResolve({ filter: /.*/ }, (a) => (mocks[a.path] ? { path: a.path, namespace: "mock" } : null));
      x.onLoad({ filter: /.*/, namespace: "mock" }, (a) => ({ contents: mocks[a.path], loader: "js" }));
    } }],
  });
  // this copy's own network and timers (1/100 of the real waits, never holding the test process open)
  (globalThis as Record<string, unknown>)[id] = {
    store: phone.store, active: phone.active,
    fetch: (url: string, init?: { body?: string }) => { phone.calls.push({ url, body: init?.body }); return phone.net(url, init?.body); },
    setTimeout: (f: () => void, ms: number) => { const t = setTimeout(f, Math.max(1, Math.floor(ms / 100))); t.unref(); return t; },
    clearTimeout,
  };
  const code = `(function(fetch,setTimeout,clearTimeout){${b.outputFiles[0].text}\n})(${env}.fetch,${env}.setTimeout,${env}.clearTimeout)`;
  const file = path.resolve(`auth-native-${id}.cjs`);
  const m = new Module(file, module) as unknown as { filename: string; exports: typeof import("../src/lib/auth.native"); _compile(c: string, f: string): void };
  m.filename = file; m._compile(code, file);
  await m.exports.finishLogouts();   // the round the app runs when it starts
  return m.exports;
}
const newPhone = (store: Record<string, string> = { [RT]: "rt-1" }): Phone =>
  ({ store: new Map(Object.entries(store)), net: async () => answer(204), calls: [], active: [] });
const logoutCalls = (p: Phone) => p.calls.filter((c) => c.url.endsWith("/api/auth/logout")).map((c) => JSON.parse(c.body ?? "{}").refresh_token);

test("the QA case: in airplane mode the phone logs out at once, and the server is told when the app is back online", async () => {
  const phone = newPhone();
  const auth = await phoneAuth(phone);
  phone.net = offline;
  assert.equal(await auth.logout(), "later");
  assert.equal(phone.store.has(RT), false);                 // no login left on the phone, even offline
  assert.equal(await auth.hasLogin(), false);
  assert.deepEqual(JSON.parse(phone.store.get(PENDING)!), ["rt-1"]);
  // airplane mode off, the person comes back to the app
  phone.net = async () => answer(204);
  phone.active.forEach((f) => f("active"));
  await auth.finishLogouts();
  assert.deepEqual(logoutCalls(phone), ["rt-1", "rt-1"]);  // the failed try, then the one that reached the server
  assert.equal(phone.store.has(PENDING), false);
});

test("online, the logout is done at once and nothing is kept", async () => {
  const phone = newPhone();
  const auth = await phoneAuth(phone);
  assert.equal(await auth.logout(), "done");
  assert.deepEqual(logoutCalls(phone), ["rt-1"]);
  assert.equal(phone.store.has(PENDING), false);
});

test("the server failing (503) keeps the logout, and it is sent again on its own while the app stays open", async () => {
  const phone = newPhone();
  const auth = await phoneAuth(phone);
  phone.net = async () => answer(503);
  assert.equal(await auth.logout(), "later");
  phone.net = async () => answer(204);
  await new Promise((r) => setTimeout(r, 700));            // RETRY_MS (60 s) runs at 1/100 here
  await auth.finishLogouts();
  assert.equal(phone.store.has(PENDING), false);
  assert.deepEqual(logoutCalls(phone), ["rt-1", "rt-1"]);
});

test("a logout kept from before is sent when the app starts", async () => {
  const phone = newPhone({ [PENDING]: JSON.stringify(["rt-old"]) });
  await phoneAuth(phone);
  assert.deepEqual(logoutCalls(phone), ["rt-old"]);
  assert.equal(phone.store.has(PENDING), false);
});

test("a network that never answers does not hold the logout", async () => {
  const phone = newPhone();
  const auth = await phoneAuth(phone);
  phone.net = () => new Promise<Res>(() => {});
  assert.equal(await auth.logout(), "later");               // cut by LOGOUT_WAIT_MS (5 s, 50 ms here)
  assert.deepEqual(JSON.parse(phone.store.get(PENDING)!), ["rt-1"]);
});

test("a second offline logout is kept with the first, and both go once online", async () => {
  const phone = newPhone();
  const auth = await phoneAuth(phone);
  phone.net = offline;
  await auth.logout();
  phone.store.set(RT, "rt-2");                              // the next person logged in (in this test without the network) and logs out offline
  await auth.logout();
  assert.deepEqual(JSON.parse(phone.store.get(PENDING)!), ["rt-1", "rt-2"]);
  phone.net = async () => answer(204);
  await auth.finishLogouts();
  assert.deepEqual(logoutCalls(phone).slice(-2), ["rt-1", "rt-2"]);
  assert.equal(phone.store.has(PENDING), false);
});
