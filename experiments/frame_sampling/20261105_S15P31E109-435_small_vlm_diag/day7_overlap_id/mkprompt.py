"""B2 지시문 만들기: day5 B 지시문의 id 줄에 번호 규칙 한 문장만 더한다."""
import pathlib
HERE = pathlib.Path(__file__).resolve().parent
b = (HERE.parent / "day5_prompt/prompt_read_B.txt").read_text(encoding="utf-8")
old = '- "id": the image id.'
assert b.count(old) == 1
new = old + ' Ids start at 1 and follow the list above: the row for "Image 1" has "id": 1, "Image 2" has "id": 2, and so on. Never use 0.'
(HERE / "prompt_read_B2.txt").write_text(b.replace(old, new), encoding="utf-8", newline="\n")
