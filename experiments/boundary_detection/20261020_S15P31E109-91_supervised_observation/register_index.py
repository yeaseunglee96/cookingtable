"""Append this experiment without rewriting existing contributors' CSV rows."""
import csv
import io
from run import ROOT,HERE,dump,sha


def main():
    path=ROOT/'experiments/index.csv'
    before=path.read_bytes()
    rows=list(csv.DictReader(io.StringIO(before.decode('utf-8-sig'))))
    identifier=HERE.name
    if any(r['id']==identifier or r['path']==HERE.relative_to(ROOT).as_posix() for r in rows):
        raise RuntimeError('Already registered; do not duplicate')
    keys=list(rows[0])
    dependencies=[r['id'] for r in rows if r['path'].endswith('20261020_S15P31E109-90_paper_top10')]
    row=dict(id=identifier,kind='experiment',family='boundary_detection',path=HERE.relative_to(ROOT).as_posix(),
             title='검수 체크 전체 S1 차분·벡터 지도 학습과 고유 프레임 예산 A 비교',status='running',
             reference_status='individual_reviewed_flags_personal_not_consensus_development_exposed',
             report_path=(HERE/'README.md').relative_to(ROOT).as_posix(),depends_on=';'.join(dependencies),
             notes='S15P31E109-91; current reviewed=true segments only; 40 videos/41 personal references; common32 separate; uniform-pairs and native DINO RBF exact-frame controls; full run pending')
    text=io.StringIO(newline='');writer=csv.DictWriter(text,fieldnames=keys,lineterminator='\r\n');writer.writerow(row)
    addition=(b'' if before.endswith(b'\n') else b'\r\n')+text.getvalue().encode('utf-8')
    # Recheck the bytes immediately before appending, in addition to the axMap claim.
    if path.read_bytes()!=before:raise RuntimeError('Index changed concurrently')
    with path.open('ab') as f:f.write(addition)
    assert path.read_bytes()[:len(before)]==before
    dump(HERE/'runs/index_registration.json',dict(status='registered_running',id=identifier,previous_rows=len(rows),
                                               previous_sha256=__import__('hashlib').sha256(before).hexdigest(),
                                               resulting_sha256=sha(path),original_rows_byte_preserved=True))
    print('Registered one new row; all previous bytes preserved')


if __name__=='__main__':main()
