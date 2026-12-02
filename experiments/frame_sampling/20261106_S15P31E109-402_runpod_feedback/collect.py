"""종료 뒤에도 볼륨의 작은 원문·로그를 수집한다. 키는 저장소 밖에서만 읽는다."""
import argparse
import hashlib
import json
from pathlib import Path

import boto3
from botocore.config import Config
from botocore.exceptions import ClientError

HERE=Path(__file__).resolve().parent


def main():
    ap=argparse.ArgumentParser();ap.add_argument('--attempt',choices=['v1','v2','v3'],required=True);a=ap.parse_args()
    values=dict(line.split('=',1) for line in (Path.home()/'.config/runpod/credentials.env').read_text().splitlines() if '=' in line)
    client=boto3.client('s3',endpoint_url='https://s3api-eu-ro-1.runpod.io',region_name='eu-ro-1',
        aws_access_key_id=values['RUNPOD_S3_ACCESS_KEY'],aws_secret_access_key=values['RUNPOD_S3_SECRET_KEY'],
        config=Config(signature_version='s3v4',connect_timeout=10,read_timeout=30,retries={'max_attempts':1},s3={'addressing_style':'path'}))
    root=(HERE/'runs'/a.attempt).resolve();root.mkdir(parents=True,exist_ok=True)
    prefix='feedback402/20261106_'+a.attempt+'/'
    receipt=[]
    for page in client.get_paginator('list_objects_v2').paginate(Bucket='f1fzlowvs2',Prefix=prefix):
        for item in page.get('Contents',[]):
            name=item['Key'][len(prefix):]
            if name.startswith('out/'):
                relative='pod/'+name[4:]
            elif name.startswith('logs/') and name.endswith('.log'):
                relative='worker_logs/'+name[5:-4]+'.txt'
            elif name in ['EXIT_CODE','STOP']:
                relative='worker_logs/'+name+'.txt'
            else:continue
            if item['Size']>15_000_000:continue
            path=(root/relative).resolve()
            if not path.is_relative_to(root):raise ValueError('Invalid artifact path')
            raw=client.get_object(Bucket='f1fzlowvs2',Key=item['Key'])['Body'].read()
            safe=raw
            for value in values.values():
                if value:safe=safe.replace(value.encode(),b'[REDACTED]')
            path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(safe)
            receipt.append({'key':item['Key'],'local':relative,'source_sha256':hashlib.sha256(raw).hexdigest(),
                'saved_sha256':hashlib.sha256(safe).hexdigest(),'credential_redacted':raw!=safe})
    # JSON의 길이가 같아도 상태는 달라질 수 있어 마지막 수집에서는 모두 다시 읽는다.
    (root/'collection.json').write_text(json.dumps(receipt,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps({'attempt':a.attempt,'artifacts':len(receipt),'redacted_files':sum(r['credential_redacted'] for r in receipt)}))


if __name__=='__main__':main()
