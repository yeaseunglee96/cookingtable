"""Source-pinned walkthrough for the20-original follow-up; preserves v4 map."""
from pathlib import Path
import shutil
import sys
import inspect
import pilot20
import collect20
import benchmark20
import verify_benchmark20
import suppression20
import verify_suppression20
import continuation_runner
import collect_deadline
import until1740
import report_until1740
import closeout_until1740
import recover_until1740_w2
import audit_until1740_rejections
HERE=Path(__file__).resolve().parent
REPO=HERE.parents[2]
sys.path.insert(0,str(REPO/'tools/code_reader'))
from make_examples import build

if __name__=='__main__':
    old=REPO/'tools/code_reader/lessons/S15P31E109-193.json'
    backup=HERE/'reader/v4-before-pilot20.json'
    if not backup.exists():shutil.copyfile(old,backup)
    p=HERE.relative_to(REPO).as_posix()
    definitions=[
      ('select','1. 원본20개와 실행 범위를 고정',p+'/pilot20.py','def select():',45,
       'TRAIN에서 이전 교정 원본을 제외하고 보존 길이별5·10·5개를 고정 해시로 선택합니다. 선택 원본에 속한 보존 클립은 모두 포함하고 원본 SHA와 실제 영상 SHA를 확인합니다.',
       '기존 AI100 manifest·allocation·media','서로 다른 원본20개·클립35개·1747표본·76요청 상한','같은 원본의 여러 클립을 독립 영상으로 부풀리지 않습니다.',
       '긴 영상과 test도 검증한 것인가요?','아닙니다. 300초 이하 TRAIN 원본의 제한된 진단입니다.'),
      ('prepare','2. 실제 원본 PTS와 이미지 고정',p+'/pilot20.py','def prepare(c):',35,
       'FFmpeg가 실제 디코딩한 PTS에서 각 정수 초 이상의 첫 프레임을 선택합니다. 이미지 SHA와 추출 명령을 남기고 원본 파일과 라벨은 바꾸지 않습니다.',
       '선택된 보존 클립','이미지·원본 PTS·프레임 manifest','1fps에서도 정확한 프레임 출처를 추적합니다.',
       '1초 사이의 짧은 사건도 모두 보이나요?','아닙니다. 입력 사이 사건은 미관측입니다.'),
      ('submit','3. 같은 AGY 대화에서 문맥 연결',p+'/pilot20.py','def submit(c,index):',len(inspect.getsource(pilot20.submit).splitlines()),
       '직전 검증 관찰·handoff와2장 겹침을 다음 묶음에 전달합니다. 새 클립에서는 장면 상태를 초기화합니다. 전송 의도를 먼저 저장하고 미확정 요청은 재전송하지 않습니다.',
       '현재 이미지와 직전 검증 문맥','요청UUID·고정 프롬프트','이전 영상의 장면이 다음 영상으로 섞이는 것을 막습니다.',
       '문맥이 있다는 이유로 현재 이미지를 생략해도 되나요?','아닙니다. 모든 이미지의 실제 도구 영수증이 필요합니다.'),
      ('validate','4. 동작 변화와 반복 회차 보존 검사',p+'/pilot20.py','def split_explicit_phase_ids(value,manifest):',len(inspect.getsource(pilot20.split_explicit_phase_ids).splitlines())+len(inspect.getsource(pilot20.validate).splitlines())+2,
       '관찰 필드를 복원해 누락·불확실성의 확정 사용·과거 회차 재사용·무기록 겹침 수정을 검사합니다. 서로 다른 동작 행이 같은 주기ID를 썼다면 원래 ID와 모든 관찰을 보존하고 명시된 상태 전환별 번호를 부여합니다. 의미 정확도는 별도입니다.',
       '표본별 미검수 관찰','구조 검증 판정','S3·S4가 할 병합을 라벨링 단계에서 대신하지 않습니다.',
       '검사 통과가 사람 정답과 일치한다는 뜻인가요?','아닙니다. 출처·구조 검증입니다.'),
      ('collect','5. 실제 이미지 열람 증거로 회수',p+'/collect20.py','def collect(ROOT,index,validate):',len(inspect.getsource(collect20.collect).splitlines()),
       'bridge 미리보기 대신 요청UUID가 일치하는 공개 최종 응답을 회수합니다. 첫 이미지 열람 순서·누락·해시와 같은 대화를 확인하며 명시적 재열람은 실제 처리량으로 별도 보존합니다. 원본 응답과 영수증은 형식 실패에도 남깁니다.',
       '공개 응답과 도구 로그','validated JSON과 실제 이미지 영수증','모델의 읽었다는 자기보고만 믿지 않습니다.',
       '재시도해서 응답을 다시 만들었나요?','미확정 전송은 자동 재시도하지 않습니다. 공개 원본을 회수합니다.'),
      ('run','6. 검증된 묶음 뒤에만 다음 묶음',p+'/pilot20.py','def run():',len(inspect.getsource(pilot20.run).splitlines()),
       '각 묶음을 한 번 제출하고 회수·검증 완료 후 다음으로 진행합니다. 진행 파일에는 원본·클립·요청·고유 표본의 완료 수를 구분합니다.',
       '고정20원본과 요청 영수증','진행률·원본별 초안','제출과 완료를 구분하며 전100개로 자동 확대하지 않습니다.',
       '원본20개 판독 후 전체100개도 자동 진행하나요?','아닙니다. 이번 범위는20원본뿐입니다.'),
      ('summary','7. 원본 관찰과 비교 한계 전달',p+'/summarize20.py','def summarize_clip(c):',65,
       'core 표본만 모으고 같은 연속 회차만 이어갑니다. 겹침의 다른 판독과 회차 충돌은 별도로 보존합니다. 기존 라벨과 project의 해시가 그대로인지 확인하고, 서로 다른 상세도의 개수 차이를 FP·FN으로 계산하지 않습니다.',
       '검증 관찰·실제 도구 영수증·원래 참조 해시','원본별 관찰 회차·전환 구간·비교 자료','관찰 정보는 보존하고 병합과 의미 정확도 판단은 후속 단계에 남깁니다.',
       '새 경계가 많으면 recall이 오른 것인가요?','그 자체로는 알 수 없습니다. 사람 대조가 필요합니다.'),
    ]
    definitions.insert(2,('parallel','3. 사용자 제공4콘솔에 영상별 고정 배정',p+'/parallel20.py','def validate_plan(plan,selection):',100,
      '같은 원본의 모든 보존 클립을 하나의 사용자 AGY 콘솔에 배정합니다. 기존 진행 요청은 원래 콘솔에서 회수하고, 나머지는 남은 요청 수로 균형 배정합니다. 로컬 Python 작업자만 시작하며 새 모델 프로세스는 만들지 않습니다.',
      '같은20원본·기존4개PID·실제연결UUID','중복 없는 원본별 배정·작업자별 상태','다른 영상은 병렬화하고 한 영상의 문맥은 같은 대화에서 이어갑니다.',
      '같은 영상의 앞뒤 묶음을 서로 다른 콘솔에 보내나요?','아닙니다. 같은 원본과 그 묶음은 한 콘솔에 고정합니다.'))
    definitions.insert(6,('scope','7. 범위 이탈은 정상 결과와 구분',p+'/derive_scope20.py','old=',len((HERE/'derive_scope20.py').read_text('utf8').splitlines())-8,
      '원래 오래된 콘솔의 자기 공개 대화로그와 이전 클립 입력2개 조회를 프로토콜 이탈로 표시해 대체 참조에서 격리합니다. 새 클립 초기화에도 이전 AI 문맥을 다시 읽었으므로 독립 입력을 지킨 것으로 세지 않습니다. 그 밖의 외부 파일은 거절하고 새3개 콘솔의 엄격한 수집기는 유지합니다.',
      '공개 응답·메타데이터 열람 경로','범위 적합 표시·격리된 구조 회수 자료','자기 이력 조회 자체를 라벨 오류나 외부 정답 유입으로 단정하지 않습니다.',
      '회수20개면20개 모두 정상 레퍼런스인가요?','아닙니다. 범위 적합 수와 의미 정확도는 별도로 판단합니다.'))
    definitions.insert(-1,('repair','형식 실패를 보존한 명시적 재판독',p+'/repair_worker1_20.py','import os',len((HERE/'repair_worker1_20.py').read_text('utf8').splitlines())-1,
      '필수 출력 규격이 사라진 응답을 추정으로 채우지 않습니다. 거절된 원문·영수증을 이동 보존하고 같은 네이티브 대화에서 그 구간만 다시 판독합니다. 계획76회와 교정2회를 분리합니다.',
      '거절된 형식 응답과 동일 이미지','거절 이력·최대78요청·동일 세션의 새 응답','형식 복구를 의미 검수나 새로운 정확도 결과로 세지 않습니다.',
      '실패한 원문은 없어지나요?','아닙니다. rejected 아래에 보존하며 열람량에도 포함합니다.'))
    definitions.insert(-1,('rebalance','미시작 영상만 빈 콘솔로 재배정',p+'/rebalance20.py','import json',len((HERE/'rebalance20.py').read_text('utf8').splitlines())-1,
      '모든 구간의 dispatch 부재를 확인한 원본15만 완료된 w2로 옮깁니다. w1의 로컬 제어기만 재시작해 기존 요청UUID를 회수하고 네이티브 모델 콘솔은 종료하지 않습니다. 이전 배정과 수정 영수증을 보존합니다.',
      '완료된 콘솔·전송 이력 없는 원본','버전 보존된 배정 수정·재개한 제어기','진행 중인 영상이나 같은 영상의 문맥을 다른 대화로 옮기지 않습니다.',
      '속도를 위해 이미 진행한 영상도 옮겼나요?','아닙니다. 첫 전송 전 원본 하나만 재배정했습니다.'))
    definitions.append(('findings','이미지 대조의 이점과 반례를 함께 보존',p+'/record_findings20.py','import pilot20',len((HERE/'record_findings20.py').read_text('utf8').splitlines())-1,
      '선택한 중간 창에서 이동·놓기·패드 접촉 보존, 손 취급 누락, 화면 근거 없는 rinsing 지속을 원문과 함께 기록합니다. 에이전트 시각 판단이며 사람 검수나 전체 정확도 수치로 변환하지 않습니다.',
      '고정59이미지 창·기록된 메모·AGY 원문','관찰 대조와 전체 확대 전 보강 제안','문맥 유지가 모든 짧은 동작의 보존을 보장한다는 주장을 피합니다.',
      '이 사례로 전체 recall과 precision을 알 수 있나요?','아닙니다. 선택된 사례의 진단이며 독립 사람 대조가 필요합니다.'))
    definitions.extend([
      ('bench-freeze','벤치의 코드·입력·비교 정책 고정',p+'/benchmark20.py','def freeze():',len(inspect.getsource(benchmark20.freeze).splitlines()),
       '같은 영상의 저장 예측과 기존/새 AI 참조를 해시로 고정합니다. 주집계17원본과 격리 포함20원본을 나누며 학습이나 임계값 선택을 하지 않습니다.',
       '고정 모델 예측·완료된 관찰·기존 라벨','덮어쓰지 않는 벤치 protocol','참조 교체 효과와 재학습 효과를 구분합니다.',
       '새 라벨로 모델을 다시 학습했나요?','아닙니다. 이 벤치는 같은 저장 예측에 참조만 교체합니다.'),
      ('bench-reference','세부 관찰을 경계 참조로 변환',p+'/benchmark20.py','def references(c,guard,scope):',len(inspect.getsource(benchmark20.references).splitlines()),
       '양쪽이 observed인 관찰 변화에서 양쪽 idle 메타데이터 변화는 제외합니다. 기존 unknown/coverage 필터를 그대로 쓰며 실제PTS 구간과 명목1fps 대표시각을 함께 남깁니다.',
       '회차 관찰·프레임·기존 coverage guard','새 경계·짧은 관찰 경계·제외 이력','모델 지원 밖의 참조를 조용히 FN 분모에서 빼지 않습니다.',
       '1fps 사이의 실제 onset을 아나요?','아닙니다. 대표 시각과 관측 구간을 별도로 평가합니다.'),
      ('bench-run','같은 예측의 두 기준 성능 집계',p+'/benchmark20.py','def run():',len(inspect.getsource(benchmark20.run).splitlines()),
       '최대1:1 매칭으로 P/R/F1·짧은 관찰 경계 누락·출력/분을 계산합니다. 지원 범위와 격리 집계를 섞지 않고 출력 수로 가능한 recall 상한을 보여줍니다.',
       '동일한 예측·기존과 새 AI 경계','48집계·840클립행·명시적 누락 목록','precision90.65%가 실제 영상 정확도나 비용 절감이라는 뜻은 아닙니다.',
       '모델 출력도 늘었나요?','아닙니다. union107개는 그대로이며 참조120→423개만 바뀝니다.'),
      ('bench-verify','기존 점수와 독립 매칭 재검증',p+'/verify_benchmark20.py','def main():',len(inspect.getsource(verify_benchmark20.main).splitlines()),
       '저장 예측이 그대로인지,17/20원본 집계가 맞는지 확인합니다. 기존630개 점 지표 재현과 독립 augmenting-path 최대매칭3360회를 검증합니다.',
       '벤치 결과·원래 예측·고정 protocol','PASS 영수증과 결과 SHA','출력 수 부족과 위치 오차를 구분하되 새 라벨의 의미 검수는 대신하지 않습니다.',
       '이 검증이 사람 정답 검수인가요?','아닙니다. 계산·출처·집계의 검증입니다.')])
    definitions.extend([
      ('nms-freeze','같은 점수와 지원 범위로 억제 실험 고정',p+'/suppression20.py','def prepare():',len(inspect.getsource(suppression20.prepare).splitlines()),
       '기존 바이너리 해시를 확인해 선택35클립의 점수·시간·마스크를 보존합니다. Mobile 기본 후보와 threshold.65·1fps를 고정하고3/2/1/0초 조건을 선언합니다.',
       '기존18D 점수·feature시간/지원·동일 라벨','새 NPZ·소스 영수증·동결 protocol','새 인코더나 학습 없이 억제 간격의 영향만 봅니다.',
       '다시 임베딩하거나 threshold를 내렸나요?','아닙니다. 두 모델 점수와.65 임계값을 그대로 썼습니다.'),
      ('nms-combine','NMS와 union 근접 제외만 완화',p+'/suppression20.py','def combine(item,arrays,ns,distance,family):',len(inspect.getsource(suppression20.combine).splitlines()),
       'peak NMS3을 유지한 거리 완화군과 NMS까지 함께 완화한 군을 나눕니다. Mobile 기본 후보는 유지하고 기존 알고리즘의 단계별 peak·마스크·근접 제외를 적용합니다.',
       '고정 scores·masks·Mobile후보','간격별 예측·추가/소실 후보','0초도 local peak와score 검사를 유지하며 모든 프레임을 내지 않습니다.',
       '완화하면 기존 후보가 항상 남나요?','보장하지 않습니다.2초에서1개 소실됐고 정확한 시각을 기록했습니다.'),
      ('nms-evaluate','기준 재현 뒤 간격별 경계·부담 평가',p+'/suppression20.py','def evaluate():',len(inspect.getsource(suppression20.evaluate).splitlines()),
       '두 실험군의3초 출력이 원래35클립과 완전히 같아야 진행합니다.17원본 주집계와20원본 민감도에서 P/R/F1·짧은 관찰 경계 누락·출력/분을 계산합니다.',
       '고정 참조·간격별 후보','48집계·2520독립 매칭·원본별 누락','3→1초의 recall 증가와 추가 후보 부담을 함께 드러냅니다.',
       '1초가 바로 운영 기본값인가요?','아닙니다. 이번 노출된 TRAIN 진단 후 S3/S4 비용 검증이 필요합니다.'),
      ('nms-verify','점수·임계값·지원 불변과 집계 검증',p+'/verify_suppression20.py','def main():',len(inspect.getsource(verify_suppression20.main).splitlines()),
       '630개 기존 지표와840클립행의 점수·마스크·출처를 검사합니다. 임계값 아래 표본이나 공통지원 내부가 확장 후보로 섞이지 않았는지 확인합니다.',
       '원래 벤치·간격별 후보와 근거','계산 검증PASS·결과SHA','참조 기준의 매칭 검증과 실제 의미 정확도를 혼동하지 않습니다.',
       '학습이나 유료 호출이 추가됐나요?','아닙니다. 기존 점수의 NumPy 후처리만 수행했습니다.')])
    definitions.extend([
      ('deadline-queue','17:40마감의4콘솔 queue 고정',p+'/until1740.py','def prepare():',len(inspect.getsource(until1740.prepare).splitlines()),
       '사용자가 승인한 남은AI100 queue에서 기존20원본을 제외하고 TRAIN·짧은 길이 우선으로 원본별 콘솔을 고정합니다.17:25마지막전송·17:40회수종료를protocol에남깁니다.',
       '기존manifest/allocation·4개사용자콘솔','남은80원본94클립·고정마감·배정','기존20개를다시처리하거나짧은완료편향을전체일반화하지않습니다.',
       '17:40까지새요청을계속보내나요?','아닙니다.15분회수여유를두고17:25새전송을중단합니다.'),
      ('deadline-submit','마감·원본PTS·요청중복을검사한전송',p+'/continuation_runner.py','def submit(c,index):',len(inspect.getsource(continuation_runner.submit).splitlines()),
       '기존v4프롬프트/회차검사를유지하고마지막전송시각을확인합니다.새클립마다준비영수증의프레임SHA를검증하고동일대화에서한번만보냅니다.',
       '고정규칙·준비이미지·이전handoff','prompt/input해시·send-intent·요청UUID','파일을추출했다는사실을판독완료로세지않습니다.',
       '기존20개원문을덮어쓰나요?','아닙니다.별도until1740-v1 run에보존합니다.'),
      ('deadline-worker','17:25전송중단·17:40미확정저장',p+'/until1740.py','def worker():',len(inspect.getsource(until1740.worker).splitlines()),
       '맡은원본의클립을순서대로준비하고구조검증뒤다음묶음을보냅니다.17:25뒤기존요청만회수하며17:40미완료UUID를남기고제어기를멈춥니다.',
       '고정배정과마감protocol','완료또는deadline_unresolved상태','응답지연을완료로바꾸거나미확정요청을재전송하지않습니다.',
       '시간이되면사용자의AGY콘솔을종료하나요?','아닙니다.로컬제어기만멈추고콘솔은열어둡니다.'),
      ('deadline-collect','새회수의범위이탈과형식실패분리',p+'/collect_deadline.py','def collect(ROOT,index,validate):',len(inspect.getsource(collect_deadline.collect).splitlines()),
       '공개최종응답·실제JPEG영수증·같은대화·스키마를검증합니다.자기공개이력읽기는격리하고다른외부파일은거절해작업자를멈춥니다.',
       '요청UUID와공개출력/도구증거','검증출력·범위이탈·원문·실패영수증','의미정답이나사람검수승인으로바꾸지않습니다.',
       '검증실패하면자동으로다시보내나요?','아닙니다.원문과재개상태를보존합니다.'),
      ('deadline-report','완료·부분·미회수를구분해Git정리',p+'/report_until1740.py','def summarize():',len(inspect.getsource(report_until1740.summarize).splitlines()),
       '추가완료원본/클립/core표본과미검증UUID를분리합니다.시작한클립의기존라벨SHA를검사하고미완료다음묶음과오류를저장해18시전공유합니다.',
       '구조검증·부분원문·worker상태','checkpoint-summary와보고서·재개목록','제출과부분회수를전체AI100완료로표시하지않습니다.',
       '남은영상은어디에서재개하나요?','각original/clip의next_unvalidated_chunk와미확정UUID를먼저확인합니다.')])
    definitions.append(('deadline-closeout','마감후최종진행과오류이력보존',p+'/closeout_until1740.py','def main():',len(inspect.getsource(closeout_until1740.main).splitlines()),
      '17:40이후네제어기가종료상태인지확인한뒤최종집계를고정합니다.재개전에발생한오류는이전JSON과SHA를남기고현재종료상태와구분하며미확정UUID를감추지않습니다.',
      '마감protocol·종료상태·검증된core·미확정UUID','closeout-audit·오류이력·최종진행','사용자AGY콘솔이나원문라벨을종료·수정하지않고18시전Git정리합니다.',
      '종료상태가아닌데완료정리하나요?','아닙니다.네제어기가종료상태일때만최종감사를진행합니다.'))
    definitions.extend([
      ('deadline-quarantine-recovery','비허용이력조회는별도격리회수',p+'/recover_until1740_w2.py','def main():',len(inspect.getsource(recover_until1740_w2.main).splitlines()),
       'w2의정확한요청과자기공개이력Select-String 명령SHA·이전같은클립입력경로를확인한뒤별도파생수집기로구조와이미지증거만회수합니다.명령재실행·새모델요청·정상참조승인은없습니다.',
       '이미완료된원문·엄격수집기거절·정확한경로','protocol_compliant:false인격리출력·복구이력','입력정책위반을지우거나기존수집기를완화하지않습니다.',
       '허용도구를쓴정상결과로바꿨나요?','아닙니다.회수하되범위이탈과대체참조부적격을명시했습니다.'),
      ('deadline-image-rejection','이미지누락묶음은완료로세지않음',p+'/audit_until1740_rejections.py','def main():',len(inspect.getsource(audit_until1740_rejections.main).splitlines()),
       'w0마지막묶음의실제JPEG영수증을원래입력과대조해표본142~159누락을기록합니다.원문은남기고검증출력을만들지않으며새모델요청하지않습니다.',
       '고정입력34장·공개도구영수증16장','18장누락감사·거절상태·재개UUID','출력JSON이있다는이유로보지않은프레임까지판독했다고세지않습니다.',
       '누락이미지를추정해채웠나요?','아닙니다.마감후재요청하지않고거절상태로보존합니다.')])
    definitions=[(d[0],f"{i+1}. "+d[1].split('. ',1)[-1],*d[2:]) for i,d in enumerate(definitions)]
    order=[d[0] for d in definitions]
    edges=[{'from':a,'to':b,'kind':'reading_order','source_ids':[a,b]} for a,b in zip(order,order[1:])]
    build('S15P31E109-193','AI100 문맥 라벨을 보존하고 고정 S1 예측을 어떻게 평가하는가?',definitions,edges)
