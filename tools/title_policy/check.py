"""Git·PR/MR·Jira 제목의 한국어 변경 설명을 검사합니다."""
import argparse
import re
from pathlib import Path

def problem(title):
    if not title.strip():
        return '제목이 비어 있습니다.'
    if '\n' in title or '\r' in title:
        return '제목은 한 줄로 작성하세요.'
    # 분류 태그만 한국어인 영어 제목도 거부합니다.
    description = re.sub(r'\[[^\]]*\]', ' ', title)
    description = re.sub(r'\b[A-Z][A-Z0-9]*-\d+\b', ' ', description)
    if not re.search(r'[가-힣]', description):
        return '분류 태그 밖의 변경 내용도 한국어로 작성하세요. 예: [S15P31E109-234] 함수 위치 이동과 코드 간격 개선'
    return None

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--kind', choices=['commit', 'mr', 'jira'], required=True)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument('--title')
    source.add_argument('--file', type=Path)
    args = parser.parse_args()
    title = args.title
    if args.file:
        lines = args.file.read_text(encoding='utf-8-sig').splitlines()
        title = lines[0] if lines else ''
    error = problem(title)
    if error:
        parser.exit(1, '한국어 제목 검사 실패: ' + error + '\n')
    print('한국어 제목 검사 통과')

if __name__ == '__main__':
    main()
