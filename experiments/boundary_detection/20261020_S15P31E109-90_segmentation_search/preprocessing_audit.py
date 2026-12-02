"""Inspect recorded resize/center-crop geometry without any encoder forward."""
import json
from pathlib import Path
import subprocess
import cv2
from PIL import Image,ImageDraw,ImageFont,ImageOps
from torchvision.transforms import Resize,CenterCrop,InterpolationMode
from search import HERE,ROOT,SNAPSHOT,sha,dump,table


def main():
    out=HERE/'runs/20261020_preprocessing_geometry_audit';out.mkdir(parents=True,exist_ok=False);(out/'images').mkdir()
    items=json.loads((SNAPSHOT/'protocol.json').read_text(encoding='utf-8'))['inputs'];rows=[]
    for i in items:
        cap=cv2.VideoCapture(str(ROOT/i['video']));w=int(cap.get(cv2.CAP_PROP_FRAME_WIDTH));h=int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT));cap.release()
        ratio=min(w,h)/max(w,h)
        rows.append(dict(video_id=i['id'],width=w,height=h,aspect_ratio=w/h,clip_approx_retained_area_fraction=ratio,dino_approx_retained_area_fraction=ratio*(224/256)**2))
    table(out/'geometry.csv',rows);samples=[];font=ImageFont.truetype('C:/Windows/Fonts/malgun.ttf',14)
    for vid,t in [('085047651fea',52),('07562391322b',127),('03c4a9ca683f',83)]:
        i=next(i for i in items if i['id']==vid);assert sha(ROOT/i['video'])==i['video_sha256'];cap=cv2.VideoCapture(str(ROOT/i['video']));cap.set(cv2.CAP_PROP_POS_MSEC,t*1000);ok,frame=cap.read();cap.release();assert ok
        h,w=frame.shape[:2];small=cv2.resize(frame,(320,round(h/w*320/2)*2),interpolation=cv2.INTER_AREA);im=Image.fromarray(cv2.cvtColor(small,cv2.COLOR_BGR2RGB))
        clip=CenterCrop(224)(Resize(224,interpolation=InterpolationMode.BICUBIC)(im));dino=CenterCrop(224)(Resize(256,interpolation=InterpolationMode.BICUBIC)(im));pad=ImageOps.pad(im,(224,224),method=Image.Resampling.BICUBIC,color='black')
        original=ImageOps.pad(im,(224,224),method=Image.Resampling.BICUBIC,color='white')
        canvas=Image.new('RGB',(960,290),'white');draw=ImageDraw.Draw(canvas);draw.text((8,4),f'{vid} / {t:.3f}s / source {w}x{h}',font=font,fill='black')
        for j,(name,picture) in enumerate([('Original fitted for display',original),('CLIP center-crop geometry',clip),('DINO center-crop geometry',dino),('Full-frame pad (no inference)',pad)]):
            canvas.paste(picture,(j*240+8,30));draw.text((j*240+8,260),name,font=font,fill='black')
        path=out/'images'/(vid+'.jpg');canvas.save(path,quality=92);samples.append(dict(video_id=vid,time_s=t,video_sha256=i['video_sha256'],image='images/'+path.name,image_sha256=sha(path)))
    dump(out/'validation.json',dict(status='passed',videos=len(items),samples=samples,source_sha256=sha(Path(__file__)),execution_code_commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),model_forwards=0,paid_api_calls=0,
                                  scope='Recorded geometric crop only. cv2 area resize approximates historical ffmpeg area pixels, not bit-identical encoder inputs. No normalized tensor values or learned model output used. Retained area is geometric, not object visibility.'))
    print(json.dumps(dict(status='complete',samples=samples)),flush=True)


if __name__=='__main__':main()
