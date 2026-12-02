"""Pod 안에서 학습 자료를 섞는다(모델 호출 없음).
- 글 예제: text_examples.json(Sonnet 묶기 65 + 한국어 65, make_text_examples.py가 만듦)
- 판독 복습 예제: 793 학습 자료(ab123 examples.json, sha256 c613f752…, 780개)에서 시드 20261116으로 READ_N개를 고른다.
  793이 이미 배운 예제를 다시 보여 판독을 잊지 않게 하는 용도다. 평가 23편과 겹치지 않는 것은 793 PREREG에서 확인됐다.
python build_mix.py <ab123 폴더(examples.json, sheets/)> <text_examples.json> <출력 폴더> <READ_N>
출력 폴더에는 examples.json만 쓴다. 사진은 ab123 폴더의 sheets/를 그대로 가리키도록 출력 폴더에 sheets 링크를 만든다.
"""
import hashlib, json, os, pathlib, random, sys


def main():
    ab, txt, out, n = pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2]), pathlib.Path(sys.argv[3]), int(sys.argv[4])
    raw = (ab / "examples.json").read_bytes()
    assert hashlib.sha256(raw).hexdigest() == "c613f752657b4f196b488ed537bef955362c0a28fee1fc6e3105dd7f045f49da"
    E = json.loads(raw)
    T = json.loads(txt.read_text(encoding="utf-8"))
    pick = random.Random(20261116).sample(range(len(E["examples"])), n)
    read = [dict(E["examples"][i], kind="read") for i in sorted(pick)]
    W = read + T["examples"]
    out.mkdir(parents=True, exist_ok=True)
    if not (out / "sheets").exists():
        os.symlink(ab / "sheets", out / "sheets")
    body = dict(epochs=E["epochs"], examples=W, n_examples=len(W), read_examples=len(read), read_ids=[w.get("id") for w in read],
                recipe_examples=T["recipe_examples"], ko_examples=T["ko_examples"], source_ab123_sha256="c613f752657b…", text_source=T["source"])
    s = json.dumps(body, ensure_ascii=False, indent=1)
    (out / "examples.json").write_text(s, encoding="utf-8")
    print("read", len(read), "recipe", T["recipe_examples"], "ko", T["ko_examples"], "total", len(W), "sha256", hashlib.sha256(s.encode()).hexdigest())


if __name__ == "__main__":
    main()
