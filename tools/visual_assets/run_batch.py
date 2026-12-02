"""명시한 한 단계만 평가합니다. 실패·중단된 호출을 자동으로 다시 보내지 않습니다."""
import argparse,json,hashlib
from evaluate import ROOT,RECORDS,evaluate
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--phase',choices=['baseline','candidate','confirm'],required=True);p.add_argument('--only',nargs='+',choices=['pipeline','context','comparison','review']);args=p.parse_args()
 revision='v1' if args.phase=='baseline' else 'v2'
 catalog=json.loads((ROOT/'tools/visual_assets/catalog.json').read_text(encoding='utf-8'))
 for asset in catalog['assets']:
  if asset['priority']!='P0':continue
  if args.only and asset['id'] not in args.only:continue
  run=args.phase+'-'+asset['id'];receipt=RECORDS/'responses'/f'{run}.json'
  if receipt.exists():
   state=json.loads(receipt.read_text(encoding='utf-8'))['state']
   if state!='accepted':raise RuntimeError('이전 실패가 있습니다. 자동 재시도하지 않습니다: '+run)
   print('이미 완료된 호출은 건너뜁니다: '+run,flush=True);continue
  image=ROOT/'tools/admin_dashboard/assets/visual-library'/asset['id']/f'{revision}.png'
  if args.phase=='confirm':
   candidate=json.loads((RECORDS/'responses'/('candidate-'+asset['id']+'.json')).read_text(encoding='utf-8'))
   if candidate['state']!='accepted' or candidate['image_sha256']!=hashlib.sha256(image.read_bytes()).hexdigest():raise RuntimeError('수정본 이미지가 바뀌었습니다. 같은 이미지의 반복 관찰이 아닙니다.')
  evaluate(image,run)
if __name__=='__main__':main()
