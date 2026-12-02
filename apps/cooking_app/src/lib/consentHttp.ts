import { Platform } from "react-native";
import { svcConfig } from "./appsvc";
/** 동의 화면을 읽은 계정의 토큰으로만 요청한다. 실패를 동의로 해석하지 않는다. */
export async function consentCall(token: string, path: string, init: RequestInit = {}) {
  const cfg = await svcConfig();
  if (!cfg.enabled) throw new Error("service disabled");
  const base = cfg.base ? cfg.base.replace(/\/+$/, "") : Platform.OS === "web" ? `${location.origin}/api/app/v1` : "https://k15e109.p.ssafy.io/api/app/v1";
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), 10000);
  try {
    const response = await fetch(base + path, { ...init, signal: controller.signal, headers: { "Content-Type": "application/json", Authorization: `Bearer ${token}` } });
    if (!response.ok) throw Object.assign(new Error("service error"), { status: response.status });
    return await response.json();
  } finally { clearTimeout(timer); }
}
