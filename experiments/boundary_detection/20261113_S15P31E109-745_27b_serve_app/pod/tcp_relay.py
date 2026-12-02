"""포드 안 TCP 중계: 0.0.0.0:<듣는 포트> → <대상 주소>:<대상 포트>. 내용은 보지도 바꾸지도 않는다.
Runpod HTTP 프록시(https://<포드>-8000.proxy.runpod.net)는 응답을 100초에 끊는데, 27B 판독 호출은 최대 120초(731 기록) 걸린다.
그래서 8001/tcp를 공개 IP로 열고 이 중계로 vLLM(8000)에 바로 잇는다. 인증은 vLLM의 API 키가 그대로 맡는다.
python tcp_relay.py 8001 127.0.0.1 8000
"""
import asyncio, sys


async def pipe(r, w):
    try:
        while True:
            b = await r.read(65536)
            if not b:
                break
            w.write(b); await w.drain()
    except Exception:
        pass
    finally:
        try:
            w.close()
        except Exception:
            pass


async def main(lport, host, port):
    async def handle(cr, cw):
        try:
            ur, uw = await asyncio.open_connection(host, port)
        except Exception:
            cw.close(); return
        await asyncio.gather(pipe(cr, uw), pipe(ur, cw))
    srv = await asyncio.start_server(handle, "0.0.0.0", lport)
    async with srv:
        await srv.serve_forever()


if __name__ == "__main__":
    asyncio.run(main(int(sys.argv[1]), sys.argv[2], int(sys.argv[3])))
