# Nginx 요청: `/api/app/` → app-service (진미리님께)

S15P31E109-305 · app-service는 `127.0.0.1:8010`에서만 열립니다(`server.address=127.0.0.1`).

```nginx
location /api/app/ {
    proxy_pass http://127.0.0.1:8010;          # 경로를 그대로 넘깁니다(/api/app/v1/... 가 서비스 경로)
    proxy_set_header Host $host;
    proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
    proxy_set_header X-Forwarded-Proto $scheme;
    client_max_body_size 1m;                    # JSON만 받습니다(영상은 request-service로)
    proxy_read_timeout 30s;
}
```

- **`X-Owner-Id` 헤더는 지워 주세요**(`proxy_set_header X-Owner-Id "";`). 서비스가 prod-jwt 모드에서는 무시하지만, 실수로 dev-header로 떠도 밖에서 다른 사람 행세를 못 하게 이중으로 막습니다.
- `Authorization` 헤더는 그대로 넘깁니다(로그인 토큰).
- 웹 `/app`과 같은 주소라 CORS 설정은 필요 없습니다. 안드로이드 앱(com.robotable.cooking)은 브라우저가 아니라 CORS와 무관합니다.
- 확인: 서비스가 뜬 뒤 `curl -s -o /dev/null -w '%{http_code}\n' https://k15e109.p.ssafy.io/api/app/v1/me` → **401**(토큰 없음)이면 연결 성공. 502면 서비스가 안 떠 있음.
