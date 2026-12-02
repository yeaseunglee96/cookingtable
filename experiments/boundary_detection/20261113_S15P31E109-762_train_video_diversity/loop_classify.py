"""마디 6-1: 묶음 사진이 만들어지는 대로 classify.py를 되풀이해 부른다. 1회차 분류 호출 상한 492(PREREG 4절)를 결과 파일에서 센 호출 수로 지킨다.
python loop_classify.py <clips.json> <사진 폴더> <결과 폴더> <사진 만들기 로그>
"""
import json, pathlib, subprocess, sys, time
clips, sheets, out = sys.argv[1:4]; out = pathlib.Path(out); CAP = 492
def used():
    n = 0
    for p in out.glob("*.json"):
        d = json.loads(p.read_text(encoding="utf-8"))
        n += d.get("attempt", 0) if "tags" in d else len(d.get("tries", []))
    return n
target = sum(1 for c in json.loads(pathlib.Path(clips).read_text(encoding="utf-8"))["clips"] if c["status"] == "분류 대상")
idle = 0
while True:
    have = len(list(pathlib.Path(sheets).glob("*.jpg"))); done = len(list(out.glob("*.json")))
    left = CAP - used()
    print(time.strftime("%H:%M:%S"), "사진", have, "결과", done, "남은 호출", left, flush=True)
    if left <= 0 or (out / "STOP").exists() or done >= target:
        break
    if have > done:
        subprocess.run([sys.executable, "classify.py", clips, sheets, str(out), "--max-calls", str(left), "--workers", "4"])
    elif have >= target:
        break
    else:
        idle += 1
        if idle > 15:  # 15분 동안 새 사진이 없으면 멈춘다(사진 만들기 실패분은 결과에 적는다)
            break
        time.sleep(60); continue
    idle = 0
print("끝", used())
