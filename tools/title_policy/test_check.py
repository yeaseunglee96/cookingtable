import unittest
from check import problem

class KoreanTitles(unittest.TestCase):
    def test_actual_description_must_be_korean(self):
        for title in ['Fix reader spacing', '[S1][기준합의] Improve title policy', 'Draft: [S15P31E109-198] Enforce Korean titles', 'S15P31E109-234: reader navigation']:
            with self.subTest(title=title): self.assertIsNotNone(problem(title))

    def test_identifiers_can_remain_unchanged(self):
        for title in ['S15P31E109-198: Git과 Jira 제목 한국어 검사', 'Draft: [S15P31E109-234] ingest 위치 이동', '[S1][기준합의] API 요청 결과 검증']:
            with self.subTest(title=title): self.assertIsNone(problem(title))

    def test_empty_and_multiline(self):
        self.assertIsNotNone(problem(''))
        self.assertIsNotNone(problem('한국어 제목\n영어 설명'))

if __name__ == '__main__': unittest.main()
