// 앱 안에서 내 목소리 녹음 (S15P31E109-890): 마이크 허용 → 녹음 → 끝내기 → 판단의 순서를 지키는 상태 기계.
// React·expo-audio 를 직접 부르지 않는다. 기기와 맞닿는 일(마이크 허용, 녹음기, 파일 지우기, 시계)은 모두 Ports 로 받아서
// tests/myvoice.test.ts 에서 가짜 기기로 순서·정리(파일 지우기, 마이크 놓기)를 시험한다. 화면(components/VoiceRecorder.tsx)은 이 상태를 그리기만 한다.
import type { PickedAudio } from "./myvoice";
import {
  CALIBRATION_MS, MAX_TOTAL_MS, POLL_MS, ambientLevel, assessRecording, canStop, mustStop, readSeconds, recordedAudio,
  type Ambient, type Assessment, type LevelSample, type Meter,
} from "./voicerec";

export type Step = "idle" | "asking" | "denied" | "recording" | "stopping" | "review" | "error";
export type Permission = { granted: boolean; canAskAgain: boolean };
export type RecorderStatus = { isRecording: boolean; durationMillis: number; metering?: number };
export type Result = { audio: PickedAudio; assessment: Assessment; readS: number };

/** 기기와 맞닿는 일. 화면은 expo-audio 로, 시험은 가짜로 채운다 */
export type Ports = {
  permission: { get(): Promise<Permission>; request(): Promise<Permission> };
  audioMode(recording: boolean): Promise<void>;                // iOS 는 녹음 모드에서 소리가 수화기로 나가서 끝나면 되돌린다
  recorder: { prepare(): Promise<void>; record(forSeconds: number): void; stop(): Promise<void>; status(): RecorderStatus; uri(): string | null };
  deleteFile(uri: string): void;
  fileSize(uri: string): number | null;
  now(): number;
  every(ms: number, fn: () => void): () => void;                // 되풀이를 걸고, 멈추는 함수를 돌려준다
  meter: Meter;
};
export type Events = {
  onState(s: SessionState): void;
  onReady(audio: PickedAudio | null): void;                     // 등록해도 되는 녹음이 생겼을 때(null: 없어졌거나 아직 아니다)
  onBusy(busy: boolean): void;                                  // 마이크를 묻거나 녹음 중일 때 true
};
export type SessionState = {
  step: Step; ms: number; db: number | null; ambient: Ambient; result: Result | null; accepted: boolean; message: string; canAskAgain: boolean;
};

const START_FAILED = "녹음이 시작되지 않았어요. 다른 앱이 마이크를 쓰고 있는지 확인하고 다시 해 주세요.";
export const BACKGROUNDED = "앱을 벗어나서 녹음이 멈췄어요. 다시 녹음해 주세요.";

export class VoiceSession {
  private s: SessionState = { step: "idle", ms: 0, db: null, ambient: "unknown", result: null, accepted: false, message: "", canAskAgain: true };
  private samples: LevelSample[] = [];
  private stopTick: (() => void) | null = null;
  private startedAt = 0;
  private lastMs = 0;
  private calibrated = false;
  private recording = false;                 // 마이크가 실제로 녹음 중
  private working = false;                   // 시작·종료 처리 중 (눌러도 한 번만)
  private file: string | null = null;        // 지금 녹음 파일: 쓰지 않게 되면 지운다
  private dead = false;

  constructor(private readonly p: Ports, private readonly ev: Events) {}

  get state(): SessionState { return this.s; }
  get isRecording(): boolean { return this.recording; }

  private set(patch: Partial<SessionState>) { if (this.dead) return; this.s = { ...this.s, ...patch }; this.ev.onState(this.s); }
  private busy(b: boolean) { if (!this.dead) this.ev.onBusy(b); }
  private ready(a: PickedAudio | null) { if (!this.dead) this.ev.onReady(a); }
  private clearTick() { this.stopTick?.(); this.stopTick = null; }
  private dropFile() { if (this.file) { try { this.p.deleteFile(this.file); } catch { /* 이미 없다 */ } } this.file = null; }

  /** 마이크를 묻고 녹음을 시작한다. disabled: 올리는 중이면 시작하지 않는다 */
  async start(disabled = false): Promise<void> {
    if (disabled || this.dead || this.working || this.recording) return;
    this.working = true;
    this.dropFile();
    this.ready(null); this.busy(true);
    this.set({ step: "asking", result: null, accepted: false, message: "" });
    try {
      let perm = await this.p.permission.get();
      if (!perm.granted && perm.canAskAgain) perm = await this.p.permission.request();
      if (this.dead) return;
      if (!perm.granted) { this.working = false; this.busy(false); this.set({ step: "denied", canAskAgain: perm.canAskAgain }); return; }
      await this.p.audioMode(true);
      await this.p.recorder.prepare();
      this.file = this.p.recorder.uri();
      this.samples = []; this.calibrated = false; this.lastMs = 0;
      this.set({ ms: 0, db: null, ambient: "unknown" });
      this.p.recorder.record(MAX_TOTAL_MS / 1000);   // 앱이 멈추지 못해도 기기가 10초에서 멈춘다
      this.recording = true; this.startedAt = this.p.now();
      this.set({ step: "recording" });
      this.stopTick = this.p.every(POLL_MS, () => { void this.tick(); });
      this.working = false;
    } catch {
      this.recording = false; this.dropFile(); this.working = false;
      this.busy(false);
      this.set({ step: "error", message: "녹음을 시작하지 못했어요. 다른 앱이 마이크를 쓰고 있는지 확인하고 다시 해 주세요." });
    }
  }

  /** 0.1초마다: 시간과 소리 크기를 읽어 쌓고, 한도·기기 멈춤·시작 실패를 본다 */
  async tick(): Promise<void> {
    if (this.dead || !this.recording || this.working) return;
    let st: RecorderStatus;
    try { st = this.p.recorder.status(); } catch { return; }
    const wall = this.p.now() - this.startedAt;
    const t = st.durationMillis > 0 ? st.durationMillis : wall;
    this.lastMs = t;
    if (typeof st.metering === "number") this.samples.push({ t, db: st.metering });
    this.set({ ms: t, db: typeof st.metering === "number" && st.metering > -120 ? st.metering : null });
    if (!this.calibrated && t >= CALIBRATION_MS) { this.calibrated = true; this.set({ ambient: ambientLevel(this.samples, this.p.meter) }); }
    if (mustStop(t) || (!st.isRecording && wall > 1500)) await this.finish();
    else if (st.durationMillis === 0 && wall > 4000) await this.abandon(START_FAILED);
  }

  /** 읽기 끝: 멈추고, 길이와 소리 크기를 보고, 다시 듣기로 */
  async finish(): Promise<void> {
    if (this.dead || this.working || !this.recording) return;
    this.working = true; this.clearTick();
    this.set({ step: "stopping" });
    const total = this.lastMs;
    try { await this.p.recorder.stop(); } catch { /* 기기가 먼저 멈췄을 수 있다 */ }
    this.recording = false;
    const uri = this.p.recorder.uri() ?? this.file;
    await this.p.audioMode(false).catch(() => undefined);
    this.working = false;
    if (this.dead) { if (uri) { try { this.p.deleteFile(uri); } catch { /* 이미 없다 */ } } return; }
    if (!uri) { this.file = null; this.busy(false); this.set({ step: "error", message: "녹음을 저장하지 못했어요. 다시 해 주세요." }); return; }
    this.file = uri;
    if (!canStop(total)) { this.dropFile(); this.busy(false); this.set({ step: "error", message: "녹음이 너무 짧아요. 문장을 끝까지 읽어 주세요." }); return; }
    let size: number | null = null;
    try { size = this.p.fileSize(uri); } catch { /* 크기를 모르면 서버가 확인한다 */ }
    const assessment = assessRecording(this.samples, this.p.meter);
    const audio = recordedAudio(uri, size);
    this.busy(false);
    this.set({ step: "review", result: { audio, assessment, readS: readSeconds(total) } });
    if (!assessment.blocked && !assessment.warn) this.ready(audio);   // 깨끗하거나 크기를 못 쟀으면 바로 쓸 수 있다
  }

  /** 시끄러운 곳 경고에서 「그래도 사용하기」 */
  accept(): void {
    const r = this.s.result;
    if (!r || r.assessment.blocked) return;
    this.set({ accepted: true });
    this.ready(r.audio);
  }

  /** 녹음을 멈추고 파일을 지운 뒤 처음 모습으로(이유가 있으면 알려 준다) */
  async abandon(why = ""): Promise<void> {
    if (this.dead || this.working) return;
    this.working = true; this.clearTick();
    if (this.recording) { try { await this.p.recorder.stop(); } catch { /* 이미 멈췄다 */ } }
    this.recording = false;
    this.dropFile();
    await this.p.audioMode(false).catch(() => undefined);
    this.working = false;
    if (this.dead) return;
    this.busy(false);
    this.set({ step: why ? "error" : "idle", result: null, accepted: false, message: why });
  }

  /** 다시 녹음하기: 쓰던 녹음은 지우고 처음부터 */
  async again(disabled = false): Promise<void> {
    if (this.dead) return;
    this.ready(null);
    this.dropFile();
    this.set({ result: null, accepted: false });
    await this.start(disabled);
  }

  /** 앱이 앞에서 사라졌다(전화·홈 버튼). 녹음 중이면 버린다 */
  appLeft(): Promise<void> { return this.recording ? this.abandon(BACKGROUNDED) : Promise.resolve(); }

  /** 설정에서 돌아왔다: 마이크가 허용됐으면 처음 모습으로, 아니면 안내 */
  async settingsReturned(): Promise<void> {
    try {
      const perm = await this.p.permission.get();
      if (this.dead) return;
      if (perm.granted) this.set({ step: "idle", message: "" });
      else this.set({ message: "아직 마이크가 허용되지 않았어요. 설정에서 마이크를 켜 주세요." });
    } catch {
      this.set({ message: "마이크 허용을 확인하지 못했어요. 다시 시도해 주세요." });
    }
  }

  /** 화면을 나간다: 녹음 중이면 멈추고 파일을 지운다. 이 뒤로는 아무 알림도 보내지 않는다 */
  dispose(): void {
    if (this.dead) return;
    this.dead = true; this.clearTick();
    const uri = this.file;
    if (this.recording) { try { this.p.recorder.stop().catch(() => undefined); } catch { /* 이미 놓임 */ } }
    this.recording = false;
    if (uri) { try { this.p.deleteFile(uri); } catch { /* 이미 없다 */ } }
    this.file = null;
  }
}
