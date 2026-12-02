// SNS 카드: the 4:5 carousel (cover, one card per step, ending) and saving it as image files.
// S15P31E109-870: the server draws the cards in the same eight designs as the short (CardNews.java: cover, one card per step, ending; the REATIC font only lives
// there). This screen asks for them (serverCardsFor: the Instagram post shares the same drawing), previews the JPEGs and saves them. Nothing is drawn here
// until the server has answered; when it cannot be reached (or nobody is signed in to the team service) the older cards below are drawn instead:
//   Web draws 1080×1350 JPEGs on a canvas from the original video (snscards.web.ts).
//   Phones render the same cards as views and capture them at 1080×1350 into the photo library.
// S15P31E109-747: every style has its own cards (cardskin.ts: photo treatment, title look, step number, progress bars/dots/count/line).
// The cards follow the style picked on the share screen: the phone redraws its views at once; the web takes the video frames once and
// only redraws the canvas pictures when another style is picked.
// SDK 58 moved saveToLibraryAsync to the legacy entry; the main entry now throws for it (found on a real phone)
import { reportError } from "../lib/appsvc";
import { coverThumb } from "../lib/domain";
import { File, Paths } from "expo-file-system";
import * as MediaLibrary from "expo-media-library/legacy";
import { useEffect, useMemo, useRef, useState } from "react";
import { StyleSheet, Text, View } from "react-native";
import { Image } from "expo-image";
import { keepIn } from "./Photo";
import { captureRef } from "react-native-view-shot";
import { cardSet } from "../lib/cardskin";
import { cardsNote, serverCardKey } from "../lib/servercardscore";
import { serverCardsFor, serverCardsUsable, type ServerCards } from "../lib/servercards";
import { drawsCards, loadFrames, makeCards, type CardImage, type Frames } from "../lib/snscards";
import * as Store from "../lib/store";
import { DEFAULT_TONE, type Tone } from "../lib/stylecore";
import { C, s } from "../lib/theme";
import type { Rec } from "../lib/types";
import { Button } from "./ui";
import { HScroll } from "./HScroll";
import { CardView, CW } from "./SnsCardViews";

// wait: asking the server; server: its cards are on screen; local: this phone (or browser) draws the older, simpler cards itself
type Mode = "wait" | "server" | "local";
const MADE_BY_PHONE = "서버에 닿지 못해 간단한 카드로 만들었어요";

export function SnsCards({ rec, onMsg, tone = DEFAULT_TONE }: { rec: Rec; onMsg: (t: string, tone?: "error") => void; tone?: Tone }) {
  const [frames, setFrames] = useState<Frames | null>(null);
  const [imgs, setImgs] = useState<CardImage[] | null>(null);
  const [busy, setBusy] = useState("");
  const [mode, setMode] = useState<Mode>("wait");
  const [server, setServer] = useState<{ id: string; cards: ServerCards } | null>(null);
  const [note, setNote] = useState("");   // why the simple cards are shown (the server could not be reached)
  // captured card views (phones only)
  const refs = useRef<unknown[]>([]);
  const made = useRef<string[]>([]);   // web: the picture URLs in use; the ones a redraw replaces are let go
  const gaveUp = useRef("");   // the record the server failed for in this visit: other styles of it are drawn here at once, without asking a server that does not answer
  const set = useMemo(() => cardSet(rec, tone), [rec.id, rec.dish, rec.duration, rec.steps, rec.info, rec.mark, tone]); // eslint-disable-line react-hooks/exhaustive-deps
  const last = coverThumb(rec);
  // what the server's cards depend on: the same string means the same drawing (shared with the Instagram post)
  const key = useMemo(() => serverCardKey(rec, tone), [rec.id, rec.dish, rec.duration, rec.steps, rec.info, rec.mark, rec.date, rec.cover, rec.coverPhoto, tone]); // eslint-disable-line react-hooks/exhaustive-deps

  // S15P31E109-870: the server's cards. The ones on screen stay until the next style's are drawn; a failure (offline, an error, a slow server) falls back to the local cards.
  useEffect(() => {
    let alive = true;
    (async () => {
      const failedBefore = gaveUp.current === rec.id;
      if (failedBefore || !(await serverCardsUsable())) { if (alive) { setMode("local"); setNote(failedBefore ? MADE_BY_PHONE : ""); } return; }
      if (!alive) return;
      setBusy("서버에서 카드를 그리는 중…");
      setMode((m) => (m === "server" ? m : "wait"));
      try {
        const cards = await serverCardsFor(rec, tone);
        if (alive) { setServer({ id: rec.id, cards }); setMode("server"); setNote(""); setBusy(""); }
      } catch (e) {
        reportError("card.server", String((e as Error)?.message ?? e), { feature: "card", recordId: rec.id });
        gaveUp.current = rec.id;
        if (alive) { setServer(null); setMode("local"); setNote(MADE_BY_PHONE); setBusy(""); }
      }
    })();
    return () => { alive = false; };
  }, [key]); // eslint-disable-line react-hooks/exhaustive-deps

  // web, once per record: a full-size frame per step out of the original video (only when the server's cards are not used)
  useEffect(() => {
    if (!drawsCards || mode !== "local") return;
    let alive = true;
    setBusy("원본 영상에서 카드를 만드는 중…");
    setFrames(null);
    Store.videoUri(rec.id).then((uri) => loadFrames(rec, uri)).then((fr) => { if (alive) setFrames(fr); })
      // S15P31E109-537: a failed drawing used to leave "만드는 중…" on the screen for good and nobody heard of it
      .catch((e) => {
        reportError("card.make", String((e as Error)?.message ?? e), { feature: "card", recordId: rec.id });
        if (alive) { setBusy(""); onMsg("카드를 만들지 못했어요. 다시 시도해 주세요", "error"); }
      });
    return () => { alive = false; };
  }, [mode, rec.id, rec.steps, rec.cover, rec.coverPhoto]); // eslint-disable-line react-hooks/exhaustive-deps

  // web: the cards of the picked style; the old ones stay on screen until the new ones are drawn
  useEffect(() => {
    if (!drawsCards || mode !== "local" || !frames) return;
    let alive = true;
    makeCards(rec, frames, tone).then((out) => {
      if (!alive) { out.forEach((im) => URL.revokeObjectURL(im.uri)); return; }
      made.current.forEach((u) => URL.revokeObjectURL(u));
      made.current = out.map((im) => im.uri);
      setImgs(out); setBusy("");
    }).catch((e) => {
      reportError("card.make", String((e as Error)?.message ?? e), { feature: "card", recordId: rec.id });
      if (alive) { setBusy(""); onMsg("카드를 만들지 못했어요. 다시 시도해 주세요", "error"); }
    });
    return () => { alive = false; };
  }, [mode, frames, tone, rec.dish, rec.duration, rec.info, rec.mark, rec.steps]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => () => { made.current.forEach((u) => URL.revokeObjectURL(u)); made.current = []; }, []);

  // the server's cards as picture files: the phone downloads them into the photo library, the web saves them from its own address
  async function saveServer(cards: ServerCards) {
    const fileName = (i: number) => `카드_${String(i + 1).padStart(2, "0")}.jpg`;
    if (drawsCards) {
      setBusy("카드를 저장하는 중…");
      try {
        for (let i = 0; i < cards.cards.length; i++) {
          const res = await fetch(cards.cards[i].url);
          if (!res.ok) throw new Error(`card ${i + 1}: ${res.status}`);
          const blob = await res.blob();
          const href = URL.createObjectURL(blob);
          const a = document.createElement("a");
          a.href = href; a.download = fileName(i); a.click();
          await new Promise((r) => setTimeout(r, 250));
          URL.revokeObjectURL(href);
        }
        onMsg(`카드 ${cards.cards.length}장을 저장했어요`);
      } catch (e) {
        reportError("card.save", String((e as Error)?.message ?? e), { feature: "card", recordId: rec.id });
        onMsg("카드를 저장하지 못했어요. 다시 시도해 주세요", "error");
      } finally { setBusy(""); }
      return;
    }
    const perm = await MediaLibrary.requestPermissionsAsync(true, ["photo"]);   // S15P31E109-686: photos only; audio is not declared
    if (!perm.granted) return onMsg("사진 보관함 저장을 허용해 주세요", "error");
    setBusy("카드를 사진 보관함에 저장하는 중…");
    let n = 0;
    try {
      for (const c of cards.cards) {
        const f = await File.downloadFileAsync(c.url, new File(Paths.cache, `card_${c.media_id.slice(0, 8)}.jpg`), { idempotent: true });
        await MediaLibrary.saveToLibraryAsync(f.uri);
        n++;
      }
      onMsg(`카드 ${n}장을 사진 보관함에 저장했어요`);
    } catch (e) {
      reportError("card.save", String((e as Error)?.message ?? e), { feature: "card", recordId: rec.id });
      onMsg(n ? `카드 ${n}장까지 저장하고 멈췄어요. 다시 시도해 주세요` : "카드를 저장하지 못했어요. 다시 시도해 주세요", "error");
    } finally {
      setBusy("");
    }
  }

  const shown = mode === "server" && server && server.id === rec.id ? server.cards : null;

  async function save() {
    if (shown) return saveServer(shown);
    if (drawsCards) {
      for (const im of imgs || []) {
        const a = document.createElement("a");
        a.href = im.uri; a.download = im.name; a.click();
        await new Promise((r) => setTimeout(r, 250));
      }
      return onMsg(`카드 ${imgs?.length || 0}장을 저장했어요`);
    }
    const perm = await MediaLibrary.requestPermissionsAsync(true, ["photo"]);   // S15P31E109-686: photos only; audio is not declared
    if (!perm.granted) return onMsg("사진 보관함 저장을 허용해 주세요", "error");
    setBusy("카드를 사진 보관함에 저장하는 중…");
    let n = 0;
    try {
      for (const v of refs.current) {
        if (!v) continue;
        const uri = await captureRef(v as Parameters<typeof captureRef>[0], { format: "jpg", quality: 0.92, width: 1080, height: 1350 });
        await MediaLibrary.saveToLibraryAsync(uri);
        n++;
      }
      onMsg(`카드 ${n}장을 사진 보관함에 저장했어요`);
    } catch (e) {
      reportError("card.save", String((e as Error)?.message ?? e), { feature: "card", recordId: rec.id });
      onMsg(n ? `카드 ${n}장까지 저장하고 멈췄어요. 다시 시도해 주세요` : "카드를 저장하지 못했어요. 다시 시도해 주세요", "error");
    } finally {
      setBusy("");
    }
  }

  // phone cards (the web draws the same cards on a canvas)
  const slides = set.cards.map((card, i) => <CardView key={`${tone}-${card.kind}-${i}`} card={card} skin={set.skin} photo={last} thumbs={rec.steps.map((x) => x.thumb)} />);
  const count = shown ? shown.count : drawsCards ? imgs?.length || 0 : slides.length;

  return (
    <View style={{ gap: 10 }}>
      <HScroll gap={10}>
        {shown
          ? shown.cards.map((c, i) => <Image key={c.media_id} source={{ uri: c.url }} style={[st.card, st.round]} cachePolicy={keepIn(c.url)} accessibilityLabel={`카드 ${i + 1}`} />)
          : mode === "wait"
            ? [<View key="wait" style={[st.card, st.round, st.wait]}><Text style={s.small}>서버에서 카드를 그리는 중…</Text></View>]
            : drawsCards
              ? (imgs || []).map((im) => <Image key={im.uri} source={{ uri: im.uri }} style={[st.card, st.round]} cachePolicy={keepIn(im.uri)} accessibilityLabel={im.name} />)
              : slides.map((el, i) => <View key={`${tone}-${i}`} style={st.round}><View ref={(r) => { refs.current[i] = r; }} collapsable={false}>{el}</View></View>)}
      </HScroll>
      <Text style={s.small}>{busy || (shown ? cardsNote(shown) : `${count}장 · 옆으로 넘겨 보세요 · 1080×1350`)}</Text>
      {mode === "local" && note ? <Text style={s.small}>{note}</Text> : null}
      <Button title="카드 이미지 저장" icon="download-outline" disabled={!!busy || mode === "wait" || (!shown && drawsCards && !imgs?.length)} onPress={save} />
    </View>
  );
}

const st = StyleSheet.create({
  // square corners so the saved 1080×1350 image has none; the rounded look comes from the wrapper below
  card: { width: CW, aspectRatio: 4 / 5, overflow: "hidden" },
  round: { borderRadius: 14, overflow: "hidden" },
  wait: { backgroundColor: C.sunk, alignItems: "center", justifyContent: "center" },
});
