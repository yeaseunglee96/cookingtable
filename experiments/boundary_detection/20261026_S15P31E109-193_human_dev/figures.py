"""Scientific figures for fixed operating points, using the shared report style."""
import importlib.util
import json
from pathlib import Path
import sys
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib import font_manager
from fontTools.ttLib import TTFont
import numpy as np

H=Path(__file__).resolve().parent;R=H.parents[2]
sys.path.insert(0,str(R/'tools/reports'))
import benchmark_style as style


def read(p):return json.loads(p.read_text('utf-8'))


def main():
    parent=H/'runs/frozen_v3';follow=H/'runs/frozen_followup_v1'
    assert (parent/'completion.json').exists() and (follow/'completion.json').exists()
    status=read(H/'controller/sequence001/status.json')['stage']
    assert status in ['prepared_sequence_complete_next_research_decision','stage_failed_no_retry'],'Avoid CPU plotting during timing pilot'
    figure=H/'figures';figure.mkdir(exist_ok=True)
    runtime=H/'runtime';runtime.mkdir(exist_ok=True)
    font=TTFont(R/'tools/reports/md_report/fonts/PretendardVariable.woff2');font.flavor=None;font.save(runtime/'PretendardVariable.ttf')
    font_manager.fontManager.addfont(str(runtime/'PretendardVariable.ttf'))
    family=font_manager.FontProperties(fname=runtime/'PretendardVariable.ttf').get_name()
    style.apply();plt.rcParams.update({'font.family':family,'svg.fonttype':'none'})
    mobile=H.with_name('20261026_S15P31E109-193_mobile_context')
    video=H.with_name('20261026_S15P31E109-193_video_context')
    ai_mobile=read(mobile/'runs/mobile_v1/exposed_development.json')
    ai=[ai_mobile['baseline'],ai_mobile['candidate'],read(mobile/'runs/obal_v2/exposed_development.json')['candidate'],
        read(mobile/'runs/soft150_v1/exposed_development.json')['candidate'],read(video/'runs/global_segments_fine_v1/exposed_development.json')['candidate']]
    base=read(parent/'results.json');extra=read(follow/'results.json')
    human=[base['baseline'],base['mobile'],extra['original_balance']['candidate'],extra['soft150']['candidate'],extra['global_segments']['candidate']]
    names=['차분 TCN','MobileNet','원본 균등','soft σ1.5','전역 DP']
    colors=[style.COLORS['baseline'],style.SERIES[0],style.SERIES[1],style.SERIES[2],style.SERIES[3]]
    fig,axes=plt.subplots(1,2,figsize=(6.3,3.4),sharex=True,sharey=True)
    handles=[]
    for ax,cohort,title in zip(axes,[ai,human],['미검수 AI 개발16','개인 검수 개발16']):
        ax.axhline(.60,color='#9aa3a8',linestyle='--',linewidth=.7)
        ax.axvline(.40,color='#9aa3a8',linestyle='--',linewidth=.7)
        for name,color,record in zip(names,colors,cohort):
            value=record['micro']['3'];handle=ax.scatter(value['recall'],value['precision'],s=32,color=color,label=name,zorder=3)
            if len(handles)<5:handles.append(handle)
        ax.set_xlim(0,1);ax.set_ylim(0,1);ax.set_xlabel('Recall');ax.set_title(title)
    axes[0].set_ylabel('Precision')
    fig.legend(handles,names,loc='lower center',ncol=3,bbox_to_anchor=(.5,-.02))
    fig.subplots_adjust(bottom=.27,wspace=.16)
    style.save(fig,figure/'fixed_precision_recall')
    fig,ax=plt.subplots(figsize=(6.3,3.1));x=np.arange(5);width=.36
    ax.bar(x-width/2,[100*r['short_omission_rate'] if r['short_omission_rate'] is not None else 0 for r in ai],width,label='AI 개발16',color='#9aa3a8')
    ax.bar(x+width/2,[100*r['short_omission_rate'] if r['short_omission_rate'] is not None else 0 for r in human],width,label='개인 검수16',color=style.COLORS['primary'])
    ax.set_xticks(x,names);ax.set_ylabel('짧은 구간 경계 누락 (%)');ax.set_ylim(0,100);ax.grid(axis='x',visible=False);ax.legend()
    style.save(fig,figure/'short_boundary_omission')
    for path in [figure/'fixed_precision_recall.svg',figure/'short_boundary_omission.svg']:
        path.write_text(path.read_text('utf-8').replace(family,'Pretendard'),'utf-8')
    (figure/'provenance.json').write_text(json.dumps({'source':'figures.py','cohorts_separate':True,'no_confidence_interval_claimed':True,
        'reference':'frozen operating points, not precision-recall curves; dashed60/40 are exploratory proposals, not user SLA',
        'font_source':'tools/reports/md_report/fonts/PretendardVariable.woff2','style_source':'tools/reports/benchmark_style.py'},indent=2),'utf-8')
    print('Fixed operating-point and short-boundary figures written')


if __name__=='__main__':main()
