"""Persist observations made by the agent from all twelve original-frame sheets."""
from collections import Counter
from cache_scores import HERE,core

FN='''low|142.5초에 손·숟가락 움직임과 김이 보이나 조미료·채소 정체는 판별하기 어렵다.
timing|224~228초에도 볶고 있다. 용기로 옮기는 명확한 장면은 234초 부근으로 사람 단계 시작 226초보다 늦다.
timing|2.788초 무렵 검은 알갱이가 나타나고 3~4초에 추가 투입된다. 선택 경계 6초는 늦다.
quiet|6.566~10.566초 고기가 끓으며 놓여 있다. 조리 시작은 큰 물체 변화가 없는 전환이다.
timing|52.5초까지 계란·채소가 보이고 53.5초 이후 그릇이 접근한다. 명확한 투입은 58초 부근이다.
quiet|241~245초 이미 빈 팬을 긁는 동작이 이어져 243초 자체는 구별하기 어렵다.
quiet|빈 팬 옆에서 0.5~2초에 손이 화구 조절부로 접근한다. 팬 내용물 변화는 작다.
quiet|4초에 기름이 이미 보이며 6~8초 퍼진다. 선택된 4초와 사람의 가열 단계 6초가 다르다.
competition|41초 양파 투입 후 손이 물러나고 42초에 팬이 조용해진다. 41초 예측이 인접 참조와 경쟁한다.
competition|47.5~48.5초 양파·손 움직임 뒤 손이 물러난다. 49초 예측이 인접 참조와 경쟁한다.
timing|116~117.5초 고기 투입 뒤 118~120초 섞기 시작이다. 선택된 116초는 조리 단계보다 빠르다.
competition|171~172초 버섯 투입 뒤 173초부터 잠시 놓여 있다. 172초 예측이 인접 참조와 경쟁한다.
timing|42~43.5초 그릇이 접근하고 44~46초 음식이 들어간다. 참조 41.5초보다 명확한 단서가 늦다.
low|69~70초 쌀 용기가 보이고 70.5초 흰 쌀 더미가 생긴다. 실제 변화에도 경계 점수가 낮다.
low|113.5~114.5초 김이 중심을 가리고 115~117초 손·작은 그릇이 보인다. 조미료 정체는 불확실하다.
low|145.5초 그릇과 조각이 접근하고 146~147.5초 투입된다. 실제 변화에도 점수가 낮다.
quiet|242.5~246.5초 빈 팬 긁기가 계속된다. 선택된 246초는 참조보다 1.5초 늦다.'''.splitlines()
FP='''start|빈 팬 준비와 숟가락·기름 취급이며 0초부터 시작한 첫 단계 안이다.
repeat|계란을 깨서 넣는 동작이며 6~22.5초의 넓은 계란 투입 단계 안이다.
repeat|계란 투입과 그릇·손 움직임이 계속된다.
repeat|계란을 다시 깨서 넣는 같은 단계의 반복 동작이다.
repeat|22.5~51초 단계 안에서 계란·채소를 젓는다.
repeat|같은 단계에서 숟가락으로 젓고 뒤집는다.
repeat|같은 단계에서 젓고 뒤집는 동작이 이어진다.
repeat|55~56초 갈색 재료 그릇이 도착한다. 51초 시작 단계의 뒤쪽 세부 동작이다.
repeat|젓기 뒤 68.5~70초 흰 그릇이 보인다. 재료 정체는 불확실하며 같은 단계 안이다.
repeat|95~96초 흰 쌀 더미와 용기 취급이 보이며 83~142.5초 단계 안이다.
repeat|135~136초 흰 알갱이·숟가락 투입이 보이나 정체는 불확실하다. 사람 단계 경계 142.5초보다 빠르다.
repeat|205~206초 숟가락 투입·젓기이며 142.5~226초 단계 안이다.
repeat|234.5~236초 투명 용기로 담는 명확한 동작이다. 사람 서빙 시작은 226초다.
repeat|같은 서빙 단계에서 다음 떠담기가 이어진다.
repeat|같은 서빙 단계에서 다시 떠서 옮긴다.
repeat|남은 밥을 용기에 반복해서 담는다.
repeat|팬의 남은 밥을 긁어 모으며 서빙 단계 안이다.
repeat|그릇·국자로 남은 밥을 긁어 담는다.
timing|4~6초 후추 알갱이 투입이 이어진다. 참조 2.288초보다 늦어 FN03과 연결된다.
timing|13초부터 도구가 들어와 고기를 움직인다. 참조 조리 시작 8.566초보다 늦다.
repeat|8.566~108.3초의 긴 단계 안에서 고기를 젓고 뒤집는다.
repeat|같은 고기 조리 단계의 반복 젓기다.
repeat|채소 투입 108.3초 이전 고기 젓기다.
repeat|109~113초 계속되는 채소 투입이다. 109초 예측 외의 추가 경계다.
start|처음 시작한 기름·준비 단계 안에서 손·숟가락이 움직인다.
repeat|14~15초 계란 투입이며 사람 단계 시작 5.5초 이후의 세부 동작이다.
quiet|20~24초 계란이 놓여 있고 표면 조리 변화가 보인다. 명확한 새 동작은 보이지 않는다.
repeat|25~52.5초 단계 안에서 계란·채소를 젓고 뒤집는다.
repeat|같은 단계에서 뒤집기가 계속된다.
repeat|50초 잠시 놓인 뒤 51.5초 도구가 움직인다. 새 재료 투입은 보이지 않는다.
timing|58.5~60초 갈색 음식이 들어간다. 참조 52.5초보다 명확한 단서가 늦다.
repeat|91초 쌀·도구 취급이며 88초 시작한 쌀 투입 단계 안이다.
repeat|98초 이후 쌀 그릇을 다시 취급하는 같은 단계의 동작이다.
repeat|206~207.5초 투명 용기에 담으며 사람 서빙 시작 199.5초 이후다.
repeat|다음 용기와 떠담기 동작이 같은 서빙 단계에서 이어진다.
repeat|199.5~243초 서빙 단계에서 남은 밥을 긁는다.
repeat|258~262초 이미 빈 팬을 긁는 같은 정리 단계의 반복이다.
repeat|49~116초 조리 단계 안에서 55~57초 양파를 젓는다.
repeat|70~73초 같은 양파 조리 단계의 반복 젓기다.
repeat|80초 이후 같은 양파 조리 단계에서 젓는다.
quiet|95.5~97.5초 양파가 대체로 놓여 있다. 손·도구는 98.5초에 접근한다.
repeat|109.5~112초 같은 양파 조리 단계에서 젓는다.
repeat|173~246초 조리 단계 안에서 208~210초 내용물·숟가락이 움직인다.
repeat|211~212.5초 잠시 놓인 뒤 213초부터 다시 젓는다.
repeat|221~225초 숟가락 움직임이 이어지는 같은 단계다.
start|0.5~1.5초 화구 조절부를 만지고 3초에 불꽃이 보인다. 첫 단계 안이다.
start|불꽃이 있는 팬 옆에서 손이 물러나는 첫 단계의 동작이다.
quiet|9~13초 기름 무늬가 퍼진다. 새 손·도구 동작은 보이지 않는다.
quiet|11~15초 기름이 놓여 있으며 명확한 새 동작은 보이지 않는다.
quiet|17~21초 기름이 놓여 있으며 명확한 새 동작은 보이지 않는다.
repeat|43초 양파를 젓고 45초 손이 물러난다. 35~125초 단계 안이다.
repeat|85.5~86초 같은 양파 조리 단계에서 젓는다.
repeat|104초 이후 같은 양파 조리 단계에서 젓는다.
repeat|116초 이후 같은 양파 조리 단계에서 젓는다.
repeat|128~130초 붉은 재료가 들어간다. 125초 시작 단계가 이미 투입·젓기를 포함한다.
repeat|152~154초 고기·양파를 젓고 155초 잠시 놓는다. 같은 단계다.
quiet|177~178초 도구 움직임 뒤 179~181초 조용하다. 새 단계 단서는 작다.
timing|181.5~182초 쌀 용기가 도착하고 182.5~184초 쌀 더미가 생긴다. 참조 185초보다 빠르다.
repeat|191초 쌀 위 소스가 이미 있고 193.5~195초 도구가 움직인다. 185~281초 단계 안이다.
repeat|30~31초 채소·용기를 취급하고 뒤집는다. 14~41.5초 단계 안이다.
repeat|39~41초 같은 단계에서 도구로 젓는다.
timing|44~45.5초 갈색 음식이 든 그릇과 투입이 보인다. 참조 41.5초보다 늦다.
repeat|41.5~69.5초 단계에서 52초 도구로 젓고 뒤집는다.
timing|74초 이미 들어간 쌀을 도구로 젓는다. 참조 쌀 투입 69.5초보다 늦다.
repeat|170~172초 흰 그릇에 떠담으며 168.5~244.5초 서빙 단계 안이다.
repeat|같은 단계에서 그릇으로 반복해서 담는다.
repeat|202.5~205초 투명 용기에 담는 같은 서빙 단계다.
repeat|남은 밥을 다시 떠담는 같은 단계다.
repeat|236.5초 이후 작은 금속 그릇과 함께 남은 것을 긁는다.
repeat|서빙 단계 안에서 팬을 긁고 그릇의 음식을 취급한다.
timing|244~248초 빈 팬 긁기이며 참조 244.5초보다 선택점 246초가 1.5초 늦다.
repeat|249~253초 같은 빈 팬 긁기가 이어지고 251.5초 이후 손·그릇이 보인다.'''.splitlines()

def main():
    cases=core.read(HERE/'runs/baseline_audit/cases.json');assert len(FN)==17 and len(FP)==72 and len(cases)==89
    records=[];counters=Counter()
    for kind,notes in [('FN',FN),('FP',FP)]:
        subset=[c for c in cases if c['kind']==kind]
        for n,(c,line) in enumerate(zip(subset,notes),1):
            category,observation=line.split('|',1);counters[kind+'_'+category]+=1
            frame=HERE/'runs/baseline_audit/individual'/f'{kind}{n:02d}.jpg'
            records.append(dict(case_id=f'{kind}{n:02d}',kind=kind,video_id=c['video_id'],oid=c['oid'],time_s=c['time_s'],
                category=category,observation=observation,evidence=str(frame),evidence_sha256=core.sha(frame),
                assignment_ambiguous=c['assignment_ambiguous'],review_type='agent visual inspection of sampled original-frame contact sheets; not human review',
                uncertainty='Nominal OpenCV sampling timestamps; ingredient identity only stated where visually evident; causal model explanation is an inference.'))
    core.dump(HERE/'runs/baseline_audit/visual_observations.json',dict(records=records,counts=dict(counters),
        pages_viewed=list(range(1,13)),contexts=89,frames=623,labels_modified=False))
    print(dict(counters))

if __name__=='__main__':main()
