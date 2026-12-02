import os, json, hashlib, subprocess
from pathlib import Path
video=Path(os.environ["TEMP"])/"robotable-qa-31s.mp4"
if not video.exists(): subprocess.run(["ffmpeg","-v","error","-f","lavfi","-i","testsrc2=size=160x284:rate=5:duration=31","-c:v","libx264","-pix_fmt","yuv420p","-movflags","+faststart","-an","-y",str(video)],check=True)
out=Path(__file__).parent/"evidence"/"cafe-flow.json"
from playwright.sync_api import sync_playwright
with sync_playwright() as p:
 b=p.chromium.launch(channel='msedge',headless=True);page=b.new_page(viewport={'width':360,'height':780});page.route('**/api/**',lambda route:route.abort())
 page.goto('http://localhost:18974/',wait_until='domcontentloaded');page.get_by_text('화면을 눌러 시작하세요').click();page.get_by_text('건너뛰기',exact=True).click();page.get_by_text('로그인 없이 둘러볼게요').click();page.wait_for_timeout(500)
 with page.expect_file_chooser() as f:page.get_by_text('찍어 둔 영상 고르기',exact=False).first.click()
 f.value.set_files(os.path.join(os.environ['TEMP'],'robotable-qa-31s.mp4'));page.wait_for_timeout(1800)
 page.get_by_text('단계 나누기',exact=True).click();page.wait_for_timeout(4500);page.get_by_text('요리 영상이 맞아요, 직접 나눌게요',exact=True).click();page.wait_for_timeout(1500);page.get_by_label('1단계 단계 1').click();page.get_by_label('1단계 이름').fill('준비');page.get_by_text('여기서 둘로 나누기',exact=True).click();page.get_by_text('레시피 카드 만들기',exact=True).click();page.wait_for_timeout(1200);page.get_by_text('기록장에 저장하기',exact=True).click();page.wait_for_timeout(1500);page.get_by_text('동의 없이 저장',exact=True).click();page.wait_for_timeout(1800);page.get_by_text('카페 후기',exact=True).first.click();page.wait_for_timeout(1000);body=page.locator('body').inner_text(); assert '아래 사진을 함께 올려요' in body and '실제 조리 시간과는 다를 수 있어요' in body; assert not any(x in body for x in ['2인분','난이도 쉬움','냉장고에 있던','팬 하나']); result={'source':'31초 합성 패턴, 모든 /api 차단, 동의 없이 기기 저장, 외부 게시 안 함','sha256':hashlib.sha256(video.read_bytes()).hexdigest(),'destination':page.url.split('?')[0],'body':body};out.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8');print('cafe preview validated:',page.url);page.go_back();page.wait_for_timeout(800);assert '/card' in page.url;print('back to card:',page.url);b.close()
