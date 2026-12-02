"""운영 27B 서비스 소스에 새 내부 endpoint만 더한 후보를 만든다. 전체 worktree·운영 변경 없음."""
from pathlib import Path
import hashlib
import io
import json
import shutil
import subprocess
import tarfile
import tempfile

ROOT=Path(__file__).resolve().parents[4]
OPERATING_SOURCE='a2f8e2a677accc934a84653b1c429cf38b024292'
FILES=['src/main/java/com/robotable/app/DashboardParticipation.java','src/test/java/com/robotable/app/DashboardParticipationTest.java']

def main():
    folder=Path(tempfile.mkdtemp(prefix='robotable-787-service-')).resolve()
    assert folder.parent==Path(tempfile.gettempdir()).resolve()
    archive=subprocess.check_output(['git','archive',OPERATING_SOURCE,'services/app-service'],cwd=ROOT)
    with tarfile.open(fileobj=io.BytesIO(archive)) as tar:
        for item in tar.getmembers():
            path=(folder/item.name).resolve()
            if not path.is_relative_to(folder) or item.issym() or item.islnk():raise RuntimeError('지원하지 않는 소스 경로')
        tar.extractall(folder,filter='data')
    service=folder/'services/app-service'
    hashes={}
    for name in FILES:
        src=ROOT/'services/app-service'/name
        target=service/name;target.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(src,target)
        hashes[name]=hashlib.sha256(src.read_bytes()).hexdigest()
    record={'operating_source':OPERATING_SOURCE,'overlay_sha256':hashes,'service':str(service),'production_changed':False}
    (folder/'candidate.json').write_text(json.dumps(record,ensure_ascii=False,indent=2),encoding='utf-8')
    print('CANDIDATE_SOURCE',str(service),flush=True)
    subprocess.run(['docker','run','--rm','--pull=never','-v',str(service)+':/work','-v',str(Path.home()/'.m2')+':/root/.m2','-w','/work','maven:3.9.11-eclipse-temurin-17','mvn','-q','-Dtest=DashboardParticipationTest,ProdJwtTest','package'],cwd=ROOT,check=True)
    jar=service/'target/app-service-0.1.0-SNAPSHOT.jar'
    record.update(jar=str(jar),jar_sha256=hashlib.sha256(jar.read_bytes()).hexdigest(),jar_bytes=jar.stat().st_size)
    (folder/'candidate.json').write_text(json.dumps(record,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(record,ensure_ascii=False),flush=True)

if __name__=='__main__':main()
