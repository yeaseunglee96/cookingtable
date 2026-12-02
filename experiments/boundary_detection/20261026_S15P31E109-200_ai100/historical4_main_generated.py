def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--freeze-only', action='store_true')
    ap.add_argument('--run', default='frozen_compare_v1')
    a = ap.parse_args()
    if a.freeze_only:
        p = H / 'comparison_freeze_v2.json'
        assert not p.exists()
        dump(p, protocol())
        print('comparison freeze written, no arrays/scores evaluated')
        return
    out = H / 'runs' / a.run
    out.mkdir(exist_ok=False)
    try:
        frozen = read(H / 'comparison_freeze_v2.json')
        for (p, d) in frozen['source_sha256'].items():
            assert sha(R / p) == d, p
        assert read(H / 'runs/feature_extract_v1/completion.json')['status'] == 'COMPLETE'
        dump(out / 'protocol.json', frozen)
        rows = read(H / 'runs/allocation_v2/allocation.json')
        selected = [x for x in rows if x['allocation'] == 'test']
        assert len(selected) == 4
        assert sha(H / 'runs/allocation_v2/allocation.json') == frozen['allocation_sha256']
        torch.set_num_threads(4)
        torch.backends.cudnn.benchmark = False
        torch.backends.cudnn.deterministic = True
        torch.backends.cuda.matmul.allow_tf32 = False
        torch.backends.cudnn.allow_tf32 = False
        (b, v, _) = paths()
        ck = torch.load(b, map_location='cpu', weights_only=False)
        vc = torch.load(v, map_location='cpu', weights_only=False)
        base = NS['Head'](len(ck['mean']), ck['spec']).cuda().eval()
        base.load_state_dict(ck['state_dict'])
        verifier = NS['Verifier'](len(vc['mean']), 32).cuda().eval()
        verifier.load_state_dict(vc['state_dict'])
        sup = read(R / 'data/ai_training_100_20261021/boundary-supervision.json')
        guards = {x['clip_sha256']: x for x in sup['clips']}
        output = {'strict': [], 'historical_point_sensitivity': []}
        receipts = []
        start = time.perf_counter()
        for (k, x) in enumerate(selected):
            if (H / 'STOP').exists():
                raise InterruptedError('STOP between clips')
            id = x['clip_sha256']
            prior = x['prior_ai50_feature_cache'] or {'state': 'not_in_prior_cache'}
            fp = Path(prior['path']) if prior['state'] == 'file_verified' else H / 'features' / f'{id}.npz'
            assert sha(fp) == (prior['sha256'] if prior['state'] == 'file_verified' else read(fp.with_suffix('.json'))['npz_sha256'])
            t0 = time.perf_counter()
            with np.load(fp, allow_pickle=False) as z:
                times = z['timestamps_s'].copy()
                diff = z['difference'].copy()
                valid = z['difference_valid'].copy()
                support = z['support_intervals_s'].copy()
                emb = z['embedding'].copy()
            project = read(R / x['project_path'])
            assert sha(R / x['project_path']) == x['project_sha256']
            assert all((s['reviewed'] is False for s in project['segments']))
            guard = guards[id]
            meta = {'duration_s': x['duration_s'], 'segments': project['segments'], 'boundary_times_s': [b['at_s'] for b in guard['boundary_candidates']], 'unknown_intervals_closed_s': guard['unknown_boundary_intervals_closed_s']}
            refs = NS['eligible_boundaries'](meta).tolist()
            short = NS['short_boundaries'](meta)
            d = np.column_stack([diff, valid]).astype(np.float32)
            dx = np.column_stack([d, np.r_[np.zeros_like(d[:1]), np.abs(np.diff(d, axis=0))]])
            e = emb / np.maximum(np.linalg.norm(emb, axis=1, keepdims=True), 1e-08)
            item = {'id': id, 'times': times, 'features': {'difference': dx, 'embedding': np.column_stack([e, np.r_[np.zeros_like(e[:1]), np.abs(np.diff(e, axis=0))]])}, 'support': support, 'valid': valid, 'meta': meta}
            with torch.inference_mode():
                bscore = torch.sigmoid(base(torch.from_numpy(np.clip((dx - ck['mean']) / ck['std'], -10, 10).T.copy())[None].cuda()))[0].cpu().numpy()
            novelty = NS['novelty_gpu'](emb, 2)
            coverage = {}
            for (key, strict) in [('strict', True), ('historical_point_sensitivity', False)]:
                (mask, mscore) = predictions(item, bscore, emb, verifier, vc, strict)
                bp = NS['peaks'](times, bscore, mask, frozen['model_freeze']['baseline_selection']['threshold'], 3.0)
                mp = NS['peaks'](times, mscore, mask, 0.25, 3.0)
                parsermask = mask.copy()
                parsermask[:2] = False
                parsermask[-2:] = False
                spans = np.column_stack([times[np.maximum(0, np.arange(len(times)) - 2)], times[np.minimum(len(times) - 1, np.arange(len(times)) + 2)]])
                parsermask &= NS['interval_mask'](spans, meta)
                (indices, _) = NS['recursive'](novelty, parsermask, 2, 0.02)
                rp = [float(times[j]) for j in indices]
                cp = sorted(mp + [t for t in rp if all((abs(t - b) > 3 for b in mp))])
                output[key].append({'id': id, 'original': x['original_sha256'], 'split': x['allocation'], 'references': refs, 'short': short, 'eligible_samples': int(mask.sum()), 'predictions': {'baseline': bp, 'mobile': mp, 'fixed_rescue': cp}})
                coverage[key] = int(mask.sum())
            rec = {'id': id, 'split': x['allocation'], 'feature_sha256': sha(fp), 'samples': len(times), 'eligible_samples': coverage, 'raw_reference_candidates': len(guard['boundary_candidates']), 'eligible_references': len(refs), 'masked_reference_candidates': len(guard['boundary_candidates']) - len(refs), 'short_references': len(short), 'cache_to_predictions_s': time.perf_counter() - t0}
            receipts.append(rec)
            dump(out / 'progress.json', {'at': now(), 'completed': k + 1, 'total': 4, 'latest': rec})
            dump(out / 'receipts.json', receipts)
            if (k + 1) % 5 == 0:
                print('COMPARE', k + 1, 4, flush=True)
            dump(H / 'live_status.json', {'schema_version': '1.0', 'updated_at': now(), 'role': 'model_research', 'phase': 'ai100_frozen_comparison', 'state': 'COMPARING', 'current_action': f'고정 모델 비교 {k + 1}/4클립 완료. 과거 평가4개는 제외 중입니다.', 'run_id': a.run, 'progress': {'completed': k + 1, 'total': 4, 'unit': '개발 클립'}, 'latest_result': {'training': False, 'policies_frozen': True}, 'evidence_paths': ['comparison_freeze_v2.json', f'runs/{a.run}/progress.json'], 'next_action': '125클립 종료 후 독립 집계·마스크 검증', 'limitations': ['미검수 AI 참조', '독립 최종평가 아님']})
        results = {}
        for (key, data) in output.items():
            results[key] = {scope: {m: metric([x for x in data if scope == 'historical_exposed_confirmation' or x['split'] == scope], m) for m in ('baseline', 'mobile', 'fixed_rescue')} for scope in ('historical_exposed_confirmation', 'test')}
        dump(out / 'predictions.json', output)
        dump(out / 'results.json', results)
        dump(out / 'completion.json', {'at': now(), 'status': 'COMPLETE', 'clips': 4, 'originals': len({x['original_sha256'] for x in selected}), 'test4': True, 'final6': False, 'training': False, 'wall_s': time.perf_counter() - start, 'results_sha256': sha(out / 'results.json'), 'reference_status': 'unreviewed_ai_only', 'promotion_allowed': False})
        print(json.dumps({k: {m: v['micro']['3'] for (m, v) in x['historical_exposed_confirmation'].items()} for (k, x) in results.items()}, indent=2))
    except BaseException:
        dump(out / 'failure.json', {'at': now(), 'traceback': traceback.format_exc()})
        raise
