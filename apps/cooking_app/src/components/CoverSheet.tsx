// 표지 사진 고르기 (S15P31E109-389, 진미리: "사진 바꾸기" only stepped to the next step photo, so it looked like the colour
// changed rather than a choice). A bottom sheet shows every step photo to pick from, plus the phone's own album for a
// photo of the finished dish. The chosen one is ringed; picking closes the sheet.
import * as ImagePicker from "expo-image-picker";
import { Pressable, ScrollView, StyleSheet, Text, useWindowDimensions, View } from "react-native";
import { Image } from "expo-image";
import { keepIn } from "./Photo";
import { FloatSheet, SHEET_SIDE } from "./FloatSheet";
import { C, s } from "../lib/theme";
import type { Step } from "../lib/types";
import { Icon, toast } from "./ui";

export function CoverSheet({ open, steps, cover, photo, onPick, onClose }: {
  open: boolean; steps: Step[]; cover?: number; photo?: string;
  // step index, or a picked album photo uri
  onPick: (choice: { step: number } | { uri: string }) => void; onClose: () => void;
}) {
  // S15P31E109-983 후속 (0.4.16 폰 확인): in the floating card a tile sized by "31.5%" + aspectRatio drew only its first row; the rows below
  // collapsed to their borders while the scroll area kept their full height. The tile now gets its size in pixels from the card's width.
  const { width: winW } = useWindowDimensions();
  const tileW = Math.floor((Math.min(winW - SHEET_SIDE * 2, 520) - 40 - 16) / 3);
  const tile = { width: tileW, height: Math.round((tileW * 3) / 4) };
  const shots = steps.map((x, k) => ({ k, thumb: x.thumb, label: x.label })).filter((x) => x.thumb);
  const current = photo ? -1 : cover ?? shots.at(-1)?.k;
  async function album() {
    let r: ImagePicker.ImagePickerResult;
    try { r = await ImagePicker.launchImageLibraryAsync({ mediaTypes: ["images"], quality: 0.9 }); }
    catch { return toast("사진 파일만 고를 수 있어요", { sub: "JPG·PNG 같은 요리 사진을 골라 주세요.", tone: "error" }); }
    if (r.canceled || !r.assets[0]) return;
    // -390: a video or other file picked through "all files" is not a cover photo
    if (r.assets[0].type && r.assets[0].type !== "image") return toast("사진 파일만 고를 수 있어요", { sub: "JPG·PNG 같은 요리 사진을 골라 주세요.", tone: "error" });
    onPick({ uri: r.assets[0].uri });
  }
  return (
    // S15P31E109-983 후속: the dim fades in place and only the floating card rises (FloatSheet); -510: the card keeps above the navigation bar
    <FloatSheet open={open} onClose={onClose}>
        <View style={st.sheet}>
          <View style={st.handle} />
          <View style={[s.row, { justifyContent: "space-between" }]}>
            <Text style={s.h2}>표지 사진 고르기</Text>
            <Pressable onPress={onClose} accessibilityRole="button" accessibilityLabel="닫기" hitSlop={8} style={({ pressed }) => [st.close, pressed && s.pressed]}><Icon name="close" size={22} /></Pressable>
          </View>
          <ScrollView style={{ maxHeight: 420 }} contentContainerStyle={st.grid}>
            <Pressable onPress={album} accessibilityRole="button" accessibilityLabel="앨범에서 사진 고르기"
              style={({ pressed }) => [st.tile, tile, st.albumTile, photo && st.on, pressed && s.pressedCard]}>
              {/* S15P31E109-888: cover, written out (QA 11/16: the chosen cover photo looked squashed): the photo fills the tile cut at its middle, its shape is kept */}
              {photo ? <Image source={{ uri: photo }} style={StyleSheet.absoluteFill} contentFit="cover" cachePolicy={keepIn(photo)} /> : null}
              <View style={[st.albumInner, photo && st.albumOnPhoto]}>
                <Icon name="images-outline" size={22} color={photo ? "#fff" : C.brandInk} />
                <Text style={[st.albumText, photo && { color: "#fff" }]}>{photo ? "다른 사진 고르기" : "앨범에서 고르기"}</Text>
              </View>
            </Pressable>
            {shots.map((x) => (
              <Pressable key={x.k} onPress={() => onPick({ step: x.k })} accessibilityRole="radio" accessibilityState={{ selected: current === x.k }}
                aria-selected={current === x.k} accessibilityLabel={`${x.k + 1}단계 ${x.label} 사진`}
                style={({ pressed }) => [st.tile, tile, current === x.k && st.on, pressed && s.pressedCard]}>
                <Image source={{ uri: x.thumb }} style={StyleSheet.absoluteFill} contentFit="cover" cachePolicy={keepIn(x.thumb)} />
                <Text style={st.stepTag} numberOfLines={1}>{x.k + 1}단계</Text>
                {current === x.k ? <View style={st.check}><Icon name="checkmark" size={14} color="#fff" /></View> : null}
              </Pressable>
            ))}
          </ScrollView>
          <Text style={s.small}>고른 사진은 레시피 카드와 내 요리 달력, SNS 표지에 쓰여요.</Text>
        </View>
    </FloatSheet>
  );
}

const st = StyleSheet.create({
  sheet: { padding: 20, paddingTop: 16, gap: 14 },
  handle: { alignSelf: "center", width: 40, height: 4, borderRadius: 2, backgroundColor: C.line, marginTop: -8 },
  close: { width: 44, height: 44, alignItems: "center", justifyContent: "center", marginRight: -10 },
  grid: { flexDirection: "row", flexWrap: "wrap", gap: 8 },
  // three across; the chosen one gets a 3px orange ring and a check
  tile: { borderRadius: 10, overflow: "hidden", backgroundColor: C.sunk, borderWidth: 3, borderColor: "transparent" },
  on: { borderColor: C.brand },
  albumTile: { backgroundColor: C.brandSoft, alignItems: "center", justifyContent: "center" },
  albumInner: { alignItems: "center", gap: 4 },
  albumOnPhoto: { backgroundColor: "rgba(0,0,0,0.45)", position: "absolute", left: 0, right: 0, top: 0, bottom: 0, justifyContent: "center" },
  albumText: { fontSize: 12, fontWeight: "700", color: C.brandInk },
  stepTag: { position: "absolute", left: 4, bottom: 4, fontSize: 11, fontWeight: "700", color: "#fff", backgroundColor: "rgba(0,0,0,0.55)", borderRadius: 6, paddingHorizontal: 5, overflow: "hidden" },
  check: { position: "absolute", right: 4, top: 4, width: 22, height: 22, borderRadius: 11, backgroundColor: C.brand, alignItems: "center", justifyContent: "center" },
});
