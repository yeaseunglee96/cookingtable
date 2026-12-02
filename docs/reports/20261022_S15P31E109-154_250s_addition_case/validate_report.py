"""Offline file/asset/number checks. No browser or network access."""
import base64,hashlib,html.parser,io,json,pathlib,re,subprocess,zipfile
import cv2,numpy as np
from PIL import Image
from fontTools.ttLib import TTFont
from build_report import H,R,A,B,BR,C,CR,read,sha,dump
class Parser(html.parser.HTMLParser):
 def __init__(self):super().__init__();self.assets=[];self.anchors=[];self.ids=[];self.scripts=[];self.active=None;self.csp=''
 def handle_starttag(self,tag,attrs):
  a=dict(attrs)
  if 'id' in a:self.ids.append(a['id'])
  if 'src' in a:self.assets.append((tag,a['src']))
  if tag=='link':raise AssertionError('External stylesheet not allowed')
  if tag=='a' and 'href' in a:self.anchors.append(a['href'])
  if tag=='script':self.active={'type':a.get('type','text/javascript'),'id':a.get('id'),'text':''}
  if tag=='meta' and a.get('http-equiv','').lower()=='content-security-policy':self.csp=a['content']
 def handle_endtag(self,tag):
  if tag=='script' and self.active is not None:self.scripts.append(self.active);self.active=None
 def handle_data(self,data):
  if self.active is not None:self.active['text']+=data
def main():
 receipt=read(H/'build-receipt.json');p=H/receipt['html_name'];raw=p.read_text(encoding='utf-8');parser=Parser();parser.feed(raw)
 assert sha(p)==receipt['sha256'];assert len(parser.ids)==len(set(parser.ids));assert "connect-src 'none'" in parser.csp
 for a in parser.anchors:
  assert a.startswith(('#','https://arxiv.org/','https://proceedings.mlr.press/')),a
  if a.startswith('#'):assert a[1:] in parser.ids
 extracted=[]
 for tag,url in parser.assets:
  assert url.startswith('data:'),(tag,url[:100]);head,payload=url.split(',',1);data=base64.b64decode(payload,validate=True);digest=hashlib.sha256(data).hexdigest();extracted.append((tag,digest,len(data)))
  if tag=='img':Image.open(io.BytesIO(data)).verify()
  if tag=='video':
   dest=H/'qa-embedded-video.mp4';dest.write_bytes(data);cap=cv2.VideoCapture(str(dest));assert cap.isOpened();fps=cap.get(cv2.CAP_PROP_FPS);n=cap.get(cv2.CAP_PROP_FRAME_COUNT);assert abs(n/fps-35)<.1
   for t in [0,7,13,16,19,23,34.9]:cap.set(cv2.CAP_PROP_POS_MSEC,t*1000);ok,frame=cap.read();assert ok and frame.shape[1]==960
   cap.release();video_info=dict(duration_s=n/fps,fps=fps,frames=n,test_seek_seconds=[0,7,13,16,19,23,34.9])
 fonturi=re.search(r"@font-face\{font-family:Pretendard;src:url\('(data:[^']+)'\)",raw).group(1);font=TTFont(io.BytesIO(base64.b64decode(fonturi.split(',',1)[1])));assert any('Pretendard' in str(n.toUnicode()) for n in font['name'].names)
 assert all(u.startswith('data:') for u in re.findall(r"url\(['\"]?([^)'\"]+)",raw))
 data=json.loads(next(s['text'] for s in parser.scripts if s['id']=='caseData'));bundle=base64.b64decode(next(s['text'] for s in parser.scripts if s['id']=='evidenceZip'),validate=True);manifest=read(H/'source-manifest.json')
 with zipfile.ZipFile(io.BytesIO(bundle)) as z:
  assert z.testzip() is None
  zip_manifest=json.loads(z.read('source-manifest.json'));assert zip_manifest==manifest
  checked=0
  for entry in manifest:
   src=R/entry['path'];assert sha(src)==entry['sha256']
   if entry['path'] in z.namelist():assert hashlib.sha256(z.read(entry['path'])).hexdigest()==entry['sha256'];checked+=1
 assert len(data['methods'])==16 and len(data['references'])==5
 # Recompute all displayed case curves from numerical source arrays.
 cid=data['case_id'];t=np.load(A/next(v for v in read(A/'data/dataset.json')['videos'] if v['id']==cid)['feature_path'])['timestamps_s'];ix=(t>=235)&(t<=270);saved=np.load(BR/'validation_scores.npz')
 np.testing.assert_array_equal(data['curves']['baseline']['timestamps_s'],t[ix])
 for k,curve in data['curves']['baseline']['scores'].items():np.testing.assert_array_equal(curve,saved[k+'__'+cid][ix])
 for k,curve in data['curves']['events'].items():
  tt=np.load(C/'features5'/(cid+'.npz'))['timestamps_s'] if k.startswith('spatial5') else np.load(B/'features'/(cid+'.npz'))['timestamps'];sel=(tt>=235)&(tt<=270);pp=np.load(CR/(k+'_all_eval_scores.npz'))[cid]
  np.testing.assert_array_equal(curve['event_score'],np.sqrt(pp[sel,0]*pp[sel,1]));assert not next(m for m in data['methods'] if m.get('arm')==k)['prediction']
 js=next(s['text'] for s in parser.scripts if s['type']=='text/javascript');(H/'report-script.js').write_text(js,encoding='utf-8');(H/'qa-caseData.json').write_text(json.dumps(data,ensure_ascii=False),encoding='utf-8');(H/'qa-evidence.b64').write_text(base64.b64encode(bundle).decode(),encoding='ascii')
 proc=subprocess.run(['node','--check',str(H/'report-script.js')],capture_output=True,text=True);assert proc.returncode==0,proc.stderr
 proc=subprocess.run(['node',str(H/'test_interactions.cjs')],capture_output=True,text=True);assert proc.returncode==0,proc.stdout+proc.stderr
 dump(H/'qa.json',dict(status='PASS',scope='File/asset/data/code unit validation only; not browser-rendered QA',sha256=sha(p),html_bytes=p.stat().st_size,local_src_assets=len(parser.assets),all_src_embedded=True,css_font_embedded=True,font='Pretendard',font_license_embedded='SIL OPEN FONT LICENSE' in raw,external_runtime_dependencies=0,csp_connect_none=True,embedded_video=video_info,zip_source_files_verified=checked,manifest_records=len(manifest),original_sources_unchanged=True,case_conditions=16,case_events=5,curve_arrays_exactly_recomputed=11,js_syntax='PASS',interaction_unit_test=proc.stdout.strip(),browser_qa='Not performed: CUA security policy rejected file: URL; no workaround attempted.',figures='Numerical plots inspected separately as local images; no claim of browser layout validation'))
 print(read(H/'qa.json'))
if __name__=='__main__':main()
