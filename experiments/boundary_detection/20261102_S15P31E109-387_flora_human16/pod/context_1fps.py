"""Explicit experimental 1fps profile; never relabel the native 4fps profile."""
from dataclasses import replace
import hashlib


def install(pipeline):
    from flora_runtime.video_segmentation import fine_temporal as temporal
    adapter = pipeline.a
    native_id = adapter.PROFILES['human']
    native = temporal.fine_window_profile(native_id)
    assert (native.slot_fps, native.slot_count, native.view_us) == (4, 64, 16_000_000)
    profile_id = 'experiment_human_64s_1hz_context8s'
    profile = replace(native, profile_id=profile_id, left_guard_us=8_000_000,
                      core_us=48_000_000, right_guard_us=8_000_000, slot_fps=1)
    temporal.FINE_WINDOW_PROFILES[profile_id] = profile
    adapter.PROFILES['human'] = profile_id
    original = adapter.temporal_prompt

    def prompt(window, pool):
        if pool != 'human':
            return original(window, pool)
        row = adapter.TEMPLATES['human']
        template = row['prompt']
        assert hashlib.sha256(template.encode()).hexdigest() == row['prompt_sha256']
        import json
        import re
        replacements = {
            'sampled at 4 Hz for one 16-second local view.': 'sampled at 1 Hz for one 64-second local view.',
            'The emit core is 12 seconds with a 2-second guard on each side.': 'The emit core is 48 seconds with an 8-second guard on each side.',
            '[0,320)': '[0,1280)',
        }
        for old, new in replacements.items():
            assert template.count(old) == 1, old
            template = template.replace(old, new)
        match = re.search(r'(Canonical window envelope:\s*)(\{[^{}]+\})', template)
        assert match
        keys = list(json.loads(match[2]))
        envelope = json.dumps({k: getattr(window, k) for k in keys}, separators=(',', ':'))
        return template[:match.start(2)] + envelope + template[match.end(2):]

    adapter.temporal_prompt = prompt
    original_plan = adapter.temporal_frame_plan

    def checked_plan(window, pts_us):
        plan = original_plan(window, pts_us)
        if window.window_profile_id == profile_id:
            assert plan['model_clock_hz'] == 1
            assert len(plan['requested_us']) == 64
            assert all(b-a == 1_000_000 for a,b in zip(plan['requested_us'], plan['requested_us'][1:]))
        return plan

    adapter.temporal_frame_plan = checked_plan
    return dict(profile_id=profile_id, sampling_fps=1, slots=64, view_seconds=64,
                core_seconds=48, left_context_seconds=8, right_context_seconds=8,
                adjacent_view_overlap_seconds=16, native_training_profile=False,
                cross_window_model_memory=False, context_method='overlapping_video_windows_and_native_stitching')
