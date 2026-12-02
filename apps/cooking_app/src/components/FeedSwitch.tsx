// "둘러보기에 보이기" (S15P31E109-912): the owner's switch on a saved record. A record the AI split on the server goes to the 둘러보기 feed for the other
// participants by default (design D1: they joined through the recruiting link); this switch hides it at once and shows it again (PUT /records/{id}/feed).
// It can only be changed with the server: signed out or offline it is shown faded with the reason (like the training consent's WITHDRAW_FAILED).
import { useEffect, useState } from "react";
import { Text, View } from "react-native";
import * as Auth from "../lib/auth";
import { feedFailure } from "../lib/explorelist";
import { feedVisibility, setFeedVisible, type FeedVisibility } from "../lib/feedsvc";
import { C, s } from "../lib/theme";
import { toast, Toggle } from "./ui";

export function FeedSwitch({ clientId }: { clientId: string }) {
  const [now, setNow] = useState<FeedVisibility | null>(null);
  const [why, setWhy] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    let alive = true;
    (async () => {
      if (!(await Auth.hasLogin().catch(() => false))) { if (alive) setWhy("로그인하면 둘러보기에 보일지 정할 수 있어요."); return; }
      try { const v = await feedVisibility(clientId); if (alive) { setNow(v); setWhy(null); } } catch (e) {
        if (alive) setWhy(feedFailure(e).kind === "offline" ? "인터넷에 연결되어야 바꿀 수 있어요." : "지금은 바꿀 수 없어요. 잠시 뒤 다시 시도해 주세요.");
      }
    })();
    return () => { alive = false; };
  }, [clientId]);
  const change = async (visible: boolean) => {
    if (!now || busy) return;
    setBusy(true);
    try {
      const v = await setFeedVisible(clientId, visible);
      setNow({ ...now, visible: v });
      toast(v ? "둘러보기에 다시 보여요" : "둘러보기에서 숨겼어요");
    } catch (e) {
      toast("바꾸지 못했어요", { sub: feedFailure(e).kind === "offline" ? "인터넷 연결을 확인한 뒤 다시 시도해 주세요" : "잠시 뒤 다시 시도해 주세요", tone: "error" });
    } finally { setBusy(false); }
  };
  const note = why ?? (now?.state === "none" ? "직접 나눈 기록은 서버에 영상이 없어서 둘러보기에 나오지 않아요." : now?.state === "pending" ? "둘러보기에 올릴 영상을 준비하고 있어요." : null);
  return (
    <View style={s.row}>
      <View style={{ flex: 1 }}>
        <Text style={{ fontSize: 15, fontWeight: "700", color: C.ink }}>둘러보기에 보이기</Text>
        <Text style={s.small}>AI로 나눈 영상은 다른 참여자에게 보여요. 끄면 바로 숨겨져요.</Text>
        {note ? <Text style={[s.small, { color: C.brandInk }]}>{note}</Text> : null}
      </View>
      <Toggle value={now ? now.visible : true} onValueChange={change} disabled={!now || busy} accessibilityLabel="둘러보기에 보이기" />
    </View>
  );
}
