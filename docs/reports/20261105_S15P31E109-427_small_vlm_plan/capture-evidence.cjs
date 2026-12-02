// 로컬 기존 자료를 읽어 문서의 분모와 교집합을 보존한다. 라벨·검수 상태는 수정하지 않는다.
'use strict';
const fs=require('node:fs');
const path=require('node:path');
const crypto=require('node:crypto');
const child=require('node:child_process');
const root=path.resolve(__dirname,'../../..'),workspace=path.dirname(root);
const hash=b=>crypto.createHash('sha256').update(b).digest('hex');
const first=path.join(workspace,'S15P31E109-luna-ref-bench/experiments/boundary_detection/20261102_ai100_luna_reference_benchmark/selection_test.json');
const second=path.join(root,'experiments/frame_sampling/20261104_S15P31E109-408_s2_v6_adaptive/selections/test.json');
const a=fs.readFileSync(first),b=fs.readFileSync(second);
const ids402=JSON.parse(a).videos.map(s=>s.replace(/^ai100-/,'' )).sort();
const ids408=Object.keys(JSON.parse(b).region).sort();
const intersection=ids402.filter(id=>ids408.includes(id));
const manifestPath=path.join(root,'Dataset/manifest.csv');
// CSV의 인용·쉼표 처리는 Python 표준 csv 모듈에 맡긴다.
const csvProgram='import csv,json,sys\nwith open(sys.argv[1],encoding="utf-8-sig",newline="") as f: print(json.dumps(list(csv.DictReader(f)),ensure_ascii=True))';
const rows=JSON.parse(child.execFileSync('python',['-X','utf8','-c',csvProgram,manifestPath],{encoding:'utf8',windowsHide:true}));
const reviewSources=[];
let segments=0,reviewed=0;
for(const file of [...new Set(rows.map(r=>r.review_path))]){
 const bytes=fs.readFileSync(path.join(root,file));
 const obj=JSON.parse(bytes.toString('utf8').replace(/^\uFEFF/,''));
 let count=0,accepted=0;
 for(const video of obj.videos||[])for(const segment of video.annotation?.segments||[]){count++;if(segment.reviewed===true)accepted++;}
 reviewSources.push({path:file,sha256:hash(bytes),segments:count,reviewed_true:accepted});
 segments+=count;reviewed+=accepted;
}
const evidence={
 captured_at:new Date().toISOString(),task:'S15P31E109-427',git_head:child.execFileSync('git',['rev-parse','HEAD'],{cwd:root,encoding:'utf8',windowsHide:true}).trim(),
 scope:'기존 자료의 읽기와 계산만 수행',
 selection402:{source:'../S15P31E109-luna-ref-bench/experiments/boundary_detection/20261102_ai100_luna_reference_benchmark/selection_test.json',sha256:hash(a),ids:ids402,count:ids402.length},
 selection408:{source:path.relative(root,second).split(path.sep).join('/'),sha256:hash(b),ids:ids408,count:ids408.length},
 intersection:{ids:intersection,count:intersection.length,meaning:'동일 12자리 클립 ID 집합의 교집합'},
 reviewed_dataset:{manifest:'Dataset/manifest.csv',manifest_sha256:hash(fs.readFileSync(manifestPath)),videos:rows.length,source_groups:new Set(rows.map(r=>r.source_group)).size,segments,reviewed_true:reviewed,review_sources:reviewSources},
 model_experiments_executed:false,new_gpu_resources:0,paid_inference_calls:0,
 limitations:['12자리 클립 ID의 직접 중복만 계산했다. 다른 파일명·같은 촬영 출처의 중복은 별도 확인이 필요하다.','남은 클립의 모든 과거 실험 노출을 확인한 것은 아니다.','개인 검수 경계는 VLM 재관측 정책의 정답이 아니다.']
};
fs.writeFileSync(path.join(__dirname,'evidence.json'),JSON.stringify(evidence,null,2)+'\n');
console.log(JSON.stringify({selection402:ids402.length,selection408:ids408.length,intersection:intersection.length,videos:rows.length,segments,reviewed_true:reviewed}));
