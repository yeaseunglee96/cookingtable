"""Gate a terminal, independently audited feature cache; never run models or Git."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import subprocess
import psutil
from search import HERE, ROOT, sha, dump


def read(path):
    return json.loads(path.read_text(encoding='utf-8'))


def live_originals(launch):
    live = []
    for name, record in launch['processes'].items():
        try:
            process = psutil.Process(record['pid'])
            if process.create_time() == record['create_time'] and process.is_running():
                assert process.cmdline() == record['command']
                live.append(name)
        except psutil.NoSuchProcess:
            pass
    return live


def main(check_only=False):
    cache_id = '20261020_dino_letterbox_2fps_attempt2'
    folder = HERE / 'feature_sets' / cache_id
    launch_path = HERE / 'pipeline_receipts/20261020_dino_letterbox_attempt2_launch.json'
    launch = read(launch_path)
    live = live_originals(launch)
    if check_only:
        print(json.dumps(dict(status='pending' if live else 'terminal_requires_full_gate',
                              verified_live_original_processes=live,
                              usage=read(folder / 'usage_receipt.json'))))
        return
    assert not live, 'Original extractor/supervisor still live; preserve current files'
    assert not (folder / 'publication_validation.json').exists()
    assert not (folder / 'failure.json').exists() and not (folder / 'postprocess_failure.json').exists()
    state = read(folder / 'postprocess_state.json')
    assert state['status'] == 'automatic_full_cache_checks_complete_agent_review_pending'
    assert state['producer_exit_code'] == 0 and len(state['completed_steps']) == 1
    assert state['completed_steps'][0]['exit_code'] == 0
    assert all(sha(HERE / name) == value for name, value in state['source_hashes'].items())
    assert sha(HERE / 'postprocess_letterbox_job.py') == state['supervisor_source_sha256']
    assert sha(folder / 'protocol.json') == state['protocol_sha256'] == launch['immutable_protocol_sha256']
    assert sha(folder / 'independent_cache_validation.json') == state['full_cache_validation_sha256']
    protocol = read(folder / 'protocol.json')
    audit = read(folder / 'independent_cache_validation.json')
    usage = read(folder / 'usage_receipt.json')
    records = read(folder / 'receipts.json')
    assert read(folder / 'validation.json')['status'] == audit['status'] == 'passed'
    assert audit['videos_checked'] == len(records) == 32
    assert usage == audit['usage_snapshot'] and records == audit['receipt_snapshot']
    assert usage['status'] == 'complete' and usage['new_letterbox_image_frames'] == 17762
    assert usage['original_crop_control_image_frames'] == 16
    assert usage['total_successful_image_frames'] == usage['attempted_image_frames'] == 17778
    assert usage['decoded_frames'] == 17762 and usage['batch_forward_calls'] == 1125
    assert usage['paid_api_calls'] == 0
    assert audit['source_protocol_sha256'] == sha(folder / 'protocol.json')
    assert audit['verifier_sha256'] == sha(HERE / 'verify_dino_letterbox.py')
    for record in records.values():
        assert sha(ROOT / record['source']) == record['sha256']
        assert sha(ROOT / record['sample_check']) == record['sample_check_sha256']
    gallery = HERE / 'diagnostics/20261020_letterbox_first_three_v1'
    review = read(gallery / 'agent_review_complete.json')
    receipt = read(gallery / 'receipt.json')
    assert review['cases'] == 3 and review['human_review'] is False and review['full_video_playback'] is False
    for name, key in [('comparison.svg', 'figure_sha256'), ('receipt.json', 'receipt_sha256'), ('review.md', 'review_sha256')]:
        assert sha(gallery / name) == review[key]
    assert receipt['source_protocol_sha256'] == sha(folder / 'protocol.json')
    assert [r['video_id'] for r in receipt['evidence']] == [i['id'] for i in protocol['inputs'][:3]]
    for row in receipt['evidence']:
        assert sha(ROOT / row['source_sample']) == row['source_sample_sha256']
    for suffix in ['stdout', 'stderr']:
        assert sha(folder / 'postprocess_output' / f'verify.{suffix}.txt') == state['completed_steps'][0][f'{suffix}_sha256']
    readme = '''# 전체 화면 동결 DINO 특징 준비 완료

기존 중심 크롭과 같은32편·2fps에서 원본 전체 화면을 종횡비 그대로224정사각형에 넣었다. RGB(124,116,104) 패딩과 BICUBIC 리사이즈를 사용한다. 동결 facebook/dinov2-base의 같은 가중치이며 새 학습·유료 API는 없다.

전체17,762개 새 letterbox 이미지와 기존 크롭 대조16개를 실제 인코더로 처리했다. 총17,778개 이미지·1,125개 배치 forward,디코딩17,762프레임이다. 추출에 모델 호출이 없었다고 보고하지 않는다. 실제 환경·가중치·설정·입력 SHA는 protocol.json,사용량은 usage_receipt.json에 보존한다. 첫 시도의0forward 실패도 별도 폴더에 남아 있다.

독립 검사는32편의 저장 배열·시각·정규화·원본 영상 SHA를 확인하고,각 영상의 첫 저장 표본을 별도 기하·픽셀 정규화·타일/전체 pooling 계산으로 재구성했다. 기존 크롭16프레임 대조의 전체 벡터 오차는0이다. 검증기는 인코더를 재실행하지 않았다. 전체 영상의 독립 재디코딩이나 행동 의미 검증은 아니다.

시각 확인은 사전 순서 첫3개 영상의 첫 프레임에 한정한다. 손·팬 손잡이 보존과 대상 축소를 함께 관찰했다. 가로 파일 속 검은 옆 띠도 그대로 남아 팬이 작아지는 사례가 있다. 에이전트 표본 확인이며 사람 검수·전체 재생이 아니다. 원본 검토와 해시는 ../../diagnostics/20261020_letterbox_first_three_v1/에 있다.

이 산출물은 특징 준비다. 경계 검출 성능·85% 달성·새 완료 벤치마크를 의미하지 않는다. 원래 사람451구간·419경계는 바꾸지 않으며,후속 W44에서 동일한 조건의 크롭·전체 화면 특징을 비교한다. NPZ는 기존 제외 규칙에 따라 로컬에 두고 코드·설정·사용량·검증·검토 기록을 Git에 공유한다.
'''
    (folder / 'README.md').write_text(readme, encoding='utf-8')
    names = ['protocol.json', 'receipts.json', 'usage_receipt.json', 'validation.json',
             'independent_cache_validation.json', 'original_crop_control.json',
             'postprocess_state.json', 'postprocess_output/verify.stdout.txt',
             'postprocess_output/verify.stderr.txt', 'README.md']
    guard = dict(status='passed', completed_detector_benchmark=False,
                 created_utc=datetime.now(timezone.utc).isoformat(),
                 execution_code_commit=subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip(),
                 finalizer_sha256=sha(Path(__file__)), launch_receipt_sha256=sha(launch_path),
                 videos=32, encoder_usage=usage, original_processes_terminal=True,
                 independent_validation_sha256=sha(folder / 'independent_cache_validation.json'),
                 preprocessing_agent_samples=3, human_review=False, full_video_playback=False,
                 preprocessing_review_sha256=sha(gallery / 'agent_review_complete.json'),
                 hashes={name: sha(folder / name) for name in names},
                 scope='Terminal full raw feature extraction and serialized/preprocessing audit only; three prior first-frame agent samples, no detector accuracy or new human review.',
                 new_model_forwards_in_finalizer=0, paid_calls=0)
    dump(folder / 'publication_validation.json', guard)
    print(json.dumps(dict(status='passed', cache_id=cache_id, videos=32, completed_detector_benchmark=False)))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--check-only', action='store_true')
    main(parser.parse_args().check_only)
