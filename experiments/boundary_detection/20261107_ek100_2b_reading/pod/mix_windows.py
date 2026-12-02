"""6사이클 학습 창 섞기: EK100 Luna 창(train_ek_luna.json) + 435 day9 AI100 Luna 창(같은 형식). → train_mix.json"""
import json, sys
ek = json.load(open(sys.argv[1], encoding="utf-8"))["windows"]
ai = json.load(open(sys.argv[2], encoding="utf-8"))["windows"]
json.dump(dict(windows=ek + ai, parts=dict(ek=len(ek), ai100=len(ai))), open(sys.argv[3], "w", encoding="utf-8"), ensure_ascii=False)
print("ek", len(ek), "ai100", len(ai))
