// 떠 있는 바텀시트의 공용 틀 (S15P31E109-983 후속, 장효준 2026-11-22: "올라가면서 그 어두운게 따라 올라가면 어떻게해 도착했을때 자연스럽게 남은 배경이
// 어두워져야지 그리고 그 모달창 좌 우 여백을 좀 주자 힌트는 다른 앱으로를 눌러보면 알 수 있어").
// 예전 Sheet·CoverSheet·PickSheet 는 Modal 자체의 slide 등장(transparent)이라 반투명 배경까지 통째로 미끄러져 올라왔다. 이제는 ConfirmSheet 와
// 안드로이드 공유 시트처럼: ① 배경 어둠은 화면 전체에 고정, 불투명도만 0→1(닫을 때 반대) ② 시트만 아래에서 translateY 로 올라옴 ③ 시트는 좌우·아래를
// 띄운 카드(네 모서리 둥글게, 아래는 안전 영역 포함), 펼친 화면에서는 본문 열 폭(520)까지만 넓어지고 가운데 ④ 배경 탭·뒤로 가기로 닫힘.
// 닫힐 때는 애니메이션이 끝난 뒤에 Modal 을 내린다(open 이 false 가 되어도 잠깐 남아 있다). '동작 줄이기'를 켠 사람에게는 움직임 없이 바로 보인다.
import { useEffect, useRef, useState, type ReactNode } from "react";
import { AccessibilityInfo, Animated, Easing, Modal, Platform, Pressable, StyleSheet, View, type StyleProp, type ViewStyle } from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";
import { C } from "../lib/theme";
import { KeyboardAvoiding } from "./KeyboardSafe";

const native = Platform.OS !== "web";
/** 시트 카드의 좌우·아래 여백(접은 화면). 펼친 화면은 maxWidth 로 가운데에 모인다 */
export const SHEET_SIDE = 12;

export function FloatSheet({ open, onClose, children, keyboard, style }: {
  open: boolean; onClose: () => void; children: ReactNode;
  /** 입력칸이 있는 시트: 키보드가 올라오면 시트도 따라 올라간다 */
  keyboard?: boolean;
  style?: StyleProp<ViewStyle>;
}) {
  const insets = useSafeAreaInsets();
  const [shown, setShown] = useState(open);
  const v = useRef(new Animated.Value(0)).current;   // 0 = 어둠 없음·시트는 화면 밖, 1 = 어둠 다 짙음·시트 제자리
  const still = useRef(false);

  useEffect(() => {
    let alive = true;
    if (open) {
      setShown(true);
      AccessibilityInfo.isReduceMotionEnabled().catch(() => false).then((reduce) => {
        if (!alive) return;
        still.current = reduce;
        if (reduce) { v.setValue(1); return; }
        Animated.parallel([
          Animated.timing(v, { toValue: 1, duration: 260, easing: Easing.out(Easing.cubic), useNativeDriver: native }),
        ]).start();
      });
    } else if (shown) {
      if (still.current) { v.setValue(0); setShown(false); return; }
      // 나갈 때는 들어올 때보다 빠르게: 닫는 사람을 기다리게 하지 않는다
      Animated.timing(v, { toValue: 0, duration: 190, easing: Easing.in(Easing.cubic), useNativeDriver: native }).start(({ finished }) => { if (finished && alive) setShown(false); });
    }
    return () => { alive = false; };
  }, [open]); // eslint-disable-line react-hooks/exhaustive-deps

  if (!shown) return null;
  const rise = v.interpolate({ inputRange: [0, 1], outputRange: [480, 0] });
  const card = (
    <Animated.View accessibilityViewIsModal style={[st.card, { marginBottom: Math.max(insets.bottom, 10) + 4, transform: [{ translateY: rise }] }, style]}>
      {children}
    </Animated.View>
  );
  return (
    <Modal visible transparent animationType="none" statusBarTranslucent onRequestClose={onClose}>
      {/* 어둠: 화면 전체에 고정, 불투명도만 바뀐다(시트와 같이 움직이지 않는다) */}
      <Animated.View style={[st.dim, { opacity: v }]}>
        <Pressable style={StyleSheet.absoluteFill} onPress={onClose} accessibilityRole="button" accessibilityLabel="닫기" />
      </Animated.View>
      {keyboard
        ? <KeyboardAvoiding style={st.wrap} pointerEvents="box-none">{card}</KeyboardAvoiding>
        : <View style={st.wrap} pointerEvents="box-none">{card}</View>}
    </Modal>
  );
}

const st = StyleSheet.create({
  dim: { position: "absolute", top: 0, right: 0, bottom: 0, left: 0, backgroundColor: "rgba(43,29,20,0.38)" },
  wrap: { flex: 1, justifyContent: "flex-end", alignItems: "center", paddingHorizontal: SHEET_SIDE },
  card: {
    width: "100%", maxWidth: 520, maxHeight: "88%", backgroundColor: C.card, borderRadius: 24, overflow: "hidden",
    shadowColor: "#2b1d14", shadowOpacity: 0.16, shadowRadius: 24, shadowOffset: { width: 0, height: 8 }, elevation: 12,
  },
});
