// 내 목소리 (S15P31E109-549): 앱에서 바로 녹음하거나(S15P31E109-890, components/VoiceRecorder.tsx) 녹음 앱으로 만든 파일을 올려 두면,
// 숏폼 해설을 그 목소리로 읽어 준다. 마이크는 「앱에서 녹음하기」를 누른 때만 쓴다(촬영은 계속 소리 없이: CameraView mute).
// 목소리는 서버에 보관되고 GPU 작업기가 문장을 만든다. 언제든 지울 수 있고, 계정을 지우면 함께 지워진다.
// No React, no device APIs (the calls are in app/myvoice.tsx), so it is unit tested. Recording rules and level checks: lib/voicerec.ts.

export type MyVoiceStatus = { registered: boolean; seconds?: number; created_at?: string; worker_online: boolean; consent_text: string; prompt_text: string };
export type PickedAudio = { uri: string; name: string; mimeType?: string | null; size?: number | null; file?: Blob | null; recorded?: boolean };   // recorded: 앱에서 방금 녹음한 것(S15P31E109-890)

export const MAX_BYTES = 20 * 1024 * 1024;

/** 인증 거절과 그 밖의 연결·서버 오류를 구분한다. */
export function statusError(error: unknown): string {
  if ((error as { status?: number } | null)?.status === 401) return "로그인이 만료됐거나 앱 가입이 필요해요. 계정을 확인해 주세요.";
  return "목소리 상태를 불러오지 못했어요. 연결을 확인하고 다시 시도해 주세요.";
}

/** 고른 소리 파일이 올릴 만한지: 소리 파일 이름·형식이고 20MB 이하. 문제 없으면 null, 있으면 사람에게 보여 줄 말 */
export function checkAudio(a: Pick<PickedAudio, "name" | "mimeType" | "size">): string | null {
  const audio = (a.mimeType ?? "").startsWith("audio/") || /\.(m4a|mp3|wav|aac|ogg|3gp|amr|flac|webm)$/i.test(a.name);
  if (!audio) return "녹음 파일(m4a, mp3, wav 등)을 골라 주세요";
  if (a.size != null && a.size > MAX_BYTES) return "파일이 너무 커요. 10초 안쪽으로 녹음해 주세요";
  return null;
}

/** 서버가 거절한 이유를 쉬운 말로 */
export function uploadError(status?: number): string {
  if (status === 422) return "3초~10초 길이의 녹음 파일인지 확인해 주세요";
  if (status === 413) return "파일이 너무 커요. 10초 안쪽으로 녹음해 주세요";
  if (status === 400) return "동의에 체크해 주세요";
  return "올리지 못했어요. 잠시 뒤 다시 해 주세요";
}
