"""Curated source map for the scoped Task193 pilot, preserving its prior lesson."""
import json
from pathlib import Path
import shutil
import sys

HERE=Path(__file__).resolve().parent
REPO=HERE.parents[2]
sys.path.insert(0,str(REPO/'tools/code_reader'))
from make_examples import build

if __name__=='__main__':
    old=REPO/'tools/code_reader/lessons/S15P31E109-193.json'
    backup=HERE/'reader/previous-lesson.json'
    if not backup.exists():backup.parent.mkdir(exist_ok=True);shutil.copyfile(old,backup)
    prefix=HERE.relative_to(REPO).as_posix()
    definitions=[
      ('prepare','1. 입력을 고정하고 원본 시각을 확인',prefix+'/run.py','def prepare():',46,
       'AI100 TRAIN 원본의 SHA를 확인하고 실제 decode PTS에서 1초 표본을 고릅니다. 기존 라벨을 수정하지 않고 별도 프레임·조건 파일을 만듭니다.',
       '기존 로컬 영상과 고정 SHA','38개 표본·원본 PTS·프레임 SHA·protocol','라벨을 보기 전에 원본과 실행 범위를 고정합니다.',
       '38장은 사람이 검수한 정답인가요?','아닙니다. 입력 이미지이며 출력도 미검수 AI입니다.'),
      ('rules','2. 큰 단계와 짧은 사건을 분리',prefix+'/rules.md','1. Read every',12,
       '큰 조리 단계가 유지돼도 관찰되는 뜨기·옮기기·붓기·복귀와 반복 회차를 별도로 남깁니다. v3의 같은 재료 반복 병합은 사용자 정정에 따라 철회했고, 병합 판단은 S3·S4로 넘깁니다.',
       '순차 이미지와 이전 관찰 요약','관찰·사건·불확실성 규칙','문맥 안정성과 짧은 사건 보존을 동시에 요구합니다.',
       '규칙이면 1fps 사이의 모든 사건도 찾을 수 있나요?','아닙니다. 입력에 없는 사건이나 가려진 동작은 보장하지 않습니다.'),
      ('prompt','3. 이전 문맥과 겹침 프레임 구성',prefix+'/run.py','def make_input(index):',47,
       '이전 validated handoff와 두 장의 겹침 이미지를 다음 묶음에 연결합니다. 정답 시각·이전 AI 라벨은 전달하지 않고 입력 manifest를 읽도록 요청합니다.',
       '직전 검증된 handoff·다음 이미지','입력 JSON·프롬프트·출처 해시','이전 상태를 유지하되 새 이미지 증거와 혼동하지 않게 합니다.',
       '이전 요약을 읽으면 현재 사진은 생략해도 되나요?','아닙니다. 각 실제 이미지 도구 결과를 별도로 확인합니다.'),
      ('submit','4. 사용자가 켠 기존 창에 한 번 제출',prefix+'/run.py','def submit(index):',21,
       '기존 PID·idle·미확정 요청 유무를 확인하고 전송 의도를 먼저 기록합니다. 사용자 창의 같은 대화에만 보내며 새 모델을 시작하지 않습니다.',
       '명시적 묶음과 기존 창','request ID와 전송 영수증','전송불명을 자동 재시도로 중복 실행하지 않습니다.',
       'submitted면 이미지 판독 완료인가요?','아닙니다. 제출과 완료·검증은 다릅니다.'),
      ('collect','5. 원본 응답과 이미지 도구 증거 검증',prefix+'/run.py','def collect(index):',69,
       '완료 요청의 원본 공개 final을 회수합니다. 도구 read_file 결과와 이미지 순서·해시, 동일 대화, 출력 schema를 확인한 뒤 validated를 씁니다. 중간 생략된 bridge 미리보기로 누락 내용을 추정하지 않습니다.',
       'request ID·원본 로그·입력 manifest','공개 응답·도구 영수증·validated JSON','모델의 읽었다는 자기보고와 실제 도구 실행 근거를 구분합니다.',
       '검증 통과면 의미 정확성도 증명되나요?','아닙니다. 구조·출처·이미지 접근 검증이며 의미 판단과 사람 검수는 별도입니다.'),
      ('summary','6. 겹침과 실행 근거의 제한된 집계',prefix+'/summarize.py',"if __name__=='__main__':",49,
       'core 표본38개와 이미지 영수증44개를 확인하고 같은 외형의 겹치는 사건 행을 연결합니다. 이 사례에 명시한 키워드만 사용하므로 일반 의미 채점기나 사람 정확도 평가로 사용할 수 없습니다.',
       '네 묶음의 validated·도구 증거·원래 파일 해시','summary.json과 다섯 episode의 출처 행',
       '원래 묶음별8행과 겹침 정리5개를 구분하고 일반화 주장을 막습니다.',
       '5개 episode이면 모든 실제 사건을 찾았다는 뜻인가요?','아닙니다. 알려진 한 편의 관찰 진단이며 표본 사이 사건과 독립 사람 정답을 검증하지 않았습니다.'),
    ]
    # The v3 controller and summary remain historical evidence. Current work
    # starts at the explicitly corrective v4 entry point, not a v3 re-submission.
    definitions[2]=('prompt','3. 같은 대화에서16표본 교정 입력 구성',prefix+'/repetition_pilot.py','def submit():',59,
      '기존 대화 UUID·idle·미확정 요청을 확인하고22..37초 JPEG16장을 재사용합니다. v3의 병합 규칙을 명시적으로 폐기한 프롬프트와 원래 입력 해시를 기록합니다.',
      '동일 원본16표본·현재 v4 규칙','한 번의 교정 요청·입력 manifest','전체 재라벨링 대신 알려진 국자 구간만 제한적으로 다시 봅니다.',
      '이 시험이 처음 보는 영상의 일반화 평가인가요?','아닙니다. 같은 대화에서 이미 본 TRAIN 구간을 다시 보는 교정 진단입니다.')
    definitions[3]=('submit','4. 세부 동작과 반복 회차 보존 검사',prefix+'/repetition_pilot.py','def validate(value,manifest):',25,
      '각 표본의 phase를 확인하고 사건 행이 서로 다른 동작 상태를 가로질러 합쳐지면 거절합니다. 중간 동작 뒤 다시 나타나는 뜨기는 새로운 occurrence_id를 가져야 합니다.',
      '표본별 phase와 occurrence 목록','누락·중첩·회차 재사용을 거절하는 구조 판정','큰 단계 수준의 병합을 현재 라벨링에서 하지 않도록 검사합니다.',
      '같은 재료이면 뜨기와 붓기를 하나로 합쳐도 되나요?','아닙니다. 관찰 전환을 보존하고 S3·S4에서 병합을 판단합니다.')
    definitions[5]=('summary','6. 교정 원본을 병합 없이 전달',prefix+'/summarize_repetition.py',"if __name__=='__main__':",43,
      '16개 실제 이미지 영수증과 동일 대화를 확인하고 phase 변화의 관찰 구간을 기록합니다. 원본 occurrence 목록을 그대로 유지하며 재료·레시피 목적에 따른 병합을 수행하지 않습니다.',
      '교정 validated·실제 도구 증거','사건 회차·관찰 구간·미측정 한계','후속 S3·S4가 병합할 수 있도록 정보와 불확실성을 보존합니다.',
      '표본 사이 동작의 정확한 시작 시각도 알 수 있나요?','아닙니다. 1fps 관찰 사이 구간만 남기며 보이지 않은 회차는 만들지 않습니다.')
    edges=[{'from':a,'to':b,'kind':'reading_order','source_ids':[a,b]} for a,b in zip(['prepare','rules','prompt','submit','collect'],['rules','prompt','submit','collect','summary'])]
    build('S15P31E109-193','AI100 전체 재라벨링 전에 문맥·짧은 사건 규칙을 어떻게 시험하는가?',definitions,edges)
