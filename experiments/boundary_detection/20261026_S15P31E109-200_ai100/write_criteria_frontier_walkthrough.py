"""Eight read-only entry points: field evidence is not model quality or new selection."""
from pathlib import Path
import sys
R=Path(__file__).resolve().parents[3];sys.path.insert(0,str(R/'tools/code_reader'));from make_examples import build
B='experiments/boundary_detection/20261026_S15P31E109-200_ai100/';P=B+'audit_label_criteria_frontier.py';V=B+'verify_label_criteria_frontier.py'
specs=[
('inputs','1. 개발125의원본경로/해시고정',P,'for a in allocation:',3,'과거4를제외한125project/CSV를같은OID·SHA로읽습니다. 라벨·flags·분할·가중치는수정하지않고원본/label/project경로를감사기록에남깁니다.'),
('model','2. 저장model과reported actual/unknown구분',P,"for receipt in j.get('provider_receipts'",6,'top-level model문자열을자동실행증거로쓰지않고actual_model보고필드와unknown을별도로셉니다. 필드출현수를유일APIcall/비용/독립annotation수로바꾸지않습니다.'),
('geometry','3. 구간/검수상태를품질등급으로쓰지않음',P,"for k,s in enumerate(j['segments']):",10,'구간범위/겹침과reviewed:false상태를보존합니다. AI100사용승인과metadata검사는의미정확도검증이나검수상태가중을뜻하지않습니다.'),
('cohorts','4. promptcohort의clip분모밀도구분',P,'for split,prompt in sorted',3,'train v5가4388/4427참조를차지합니다. topversion/count/길이밀도는기술통계이며버전의품질/인과나독립원본수로추론하지않습니다.'),
('frontier','5. 기존30설정의P/R frontier만재집계',P,'for x in table:',4,'다른설정의P/R동시우세여부로기존비지배24점을찾습니다. 새threshold/모델평가·기존후보재선택을하지않습니다.'),
('folds','6. 고정출력을held원본그룹별합산',P,'for x in table:',14,'같은OOF30설정의3held그룹을90요약으로재집계합니다. 기존고정선형P55.13~63.62%구성민감도이며새독립CV점수가아닙니다.'),
('verify','7. CSV7543행과별도skyline검산',V,'for x in a:',17,'125CSVheader·구간/라벨7543행을JSON과대조합니다. 뒤에서precision순skyline으로frontier24와fold90합도독립대조하며새정책은추가하지않습니다.'),
('plot','8. 고정결과그래프도새선택아님',B+'report_label_criteria_frontier.py',"for kind,color,marker,label in",8,'기존선형/tree15설정을그려tradeoff와기존선택만표시합니다. Pretendard텍스트SVG/PNG를내보내고SVG폰트를내장했으며모든조건최고pipeline이라고부르지않습니다.')]
sources=[(i,t,p,m,n,e,'원본metadata·CSV·기존OOFraw','해시/일치도/고정frontier·해석근거','출처/기준/버전/실측/선택역할을분리합니다.','같은policyID나reviewed상태가품질을증명하나요?','아니요. 의미기준의동일성/품질우열은별도검증대상이며이감사는읽기전용으로현재입력과정책을보존합니다.') for i,t,p,m,n,e in specs]
edges=[{'from':a[0],'to':b[0],'kind':'reading_order','source_ids':[b[0]],'explanation':'감사흐름을이해하는읽기순서이며직접함수호출주장아님'} for a,b in zip(specs,specs[1:])]
build('S15P31E109-200','라벨기준 metadata와 기존 OOF frontier를 어떻게 과장 없이 읽는가?',sources,edges)
