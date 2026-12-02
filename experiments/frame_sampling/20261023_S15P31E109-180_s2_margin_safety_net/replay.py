"""실제 판독 재생: 1fps 판독 기록에서 고른 시각의 판독을 꺼내는 판독 함수.

select.py는 판독 함수 read(t) -> label_norm 또는 None(실패)만 알면 된다.
오라클은 common.oracle_reader, 실제 판독은 이 파일의 gemini_reader를 넘긴다.
"""
from pathlib import Path

from common import HERE, label_norm, read_csv


def load_reads(video_id, reads_dir=None):
    """{t_s(int): row}. 같은 시각이 여러 번 있으면 마지막 행을 쓴다."""
    reads_dir = Path(reads_dir or HERE / 'reads' / 'gemini_1fps')
    path = reads_dir / f'{video_id}.csv'
    if not path.is_file():
        raise FileNotFoundError(f'판독 기록 없음: {path}')
    out = {}
    for r in read_csv(path):
        out[int(round(float(r['t_s'])))] = r
    return out


def gemini_reader(video_id, reads_dir=None):
    rows = load_reads(video_id, reads_dir)

    def read(t):
        r = rows.get(int(t))
        if r is None or r.get('status') != 'ok':
            return None
        return r.get('label_norm') or label_norm(r.get('label'))
    read.rows = rows
    return read


def tokens(rows, times):
    """고른 시각들의 기록 토큰 합. 기록이 없으면 None(미측정)."""
    total, seen = 0, False
    for t in times:
        r = rows.get(int(t))
        if not r:
            continue
        for k in ('prompt_tokens', 'output_tokens'):
            if r.get(k) not in (None, ''):
                total += int(float(r[k]))
                seen = True
    return total if seen else None
