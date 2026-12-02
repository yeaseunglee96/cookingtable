// 내 요리 맨 위의 "AI 판독 중" 줄 (S15P31E109-932). 아직 저장되지 않은 영상은 지금까지 홈 진행 카드(components/AnalysisCards.tsx)에만 나왔다.
// 홈과 같은 출처를 쓴다: 이 휴대폰의 단계 나누기(splitJobs), 휴대폰에 남긴 서버 분석 주소(analysisPointers)와 서버 상태(requestApi),
// 홈 카드를 치운 기록(cardclosecore). 누르면 홈 카드와 같은 곳(분석 화면 / 분석 상태 화면)으로 간다.
// 어떤 분석을 보일지·칩 문구는 participationrewards.ts(순수, 시험 있음)가 정한다.
// S15P31E109-928: React Compiler는 useCallback을 본문이 실제로 읽는 값으로 기억한다. 진행 중(going)일 때 20초마다 다시 묻는 계기를
// 의존값 목록에만 쓰면 다시 만들어지지 않으므로, 본문에서 going과 저장된 기록(savedKey)을 실제로 읽는다(tests/compilerdeps928.test.ts가 확인).
import AsyncStorage from "@react-native-async-storage/async-storage";
import { useFocusEffect } from "expo-router";
import { useCallback, useState } from "react";
import { accessToken } from "./auth";
import { analysisPointers, requestApi } from "./analysisTransport";
import { closedFor, hideServerCard } from "./cardclosecore";
import { pointersFor, viewStatus, type AnalysisView } from "./durableAnalysis";
import { jobChip, readingChip, readingPointers, type Chip } from "./participationrewards";
import { tokenSubject } from "./ratingcore";
import { homeLine, phaseRow, PIPE_STAGES } from "./splitJob";
import { useSplitJob } from "./splitJobStore";

export type ReadingRow = { key: string; dish: string; sub: string; chip: Chip; open: { pathname: "/analyze" | "/analysis-status"; params: Record<string, string> } };
type Server = { recordId: string; dish: string; view: AnalysisView };

/** saved: 이미 저장된 기록 id(저장되면 그 줄은 모든 기록의 보통 줄이 맡는다) */
export function useReadingRows(saved: ReadonlySet<string>): ReadingRow[] {
  const job = useSplitJob();
  const [server, setServer] = useState<Server[]>([]);
  // 저장된 기록이 바뀌면(방금 저장) 다시 고른다. Set은 그릴 때마다 새로 만들어지므로 글자 하나로 바꿔 비교한다
  const savedKey = [...saved].sort().join("|");
  const going = server.some((x) => readingChip(x.view)?.label === "AI 판독 중");
  // 홈에 올 때마다, 판독이 진행 중이면 20초마다(홈 카드와 같은 간격)
  useFocusEffect(useCallback(() => {
    let on = true;
    const ids = new Set(savedKey ? savedKey.split("|") : []);
    const load = async () => {
      const owner = tokenSubject(await accessToken());
      if (!owner) { if (on) setServer([]); return; }
      const picked = readingPointers(await pointersFor(analysisPointers, owner), ids, Date.now());
      const closed = await closedFor(AsyncStorage, owner);
      const rows = await Promise.all(picked.map(async (p): Promise<Server | null> => {
        // 서버에 묻지 못한 것은 보이지 않는다(옛 상태를 "판독 중"으로 잘못 보이지 않게). 홈 카드와 같이 치운 것·하루 지난 끝난 것도 숨긴다
        const status = p.requestId ? await requestApi(owner).status(p.requestId).catch(() => undefined) : null;
        if (status === undefined) return null;
        const view = viewStatus(status, !!p.inputRef);
        if (hideServerCard({ phase: view.phase, createdAt: p.createdAt, now: Date.now(), closed: closed.includes(p.recordId) })) return null;
        return { recordId: p.recordId, dish: p.dish || "오늘의 요리", view };
      }));
      if (!on || tokenSubject(await accessToken()) !== owner) return;
      setServer(rows.filter((x): x is Server => !!x));
    };
    const run = () => { load().catch(() => { if (on) setServer([]); }); };
    run();
    if (!going) return () => { on = false; };
    const t = setInterval(run, 20000);
    return () => { on = false; clearInterval(t); };
  }, [going, savedKey]));

  const rows: ReadingRow[] = [];
  const local = job && !job.cancelled && job.end?.kind !== "sent" ? jobChip(job.end) : null;
  if (job && local && !saved.has(job.id)) {
    rows.push({ key: `job-${job.id}`, dish: job.dish || "오늘의 요리", sub: homeLine(job).sub, chip: local, open: { pathname: "/analyze", params: job.params } });
  }
  for (const x of server) {
    const chip = readingChip(x.view);
    if (!chip || saved.has(x.recordId) || (job && local && job.id === x.recordId)) continue;
    const row = phaseRow(x.view.phase);
    const sub = x.view.notCooking ? "다른 영상을 골라 주세요" : x.view.phase === "ready" ? "눌러서 나뉜 단계를 확인해 주세요"
      : row >= 0 && row < PIPE_STAGES.length ? `${row + 1}/${PIPE_STAGES.length} ${PIPE_STAGES[row]}${x.view.percent !== null ? ` · ${x.view.percent}%` : ""}` : "눌러서 자세히 보기";
    rows.push({ key: `server-${x.recordId}`, dish: x.dish, sub, chip, open: { pathname: "/analysis-status", params: { recordId: x.recordId } } });
  }
  return rows;
}
