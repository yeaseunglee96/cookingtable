"""재료 이름 학습 진입점(다음 마디 1-다-1용). 기존 2B 학습 스크립트 train_ek.py를 그대로 쓰고 입력 만들기만 바꾼다.

train_ek.py와 같은 폴더에 두고 실행한다. 바뀌는 것: 사진은 FRAMES_DIR/896/<클립>/<초:05d>.jpg 1장, 지시문은 창의 prompt, 목표는 창의 answer.
LoRA 설정·학습률 스케줄·묶음·저장 방식은 train_ek.py 그대로다.

python train_ingredient.py --windows train_windows.json --out out/ingr --vision --save-merged --lr 5e-5 --epochs 2
"""
import os, pathlib

import train_ek as T
from PIL import Image

FR = pathlib.Path(os.environ["FRAMES_DIR"])


def build(proc, w, device):
    im = Image.open(FR / str(w["size"]) / w["clip"] / f"{w['ts'][0]:05d}.jpg").convert("RGB")
    user = [{"type": "image", "image": im}, {"type": "text", "text": w["prompt"]}]
    kw = dict(tokenize=True, return_dict=True, return_tensors="pt", enable_thinking=False)
    p = proc.apply_chat_template([{"role": "user", "content": user}], add_generation_prompt=True, **kw)
    f = proc.apply_chat_template([{"role": "user", "content": user}, {"role": "assistant", "content": [{"type": "text", "text": w["answer"]}]}], add_generation_prompt=False, **kw)
    labels = f["input_ids"].clone(); labels[:, :p["input_ids"].shape[1]] = -100
    f = {k: v.to(device) for k, v in f.items()}; f["labels"] = labels.to(device)
    return f, 0, False


T.build = build
if __name__ == "__main__":
    T.main()
