# Nginx 요청 사항 — request-service 업로드 API (진미리님께)

관련 작업: S15P31E109-289 · 요청자: request-service·DB 담당(장효준)

Nginx와 CI는 진미리님 담당이라, 이 문서는 **요청 사항만** 적습니다. 서버 설정은 이 작업에서 바꾸지 않았습니다. 아래 설정 조각은 의도를 보여 주는 예시이고, 실제 파일 구조·이름은 진미리님 방식에 맞춰 주세요.

## 무엇을 열어야 하나요?

request-service가 k15e109에서 `127.0.0.1:8000`으로 뜹니다(외부 포트 아님). 앱은 같은 주소(`https://k15e109.p.ssafy.io`) 아래에서 부르므로 CORS 설정은 필요 없습니다.

| 경로 | 전달 | 요청 |
|---|---|---|
| `/api/v1/` | `http://127.0.0.1:8000` (경로 그대로) | 열어 주세요 |
| `/api/healthz` | 같은 곳 | 외부 공개는 선택입니다. 서버 안 `curl`로도 확인할 수 있습니다 |
| `/internal/`, `/ops/` | — | **전달하지 말아 주세요.** 서비스도 403으로 막지만, 바깥에서 닿지 않게 한 겹 더 막습니다 |
| `/api/app/…`, `/api/auth/…` | app-service·로그인 서비스 | `/api/v1/`과 겹치지 않는지만 확인 부탁드립니다(더 긴 prefix가 우선) |

`apps/cooking_app/deploy/nginx-cooking-app.conf`의 주석에 "/api/ (already proxied)"라고 되어 있습니다. 지금 `/api/`가 어디로 가는지 알려 주시면, 그 설정과 겹치지 않게 맞추겠습니다.

## 본문 크기: 조각이 16MiB입니다

| 경로 | 한 요청 본문 최대 | 요청 값 |
|---|---|---|
| `PUT /api/v1/uploads/{id}/parts/{n}` | 16,777,216바이트(16MiB) 조각 하나 | `client_max_body_size 17m` 이상 |
| `POST /api/v1/inputs` (기존 한 파일 업로드) | multipart 33MB까지 | 이 경로도 쓰면 `34m` |
| 그 밖의 `/api/v1/` | JSON 몇 KB | 기본값(1m)으로 충분 |

Nginx 기본값 1m이면 조각 PUT은 413으로 막힙니다. 두 업로드 경로를 위해 `/api/v1/` 전체를 34m으로 해도 되고, 업로드 경로만 따로 키워도 됩니다.

## 전달 방식과 타임아웃

- `proxy_request_buffering off;` — 조각을 Nginx 임시 파일에 한 번 더 쓰지 않고 바로 서비스로 흘려보냅니다. 서비스가 받으면서 크기·sha256을 확인하고 디스크에 씁니다.
- `client_body_timeout 60s;` — 모바일에서 16MiB를 보내는 중 60초 동안 아무것도 안 오면 끊습니다. 끊긴 조각은 서버에 기록되지 않고 앱이 그 번호만 다시 보냅니다.
- `proxy_read_timeout 120s;`, `proxy_send_timeout 120s;` — 확정(finalize)은 조각 해시를 모두 다시 계산하고 ffprobe를 돌립니다(서비스 안의 ffprobe 시간 상한 10초). 실제 128.8MB 영상의 finalize가 이 PC loopback에서 0.58초였으므로 여유 있게 잡은 값이고, 서버에서 잰 값은 아닙니다.
- 헤더 `Authorization`과 `X-Part-Sha256`이 그대로 전달돼야 합니다(Nginx 기본 동작으로 전달됨. 밑줄이 없는 이름이라 `underscores_in_headers`도 필요 없음).

```nginx
# 예시: 443 server 블록 안
location /api/v1/ {
    proxy_pass http://127.0.0.1:8000;
    proxy_http_version 1.1;
    proxy_set_header Host $host;
    proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
    proxy_set_header X-Forwarded-Proto $scheme;
    client_max_body_size 34m;
    client_body_timeout 60s;
    proxy_request_buffering off;
    proxy_read_timeout 120s;
    proxy_send_timeout 120s;
}
location /internal/ { return 404; }
location /ops/ { return 404; }
```

## 확인 방법 (설정 후)

```sh
sudo nginx -t && sudo systemctl reload nginx
curl -s -o /dev/null -w '%{http_code}\n' https://k15e109.p.ssafy.io/api/v1/capabilities     # 401(토큰 없음) — 서비스까지 닿았다는 뜻
curl -s -o /dev/null -w '%{http_code}\n' https://k15e109.p.ssafy.io/internal/v1/requests/next # 404
# 16MiB 본문이 Nginx에서 413으로 막히지 않는지(토큰이 없으니 서비스가 401을 돌려주면 통과):
head -c 16777216 /dev/zero > /tmp/part.bin
curl -s -o /dev/null -w '%{http_code}\n' -X PUT -H 'Content-Type: application/octet-stream' --data-binary @/tmp/part.bin https://k15e109.p.ssafy.io/api/v1/uploads/00000000-0000-0000-0000-000000000000/parts/0
```

마지막 명령이 413이면 Nginx 본문 크기 제한이 남아 있는 것이고, 401이면 통과입니다.
