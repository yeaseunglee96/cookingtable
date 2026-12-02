// The app's one split job (S15P31E109-792) and the phone notification when it ends while the app is in the background.
import { useSyncExternalStore } from "react";
import { AppState, Platform } from "react-native";
import { createSplitJobs } from "./splitJob";
import type { UNREAD_TEXT } from "./readsteps";
import type { Rec } from "./types";

export type UnreadWhy = keyof typeof UNREAD_TEXT;
export const splitJobs = createSplitJobs<Rec, UnreadWhy>();

export function useSplitJob() {
  return useSyncExternalStore(splitJobs.subscribe, splitJobs.get, splitJobs.get);
}

type Notifications = typeof import("expo-notifications");
function native(): Notifications | null {
  if (Platform.OS === "web") return null;
  try { return require("expo-notifications") as Notifications; } catch { return null; }
}

/** asked when the person chooses to wait elsewhere; a refusal only means no phone notice (the home card still shows the end) */
export async function askSplitNotice(): Promise<boolean> {
  const n = native(); if (!n) return false;
  try {
    let p = await n.getPermissionsAsync();
    if (!p.granted && p.canAskAgain) p = await n.requestPermissionsAsync();
    return p.granted;
  } catch { return false; }
}

// S15P31E109-795: on Android the keep-alive service (bgSplit.ts) already shows this run in the status bar and leaves its own end
// notice there, so this one is skipped for that run instead of showing the same news twice.
let ownedByKeepAlive: () => boolean = () => false;
export function setSplitNoticeOwner(owned: () => boolean) { ownedByKeepAlive = owned; }

/** a local notice on this phone (no server, no push setup needed); only when the app is not on screen */
export async function noticeSplitEnd(title: string, body: string): Promise<void> {
  const n = native(); if (!n || AppState.currentState === "active" || ownedByKeepAlive()) return;
  try {
    if (!(await n.getPermissionsAsync()).granted) return;
    await n.scheduleNotificationAsync({ content: { title, body, data: { kind: "split" } }, trigger: null });
  } catch { /* the home card still shows it */ }
}
