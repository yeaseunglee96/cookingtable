// S15P31E109-863 (B안): a closable notice above every web screen that says which device this works best on.
// PC → "휴대폰에서 더 잘 돼요" with a QR code of this page and the Android app link; Android browser → "앱을 설치하면 …".
// iPhone/iPad and the installed app get nothing. It never covers the screen (it sits above it) and, once closed, stays
// closed on that device. Which notice to show is decided in lib/deviceGuide.ts.
import { useMemo, useState } from "react";
import { Platform, Pressable, StyleSheet, Text, useWindowDimensions, View } from "react-native";
import Svg, { Path, Rect } from "react-native-svg";
import { usePathname } from "expo-router";
import { Icon } from "./ui";
import { C, FONT } from "../lib/theme";
import { APK_URL, guideKind, phoneAddress, rememberClosed, showGuide, wasClosed, type GuideKind } from "../lib/deviceGuide";
import { qrMatrix, qrPath } from "../lib/qrcode";
import { useSplitJob } from "../lib/splitJobStore";

const storage = () => { try { return typeof localStorage === "undefined" ? undefined : localStorage; } catch { return undefined; } };
const media = (q: string) => { try { return typeof matchMedia === "function" && matchMedia(q).matches; } catch { return false; } };

function useGuideKind(): GuideKind {
  const { width } = useWindowDimensions();
  if (Platform.OS !== "web" || typeof navigator === "undefined") return null;
  return guideKind({ ua: navigator.userAgent ?? "", maxTouchPoints: navigator.maxTouchPoints ?? 0, finePointer: media("(pointer: fine)"), hover: media("(hover: hover)"), width });
}

// a real <a href> on the web so the APK downloads in the same tab like the recruiting page's link
const linkProps = { href: APK_URL } as object;

export function DeviceGuide() {
  const kind = useGuideKind();
  const [closed, setClosed] = useState<Record<string, boolean>>({});
  // S15P31E109-888: a video is really going up (an automatic split is running); the Android notice is only worth a line then (deviceGuide.showGuide)
  const job = useSplitJob();
  const sending = !!job && !job.end && !job.cancelled && job.mode === "auto";
  if (!kind || !showGuide(kind, sending) || closed[kind] || wasClosed(storage(), kind)) return null;
  const close = () => { rememberClosed(storage(), kind); setClosed((c) => ({ ...c, [kind]: true })); };
  return kind === "pc" ? <PcGuide onClose={close} /> : <AndroidGuide onClose={close} />;
}

function CloseButton({ onClose }: { onClose: () => void }) {
  return (
    <Pressable onPress={onClose} accessibilityRole="button" accessibilityLabel="휴대폰 안내 닫기" testID="device-guide-close"
      style={({ pressed }) => [st.close, pressed && { opacity: 0.6 }]}>
      <Icon name="close" size={24} color={C.ink2} />
    </Pressable>
  );
}

function PcGuide({ onClose }: { onClose: () => void }) {
  const pathname = usePathname(); // re-draws the code when the page changes
  const address = typeof location === "undefined" ? "" : phoneAddress(location.origin, location.pathname);
  const qr = useMemo(() => (address ? qrMatrix(address) : null), [address, pathname]); // eslint-disable-line react-hooks/exhaustive-deps
  return (
    <View style={st.bar} testID="device-guide-pc">
      <View style={st.inner}>
        <View style={{ flex: 1, gap: 6 }}>
          <Text style={st.title}>휴대폰에서 더 잘 돼요</Text>
          <Text style={st.body}>영상 녹화, 화면을 꺼도 계속 올리기, 분석이 끝났다는 알림은 휴대폰에서만 돼요. 오른쪽 QR 코드를 휴대폰 카메라로 찍으면 지금 화면이 휴대폰에서 열려요.</Text>
          <Text style={st.body}>
            <Text {...linkProps} accessibilityRole="link" style={st.link}>Android 앱 받기</Text>
            <Text style={st.note}>{"  ·  아이폰은 사파리에서 그대로 쓰면 돼요"}</Text>
          </Text>
        </View>
        {qr ? (
          <View style={st.qr} accessible accessibilityRole="image" accessibilityLabel="지금 화면을 휴대폰에서 여는 QR 코드">
            <Svg width={112} height={112} viewBox={`0 0 ${qr.length + 8} ${qr.length + 8}`}>
              <Rect x={0} y={0} width={qr.length + 8} height={qr.length + 8} fill="#ffffff" />
              <Path d={qrPath(qr)} fill="#000000" />
            </Svg>
          </View>
        ) : null}
        <CloseButton onClose={onClose} />
      </View>
    </View>
  );
}

function AndroidGuide({ onClose }: { onClose: () => void }) {
  return (
    <View style={st.bar} testID="device-guide-android">
      <View style={[st.inner, { gap: 10 }]}>
        <Text style={[st.body, { flex: 1, color: C.ink }]}>앱을 설치하면 화면을 꺼도 뒤에서 분석되고, 끝나면 알림이 와요.</Text>
        <Text {...linkProps} accessibilityRole="link" style={st.appBtn}>앱 받기</Text>
        <CloseButton onClose={onClose} />
      </View>
    </View>
  );
}

const st = StyleSheet.create({
  bar: { backgroundColor: C.brandSoft, borderBottomWidth: 1, borderBottomColor: C.line },
  inner: { flexDirection: "row", alignItems: "center", gap: 20, paddingVertical: 12, paddingLeft: 20, paddingRight: 8, width: "100%", maxWidth: 1040, alignSelf: "center" },
  title: { fontFamily: FONT.bold, fontSize: 18, color: C.ink, letterSpacing: -0.3 },
  body: { fontFamily: FONT.regular, fontSize: 16, lineHeight: 24, color: C.ink2 },
  link: { fontFamily: FONT.bold, fontSize: 16, color: C.brandInk, textDecorationLine: "underline" },
  note: { fontFamily: FONT.regular, fontSize: 15, color: C.ink3 },
  qr: { backgroundColor: "#ffffff", borderRadius: 10, padding: 4 },
  close: { width: 44, height: 44, alignItems: "center", justifyContent: "center", borderRadius: 22 },
  appBtn: { fontFamily: FONT.bold, fontSize: 16, color: "#ffffff", backgroundColor: C.brand, borderRadius: 10, paddingHorizontal: 16, paddingVertical: 11, overflow: "hidden" },
});
