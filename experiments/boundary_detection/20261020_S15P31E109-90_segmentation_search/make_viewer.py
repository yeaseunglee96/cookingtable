"""Read-only original-video and exact-boundary viewer for saved cross-fit results."""
import argparse
import csv
import gzip
import json
import os
from pathlib import Path
from search import ROOT, match, sha, dump


TEMPLATE=r'''<!doctype html><html lang="ko"><meta charset="utf-8">
<title>원본 영상과 사람·예측 분할 비교</title>
<style>
body{font:15px system-ui,sans-serif;background:#f5f6f8;color:#17202b;margin:24px auto;max-width:1300px;padding:0 20px}
h1{font-size:24px}p{line-height:1.6}select,input,button{font:inherit;padding:7px;margin:4px;border:1px solid #b5bdc8;border-radius:4px}
video{display:block;width:min(100%,800px);height:350px;background:#111;margin:16px auto}svg{width:100%;height:300px;background:white;border:1px solid #cbd2db}
table{border-collapse:collapse;width:100%;background:white}td,th{text-align:left;border-bottom:1px solid #d8dee7;padding:9px}button{cursor:pointer}#events button{padding:2px 6px}small{color:#495667}.scroll{max-height:420px;overflow:auto}.legend{color:#495667}
</style><h1>원본 영상과 사람·예측 분할 비교</h1>
<p>사람의 촘촘한·듬성한 구간을 그대로 표시합니다. 경계 F1 목표와 구간 IoU 목표에서 각각 선택한 cross-fit 예측입니다. 같은 원본 그룹 밖에서 설정을 선택했지만, 현재 자료는 이미 개발에 노출되었습니다. 이 화면은 새 사람 검수 결과가 아닙니다.</p>
<div><label>영상 <select id="videoSelect"></select></label><label>시작(초) <input id="start" type="number" min="0" step="0.125" value="0"></label><label>끝(초) <input id="end" type="number" min="0" step="0.125"></label><button id="full">전체</button><button id="near">현재 시각 ±10초</button></div>
<p id="summary"></p><video id="player" controls preload="metadata"></video>
<p class="legend">사람 구간은 파랑. 예측 경계는 ±1초 일대일 매칭 성공이면 초록, 미매칭이면 빨강입니다. 선/구간에 마우스를 올리면 시각을 확인할 수 있습니다. 타임라인을 클릭하면 원본 영상의 해당 시각으로 이동합니다.</p>
<svg id="timeline" viewBox="0 0 1200 300" role="img" aria-label="사람 구간과 두 예측 경계의 실제 시간 위치"></svg>
<p id="playback"></p><div class="scroll"><table><thead><tr><th>사람 시작</th><th>라벨(원문)</th><th>경계 목표 예측</th><th>구간 목표 예측</th></tr></thead><tbody id="events"></tbody></table></div>
<small>로컬 HTML을 저장소 안에서 열면 상대 경로의 원본 영상을 읽습니다. 원본 파일이 없는 환경에서도 분할 시각과 수치는 볼 수 있습니다. 예측 개수를 사람 경계 수에 맞추거나 라벨을 병합하지 않았습니다.</small>
<script id="payload" type="application/json">__DATA__</script>
<script>
'use strict';
const data=JSON.parse(document.getElementById('payload').textContent),byId=id=>document.getElementById(id),NS='http://www.w3.org/2000/svg';
let current,viewStart=0,viewEnd=1;
const pct=x=>(100*x).toFixed(1)+'%',sec=x=>x.toFixed(3)+'s';
function node(tag,attrs,parent,text){const n=document.createElementNS(NS,tag);for(const [k,v]of Object.entries(attrs))n.setAttribute(k,v);if(text!==undefined)n.textContent=text;parent.appendChild(n);return n;}
function matchedDescription(which,index){const lane=current.lanes[which],hit=lane.pairs.find(p=>p[0]===index);return hit?sec(lane.times[hit[1]])+' (차이 '+(lane.times[hit[1]]-current.boundaries[index].time_s).toFixed(3)+'s)':'미포착';}
function choose(){current=data.videos[Number(byId('videoSelect').value)];byId('start').value=0;byId('end').value=current.duration_s;byId('player').src=current.video_relative;const s=current.lanes;
byId('summary').textContent=current.id+' · '+current.source_group+' · '+current.segments.length+'개 사람 구간 / '+current.boundaries.length+'개 내부 경계. '+Object.entries(s).map(([k,v])=>k+': P '+pct(v.scores.precision)+' / R '+pct(v.scores.recall)+' / F1 '+pct(v.scores.f1)+' / 구간 IoU '+pct(v.scores.gt_matched_miou)+' / 대칭 IoU '+pct(v.scores.symmetric_matched_iou)).join(' | ');
byId('events').replaceChildren();for(let i=0;i<current.boundaries.length;i++){const r=current.boundaries[i],tr=document.createElement('tr'),td=document.createElement('td'),b=document.createElement('button');b.textContent=sec(r.time_s);b.onclick=()=>{byId('player').currentTime=r.time_s;byId('start').value=Math.max(0,r.time_s-10);byId('end').value=Math.min(current.duration_s,r.time_s+10);draw();};td.appendChild(b);tr.appendChild(td);for(const text of [r.raw_label,matchedDescription('boundary_f1',i),matchedDescription('interval_iou',i)]){const t=document.createElement('td');t.textContent=text;tr.appendChild(t);}byId('events').appendChild(tr);}draw();}
function draw(){viewStart=Math.max(0,Math.min(current.duration_s-.001,Number(byId('start').value)||0));viewEnd=Math.min(current.duration_s,Math.max(viewStart+.001,Number(byId('end').value)||current.duration_s));const svg=byId('timeline');svg.replaceChildren();const x=t=>150+1020*(t-viewStart)/(viewEnd-viewStart);
for(let i=0;i<=10;i++){const t=viewStart+(viewEnd-viewStart)*i/10;node('line',{x1:x(t),x2:x(t),y1:25,y2:255,stroke:'#e3e7ed'},svg);node('text',{x:x(t),y:280,'font-size':12,'text-anchor':'middle'},svg,t.toFixed(1));}
node('text',{x:10,y:60,'font-size':14},svg,'사람 구간');for(const [i,s]of current.segments.entries()){const a=Math.max(s.start_s,viewStart),b=Math.min(s.end_s,viewEnd);if(b<=a)continue;const rect=node('rect',{x:x(a),y:38,width:Math.max(.3,x(b)-x(a)),height:42,fill:i%2?'#bdd2eb':'#9dbfe3',stroke:'#fff'},svg);node('title',{},rect,sec(s.start_s)+'–'+sec(s.end_s)+' '+s.label);}
for(const [j,key]of ['boundary_f1','interval_iou'].entries()){const lane=current.lanes[key],y=140+j*85;node('text',{x:10,y:y+5,'font-size':14},svg,key==='boundary_f1'?'경계 목표':'구간 목표');node('line',{x1:150,x2:1170,y1:y,y2:y,stroke:'#abb4c1'},svg);const hits=new Set(lane.pairs.map(p=>p[1]));for(const [i,t]of lane.times.entries()){if(t<viewStart||t>viewEnd)continue;const line=node('line',{x1:x(t),x2:x(t),y1:y-25,y2:y+25,stroke:hits.has(i)?'#168346':'#c94141','stroke-width':2},svg);node('title',{},line,sec(t)+(hits.has(i)?' · ±1초 일대일 매칭':' · 미매칭'));}}
}
for(const [i,v]of data.videos.entries()){const o=document.createElement('option');o.value=i;o.textContent=v.id+' · '+v.source_group;byId('videoSelect').appendChild(o);}byId('videoSelect').onchange=choose;byId('start').onchange=draw;byId('end').onchange=draw;byId('full').onclick=()=>{byId('start').value=0;byId('end').value=current.duration_s;draw();};byId('near').onclick=()=>{const t=byId('player').currentTime;byId('start').value=Math.max(0,t-10);byId('end').value=Math.min(current.duration_s,t+10);draw();};byId('timeline').onclick=e=>{const r=e.currentTarget.getBoundingClientRect(),x=(e.clientX-r.left)/r.width*1200;if(x>=150&&x<=1170)byId('player').currentTime=viewStart+(x-150)/1020*(viewEnd-viewStart);};byId('player').ontimeupdate=()=>{byId('playback').textContent='원본 현재 시각 '+sec(byId('player').currentTime);};choose();
</script></html>'''


def main(out):
    protocol=json.loads((out/'protocol.json').read_text(encoding='utf-8'))
    with (out/'crossfit_per_video_scores.csv').open(encoding='utf-8-sig',newline='') as f:rows=list(csv.DictReader(f))
    wanted={(r['config_id'],r['video_id']) for r in rows};pred={}
    with gzip.open(out/'predictions.jsonl.gz','rt',encoding='utf-8') as f:
        for line in f:
            r=json.loads(line);key=(r['config_id'],r['video_id'])
            if key in wanted:pred[key]=r['times_s']
    videos=[]
    for item in protocol['inputs']:
        assert sha(ROOT/item['video'])==item['video_sha256']
        lanes={}
        for objective in ['boundary_f1','interval_iou']:
            r=next(r for r in rows if r['video_id']==item['id'] and r['objective']==objective)
            times=pred[(r['config_id'],item['id'])];pairs,_=match(times,[b['time_s'] for b in item['boundaries']],1)
            lanes[objective]=dict(times=times,pairs=pairs,config_id=r['config_id'],scores={k:float(r[k]) for k in ['precision','recall','f1','gt_matched_miou','symmetric_matched_iou']})
        segments=[dict(start_s=s['start_s'],end_s=s['end_s'],label=s.get('raw_label',s.get('label',''))) for s in item['segments']]
        videos.append(dict(id=item['id'],source_group=item['source_group'],duration_s=item['duration_s'],video_relative=os.path.relpath(ROOT/item['video'],out).replace('\\','/'),segments=segments,boundaries=item['boundaries'],lanes=lanes))
    payload=json.dumps(dict(videos=videos),ensure_ascii=False,separators=(',',':')).replace('<','\\u003c')
    output=out/'timeline_viewer.html';output.write_text(TEMPLATE.replace('__DATA__',payload),encoding='utf-8')
    dump(out/'viewer_receipt.json',dict(videos=len(videos),source_sha256=sha(Path(__file__)),output_sha256=sha(output),original_video_hashes_checked=True,scope='read-only visualization of saved cross-fit predictions; no model/API calls'))
    print(json.dumps(dict(videos=len(videos),viewer=str(output))))


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('run_path',type=Path);a=p.parse_args();main(a.run_path)
