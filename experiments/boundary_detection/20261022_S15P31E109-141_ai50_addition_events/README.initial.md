# AI50 반복 투입 사건 TCN

Jira [S15P31E109-141](https://ssafy.atlassian.net/browse/S15P31E109-141), Parent S1 Epic1 / 대표 벤치마크 Story31. 선행134의 AI50-only Gemma·KTS·TCN 경계 검출에 독립 투입 사건 가지를 추가한다.

실행 중이다. 최종 실측은 [보고서](runs/events_v1/report.md), [영상·그래프 동기화 보기](runs/events_v1/review.html), [사건별 수치](runs/events_v1/case_240_265.json), [검증](runs/events_v1/verification.json)에 기록한다. 아직 생성되지 않은 결과를 성공으로 간주하지 않는다.

투입 TCN은 전체 영상을 훑되 각 시점의 짧은 앞뒤 문맥을 본다. 비교 범위는1fps±3/7초,5fps±1.4/3초다. 5fps±1.4초는15개 관측,±3초는31개 관측이다. 고정 화면 특징과 이전시점1fps Gemma를 결합하므로 손·그릇 추적 또는5fps Gemma 재인코딩으로 표현하지 않는다. 직전차분과이전시점hold가추가과거관측을참조한다.

AI50 기존50원본65클립/30·16·4분할 유지. 과거32편 입력0. reviewed:false 보존. 참조는 사람 정답이 아닌 미검수 AI이며 영어 label 규칙으로 투입 후보를 추출한다. bcf4b4eacff3 원본은학습·정상화·체크포인트·모델·임계값 선택에서제외한다. 다른검증15편에서선택하고사례와기존노출test4에그대로적용한다. 대상은이미실패가노출된개발사례이므로블라인드일반화성능을주장하지않는다.

protocol.json은특징추출/학습전에고정했다. event-audit.json에는원래segment index,정확한구간,reviewed상태와평가가능여부를보존한다. 기존unknown의시작·끝·중심제외규칙때문에후보전체와평가수량이다르다. 라벨/체크박스를수정하지않는다.

실행은선행134의runtime/Scripts/python.exe로extract.py,experiment.py --run <새이름>,verify.py --run <이름>,report.py --run <이름>순이다. 모든모델은로컬RTX4050에서학습하며유료API는호출하지않는다. 실행소스·프로토콜·해시·가중치·실패로그·실측시간을보존한다. Gitpush/merge는수행하지않는다.

공통experiments/index.csv는타세션선점중이어서등록대기기록을남긴다. 원본128/134및다른세션파일을변경하지않는다.
