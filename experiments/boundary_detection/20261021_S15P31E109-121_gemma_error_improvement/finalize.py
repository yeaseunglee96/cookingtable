"""Register local evidence without rewriting prior experiment index bytes."""
import csv,io,json,hashlib
from cache_scores import HERE,ROOT,OLD,core

def main():
    assert core.read(HERE/'verification.json')['status']=='passed'
    assert core.read(HERE/'followup_verification.json')['status']=='passed'
    outcome=core.read(HERE/'outcome.json');assert outcome['status']=='analysis_complete_improvement_not_achieved' and not outcome['adopted']
    models=[]
    for family,expected_steps,count in [('train_v1',200,30),('localize_v1',300,15)]:
        files=sorted((HERE/'runs'/family).glob('*/seed*/receipt.json'));assert len(files)==count
        for p in files:
            r=core.read(p);assert r['steps']==expected_steps and core.sha(p.parent/'best.pt')==r['checkpoint_sha256']
            models.append(dict(receipt=p.relative_to(HERE).as_posix(),receipt_sha256=core.sha(p),checkpoint_sha256=r['checkpoint_sha256'],steps=r['steps']))
    assert len(models)==45 and sum(m['steps'] for m in models)==10500
    index=ROOT/'experiments/index.csv';before=index.read_bytes();reader=csv.DictReader(io.StringIO(before.decode('utf-8-sig')));fields=reader.fieldnames;existing=list(reader);ids={r['id'] for r in existing}
    pending=core.read(OLD/'pending_index_registration.json');row116=pending['intended_row']
    row121=dict(id=HERE.name,kind='experiment',family='boundary_detection',path=HERE.relative_to(ROOT).as_posix(),title='Gemma TCN 89개 원본 오류 분석과 4가지 개선 실험',status='in_progress',
        reference_status='individual_reviewed_true_personal_fixed_split_development_exposed',report_path=(HERE/'report.md').relative_to(ROOT).as_posix(),depends_on=OLD.name,
        notes='S15P31E109-121;89errorcontexts623originalframes;4finitevalidationselectedtrials;45newmodels10500updates;simultaneousrecallFPimprovementNOTachieved;baselinekept;576newselectedarraysbitwise576graphrows;Jirainprogress;API0;localuncommittedunshared')
    newrows=[r for r in [row116,row121] if r['id'] not in ids]
    if newrows:
        buffer=io.StringIO(newline='');writer=csv.DictWriter(buffer,fieldnames=fields,lineterminator='\r\n');writer.writerows(newrows)
        payload=(b'' if before.endswith(b'\n') else b'\r\n')+buffer.getvalue().encode('utf-8')
        with index.open('ab') as f:f.write(payload)
    after=index.read_bytes();assert after.startswith(before)
    rows=list(csv.DictReader(io.StringIO(after.decode('utf-8-sig'))))
    for row in [row116,row121]:assert len([r for r in rows if r['id']==row['id']])==1
    core.dump(HERE/'index_registration.json',dict(at=core.now(),prior_sha256=hashlib.sha256(before).hexdigest(),after_sha256=core.sha(index),prior_bytes_preserved=True,appended_ids=[r['id'] for r in newrows],
        resolved_prior_pending_record=(OLD/'pending_index_registration.json').relative_to(ROOT).as_posix(),historical_pending_record_unchanged=True,status121='in_progress',status116='completed'))
    core.dump(HERE/'completion.json',dict(at=core.now(),status='analysis_and_four_trials_complete_improvement_goal_unmet',adopted=False,baseline_retained=True,
        models=models,report_sha256=core.sha(HERE/'report.md'),verification_sha256=core.sha(HERE/'verification.json'),followup_verification_sha256=core.sha(HERE/'followup_verification.json'),
        limitations=['Original clips analyzed through sampled frames, not exhaustive playback or new human review.','Test is development exposed.','No simultaneous recall and FP improvement; Jira121 remains in progress.'],paid_calls=0))
    print(json.dumps(dict(models=len(models),updates=sum(m['steps'] for m in models),appended_ids=[r['id'] for r in newrows],prior_bytes_preserved=True)),flush=True)

if __name__=='__main__':main()
