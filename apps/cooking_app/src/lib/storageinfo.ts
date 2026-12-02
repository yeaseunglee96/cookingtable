// 설정 > "이 휴대폰에 저장된 데이터" (S15P31E109-909, 팀원 QA 11/17: "영상 저장 공간"이 무엇의 공간인지 헷갈렸다). Each line says what it counts, and the phone's own
// free space is a separate line with its own name, so the two numbers are never read as one. No React and no device modules: tests/storageinfo.test.ts.
// The numbers come from Store.usage (the videos this app keeps) and lib/devicespace.ts (the phone's free storage).

/** bytes as the phone's settings say them: 1.2GB, 123MB; under 1MB is told as such so a short clip does not read "0MB" */
export function formatBytes(bytes: number): string {
  if (!Number.isFinite(bytes) || bytes <= 0) return "0MB";
  const mb = Math.round(bytes / 1e6);
  if (mb >= 1000) return `${(bytes / 1e9).toFixed(1)}GB`;
  return mb >= 1 ? `${mb}MB` : "1MB 미만";
}

export type StorageRow = { key: "videos" | "free" | "records"; label: string; value: string; hint: string };

/**
 * space: what Store.usage found (null while it is still reading). free: the phone's free storage in bytes, null where it cannot be read (the web).
 * records: how many dishes are recorded. The free-space line is only there when its number is known.
 */
export function storageRows(i: { space: { count: number; bytes: number } | null; free: number | null; records: number }): StorageRow[] {
  const rows: StorageRow[] = [{
    key: "videos",
    label: "이 앱이 휴대폰에 저장한 영상 용량",
    value: i.space ? formatBytes(i.space.bytes) : "확인 중…",
    hint: !i.space ? "" : i.space.count ? `영상 ${i.space.count}개` : "아직 저장한 영상이 없어요",
  }];
  if (i.free !== null) {
    rows.push({ key: "free", label: "휴대폰 남은 저장 공간", value: formatBytes(i.free), hint: "이 앱만이 아니라 휴대폰 전체에 비어 있는 공간이에요" });
  }
  rows.push({ key: "records", label: "기록한 요리", value: `${i.records}개`, hint: "" });
  return rows;
}
