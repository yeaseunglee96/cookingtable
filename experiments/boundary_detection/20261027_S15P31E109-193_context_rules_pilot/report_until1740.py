"""Checkpoint completed, rejected and unresolved continuation work separately."""
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
import continuation_runner as p
import run as base

def summarize():
    selection=base.read(p.ROOT/'selection.json');originals=[];pending=[];requests=[];bad=[];prepared=0;images=0;bad_images=0
    for o in selection['originals']:
        cs=[]
        for c in o['clips']:
            root=p.clip_root(c);validated=0;core=0;scope=[];dispatched=0;raw=0;reject=[]
            if (root/'frames.json').exists():prepared+=1
            for i in range(c['chunks']):
                folder=root/'chunks'/f'{i:03d}'
                if (folder/'dispatch.json').exists():
                    dispatch=base.read(folder/'dispatch.json');dispatched+=1;requests.append(dispatch['id'])
                    if not (folder/'validated.json').exists():
                        path=Path.home()/'.axmap/bridge/requests'/f"{dispatch['id']}.json"
                        state=base.read(path) if path.exists() else {}
                        pending.append({'clip':c['clip_sha256'],'chunk':i,'request_id':dispatch['id'],
                          'bridge_state':state.get('state'),'raw_saved':(folder/'raw-output.json').exists(),
                          'validation_error':base.read(folder/'validation-error.json') if (folder/'validation-error.json').exists() else None,
                          'image_coverage_rejection':base.read(folder/'image-coverage-rejection.json') if (folder/'image-coverage-rejection.json').exists() else None,
                          'protocol_tool_rejection':base.read(folder/'protocol-rejection.json') if (folder/'protocol-rejection.json').exists() else None,
                          'scope_deviation':base.read(folder/'scope-violation.json') if (folder/'scope-violation.json').exists() else None,
                          'resend_prohibited':True})
                raw+=(folder/'raw-output.json').exists()
                if (folder/'validated.json').exists():
                    v=base.read(folder/'validated.json');e=base.read(folder/'image-tool-evidence.json')
                    assert e['session_id']==p.binding_for_clip(c)['session_id']
                    assert i==validated,'Noncontiguous accepted chunks'
                    validated+=1;core+=len(base.read(folder/'input.json')['core_samples'])
                    if e.get('protocol_compliant') is False:
                        scope.append(i);bad_images+=len(base.read(folder/'input.json')['core_samples'])
                if (folder/'validation-error.json').exists():reject.append(i)
            images+=core
            if dispatched:
                assert base.sha(p.REPO/c['labels_path'])==c['labels_sha256']
                assert base.sha(p.REPO/c['project_path'])==c['project_sha256']
            if scope:bad.append(c['clip_sha256'])
            cs.append({'clip':c['clip_sha256'],'planned_chunks':c['chunks'],'validated_chunks':validated,
              'core_images':core,'planned_images':c['sample_count'],'dispatched':dispatched,'raw_outputs':raw,
              'scope_deviation_chunks':scope,'rejected_schema_chunks':reject,'complete':validated==c['chunks'],
              'human_reviewed':False,'replacement_reference_eligible':False,'media_path':c['media_absolute_path'],
              'old_label_path':c['labels_path'],'old_project_path':c['project_path'],
              'next_unvalidated_chunk':validated if validated<c['chunks'] else None})
        originals.append({'ordinal':o['ordinal'],'original':o['original_sha256'],'duration_s':o['duration_s'],
          'complete':all(c['complete'] for c in cs),'started':any(c['dispatched'] for c in cs),
          'scope_compliant':not any(c['scope_deviation_chunks'] for c in cs),'clips':cs})
    assert len(requests)==len(set(requests)),'Duplicate dispatch UUID'
    states=[base.read(x) for x in (p.ROOT/'worker-state').glob('*.json')]
    summary={'at':p.now(),'last_dispatch_utc':base.read(p.ROOT/'protocol.json')['last_dispatch_utc'],
      'stop_utc':base.read(p.ROOT/'protocol.json')['stop_utc'],'completed_originals':sum(o['complete'] for o in originals),
      'completed_scope_clean_originals':sum(o['complete'] and o['scope_compliant'] for o in originals),
      'started_originals':sum(o['started'] for o in originals),'completed_clips':sum(c['complete'] for o in originals for c in o['clips']),
      'prepared_clips':prepared,'validated_chunks':sum(c['validated_chunks'] for o in originals for c in o['clips']),
      'validated_core_images':images,'scope_deviation_core_images':bad_images,'scope_clean_core_images':images-bad_images,
      'dispatched_requests':len(requests),'scope_deviation_clips':bad,
      'pending_or_rejected_requests':pending,'workers':states,'originals':originals,'human_reviewed':False,
      'actual_model':None,'usage':None,'billed_cost':None,'old_references_unchanged_for_started_clips':True,
      'prior_pilot_completed_originals':20,'prior_pilot_core_images':1747,
      'cutoff_reached':p.now()>=base.read(p.ROOT/'protocol.json')['stop_utc']}
    p.write(p.ROOT/'checkpoint-summary.json',summary)
    return summary

def report():
    s=summarize();cutoff=s['cutoff_reached'];pending=len(s['pending_or_rejected_requests'])
    text=f'''# 17시40분 마감까지 AI100 라벨링을 얼마나 회수했는가?

| 항목 | 내용 |
|---|---|
| 작성 · 상태 | Codex · 2026-10-27 · {'마감 회수·미완료 분리' if cutoff else '판독 진행 중 체크포인트'} · {s['at']} |
| Jira | S15P31E109-193 · Story31 · Epic1 · 기존 Draft MR144 |
| 질문 | 사용자 제공4개AGY로17:40까지 판독하고18시 전 완료·실패·재개 위치를 공유할 수 있는가? |
| 대상 | 이전20원본35클립 제외, 남은80원본94클립의 고정 queue. TRAIN 우선·짧은 보존 길이 우선 |
| 정답 성격 | AI100 기존·새 참조 모두 미검수AI. reviewed 변경 없음·사람 정답 아님 |
| 평가 층 | 이미지 접근·구조·문맥 연속성·진행 및 마감 감사. 의미 정확도/학습 성능 평가 아님 |
| 판독 주체 | 사용자 제공4개 기존 AGY PID·대화 고정. 실제 provider/usage 미확인 |
| 기준선 · 상한 | 이전20원본은 중복 판독하지 않음. 전체80개 완료를 주장하지 않음 |
| 개발 · 평가 분할 | allocation·노출 이력 보존, TRAIN→validation→test queue. 현재 처리된 split은 아래와 원문 참조 |
| 매칭 · 허용 오차 | 경계 F1·IoU 매칭 없음.1fps actual decoded PTS와 이미지 SHA 보존 |
| 모델 · 비용 | 기존 사용자 모델 설정 유지. 새 모델 프로세스·직접API0, actual_model/usage/billed_cost=null |
| 예산 | 새 전송17:25중단·기존 요청17:40까지 회수.32core+2overlap·read_file 묶음≤16 |
| 코드 · 자료 | until1740.py·continuation_runner.py·collect_deadline.py·runs/until1740-v1/ |

![마감 회수 흐름](figures/until1740.svg)

**그림 1.** 네 콘솔은 서로 다른 원본을 맡고, 같은 클립은 같은 대화에서 순서대로 읽습니다.17:40 뒤에는 완료와 미완료를 나눠Git 정리합니다.

## 요약

**쉽게 말하면** 현재 추가로 완료한 원본은{s['completed_originals']}개,클립{s['completed_clips']}개,구조 회수{s['validated_chunks']}묶음·고유{s['validated_core_images']}이미지입니다. 전송{s['dispatched_requests']}요청 중 검증되지 않은 요청은{pending}개이며 아래에 따로 남깁니다. 이전20원본·1747이미지와 구분합니다. 모든 새 출력은 사람 의미 검수 전입니다.

## 1. 질문과 범위

사용자가17:40까지4개 AGY 판독 후Git 정리·18시퇴근을 지시했습니다.16:48부터 새 continuation을 시작했고 이전20개 원문/라벨링·벤치·억제 실험은 보존했습니다. 마지막 새 요청은17:25로 제한해 회수 여유15분을 뒀습니다.17:40에는 미확정 UUID를 남기고 제어기를 멈춥니다. 네이티브 모델 콘솔은 종료하지 않습니다.

## 2. 정답 자료

기존 manifest의 AI100·allocation·exposure를 유지하며 새 규칙은 기존v4 그대로입니다. 원본별 모든 보존 클립을 같은 세션에 고정하고 새 클립에서는 장면 상태를 초기화합니다. 기존 라벨·project·human reviewed 플래그를 변경하지 않습니다. 시작한 클립의 기존 라벨/project SHA를 체크포인트마다 확인합니다. 길이 우선 종료 편향으로 전체AI100·긴영상 일반화를 주장하지 않습니다.

## 3. 방법과 비교 대상

동일1fps·32core·2겹침, 각 JPEG 실제 read_file 영수증을 검증합니다. 반복 회차·짧은 관찰을 보존하고 S3/S4 병합은 수행하지 않습니다. 준비는 원본을 해시검증한 뒤 실제 decoded PTS와 추출이미지를 고정하는 기존 방식입니다. 전체80개를 미리 추출하지 않고 맡은 클립만 준비합니다. 전송 의도/UUID가 있으면 자동 재전송하지 않습니다.

## 4. 측정 방법

원본·클립·표본·전송·구조 회수 수를 구분합니다. 자기 공개 transcript 조회는 범위 이탈로 격리하며, 다른 외부 파일 읽기나 schema 실패는 해당 작업자를 멈춰 원문을 보존합니다. 이를 정상 대체 참조로 승인하지 않습니다. 학습/새 벤치·API비용·B2C지연 측정은 없습니다.

## 5. 결과

| 항목 | 값 | 반복 수 · 범위 |
|---|---:|---|
| 추가 완료 원본 | {s['completed_originals']} | 고정1회·남은80원본queue |
| 입력 범위 준수 추가 완료 원본 | {s['completed_scope_clean_originals']} | 의미 검수와 구분 |
| 시작 원본 | {s['started_originals']} | 일부 완료 포함 |
| 추가 완료 클립 | {s['completed_clips']} | 남은94클립queue |
| 준비 클립 | {s['prepared_clips']} | 이미지 추출만은 판독 완료 아님 |
| 구조 회수 묶음 | {s['validated_chunks']} | 검증된 core만 집계 |
| 고유 core 이미지 | {s['validated_core_images']} | 겹침·재열람 중복 제외 |
| 입력 범위 준수 core 이미지 | {s['scope_clean_core_images']} | 의미 검수와 구분 |
| 입력 범위 이탈 core 이미지 | {s['scope_deviation_core_images']} | 격리·대체 참조 승인 없음 |
| 전송 요청 | {s['dispatched_requests']} | UUID 중복 없음 |
| 미회수·거절 요청 | {pending} | 완료로 세지 않음 |
| 범위 이탈 클립 | {len(s['scope_deviation_clips'])} | 격리 |

## 6. 무엇을 놓쳤나(사례)

미처리 영상과 미완료 묶음은 checkpoint-summary.json의 originals/clips/next_unvalidated_chunk에 있습니다. 전송된 요청은 pending_or_rejected_requests의 정확한 UUID·bridge상태·원문 저장 여부·거절 사유로 재개합니다. 이 요청을 다시 보내면 중복 판독할 수 있으므로 먼저 회수해야 합니다. 단순 제출·준비·부분 표본을 전체 영상 완료로 바꾸지 않습니다.

## 7. 다음 단계에 주는 것(제안)

마감 후 저장된 미확정 요청을 원래 콘솔에서 먼저 회수하고, 그 다음 미검증 묶음을 같은 세션·같은 영상 문맥으로 재개할 수 있습니다. 새 세션이 필요하면 문맥 이전을 별도 기록해야 하며 임의로 다른 콘솔로 옮기지 않습니다. 모든 새 관찰은 미검수AI이고 사람 검수나 전체 학습 확대를 자동 승인하지 않습니다.

## 8. 한계와 비용

짧은 TRAIN을 먼저 처리하므로 이 완료 속도를 전체80개·긴영상에 일반화하지 않습니다. 실제모델·청구usage는미확인, 비용0이라는뜻이 아닙니다.1fps 사이 사건과 가려진 동작을 규칙만으로 복원하지 않습니다. 이전 파일럿의 의미 오류 반례도 남아 있습니다. 자기 이력 조회는 프로토콜 이탈이지만 그 자체로 라벨 오류/외부 정답 유입을 입증하는 것은 아닙니다.

## 9. 재현

until1740.py prepare→run,report_until1740.py 순서입니다. 고정 protocol·selection·배정과 각클립 preparation-receipt·input·prompt·send-intent·dispatch·공개원문·이미지영수증·검증결과를 함께 보존합니다.17:25/17:40 cutoff가 지난 현재 protocol로 새 전송하지 않습니다. 다음 실행은 새 사용자 승인과 새시간 protocol이 필요합니다. [코드 읽기](http://127.0.0.1:18766/read/S15P31E109-193)를 제공합니다.

## 10. 정정 이력

첫 시작에서w3은 Models & Quota 조회창 때문에 idle 확인이 안 됐습니다. 현재PID·시작시각·해당화면을 확인해 Escape만 보내닫고 같은콘솔에서 재개했습니다. 설정변경·새모델시작·중복전송없음. quota-modal-close-w3.json에조치를남겼습니다. 실패/범위이탈/형식거절/마감미회수는별도보존합니다. Task193은계속진행중입니다.

중간공유 publisher의 한국어 본문이 PowerShell stdin 변환으로 깨진 것을 원격Chrome에서 확인해 UTF8직접 템플릿으로 수정했습니다. 이전소스·publisher-utf8-fix.json을 보존하며 라벨원문·모델요청은 영향없습니다. 수정후 원격본문이 한국어로 읽히고 Draft/Open·Mentions issue S15P31E109-193이며 Closes/Will close문구가 없음을 확인했습니다. remote-mr-verification.json에 기록했습니다.

17:10 Git공유의 첫 시도는 갱신중인 worker-state/w1.json을 인덱싱하다 short read가 발생해 멈췄습니다. 동일 판독 결과를 두번째 게시 시도에서 공유했으며 새모델요청이나 라벨재판독은 없었습니다. publish-1710.log와 published-1710.json에 실패와 게시SHA·시도수를 보존했습니다.

마지막w2의 f857a250 chunk3은 제공된입력 외에 이전같은클립 chunk2 input과 자기공개 transcript를 읽었고, Select-String 명령도구로 이력을 조회했습니다. 엄격수집기가 거절한 뒤 정확한요청UUID·명령SHA·경로를 검토해 별도파생수집기로 이미지영수증·구조만 회수했습니다. 명령을재실행하거나 새모델요청하지않았고 protocol_compliant:false·replacement_reference_eligible:false로격리했습니다. 첫복구helper의문자열인용구문오류와 추가이전입력조회거절,최종격리회수이력은 w2-recovery-attempts.json·protocol-rejection.json·w2-quarantine-recovery.json 및 파생수집기 두버전에보존했습니다. 원래 read_file 전용 수집기·규칙은수정하지않았습니다.

마지막w0의 2e269ac7 chunk4는34장 중16장만 열람하고 표본142~159의18장을 누락해 거절했습니다. 원문은보존하되 읽지않은이미지를추정해 검증출력으로만들지않았습니다. image-coverage-rejection.json에정확한표본과실제읽기순서를남겼고 마감후재요청하지않았습니다.
'''
    (p.HERE/'report/until1740.md').write_bytes(text.encode('utf8'))
    svg=(p.HERE/'report/figures/suppression20.svg').read_text('utf8')
    for a,b in [('supp20','until1740'),('같은 점수의 후보 억제만 줄이는 실험','17시40분까지 네 콘솔 판독과 마감 회수'),
      ('점수와 임계값을 고정하고3초 후보를 재현한 뒤2초1초0초로 억제를 줄여 비교한다.','기존20원본을 제외한 영상을 네 콘솔에 배정하고17시25분 전송 중단·17시40분 회수 후 완료와 미완료를 Git에 보존한다.'),
      ('고정18D 점수','미처리80원본'),('임계값·지원 고정','기존20원본 제외'),('3초 후보 재현','AGY4콘솔'),('원래107개 일치','영상별 문맥 고정'),
      ('2·1·0초 억제','17:25전송중단'),('다른 조건은 동일','17:40회수 종료'),('17원본 경계 벤치','Git마감 정리'),('P·R·누락·출력/분','완료·미완료 구분')]:svg=svg.replace(a,b)
    (p.HERE/'report/figures/until1740.svg').write_bytes(svg.encode('utf8'))
    print({k:s[k] for k in ['completed_originals','validated_chunks','validated_core_images','dispatched_requests']})

if __name__=='__main__':report()
