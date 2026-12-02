"""Render all-video reference/selected-frame diagnostics without relabeling."""
import io
import json
import subprocess
import time
from PIL import Image,ImageDraw,ImageFont
import imageio_ffmpeg
from run import HERE,ROOT,sha,dump


def main():
    out=HERE/'runs/20261020_visual_cases41_v2'
    if out.exists():raise RuntimeError('Output exists')
    out.mkdir(parents=True)
    source=HERE/'runs/20261020_full41_mobile_v2/fusion_tcn.json'
    while not source.exists():time.sleep(5)
    results=json.loads(source.read_text(encoding='utf-8'))
    cohort=json.loads((HERE/'runs/20261020_cohort_audit_v2/cohort.json').read_text(encoding='utf-8'))
    videos={v['id']:v for v in cohort['videos']}
    rows=sorted([r for r in results['per_video'] if r['budget_fps']==.25],key=lambda r:r['id'])
    assert len(rows)==41
    font_path=next(ROOT.parent.rglob('Pretendard-Regular.otf'))
    title=ImageFont.truetype(str(font_path),22);font=ImageFont.truetype(str(font_path),17)
    ffmpeg=imageio_ffmpeg.get_ffmpeg_exe();manifest=[]
    for start in range(0,len(rows),9):
        page_rows=rows[start:start+9];canvas=Image.new('RGB',(1100,85+len(page_rows)*185),(10,12,13));draw=ImageDraw.Draw(canvas)
        draw.text((20,16),f'41편 전체 사례 점검 · 소형 결합 TCN · 0.25fps 예산 · {start+1}–{start+len(page_rows)}',font=title,fill='#eff5f3')
        draw.text((20,48),'사람 참조 주변 2장 / 실제 S2 선택 전후 2장 · 보이는 차이가 의미적 정답을 보증하지는 않음',font=font,fill='#a8b2b5')
        for rownum,row in enumerate(page_rows):
            v=videos[row['id']];ref=row['references'][0];misses=[i for i,h in enumerate(ref['hits']) if not h]
            index=misses[len(misses)//2] if misses else len(ref['hits'])//2
            boundary=ref['boundaries'][index];hit=ref['hits'][index];selected=row['selected_times']
            left=[t for t in selected if t<boundary];right=[t for t in selected if t>=boundary]
            before=left[-1] if left else None;after=right[0] if right else None
            times=[max(0,boundary-.5),min(v['duration_s']-.05,boundary+.5),before,after]
            y=85+rownum*185
            color='#a0d9c8' if hit else '#ffb292'
            draw.text((20,y),f'{row["id"]}  참조 {boundary:.3f}s  {"포착" if hit else "미포착"}  영상 A={row["macro_reference_rate"]:.1%}',font=font,fill=color)
            for col,(label,t) in enumerate(zip(['참조 직전','참조 직후','선택 이전','선택 이후'],times)):
                x=20+col*270
                if t is not None:
                    command=[ffmpeg,'-v','error','-threads','1','-ss',str(t),'-i',str(ROOT/v['cache_path']),'-an','-frames:v','1','-vf',
                             'scale=248:136:force_original_aspect_ratio=decrease,pad=248:136:(ow-iw)/2:(oh-ih)/2','-f','image2pipe','-vcodec','png','-']
                    proc=subprocess.run(command,capture_output=True)
                    if proc.returncode or not proc.stdout:raise RuntimeError('Frame read failed '+row['id'])
                    frame=Image.open(io.BytesIO(proc.stdout)).convert('RGB');canvas.paste(frame,(x,y+26))
                    stamp=f'{label}  {t:.3f}s'
                else:stamp=label+' 없음'
                draw.text((x,y+163),stamp,font=font,fill='#bbc3c5')
            manifest.append(dict(id=row['id'],source_oid=v['oid'],reference_path=ref['path'],boundary=boundary,hit=hit,
                                 reference_context_times=times[:2],selected_before=before,selected_after=after,
                                 selected_gap=None if before is None or after is None else after-before))
        target=out/f'cases_{start//9+1:02d}.png';canvas.save(target)
        print(json.dumps(dict(page=target.name,videos=len(page_rows))),flush=True)
    dump(out/'manifest.json',dict(jira='S15P31E109-91',source_sha256=sha(__file__),source_predictions_sha256=sha(source),
                                  source_font_sha256=sha(font_path),videos=41,cases=manifest,source_labels_modified=False,new_human_review=False,paid_calls=0))


if __name__=='__main__':main()
