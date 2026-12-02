"""Publish the round evidence locally; research state remains active."""
import importlib.util
from pathlib import Path
import sys

H=Path(__file__).resolve().parent
s=importlib.util.spec_from_file_location('context_round',H/'run.py');m=importlib.util.module_from_spec(s);s.loader.exec_module(m)
p=m.p

def finalize(root,runid,decision_name,encoder_note):
    out=root/'runs'/runid;rows=p.read(out/'results.json')['rows'];d=p.read(out/'exposed_development.json')
    body=(out/'report.md').read_text('utf-8')
    insert='\n### 선택 고정 후 기노출 개발 진단\n\n'+encoder_note+'\n\n'
    insert+='| 조건 | P ±3초(%) | R ±3초(%) | F1 ±3초(%) | 반복 수 · 범위 |\n|---|---:|---:|---:|---|\n'
    for key,label in [('baseline','차분 기준선'),('candidate','고정 후보')]:
        v=d[key]['micro']['3'];insert+=f"| {label} | {v['precision']*100:.2f} | {v['recall']*100:.2f} | {v['f1']*100:.2f} | seed104 1회 |\n"
    insert+='\n이는독립최종평가가아니다. 두모델과정규화fit에탐색8원본을사용하지않았으나16조건또는8조건선택에반복사용했으므로내부점수도개발점수다. 제안precision60%미달,운영채택보류. 연구state는active로다음방법을계속검증한다.\n'
    insert+='\n캐시속도범위: '+d['speed']['scope']+'. 전체파일decode/인코더비용을포함하지않는다.\n'
    body=body.replace('## 6. 무엇을 놓쳤나 (사례)',insert+'\n## 6. 무엇을 놓쳤나 (사례)',1)
    (out/'report.md').write_text(body,encoding='utf-8')
    decision=p.R/'research/decisions'/decision_name
    decision.write_text(body.replace('](figures/','](../../'+str(out.relative_to(p.R)).replace('\\','/')+'/figures/'),encoding='utf-8')
    import subprocess
    for path in [out/'report.md',decision]:
        subprocess.run(['node','tools/reports/md_report/check.js',str(path),'--strict'],cwd=p.R,check=True)
        subprocess.run(['node','tools/reports/md_report/build.js',str(path),'--html'],cwd=p.R,check=True)

if __name__=='__main__':
    finalize(H,'contrast_v1','20261026_S15P31E109-193_context_confirm.md','実験'.replace('実験','2차확인기: Gemma임베딩·attention요약·차분을전후문맥으로확인한다. 큰벡터를그대로추론하는1차모델과구분한다.'))
    mobile=H.with_name('20261026_S15P31E109-193_mobile_context')
    if (mobile/'runs/mobile_v1/round_completion.json').exists():
        finalize(mobile,'mobile_v1','20261026_S15P31E109-193_mobile_context.md','3차의실제임베딩은MobileNetV3Small576차원캐시다. Gemma/attention특징은이후보의입력으로사용하지않으며기존stage1 OOF후보를재사용한다. short는2초문맥만사용한다. 인코더실제새영상속도는다음별도probe에서측정한다.')
