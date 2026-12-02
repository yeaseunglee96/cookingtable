"""PC 쪽 예산 감시: 이 마디가 만든 Pod 하나만, 정해진 시각이 되면 지운다(Pod 안 감시가 실패해도 상한을 지키기 위해).
python guard.py <pod id> <deadline epoch>
"""
import sys, time, urllib.request, urllib.error, winreg

KEY = winreg.QueryValueEx(winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment"), "RUNPOD_API_KEY")[0]
pid, deadline = sys.argv[1], float(sys.argv[2])
assert pid != "951vod1cvx4yo1", "운영 Pod는 절대 지우지 않는다"


def call(method):
    r = urllib.request.Request(f"https://rest.runpod.io/v1/pods/{pid}", method=method, headers={"Authorization": "Bearer " + KEY, "User-Agent": "pod-guard/1.0"})
    try:
        with urllib.request.urlopen(r, timeout=30) as x:
            return x.status
    except urllib.error.HTTPError as e:
        return e.code
    except Exception as e:
        return type(e).__name__


while time.time() < deadline:
    s = call("GET")
    print(time.strftime("%H:%M:%S"), "GET", s, flush=True)
    if s == 404:
        print("이미 없음, 감시 끝", flush=True); sys.exit(0)
    time.sleep(min(300, max(1, deadline - time.time())))
for i in range(20):
    s = call("DELETE"); print(time.strftime("%H:%M:%S"), "DELETE", s, flush=True)
    if call("GET") == 404:
        print("삭제 확인 404", flush=True); break
    time.sleep(10)
