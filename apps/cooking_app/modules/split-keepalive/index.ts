// S15P31E109-795: the native side of keeping the upload and analysis wait alive (see android/ and ios/ in this folder).
// Null on the web and in a build made before this module was added (the app then works as before, in the foreground only).
import { requireOptionalNativeModule } from "expo";
import type { FinalNotice, KeepAliveNotice } from "../../src/lib/bgnotice";

export type SplitKeepAliveNative = {
  /** Android: starts the foreground service with this first notice; false when the phone refused. iOS: asks for the short background time. */
  start(notice: KeepAliveNotice): boolean;
  /** Android: redraws the ongoing notice. iOS: nothing. */
  update(notice: KeepAliveNotice): void;
  /** ends it; Android leaves `final` as one ordinary notice (null = leave nothing) */
  finish(final: FinalNotice | null): void;
  isRunning(): boolean;
  /** Android polling wait independent of RN's frame-based JS timers. */
  waitForUpdate?(milliseconds: number): Promise<void>;
};

export default requireOptionalNativeModule<SplitKeepAliveNative>("SplitKeepAlive");
