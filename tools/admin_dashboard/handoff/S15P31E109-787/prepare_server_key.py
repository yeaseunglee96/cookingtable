"""운영 담당자가 Linux 서버에서 sudo로 실행하는 준비 도구. 키 내용은 출력하지 않는다.
기존 키를 재사용하고 이번 기능의 전용 경로만 준비한다. 서비스 재시작·Nginx reload는 수행하지 않는다.
"""
import os
from pathlib import Path
import pwd
import re
import secrets

def main():
    if os.name != 'posix' or os.geteuid() != 0:
        raise SystemExit('Linux 서버에서 운영 담당자가 sudo로 실행해 주세요.')
    group = pwd.getpwnam('robotable-app').pw_gid
    directory = Path('/etc/robotable-dashboard')
    key_file = directory/'participation.key'
    nginx_file = Path('/etc/nginx/snippets/robotable-dashboard-participation-key.conf')
    if any(p.is_symlink() for p in [directory,key_file,nginx_file]):
        raise SystemExit('전용 설정 경로의 심볼릭 링크를 확인해 주세요. 변경하지 않았습니다.')
    directory.mkdir(mode=0o750,exist_ok=True)
    os.chown(directory,0,group);os.chmod(directory,0o750)
    if key_file.exists():
        value=key_file.read_text(encoding='ascii').strip()
        if not re.fullmatch('[A-Za-z0-9_-]{43,128}',value):
            raise SystemExit('기존 전용 키 형식이 잘못됐습니다. 덮어쓰지 않았습니다.')
    else:
        value=secrets.token_urlsafe(32)
        fd=os.open(key_file,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o640)
        with os.fdopen(fd,'w',encoding='ascii') as f:f.write(value+'\n')
    os.chown(key_file,0,group);os.chmod(key_file,0o640)
    # nginx master는 root로 이 파일을 읽고 worker 설정에는 메모리로 전달한다.
    fd=os.open(nginx_file,os.O_WRONLY|os.O_CREAT|os.O_TRUNC,0o600)
    os.fchmod(fd,0o600)
    with os.fdopen(fd,'w',encoding='ascii') as f:
        f.write('proxy_set_header X-Robotable-Dashboard-Key "'+value+'";\n')
    os.chown(nginx_file,0,0)
    print('전용 키와 Nginx 헤더 파일을 준비했습니다. 키 내용은 출력하지 않았습니다.')
    print('APP_DASHBOARD_KEY_FILE=/etc/robotable-dashboard/participation.key')
    print('APP_DASHBOARD_PUBLIC_ORIGIN=https://k15e109.p.ssafy.io')

if __name__=='__main__':main()
