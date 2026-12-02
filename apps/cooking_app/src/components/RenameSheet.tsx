// Renaming a record (S15P31E109-434, 진미리): the dish name was fixed after the analyze screen, so a record saved as
// "오늘의 요리" stayed that way. Opened from the card title and from a row's menu in 내 요리 (기록장 until S15P31E109-892).
import { type ElementRef, useEffect, useRef, useState } from "react";
import { Text, TextInput } from "react-native";
import { useApp } from "../lib/state";
import { C, s } from "../lib/theme";
import type { Rec } from "../lib/types";
import { Sheet } from "./Sheet";
import { Button, toast } from "./ui";

export const DISH_MAX = 30;

export function RenameSheet({ rec, open, onClose }: { rec: Rec | null | undefined; open: boolean; onClose: () => void }) {
  const { updateRecord, syncToService } = useApp();
  const [name, setName] = useState("");
  const input = useRef<ElementRef<typeof TextInput>>(null);
  // the box starts empty with the current name as its placeholder, so typing is the new name (selecting the old text
  // inside a web Modal was unreliable). autoFocus does not reach an input inside a Modal on the web, so focus it here.
  useEffect(() => {
    if (!open || !rec) return;
    setName("");
    const t = setTimeout(() => input.current?.focus(), 300);
    return () => clearTimeout(t);
  }, [open, rec]);
  const next = name.trim();
  async function save() {
    if (!rec || !next || next === rec.dish) return onClose();
    await updateRecord(rec.id, { dish: next });
    // the team app service keeps the dish name too (an upsert, so no second set of points)
    if (!rec.sample) syncToService(rec.id).catch(() => {});
    toast("이름을 바꿨어요");
    onClose();
  }
  return (
    <Sheet open={open} title="이름 바꾸기" onClose={onClose}>
      <TextInput ref={input} style={s.input} value={name} onChangeText={setName} maxLength={DISH_MAX} placeholder={rec?.dish || "요리 이름 (예: 김치볶음밥)"}
        placeholderTextColor={C.hint} returnKeyType="done" onSubmitEditing={save} accessibilityLabel="요리 이름" />
      <Text style={s.small}>{next ? `${next.length}/${DISH_MAX}자 · 내 요리 검색에 이 이름이 쓰여요` : `지금 이름: ${rec?.dish ?? ""}`}</Text>
      <Button title="저장" onPress={save} disabled={!next || next === rec?.dish} />
    </Sheet>
  );
}
