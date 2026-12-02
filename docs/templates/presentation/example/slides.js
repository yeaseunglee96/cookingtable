// 예시 덱: 모든 레이아웃과 부품을 한 번씩 보여 줍니다. 내용은 자리표시이고, 수치는 모두 "예시 값"입니다(실제 측정 아님).
// 새 발표는 이 파일을 복사해 내용만 바꿉니다. 화면 모양은 tokens.css·deck.css에서만 고칩니다.
'use strict';
const C = require('../components.js');

const photo = (label, tone, extra = {}) => C.photo({ src: C.placeholder(label, tone), caption: '사진 설명 자리 · 출처와 시점을 적습니다', alt: label, ...extra });
const SERIES = [{ name: '대상 A', color: 1 }, { name: '대상 B', color: 2 }, { name: '대상 C', color: 3 }];

module.exports = {
  title: '발표 디자인 시스템 예시',
  slides: [
    {
      layout: 'cover', tag: '발표 분류 자리',
      title: ['발표 제목 첫 줄', '둘째 줄은 회색으로'],
      lead: '한두 문장으로 이 발표가 무엇을 말하는지 적습니다. 제목은 두 줄까지만 씁니다.',
      meta: [['발표일', '0000-00-00'], ['발표자', '이름 자리'], ['관련 작업', '작업 키 자리']],
      right: photo('표지 사진 자리', 0, { fill: true }),
      notes: ['표지: 어두운 장(B). 오른쪽은 사진이나 큰 그림 하나만 둡니다.'],
    },
    {
      layout: 'bodyA', tag: '본문 A · 밝은 장',
      title: ['핵심 주장 한 줄', '그 근거를 회색 둘째 줄로'],
      blocks: [['무엇을 했나', '설명 블록은 두 개입니다. 각 블록은 서너 줄 안으로 씁니다.'], ['왜 중요한가', '**굵게**로 한 군데만 강조합니다. 나머지는 회색 본문입니다.']],
      right: photo('본문 사진 자리', 2) + C.stats([
        { label: '큰 숫자 이름', value: '42', unit: '%', delta: { text: '12%p', up: true }, basis: '예시 값 · 측정 조건(자료·기준·날짜)을 여기에' },
        { label: '두 번째 숫자', value: '0.73', basis: '예시 값 · 비교 기준을 함께 적습니다' },
        { label: '세 번째 숫자', value: '1,280', unit: '개', delta: { text: '80개', up: false }, basis: '예시 값 · 줄어든 값은 ▼와 회색' },
      ]),
      foot: '바닥 줄: 이 장의 수치 출처나 한계를 한 줄로 적습니다.',
      notes: ['본문 A: 왼쪽 제목과 설명 두 칸, 오른쪽 사진과 큰 숫자 카드 2~3개.', '수치 카드의 basis에는 반드시 측정 조건을 씁니다.'],
    },
    {
      layout: 'section', no: '01', title: ['장 구분 제목', '이 장에서 답할 질문'],
      lead: '장 구분은 번호·제목·한 문장만 둡니다.',
      notes: ['장 구분: 어두운 장. 장이 바뀐다는 신호만 줍니다.'],
    },
    {
      layout: 'wide', tag: '비교 표',
      title: ['여러 방법을 한 표로', '고른 열은 바탕색과 글자로 함께 표시'],
      body: C.table({
        caption: '방법 비교 (예시 값)',
        columns: ['방법', '방법 1', '방법 2 (고른 것)', '방법 3'],
        pick: 2, numeric: [1, 2, 3],
        rows: [
          ['지표 1', '0.41', '0.58', '0.47'],
          ['지표 2 (초)', '12.0', '8.5', '10.1'],
          ['조건 충족', { no: '아니요' }, { yes: '예' }, { yes: '예' }],
          ['비용', '낮음', '중간', '높음'],
        ],
      }),
      foot: '표: 숫자 열은 오른쪽 정렬, 충족 여부는 ✓/✕ 글자로. 색만으로 구분하지 않습니다.',
      notes: ['비교 표: pick으로 고른 열을 강조합니다. 열 이름에도 "(고른 것)"을 적습니다.'],
    },
    {
      layout: 'wide', tag: '그래프', cols: 2,
      title: ['같은 시간축의 점, 오른쪽에 개수 막대', '색은 대상마다 고정'],
      body: [
        C.dots({
          caption: '시간축 위의 사건 위치 (예시 값)', series: SERIES,
          axis: { max: 120, ticks: [0, 20, 40, 60, 80, 100, 120], label: '시간 (초)', unit: '초' },
          rows: [
            { label: '대상 A', sub: '설명 자리', series: 1, points: [6, 19, 33, 47, 58, 71, 90, 104, 113] },
            { label: '대상 B', sub: '설명 자리', series: 2, points: [12, 40, 66, 98] },
            { label: '대상 C', sub: '설명 자리', series: 3, points: [25, 61, 88] },
          ],
        }),
        C.bars({
          caption: '분당 개수 (예시 값)', unit: '개/분', series: SERIES,
          items: [{ label: '대상 A', value: 4.5, series: 1 }, { label: '대상 B', value: 2, text: '2.0', series: 2 }, { label: '대상 C', value: 1.5, series: 3 }, { label: '무작위', sub: '기준선', value: 1.8, series: 'neutral' }],
        }),
      ],
      foot: '그래프: 값은 막대 끝·줄 끝에 직접 적고, 범례도 둡니다. 마우스를 올리면 값이 뜹니다.',
      notes: ['데이터 색은 --ds-data-1~3 순서 고정, 기준선·무작위는 회색(--ds-data-neutral).'],
    },
    {
      layout: 'wide', tag: '단계 흐름',
      title: ['입력에서 결과까지 세 단계', '각 단계의 문제를 ✓/✕로'],
      body: [
        C.flow([
          { title: '1단계 이름', text: '이 단계가 하는 일을 한두 문장으로 적습니다.', note: '잘 된 점 한 줄', state: 'ok' },
          { title: '2단계 이름', text: '입력과 출력을 함께 적으면 흐름이 읽힙니다.', note: '문제 한 줄', state: 'bad' },
          { title: '3단계 이름', text: '마지막 단계의 결과물을 적습니다.', note: '아직 판단 전' },
        ]),
        C.stats([
          { label: '단계 1 수치', value: '00', basis: '예시 값' },
          { label: '단계 2 수치', value: '00', basis: '예시 값' },
          { label: '단계 3 수치', value: '00', basis: '예시 값' },
        ], { row: true }),
      ],
      notes: ['흐름: 3~4단계. 상태가 없는 단계는 바탕만 회색입니다.'],
    },
    {
      layout: 'bodyB', tag: '본문 B · 어두운 장',
      title: ['강조하고 싶은 장', '어두운 바탕으로'],
      lead: '설명 문단은 세 줄 안으로 씁니다.',
      list: [['목록 항목 제목', '한 줄 설명'], ['두 번째 항목', '한 줄 설명'], ['세 번째 항목', '한 줄 설명']],
      right: photo('세로 사진 자리', 3, { fill: true }),
      notes: ['본문 B: 왼쪽 제목·설명·목록, 오른쪽 세로로 긴 사진 하나.'],
    },
    {
      layout: 'bodyB', tag: '셔터 전환', transition: 'shutter',
      title: ['찰칵 하고 넘어오는 장', '사진이 한 장씩 찍힙니다'],
      lead: '이 장으로 넘어올 때 셔터가 닫혔다 열리고, 아래 사진들이 차례로 나옵니다. 움직임 줄이기 설정에서는 처음부터 다 보입니다.',
      right: photo('뷰파인더 자리', 1, { fill: false }) + '<div style="height:16px"></div>'
        + C.strip([0, 1, 2, 3, 4].map(k => ({ src: C.placeholder(k + 1 + '번째 장면', k), caption: '장면 ' + (k + 1) + ' · 0' + k + '초' }))),
      notes: ['셔터 전환은 사용자가 장을 넘길 때만 돕니다. 주소(#8)로 바로 열면 정지 화면입니다.', '소리는 막대의 "소리 켬/끔"으로 끕니다.'],
    },
    {
      layout: 'closing', tag: '마무리',
      title: ['정리 한 줄', '다음에 할 일을 회색으로'],
      buttons: ['다음 결정 자리', '자료 위치 자리'],
      list: [['정리 1', '한 줄 요약'], ['정리 2', '한 줄 요약'], ['남은 일', '담당·시점이 정해졌으면 함께']],
      notes: ['마무리: 어두운 장. 결론과 다음 할 일만.'],
    },
  ],
};
