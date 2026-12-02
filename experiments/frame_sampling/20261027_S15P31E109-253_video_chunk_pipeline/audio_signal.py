"""오디오 신호 처리 (임베딩·모델 호출 없음). 원본 오디오를 16kHz 모노로 뽑아 10Hz 특징을 만든다.

  python audio_signal.py            # 16편 특징 계산 + 정답 사건 시작 주변 반응 점검

특징 (10Hz, 프레임 0.1초):
  rms      전체 에너지(dB)
  flux     스펙트럼 양의 변화량(onset 세기), 로그 멜 대역
  hiband   3~8kHz 에너지 비율(dB) — 기름에 재료가 닿을 때의 지글거림
결과 캐시: tmp/video_chunk_pipeline/<video_id>/audio_10hz.npz
"""
import subprocess
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from run import CACHE, C, ROOT  # noqa: E402

SR, HOP = 16000, 1600  # 10Hz


def load_audio(video):
    import imageio_ffmpeg
    p = subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), '-v', 'error', '-i', str(ROOT / video['path']), '-vn', '-ac', '1', '-ar', str(SR),
                        '-f', 's16le', '-'], capture_output=True)
    if p.returncode != 0 or not p.stdout:
        return None
    return np.frombuffer(p.stdout, dtype=np.int16).astype(np.float32) / 32768.0


def features(video):
    out = CACHE / video['video_id'] / 'audio_10hz.npz'
    if out.exists():
        z = np.load(out)
        return {k: z[k] for k in z.files} if z.files else None
    out.parent.mkdir(parents=True, exist_ok=True)
    x = load_audio(video)
    if x is None or np.abs(x).max() < 1e-4:
        np.savez(out)
        return None
    n = len(x) // HOP
    win = np.hanning(2048).astype(np.float32)
    pad = np.pad(x, (1024, 1024 + 2048))
    frames = np.stack([pad[i * HOP:i * HOP + 2048] * win for i in range(n)])
    spec = np.abs(np.fft.rfft(frames, axis=1)) ** 2
    freqs = np.fft.rfftfreq(2048, 1 / SR)
    # 로그 간격 32대역
    edges = np.geomspace(60, 7900, 33)
    bands = np.stack([spec[:, (freqs >= a) & (freqs < b)].sum(axis=1) for a, b in zip(edges, edges[1:])], axis=1)
    logb = np.log10(bands + 1e-10)
    flux = np.concatenate([[0], np.maximum(np.diff(logb, axis=0), 0).sum(axis=1)])
    rms = 10 * np.log10(spec.sum(axis=1) + 1e-10)
    hi = spec[:, (freqs >= 3000) & (freqs < 8000)].sum(axis=1)
    hiband = 10 * np.log10(hi / (spec.sum(axis=1) + 1e-10) + 1e-10)
    f = dict(rms=rms.astype(np.float32), flux=flux.astype(np.float32), hiband=hiband.astype(np.float32),
             hi_db=(10 * np.log10(hi + 1e-10)).astype(np.float32))
    np.savez(out, **f)
    return f


def check():
    """정답 사건 시작(U2) 주변 반응: 시작 전 3초 대비 시작 후 3초의 평균 차이와 flux 봉우리 비율을, 무작위 시각과 비교."""
    from unify import bounds
    rng = np.random.default_rng(0)
    res = {k: ([], []) for k in ('hi_db_step', 'rms_step', 'flux_peak')}
    for v in C.load_videos():
        f = features(v)
        if f is None:
            print(v['video_id'], '오디오 없음')
            continue
        n = len(f['rms'])
        ev = [g for g in bounds([[s, e, l] for s, e, l in C.gt_segments(v)], 'U2')]
        rnd = rng.uniform(5, n / 10 - 5, size=len(ev) * 5)
        for group, ts in ((0, ev), (1, rnd)):
            for t in ts:
                i = int(t * 10)
                if i < 30 or i > n - 30:
                    continue
                res['hi_db_step'][group].append(f['hi_db'][i:i + 30].mean() - f['hi_db'][i - 30:i].mean())
                res['rms_step'][group].append(f['rms'][i:i + 30].mean() - f['rms'][i - 30:i].mean())
                z = (f['flux'] - np.median(f['flux'])) / (np.percentile(f['flux'], 90) - np.median(f['flux']) + 1e-6)
                res['flux_peak'][group].append(z[i - 20:i + 20].max())
    for k, (a, b) in res.items():
        a, b = np.array(a), np.array(b)
        print(f'{k:11s} 사건 시작 n={len(a)} 평균 {a.mean():+.2f} 중앙 {np.median(a):+.2f} | 무작위 n={len(b)} 평균 {b.mean():+.2f} 중앙 {np.median(b):+.2f}'
              f' | 사건>무작위 확률(AUC) {(a[:, None] > b[None, :]).mean():.3f}')


if __name__ == '__main__':
    check()
