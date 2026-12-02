// Expo notifications are optional in the current native build. Permission refusal leaves
// server status available in the app; it never changes the analysis job itself.
import AsyncStorage from "@react-native-async-storage/async-storage";
import Constants from "expo-constants";
import * as Crypto from "expo-crypto";
import { Platform } from "react-native";
import { accessToken, renewAfter401 } from "./auth";
import { retryAfter401 } from "./authcore";
import { tokenSubject } from "./ratingcore";
import { base64UrlToBytes, bytesToBase64Url, isIos, webDeviceBody, type WebEnv } from "./webpushcore";

type Notifications = typeof import("expo-notifications");
const ID_KEY="cooking-analysis-device-v1";
const root=()=>Platform.OS==="web" ? `${location.origin}/api/v1` : "https://k15e109.p.ssafy.io/api/v1";
function native(): Notifications | null {
  if(Platform.OS==="web") return null;
  try { return require("expo-notifications") as Notifications; } catch { return null; }
}
async function deviceId(): Promise<string> {
  const existing=await AsyncStorage.getItem(ID_KEY).catch(()=>null);
  if(existing && /^[0-9a-f-]{36}$/i.test(existing)) return existing;
  const id=Crypto.randomUUID();
  await AsyncStorage.setItem(ID_KEY,id);
  return id;
}
async function bound(path:string,owner:string,init:RequestInit):Promise<Response> {
  const token=await accessToken();
  if(!token || tokenSubject(token)!==owner) throw new Error("원래 계정으로 다시 로그인해 주세요");
  const send=(t:string|null)=>fetch(root()+path,{...init,headers:{"Content-Type":"application/json",Authorization:`Bearer ${t}`}});
  const answer=await retryAfter401(await send(token),token,async()=>{
    const fresh=await renewAfter401(); return tokenSubject(fresh)===owner?fresh:null;
  },send);
  if(tokenSubject(await accessToken())!==owner) throw new Error("계정이 바뀌었어요");
  return answer.res;
}
export type NoticeRegistration = "registered" | "permission_denied" | "unsupported" | "project_unconfigured" | "server_unconfigured" | "server_unavailable";
// ---- S15P31E109-941: the web app (/app/) on an iPhone Home Screen gets standard Web Push ----
type PushSub = { endpoint?: string; options?: { applicationServerKey?: ArrayBuffer | null }; toJSON: () => { endpoint?: string; keys?: Record<string,string|undefined> }; unsubscribe: () => Promise<boolean> };
type PushReg = { pushManager: { getSubscription: () => Promise<PushSub|null>; subscribe: (o: { userVisibleOnly: boolean; applicationServerKey: Uint8Array }) => Promise<PushSub> } };
type WebGlobals = {
  navigator?: { userAgent?: string; maxTouchPoints?: number; standalone?: boolean;
    serviceWorker?: { register: (url: string, o: { scope: string }) => Promise<PushReg>; ready: Promise<PushReg> } };
  Notification?: { permission: "default"|"granted"|"denied"; requestPermission: () => Promise<"default"|"granted"|"denied"> };
  PushManager?: unknown;
  matchMedia?: (q: string) => { matches: boolean };
};
const g=()=>globalThis as unknown as WebGlobals;
export function webEnv(): WebEnv {
  const w=g(), nav=w.navigator;
  const standalone=!!nav?.standalone || !!w.matchMedia?.("(display-mode: standalone)").matches;
  return { ios:isIos(nav?.userAgent??"",nav?.maxTouchPoints??0), standalone,
    push:!!nav?.serviceWorker && !!w.PushManager && !!w.Notification, permission:w.Notification?.permission??"default" };
}
/** the server's public key, or "" when it does not send web notices (or cannot be asked) */
export async function webPushKey(): Promise<string> {
  if(Platform.OS!=="web") return "";
  const owner=tokenSubject(await accessToken()); if(!owner) return "";
  try {
    const r=await bound("/analysis-notifications/web-push-key",owner,{method:"GET"});
    if(!r.ok) return "";
    const b=await r.json() as { configured?: boolean; public_key?: string };
    return b.configured===true && typeof b.public_key==="string" ? b.public_key : "";
  } catch { return ""; }
}
/** call first thing in the button's press: Safari asks only while the tap is still "fresh", so nothing may be awaited before it */
export function askWebPermission(): Promise<"default"|"granted"|"denied"> {
  const n=g().Notification;
  if(!n) return Promise.resolve("denied");
  return n.permission==="default" ? n.requestPermission() : Promise.resolve(n.permission);
}
async function registerWeb(): Promise<NoticeRegistration> {
  const env=webEnv(); if(!env.push) return "unsupported";
  if(env.permission!=="granted") return "permission_denied";   // asking is the button's job (askWebPermission)
  const token=await accessToken(); const owner=tokenSubject(token);
  if(!owner) return "unsupported";
  const key=await webPushKey(); if(!key) return "server_unconfigured";
  try {
    const sw=g().navigator!.serviceWorker!;
    await sw.register("/app/sw.js",{scope:"/app/"});
    const reg=await sw.ready;
    let sub=await reg.pushManager.getSubscription();
    // a subscription made for an older server key would be refused by the push service
    if(sub && bytesToBase64Url(sub.options?.applicationServerKey)!==key){ await sub.unsubscribe().catch(()=>false); sub=null; }
    if(!sub) sub=await reg.pushManager.subscribe({userVisibleOnly:true,applicationServerKey:base64UrlToBytes(key)});
    const body=webDeviceBody(sub.toJSON()); if(!body) return "server_unavailable";
    const id=await deviceId();
    const response=await bound(`/analysis-notifications/devices/${id}`,owner,{method:"PUT",body:JSON.stringify(body)});
    if(!response.ok) return "server_unavailable";
    return (await response.json()).state==="registered"?"registered":"server_unconfigured";
  } catch { return "server_unavailable"; }
}

export async function registerAnalysisNotifications(askPermission=true):Promise<NoticeRegistration> {
  if(Platform.OS==="web") return registerWeb();
  const n=native(); if(!n) return "unsupported";
  const token=await accessToken(); const owner=tokenSubject(token);
  if(!owner) return "unsupported";
  const projectId=Constants.easConfig?.projectId;
  if(!projectId) return "project_unconfigured";
  try {
    let permission=await n.getPermissionsAsync();
    if(!permission.granted && askPermission) permission=await n.requestPermissionsAsync();
    if(!permission.granted) return "permission_denied";
    const push=(await n.getExpoPushTokenAsync({projectId})).data;
    if(!push) return "server_unavailable";
    const id=await deviceId();
    const response=await bound(`/analysis-notifications/devices/${id}`,owner,{method:"PUT",body:JSON.stringify({expo_token:push,platform:Platform.OS})});
    if(!response.ok) return "server_unavailable";
    return (await response.json()).delivery_configured===true?"registered":"server_unconfigured";
  } catch { return "server_unavailable"; }
}
// Call while the old login still exists. On failure the app should retry revocation at its
// next authenticated opening; the server sends no private details in a notification.
export async function revokeAnalysisNotifications():Promise<boolean> {
  const owner=tokenSubject(await accessToken());
  const id=await AsyncStorage.getItem(ID_KEY).catch(()=>null);
  if(!id) return true;
  if(!owner) return false;
  try { return (await bound(`/analysis-notifications/devices/${id}`,owner,{method:"DELETE"})).ok; }
  catch { return false; }
}
export async function clearAnalysisNoticeResponse():Promise<void> {
  const n=native();if(!n)return;
  await n.clearLastNotificationResponseAsync().catch(()=>{});
}
