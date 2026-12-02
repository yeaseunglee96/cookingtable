# 2026-10-14 폴더 정리

48개 영상과 63개 실행 스크립트를 새 구조로 이동했습니다. 영상 바이트와 PostgreSQL ID/수정 이력은 변경하지 않았습니다. 실제 미디어 43개는 전체 SHA256을 확인했고, 미다운로드 LFS 포인터 5개는 기존 OID와 파일 크기를 유지했습니다.

기존 영상 목록은 research/collections/에 보존하고 통합 목록은 video/manifest.csv에 작성했습니다. data/에는 영상이 남지 않습니다. 이전 output/의 보고서는 docs/reports/에 이동했습니다. 기존 실험 결과 폴더와 실행 영수증은 보존합니다.

청경채 볶음의 DB 버전 13, 8개 구간을 labels_작성자미입력.csv에 추출했습니다. 작성자와 검수 확정 여부를 새로 만들어 넣지 않았습니다. 전체 DB 라벨 이력의 이동 전 로컬 백업은 tmp/labels-history-before-folder-migration.json에 있습니다. Git 공유용 이력은 tools/manual_labeling/checkpoints/latest.json을 별도 export할 수 있습니다.

팀/개인 도구의 출력은 현재 선택 영상의 세 컬럼 CSV입니다. 저장소/DB 형식과 메모/불확실 판단은 유지되고, CSV에는 시작/종료/라벨만 포함합니다.

## 영상 이동 목록

| 이전 | 현재 |
|---|---|
| data/benchmark_1080p/zsDQ1FKTFqk_1080p.mp4 | video/청경채볶음_1080p_04m33s_477b9ab44f95/청경채볶음_1080p_04m33s_477b9ab44f95.mp4 |
| data/fixed_camera_cooking/9qLuNvkY5g0.mp4 | video/매운마늘가지볶음_720p_06m06s_3b6d62e70fb1/매운마늘가지볶음_720p_06m06s_3b6d62e70fb1.mp4 |
| data/fixed_camera_cooking/clips/FC01_oknkiMge7x4.mp4 | video/베니하나스타일닭고기볶음밥_720p_06m00s_d810f83f1538/베니하나스타일닭고기볶음밥_720p_06m00s_d810f83f1538.mp4 |
| data/fixed_camera_cooking/clips/FC02_IaxeDEBj2GQ.mp4 | video/볶음밥_720p_04m03s_add5e7e923a2/볶음밥_720p_04m03s_add5e7e923a2.mp4 |
| data/fixed_camera_cooking/clips/FC03_NcnkOMQtLaA.mp4 | video/제너럴쏘닭고기볶음_720p_03m24s_1c266be979b6/제너럴쏘닭고기볶음_720p_03m24s_1c266be979b6.mp4 |
| data/fixed_camera_cooking/clips/FC04_exlvwpy-d4E.mp4 | video/오렌지닭고기볶음_720p_02m07s_eb102f61c1ad/오렌지닭고기볶음_720p_02m07s_eb102f61c1ad.mp4 |
| data/fixed_camera_cooking/clips/FC05_WknPXEC8JPk.mp4 | video/피망소고기볶음_720p_02m09s_ba1d4824ae50/피망소고기볶음_720p_02m09s_ba1d4824ae50.mp4 |
| data/fixed_camera_cooking/clips/FC06_zsDQ1FKTFqk.mp4 | video/청경채볶음_720p_03m36s_03c4a9ca683f/청경채볶음_720p_03m36s_03c4a9ca683f.mp4 |
| data/fixed_camera_cooking/clips/FC07_9qLuNvkY5g0.mp4 | video/매운마늘가지볶음_720p_03m12s_6fe8240e95cc/매운마늘가지볶음_720p_03m12s_6fe8240e95cc.mp4 |
| data/fixed_camera_cooking/clips/FC08_SGO4VU0ANlk.mp4 | video/피시소스허니버터닭날개_720p_01m12s_8e1aef58601d/피시소스허니버터닭날개_720p_01m12s_8e1aef58601d.mp4 |
| data/fixed_camera_cooking/clips/FC09_Md5VYT1RQSc.mp4 | video/간장볶음밥_720p_04m06s_50fc73887348/간장볶음밥_720p_04m06s_50fc73887348.mp4 |
| data/fixed_camera_cooking/clips/FC10_shiKInvT1hg.mp4 | video/닭고기볶음세가지_720p_02m25s_565a35402049/닭고기볶음세가지_720p_02m25s_565a35402049.mp4 |
| data/fixed_camera_cooking/exlvwpy-d4E.mp4 | video/오렌지닭고기볶음_720p_05m35s_3d5c1d36a5c6/오렌지닭고기볶음_720p_05m35s_3d5c1d36a5c6.mp4 |
| data/fixed_camera_cooking/IaxeDEBj2GQ.mp4 | video/볶음밥_720p_05m14s_6ee356d3e279/볶음밥_720p_05m14s_6ee356d3e279.mp4 |
| data/fixed_camera_cooking/Md5VYT1RQSc.mp4 | video/간장볶음밥_720p_06m24s_fa70f5effe9c/간장볶음밥_720p_06m24s_fa70f5effe9c.mp4 |
| data/fixed_camera_cooking/NcnkOMQtLaA.mp4 | video/제너럴쏘닭고기볶음_720p_07m30s_cac4c0b1eae4/제너럴쏘닭고기볶음_720p_07m30s_cac4c0b1eae4.mp4 |
| data/fixed_camera_cooking/oknkiMge7x4.mp4 | video/베니하나스타일닭고기볶음밥_720p_07m17s_b3f2c862d3e5/베니하나스타일닭고기볶음밥_720p_07m17s_b3f2c862d3e5.mp4 |
| data/fixed_camera_cooking/SGO4VU0ANlk.mp4 | video/피시소스허니버터닭날개_720p_04m11s_15674b937f6d/피시소스허니버터닭날개_720p_04m11s_15674b937f6d.mp4 |
| data/fixed_camera_cooking/shiKInvT1hg.mp4 | video/닭고기볶음세가지_720p_10m15s_eed343b40d5d/닭고기볶음세가지_720p_10m15s_eed343b40d5d.mp4 |
| data/fixed_camera_cooking/WknPXEC8JPk.mp4 | video/피망소고기볶음_720p_05m40s_9634dbf803d0/피망소고기볶음_720p_05m40s_9634dbf803d0.mp4 |
| data/fixed_camera_cooking/zsDQ1FKTFqk.mp4 | video/청경채볶음_720p_04m33s_66b491c6f07f/청경채볶음_720p_04m33s_66b491c6f07f.mp4 |
| data/recipe_shorts_1080p/K1_kimchi_fried_rice_porkbelly.mp4 | video/김치볶음밥삼겹살_1080p_00m39s_a51a470fbf09/김치볶음밥삼겹살_1080p_00m39s_a51a470fbf09.mp4 |
| data/recipe_shorts_1080p/K2_cheese_kimchi_fried_rice.mp4 | video/치즈김치볶음밥스팸_1080p_00m39s_c2ddef673d31/치즈김치볶음밥스팸_1080p_00m39s_c2ddef673d31.mp4 |
| data/recipe_shorts_1080p/K3_soy_sauce_fried_chicken.mp4 | video/간장치킨_1080p_00m43s_aa202fac3c28/간장치킨_1080p_00m43s_aa202fac3c28.mp4 |
| data/recipe_shorts_1080p/K4_cream_glass_noodles.mp4 | video/크림넓적당면_1080p_00m43s_f764dc07281f/크림넓적당면_1080p_00m43s_f764dc07281f.mp4 |
| data/recipe_shorts_1080p/K5_mazesoba.mp4 | video/마제소바_1080p_00m49s_97392f023ab5/마제소바_1080p_00m49s_97392f023ab5.mp4 |
| data/youtube/Lf44Fk7H24s.mp4 | video/김치볶음밥_480p_04m11s_5581dc7e3e9e/김치볶음밥_480p_04m11s_5581dc7e3e9e.mp4 |
| data/youtube/Lf44Fk7H24s_h264.mp4 | video/김치볶음밥_480p_04m11s_4df1bddf7f93/김치볶음밥_480p_04m11s_4df1bddf7f93.mp4 |
| data/youtube/uxaviluHHm4_1550-2546.mp4 | video/불고기_480p_16m36s_2a9b41829377/불고기_480p_16m36s_2a9b41829377.mp4 |
| data/youtube/uxaviluHHm4_1560-2546.mp4 | video/불고기_480p_16m26s_f7e32e89f159/불고기_480p_16m26s_f7e32e89f159.mp4 |
| data/youtube/uxaviluHHm4_full.mp4 | video/불고기_480p_44m32s_573bd317270c/불고기_480p_44m32s_573bd317270c.mp4 |
| presentations/robotable_direction/assets/fc06_20-23.mp4 | video/청경채볶음_720p_00m03s_17895072d27c/청경채볶음_720p_00m03s_17895072d27c.mp4 |
| presentations/robotable_direction/assets/fc06_20-30.mp4 | video/청경채볶음_720p_00m10s_eace64e2c650/청경채볶음_720p_00m10s_eace64e2c650.mp4 |
| tools/manual_labeling/videos1080/hd1080_5qbePpD4MsI_63_170.mp4 | video/계란채소치즈볶음_1080p_01m47s_dccab305e722/계란채소치즈볶음_1080p_01m47s_dccab305e722.mp4 |
| tools/manual_labeling/videos1080/hd1080_gObtyEHrHuA_310_430.mp4 | video/전분입힌닭고기볶음_1080p_02m00s_714664eea0a8/전분입힌닭고기볶음_1080p_02m00s_714664eea0a8.mp4 |
| tools/manual_labeling/videos1080/hd1080_lseGw6q-Klw_15_502.mp4 | video/닭고기채소볶음_1080p_08m07s_1e2f5314482b/닭고기채소볶음_1080p_08m07s_1e2f5314482b.mp4 |
| tools/manual_labeling/videos1080/hd1080_vhtF2x5eZVA_246_440.mp4 | video/닭고기굽기_1080p_03m14s_a031af9bdba1/닭고기굽기_1080p_03m14s_a031af9bdba1.mp4 |
| tools/manual_labeling/videos1080/hd1080_zsDQ1FKTFqk_49_245.mp4 | video/청경채볶음_1080p_03m16s_dbb916187486/청경채볶음_1080p_03m16s_dbb916187486.mp4 |
| video/4FBVjxG6X48.mp4 | video/볶음밥_1280p_87m31s_c294b16198fb/볶음밥_1280p_87m31s_c294b16198fb.mp4 |
| video/8jWUHMSqRaw.mp4 | video/볶음밥_1280p_51m03s_8c450b1cceb0/볶음밥_1280p_51m03s_8c450b1cceb0.mp4 |
| video/db3XAh7dIDw.mp4 | video/볶음밥_1280p_64m49s_589a2e4c0165/볶음밥_1280p_64m49s_589a2e4c0165.mp4 |
| video/f1n3Zd_7jDo.mp4 | video/볶음밥_1280p_106m40s_a28ea69727c0/볶음밥_1280p_106m40s_a28ea69727c0.mp4 |
| video/MpesAnPF4R8.mp4 | video/볶음밥_1280p_78m28s_1bef31d0b087/볶음밥_1280p_78m28s_1bef31d0b087.mp4 |
| video/OsF1iIOmOUU.mp4 | video/볶음밥_1280p_105m39s_22aa9992f15c/볶음밥_1280p_105m39s_22aa9992f15c.mp4 |
| video/U13KS54MEGM.mp4 | video/볶음밥_1280p_101m45s_3255b269667e/볶음밥_1280p_101m45s_3255b269667e.mp4 |
| video/U84grB8u_-k.mp4 | video/스테이크_352p_02m17s_10b48d988190/스테이크_352p_02m17s_10b48d988190.mp4 |
| video/v1YPMTSLHr4.mp4 | video/볶음밥_1280p_81m32s_7aa82804dd0c/볶음밥_1280p_81m32s_7aa82804dd0c.mp4 |
| video/xokD75rCBT0.mp4 | video/볶음밥_1280p_53m33s_8625f744d441/볶음밥_1280p_53m33s_8625f744d441.mp4 |

스크립트와 폴더 이동 전체 매핑: tools/dataset/legacy_paths.json

## 검증 결과

- 전체 48개 영상의 파일 크기/OID 및 실제 미디어 43개의 SHA256 일치; 5개 미다운로드 LFS 포인터 보존.
- 기존 이미지 13개는 실제 이미지 SHA256과 일치하는 LFS 포인터로 스테이징.
- Python 코드 74개 구문 검사 통과.
- CSV/경계 Python 테스트 4개, JavaScript CSV 왕복/오류 테스트 3개 통과.
- 과거 경로 122개가 현재 파일/폴더로 연결됨. 기존 10개 영상 실험 inventory 및 5개 팀 플레이어 경로 확인.
- 팀/개인 서버 재시작 후 PostgreSQL 버전 13 및 8개 구간이 이동 전과 완전히 일치. 영상 Range 요청 206 및 양쪽 CSV 모듈 응답 200 확인.
- 실제 팀 화면 코드를 실행해 8개 구간 표시와 세 컬럼 CSV 다운로드 확인.
- 새 경로에서 전체 기존 벤치마크를 재실행하지 않았고 모델 호출은 하지 않았음.

변경은 로컬 스테이징까지 수행하며 커밋/원격 푸시는 별도입니다.
