"""이 실행의 Pod만 만드는 외부 예산 감시기. 키 값과 Pod 환경을 출력하지 않는다."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import signal
import subprocess
import tempfile
import time

import boto3
from botocore.config import Config
from botocore.exceptions import ClientError
def budget_seconds(rate,already_spent,max_minutes):
    return int(min((18-already_spent)/rate*3600,max_minutes*60, max(0,(datetime(2026,11,7,4,30,tzinfo=timezone.utc)-datetime.now(timezone.utc)).total_seconds())))

HERE=Path(__file__).resolve().parent
PREFIX='s4train498/20261107_v1'
BUCKET='f1fzlowvs2'


def write(path, value):
    tmp=path.with_suffix('.tmp');tmp.write_text(json.dumps(value,ensure_ascii=False,indent=2)+'\n');tmp.replace(path)


def mcp(name, args=None):
    helper=Path.home()/'.local/share/runpod-mcp/call.mjs'
    with tempfile.TemporaryDirectory(prefix='runpod-call-') as tmp:
        p=Path(tmp)/'args.json';p.write_text(json.dumps(args or {}));p.chmod(0o600)
        r=subprocess.run(['node',str(helper),name,str(p)],capture_output=True,text=True,timeout=65)
    lines=r.stdout.strip().splitlines()
    result=json.loads(lines[-1]) if lines else {'isError':True}
    if r.returncode or result.get('isError'):
        # API 거절은 키를 지운 뒤 제한된 오류 정보만 보존한다.
        message=json.dumps(result,ensure_ascii=False)
        private=Path.home()/'.config/runpod/credentials.env'
        for line in private.read_text().splitlines():
            if '=' in line:message=message.replace(line.split('=',1)[1],'[REDACTED]')
        raise RuntimeError('RunPod MCP operation failed: '+name+' '+message[:2500])
    return result['result']


def main():
    ap=argparse.ArgumentParser();ap.add_argument('--attempt',choices=['v1','v2','v3','v4','v5','v6','v7'],default='v1');ap.add_argument('--resume-upload',action='store_true');ap.add_argument('--gpu',default='NVIDIA GeForce RTX 5090')
    ap.add_argument('--code-variant',choices=['original','stable'],default='original');ap.add_argument('--reserved-rate',type=float,default=1.25)
    ap.add_argument('--max-minutes',type=int,default=90);ap.add_argument('--reuse-s3-prefix');ap.add_argument('--reuse-train-prefix');a=ap.parse_args()
    global PREFIX
    PREFIX='s4train498/20261107_'+a.attempt
    if not 0<a.reserved_rate<=2.65:raise ValueError('Rate outside registered ceiling')
    out=HERE/'runs'/a.attempt;out.mkdir(parents=True,exist_ok=True)
    if (out/'pod.json').exists():raise RuntimeError('Existing attempt preserved; do not create duplicate Pod')
    private=Path.home()/'.config/runpod'
    values=dict(line.split('=',1) for line in (private/'credentials.env').read_text().splitlines() if '=' in line)
    s3=boto3.client('s3',endpoint_url='https://s3api-eu-ro-1.runpod.io',region_name='eu-ro-1',
        aws_access_key_id=values['RUNPOD_S3_ACCESS_KEY'],aws_secret_access_key=values['RUNPOD_S3_SECRET_KEY'],
        config=Config(signature_version='s3v4',connect_timeout=10,read_timeout=20,retries={'max_attempts':1},s3={'addressing_style':'path'}))
    def remote_json(key):
        try:return json.loads(s3.get_object(Bucket=BUCKET,Key=f'{PREFIX}/{key}')['Body'].read())
        except ClientError as e:
            if e.response['Error']['Code'] in ['NoSuchKey','404']:return None
            raise
    billing=mcp('list-pod-billing',{'lastN':1,'bucketSize':'day'})
    observed_spent=billing['metadata']['totals']['totalAmount']
    local_increment=sum(json.loads(p.read_text()).get('estimated_pod_usd',0) for p in (HERE/'runs').glob('*/shutdown.json'))
    spent=max(observed_spent,11.820677072722092+local_increment)
    write(out/'billing_before.json',billing)
    seconds=budget_seconds(a.reserved_rate,already_spent=max(spent,11.820677072722092),max_minutes=a.max_minutes)
    if seconds<600:raise RuntimeError('Insufficient budget after reserve')
    pods=mcp('list-pods')
    if pods.get('pods'):raise RuntimeError('Other Pods are active; shared budget is not isolated')
    if s3.list_objects_v2(Bucket=BUCKET,Prefix=PREFIX+'/',MaxKeys=1).get('KeyCount',0):
        if not a.resume_upload or not (out/'controller_error.json').exists():
            raise RuntimeError('Remote attempt exists; preserved')
        if s3.list_objects_v2(Bucket=BUCKET,Prefix=PREFIX+'/out/',MaxKeys=1).get('KeyCount',0):
            raise RuntimeError('Remote outputs exist; preserve previous execution')
        rejections=out/'creation_rejections';rejections.mkdir(exist_ok=True)
        (rejections/(str(time.time_ns())+'.json')).write_bytes((out/'controller_error.json').read_bytes())
    for name in ['core.py','read_s3.py','train.py','evaluate.py','self_guard.py','verify_reuse.py','verify_training.py','dev_inputs.json','train_targets.json','s3_windows.json','prompt_read.txt']:
        source=(HERE/'stable'/name) if a.code_variant=='stable' and name in ['core.py','train.py','evaluate.py'] else HERE/name
        s3.upload_file(str(source),BUCKET,f'{PREFIX}/code/{name}')
    s3.upload_file(str(HERE/'start.sh'),BUCKET,f'{PREFIX}/start.sh')
    spec={'name':'S15P31E109-498-s4-improve-'+a.attempt,'cloud':'SECURE','gpu':{'id':a.gpu,'count':1,'minCudaVersion':'12.8'},
          'dataCenterIds':['EU-RO-1'],'image':'runpod/pytorch:1.0.2-cu1281-torch280-ubuntu2404',
          'disk':45,'mounts':{'network':[{'volumeId':BUCKET,'path':'/workspace'}]},
          'entrypoint':['/bin/bash','-c'],'cmd':[f'bash /workspace/{PREFIX}/start.sh'],
          'env':{'LIMIT_SECONDS':str(seconds),'S4_ROOT':'/workspace/'+PREFIX},'ports':[],'startSsh':False,'startJupyter':False}
    if a.reuse_s3_prefix:
        if a.reuse_s3_prefix!='s4train497/20261106_v4':raise ValueError('Unregistered S3 reuse source')
        source=a.reuse_s3_prefix
        rr=json.loads(s3.get_object(Bucket=BUCKET,Key=source+'/out/s3_rows.json')['Body'].read())
        failures=json.loads(s3.get_object(Bucket=BUCKET,Key=source+'/out/s3_failures.json')['Body'].read())
        refs=json.loads((HERE/'train_targets.json').read_text())['clips']
        if failures or set(rr)!=set(refs):raise ValueError('Incomplete S3 reuse source')
        for clip,ref in refs.items():
            if sorted(r['t'] for r in rr[clip])!=list(range(0,ref['n'],3)):raise ValueError('S3 timestamps incomplete')
        for name in ['s3_windows.json','train_targets.json','prompt_read.txt']:
            if s3.get_object(Bucket=BUCKET,Key=source+'/code/'+name)['Body'].read()!=(HERE/name).read_bytes():raise ValueError('S3 reuse input changed')
        spec['env']['S3_REUSE_ROOT']='/workspace/'+source
        write(out/'reuse_source.json',{'prefix':source,'clips':len(rr),'frames':sum(len(v) for v in rr.values()),'fresh_s3_calls':0})
    if a.reuse_train_prefix:
        if a.reuse_train_prefix!='s4train498/20261107_v5':raise ValueError('Unregistered training source')
        source=a.reuse_train_prefix
        rep=json.loads(s3.get_object(Bucket=BUCKET,Key=source+'/out/train_report.json')['Body'].read())
        if rep.get('epochs_done')!=2 or rep['log'][-1]['step']!=70:raise ValueError('Incomplete trained checkpoints')
        for ep in [1,2]:s3.head_object(Bucket=BUCKET,Key=source+f'/out/train/ckpt_ep{ep}/adapter_model.safetensors')
        spec['env']['S4_TRAIN_ROOT']='/workspace/'+source+'/out/train'
        spec['env']['REUSE_S4_CALLS_ROOT']='/workspace/'+source+'/out'
        write(out/'reuse_training_source.json',{'prefix':source,'fresh_training_steps':0,'source_epochs':2})
    write(out/'pod_spec.json',spec)
    write(out/'budget.json',{'cap_usd':20,'prior_pod_billing_usd':spent,'reserve_usd':2,
          'observed_pod_billing_usd':observed_spent,'local_estimated_increment_usd':local_increment,'reserved_hourly_usd':a.reserved_rate,'max_seconds':seconds,'billing_scope':billing['metadata']['query'],
          'not_a_provider_spending_limit':True})
    pod_id=None;stopped=False;create_attempted=False;started=time.monotonic()
    def interrupt(signum,frame):raise KeyboardInterrupt()
    for sig in [signal.SIGTERM,signal.SIGINT]:signal.signal(sig,interrupt)
    try:
        create_attempted=True
        runtime_spec=json.loads(json.dumps(spec));runtime_spec['env']['RUNPOD_API_KEY']=values['RUNPOD_API_KEY']
        created=mcp('create-pod',{'body':runtime_spec})
        pod=created.get('pod',created)
        pod_id=pod['id']
        # Pod 환경 변수와 SSH 정보는 저장하지 않는다.
        safe={k:v for k,v in pod.items() if k in ['id','name','status','desiredStatus','price','cost','costPerHr','costPerHour','gpu','dataCenterId','dataCenter']}
        write(out/'pod.json',safe)
        print(json.dumps({'pod_created':pod_id,'gpu':a.gpu,'max_seconds':seconds,'remaining_after_reserve':18-spent}),flush=True)
        # 실제 할당 단가를 확인하고 모르면 상한 단가 예약을 유지한다.
        rates=[pod.get(k) for k in ['cost','costPerHr','costPerHour'] if isinstance(pod.get(k),(int,float))]
        if isinstance(pod.get('price'),(int,float)):rates.append(pod['price'])
        if rates and max(rates)>a.reserved_rate:raise RuntimeError('Allocated rate exceeds reservation')
        errors=0
        while time.monotonic()-started<seconds-60:
            elapsed=time.monotonic()-started
            try:
                progress=remote_json('out/progress.json')
                done=remote_json('out/DONE.json')
                if progress:write(out/'progress.json',progress)
                status={'elapsed_s':round(elapsed),'estimated_pod_usd':round(elapsed*a.reserved_rate/3600,4),'progress':progress,'done':done}
                write(out/'controller_status.json',status)
                print(json.dumps(status),flush=True)
                if done:break
                # 오류 종료도 성공으로 세지 않고 외부에서 삭제한다.
                try:
                    exit_code=s3.get_object(Bucket=BUCKET,Key=f'{PREFIX}/EXIT_CODE')['Body'].read().decode().strip()
                except ClientError as e:
                    if e.response['Error']['Code'] in ['NoSuchKey','404']:exit_code=None
                    else:raise
                if exit_code is not None:
                    write(out/'worker_exit.json',{'exit_code':exit_code});break
                errors=0
            except Exception as e:
                errors+=1;write(out/'observation_error.json',{'type':type(e).__name__,'count':errors})
                if errors>=3:break
            time.sleep(25)
    except BaseException as e:
        write(out/'controller_error.json',{'type':type(e).__name__,'message':str(e) if isinstance(e,RuntimeError) else 'details withheld'})
        raise
    finally:
        if not pod_id and create_attempted:
            # 생성 응답이 유실돼도 같은 실행 이름의 Pod를 찾아 중복 생성 없이 회수한다.
            try:
                matches=[p for p in mcp('list-pods').get('pods',[]) if p.get('name')==spec['name']]
                if len(matches)==1:pod_id=matches[0]['id']
            except Exception:pass
        if pod_id:
            # 이 실행의 Pod 한 대만 종료하며 API 장애 재시도도 제한한다.
            for attempt in range(3):
                try:mcp('delete-pod',{'id':pod_id});break
                except Exception:time.sleep(3)
            for attempt in range(4):
                try:
                    remaining=mcp('list-pods').get('pods',[])
                    stopped=not any(p.get('id')==pod_id for p in remaining)
                    if stopped:break
                except Exception:pass
                time.sleep(3)
            write(out/'shutdown.json',{'pod_id':pod_id,'confirmed_absent':stopped,'elapsed_s':round(time.monotonic()-started),
                 'estimated_pod_usd':round((time.monotonic()-started)*a.reserved_rate/3600,4),
                 'checked_at':datetime.now(timezone.utc).isoformat()})
            print(json.dumps({'pod_id':pod_id,'confirmed_absent':stopped}),flush=True)
            if not stopped:raise RuntimeError('Pod deletion not confirmed; requires immediate attention')
        try:write(out/'billing_after.json',mcp('list-pod-billing',{'lastN':1,'bucketSize':'day'}))
        except Exception:pass


if __name__=='__main__':main()
