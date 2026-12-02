"""Correct cumulative agy snapshots without modifying historical receipts."""
import hashlib
import argparse
import json
from pathlib import Path
from datetime import datetime,timezone

H=Path(__file__).resolve().parent;OLD=H.with_name('20261026_S15P31E109-193_local_research')

def normalized(raw):
    keys=['input_tokens','output_tokens','thinking_tokens','cache_read_tokens','total_tokens']
    if not raw or any(type(raw.get(k)) is not int or not 0<=raw[k]<=2**53-1 for k in keys):return None
    if raw['thinking_tokens']>raw['output_tokens']:return None
    if raw['total_tokens']+raw['cache_read_tokens']>2**53-1:return None
    return {'uncached_input_tokens':raw['input_tokens'],'cached_read_tokens':raw['cache_read_tokens'],
            'output_tokens':raw['output_tokens'],'thinking_tokens_subset_of_output':raw['thinking_tokens'],
            'provider_total_tokens':raw['total_tokens'],'processed_tokens_including_cache':raw['total_tokens']+raw['cache_read_tokens']}

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--output',required=True);args=ap.parse_args()
    dest=H/args.output
    assert dest.parent==H and not dest.exists(),'New output filename required; preserve historical corrections'
    rows=[]
    paths=list(OLD.glob('preflight/**/raw.json'))+list(OLD.glob('context_probe/**/raw.json'))+list(OLD.glob('runs/night_v1/agy/**/raw.json'))+list(H.glob('agy/**/raw.json'))+list(H.with_name('20261026_S15P31E109-193_video_context').glob('agy/**/raw.json'))
    for path in paths:
        raw=json.loads(path.read_text('utf-8-sig'))
        if raw.get('conversation_id') and raw.get('usage'):
            rows.append({'path':str(path),'raw_sha256':hashlib.sha256(path.read_bytes()).hexdigest(),
                         'local_invocation_identity':str(path.parent),'provider_source_receipt_id':raw.get('receipt_id'),
                         'observed_file_mtime_ns':path.stat().st_mtime_ns,
                         'collected_at_proxy':datetime.fromtimestamp(path.stat().st_mtime,timezone.utc).isoformat(),
                         'collected_at_status':'filesystem write-time proxy, not original provider event time or dedup key',
                         'conversation_id':raw['conversation_id'],'num_turns':raw.get('num_turns'),
                         'duration_seconds_cumulative':raw.get('duration_seconds'),'usage_raw':raw['usage'],
                         'normalized':normalized(raw['usage'])})
    sessions=[];keys=list(normalized(rows[0]['usage_raw']))
    for cid in sorted({x['conversation_id'] for x in rows}):
        group=sorted([x for x in rows if x['conversation_id']==cid],key=lambda x:x['observed_file_mtime_ns'])
        prev=None;events=[]
        for row in group:
            current=row['normalized'];delta={k:current[k]-prev[k] for k in keys} if current and prev else None
            state='first_observed_snapshot_baseline_unknown' if prev is None else 'observed_monotonic_interval'
            if current is None:state='invalid_counter_snapshot_no_attribution'
            if delta is not None and any(v<0 for v in delta.values()):
                delta=None;state='counter_reset_or_order_ambiguous_do_not_attribute'
            events.append({**row,'delta_since_previous_recorded_snapshot':delta,
                           'interval_status':state,
                           'attribution':'interval between recorded snapshots; not guaranteed one provider call if intermediate activity unobserved'})
            prev=current
        sessions.append({'conversation_id':cid,'latest_normalized':prev,'events':events})
    totals={k:sum(s['latest_normalized'][k] for s in sessions if s['latest_normalized']) for k in keys}
    adapter=Path.home()/'.axmap/app/src/session-usage.mjs'
    result={'normalization_status':'local_adapter_contract_verified_not_provider_billing_verified',
            'transformer_version':'r193_usage_correction_v3_safe_addition',
            'contract_source':str(adapter),'contract_sha256':hashlib.sha256(adapter.read_bytes()).hexdigest(),
            'historical_receipts_modified':False,'total_recorded_cli_invocations':len(rows),'sessions':sessions,'totals':totals,
            'totals_scope':'sum of latest observed cumulative counters by known local conversation; not attributable call cost',
            'dedup_policy':'no global raw-hash dedup; distinct invocations preserved; provider receipt identity unavailable so cross-source dedup ambiguous',
            'unknown_baselines':len(sessions),
            'correction':'Prior 244220 was a sum of cumulative snapshots, not actual incremental usage. Never use it as a spend total.',
            'billing_amount':'unmeasured; token normalization does not establish monetary cost',
            'cache_semantics':'agy cached reads separate from provider input/total; reasoning subset of output, do not add twice'}
    dest.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({'totals':totals,'sessions':len(sessions),'cli_invocations':len(rows)},ensure_ascii=False))

if __name__=='__main__':main()
