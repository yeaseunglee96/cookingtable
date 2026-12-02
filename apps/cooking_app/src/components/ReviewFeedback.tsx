import { useState } from "react";
import { Text, TextInput, View } from "react-native";
import { BOX_MAX_HEIGHT } from "../lib/inputlimits";
import { C, s } from "../lib/theme";
import { Button } from "./ui";

export type Feedback = { problem_seconds: { start_s: number; end_s: number }[]; comment: string; relabel: boolean };

/** The player supplies seconds, not original frame indices. */
export function ReviewFeedback({ canSend, onSend, onRetry, onCompleted }: { now: number; duration: number; canSend: boolean; onSend: (v: Feedback) => Promise<"sent" | "local">; onRetry: () => Promise<"sent" | "local">; onCompleted: () => void }) {
  const [open, setOpen] = useState(false);
  const [comment, setComment] = useState("");
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const [local, setLocal] = useState(false);
  async function send(relabel: boolean) {
    if (busy) return;
    setBusy(true);
    try {
      const outcome = await onSend({ problem_seconds: [], comment: comment.trim(), relabel });
      setLocal(outcome === "local");
      setMessage(outcome === "sent" ? "의견과 선택한 요청이 서버에 접수됐어요. 다시 나누기 완료는 아니에요." : canSend ? "기기에 보관했어요. 서버 접수 여부를 확인하지 못했어요." : "의견을 이 기기에만 보관했어요. 서버에는 전달되지 않았어요.");
      onCompleted();
      setOpen(false);
    } catch { setMessage("기기의 검수 내용을 읽거나 저장하지 못했어요. 앱을 지우지 말고 운영자에게 알려 주세요."); }
    finally { setBusy(false); }
  }
  return <View style={{ gap: 10, marginTop: 14, marginBottom: 8 }}>
    <Button title={open ? "의견 입력 닫기" : "추가로 전할 내용"} kind="soft" onPress={() => setOpen(!open)} />
    {message ? <Text style={s.body}>{message}</Text> : null}
    {local && canSend ? <Button title={busy ? "다시 보내는 중…" : "다시 보내기"} kind="ghost" disabled={busy} onPress={async () => {
      setBusy(true);
      try {
        const outcome = await onRetry();
        setLocal(outcome === "local");
        setMessage(outcome === "sent" ? "의견과 선택한 요청이 서버에 접수됐어요. 다시 나누기 완료는 아니에요." : "기기에 보관했어요. 서버 접수 여부를 확인하지 못했어요.");
      } catch { setMessage("기기에 보관했어요. 서버 접수 여부를 확인하지 못했어요."); }
      finally { setBusy(false); }
    }} /> : null}
    {open ? <View style={{ gap: 10 }}>
      <Text style={s.body}>단계 이름과 구간은 위에서 직접 고칠 수 있어요. 덧붙일 말이 있다면 적어 주세요.</Text>
      <TextInput value={comment} onChangeText={setComment} maxLength={1000} multiline placeholder="추가로 전할 내용 (선택)" placeholderTextColor={C.hint}
        accessibilityLabel="추가로 전할 내용" style={[s.input, { minHeight: 60, maxHeight: BOX_MAX_HEIGHT }]} />
      <Button title={busy ? "담는 중…" : "의견만 보내기"} disabled={busy || !comment.trim()} onPress={() => send(false)} />
      <Text style={s.body}>다시 나누기를 원하면 이유를 적고 아래 버튼을 눌러 주세요. 요청만 접수되며 자동으로 판독하지 않아요.</Text>
      <Button title={busy ? "담는 중…" : "이유와 함께 다시 나누기 요청"} kind="soft" disabled={busy || !comment.trim()} onPress={() => send(true)} />
    </View> : null}
  </View>;
}
