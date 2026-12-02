# Spreadsheet answer labels: transcription notes

Source: `source/로보터블_조리영상 정답 라벨 데이터.xlsx` (SHA-256 `b48d19fa85c8e867bbf6bf3ba5e21506753312e875ef3eba2fd8c02a8457cd9e`), 15 sheets.
These are a separate answer set, kept outside `Dataset/`. They are not Dataset labels.

## Rules

Rules for labels/*.csv:
  * "A~B": start=A, end=B. A right side without minutes inherits the left's ("1분 7~12" -> 67..72).
  * single time ("46초") or empty end ("0초~ 초"): end = next row's start (point event if equal).
  * label text: surrounding whitespace stripped; otherwise unchanged.
  * a reversed range is corrected only when it is unambiguous and the correction is logged.
Overlaps and gaps between rows are kept as written.

Benchmark boundaries are the start of every row after the first (deduplicated, 0 s excluded).

## Per-sheet notes

### 김치우동1
- row 2: '00초' has no end; end set to next start 2 s
- rows 6-7: gap 42-44 s; kept

### 김치우동2
- no normalization needed

### 김치우동 3
- row 2: '00초' has no end; end set to next start 1 s
- row 6: '46초' has no end; end set to next start 47 s
- row 22: '2분 54초' has no end; end set to next start 175 s
- row 25: '3분 4초' has no end; point event
- rows 28-29: gap 298-300 s; kept

### 토마토 파스타 1
- row 32: empty time cell, skipped (label '')
- row 2: '0초' has no end; point event
- row 10: '1분 59초' has no end; end set to next start 120 s
- row 21: '4분 17초' has no end; end set to next start 258 s
- row 5: starts 5 s before previous row ends (10 s); kept

### 토마토 파스타2
- row 2: '0초~ 초' has no end; end set to next start 3 s
- row 19: '2분 34초' has no end; end set to next start 155 s

### 토마토 파스타3
- rows 22-23: gap 154-169 s; kept

### 리조또1
- no normalization needed

### 리조또2
- no normalization needed

### 리조또3
- row 11: '1분17초~1분10초' -> 61-70 s (start '1분17초' read as 1분1초: previous row ends at 1분1초 and this row ends at 1분10초, so 77 s would reverse the range)

### 불고기1
- no normalization needed

### 불고기2
- row 7: starts 40 s before previous row ends (42 s); kept

### 불고기3
- no normalization needed

### 필라프1
- rows 15-16: gap 162-171 s; kept

### 필라프2
- no normalization needed

### 필라프3
- row 5: starts 10 s before previous row ends (12 s); kept
