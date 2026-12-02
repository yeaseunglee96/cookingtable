"""Render completed saved restrictions only after independent selected matching."""
import argparse
import csv
import json
import math
from pathlib import Path
from search import HERE,sha,dump,aggregate


def main(run_name):
    source=HERE/'runs'/run_name;protocol=json.loads((source/'protocol.json').read_text(encoding='utf-8'));cfg=protocol['config']
    activity=bool(cfg.get('activity_feature_set'))
    text_states=bool(cfg.get('vocabularies'))
    membership='state_membership_validation.json' if text_states else 'profile_membership_validation.json' if activity else 'proposal_membership_validation.json'
    assert json.loads((source/membership).read_text(encoding='utf-8'))['status']=='passed'
    groups=[('family_conditions','vocabulary',cfg['vocabularies'])] if text_states else [('negative_pool_conditions','negative_mode',cfg['negative_modes'])]
    if len(cfg.get('descriptor_modes',['transition']))>1:groups.append(('descriptor_conditions','descriptor_mode',cfg['descriptor_modes']))
    if cfg.get('encoder_restrictions'):groups.append(('encoder_conditions','encoder',cfg['encoders']))
    if cfg.get('content_feature_set') or cfg.get('directed_feature_set'):groups=[('family_conditions','representation',cfg['representations'])]
    elif activity:groups=[('family_conditions','family',['profile_only','hybrid_boundary_f1','hybrid_interval_iou'])]
    configs=json.loads((source/'configurations.json').read_text(encoding='utf-8'))['configs']
    minutes=sum(item['duration_s'] for item in protocol['inputs'])/60
    for name,field,variants in groups:
        out=source/name;assert not (out/'report.md').exists() and not (out/'report_consistency_validation.json').exists()
        receipt=json.loads((out/'receipt.json').read_text(encoding='utf-8'));assert receipt['status']=='passed' and receipt['source_prediction_sha256']==sha(source/'predictions.jsonl.gz')
        verification=json.loads((out/'independent_interval_validation.json').read_text(encoding='utf-8'));assert verification['status']=='passed'
        summary=json.loads((out/'summary.json').read_text(encoding='utf-8'))
        with (out/'crossfit_per_video_scores.csv').open(encoding='utf-8-sig',newline='') as stream:raw=list(csv.DictReader(stream))
        assert len(raw)==verification['rows_checked']==64*len(variants)
        assert len({(r['policy'],r['video_id']) for r in raw})==len(raw)
        assert {r['policy'] for r in summary}=={variant+'/'+objective for variant in variants for objective in ['boundary_f1','interval_iou']}
        for row in summary:
            subset=[r for r in raw if r['policy']==row['policy']];assert len(subset)==32
            textual={'policy','variant','objective','config_id','video_id','source_group'}
            numeric=[{key:value if key in textual else float(value) for key,value in r.items()} for r in subset]
            computed=aggregate(numeric)
            for key,value in computed.items():assert math.isclose(value,row[key],rel_tol=1e-10,abs_tol=1e-10),(name,row['policy'],key)
            assert all(configs[r['config_id']].get(field,'transition')==r['variant'] and r['policy']==r['variant']+'/'+r['objective'] for r in subset)
        sizes={variant:sum(s.get(field,'transition')==variant for s in configs.values()) for variant in variants}
        if text_states:assert sorted(sizes.values())==[48,48]
        elif cfg.get('local_content_profiles'):assert sorted(sizes.values())==[672,672,672,672,672,672]
        elif cfg.get('view_content_profiles'):assert sorted(sizes.values())==[672,672,672,672,672]
        elif cfg.get('late_profile_fusion'):assert sorted(sizes.values())==[672,672,672,672,672]
        elif cfg.get('joint_content_weights'):assert sorted(sizes.values())==[672,672,672,672,672]
        elif cfg.get('content_feature_set'):assert sorted(sizes.values())==[672,672,672,672]
        elif cfg.get('directed_feature_set'):assert sorted(sizes.values())==[672,672,672]
        elif cfg.get('rank_blend_weights'):assert sorted(sizes.values())==[864,864,864]
        elif cfg.get('calibration_methods'):assert sorted(sizes.values())==[576,576,576]
        elif activity:assert sorted(sizes.values())==[144,432,432]
        else:assert len(set(sizes.values()))==1
        lines=['# Saved '+name.replace('_',' ')+' analysis','',
            'Same32 development-exposed videos/22 source groups. Human451 segments/419 boundaries unchanged. Fixed restrictions reselect settings on outer-training scores only;they reuse one completed experiment and are not independent new runs. No new model,encoder forwards,training or paid calls.','',
            (f'Whole-video retrieval counts:{sizes}. Equal672-setting grids,same136-dimensional joint75 metric and exemplar definitions;only permitted reference source groups change. CLIP3,DINO3,mixed1/3/7 groups. No fitted parameters.' if cfg.get('retrieval_reference_methods') else f'Vocabulary configuration counts:{sizes}. Same factor grids;generic22 versus99~167 eligible label strings. Vocabulary size differs;no size-controlled causal claim.' if text_states else f'Paired-reference counts:{sizes}. Equal672-setting grids,same136-dimensional joint75 descriptors and4fps query/reference centers. Only aggregation changes:global nearest3,nearest1/3/7 paired references by total distance,equal-source-group mean/median. No fitted parameters.' if cfg.get('paired_reference_methods') else f'Anchored profile counts:{sizes}. Equal672-setting grids;old3 controls use4fps queries. New diagonal/band1/band2 share2fps query centers and unchanged4fps reference banks;17 time lags,x8 joint channels,center fixed. Compare warps against diagonal to separate center sampling from alignment. No new fitted parameters.' if cfg.get('anchored_profile_bands') else f'Crop/full-view counts:{sizes}. Equal672-setting grids and68-dimensional motifs. Full-frame coverage,object scale and padding change jointly;no isolated causal coverage claim.' if cfg.get('view_content_profiles') else f'Late score fusion counts:{sizes}. Equal grids;mean/maximum/minimum of independently matched native activity/content scores,then interpolation. No fitted head.' if cfg.get('late_profile_fusion') else f'Joint metric configuration counts:{sizes}. Same grids;endpoints68 dimensions,joint combinations136 dimensions;fixed metric weights before nearest-example selection,no fitted head.' if cfg.get('joint_content_weights') else f'Family configuration counts:{sizes}. Equal factor grids;fixed semantic base policies differ.' if cfg.get('calibration_methods') or cfg.get('rank_blend_weights') or cfg.get('directed_feature_set') or cfg.get('content_feature_set') else f'Family configuration counts:{sizes}. Counts differ;not an equal-grid isolated causal comparison.' if activity else f'Each restriction has{next(iter(sizes.values()))} otherwise identical grid settings. Different encoder/representation restrictions may also differ in dimension;uniform/variance/motion DINO pools share768 dimensions.'),'',
            '| Restriction / objective | P | R | F1 | Interval IoU | Symmetric IoU | Boundaries | FP/min |','|---|---:|---:|---:|---:|---:|---:|---:|']
        for row in summary:lines.append(f'| {row["policy"]} | {row["precision"]:.2%} | {row["recall"]:.2%} | {row["f1"]:.2%} | {row["gt_matched_miou_macro_video"]:.2%} | {row["symmetric_matched_iou_macro_video"]:.2%} | {row["n_pred"]} | {row["fp"]/minutes:.3f} |')
        lines+=['',f'Independent boundary matching is in [full membership validation](../{membership});independent scalar/NetworkX interval matching is in [interval validation](independent_interval_validation.json). This report also reaggregates all selected CSV rows against saved summaries.','',
            'Keep F1 and IoU selections separate. Do not combine their best numbers as one policy,declare fine actions inherently wrong,or treat selected restrictions as independent final confirmation. Targets remain85% at+/-1s one-to-one F1 and separate interval IoU. Agent sampled-frame interpretation is recorded separately when available.','']
        (out/'report.md').write_text('\n'.join(lines),encoding='utf-8')
        dump(out/'report_consistency_validation.json',dict(status='passed',selected_rows=len(raw),same_grid_restriction_sizes=sizes,summary_sha256=sha(out/'summary.json'),
            scores_sha256=sha(out/'crossfit_per_video_scores.csv'),report_sha256=sha(out/'report.md'),generator_sha256=sha(Path(__file__)),model_calls=0,paid_calls=0,
            scope='Summary/CSV/variant consistency and report generation;independent numerical matching is linked separately. No human or agent semantic review inferred.'))
        print(json.dumps(dict(status='report_generated',analysis=name,selected_rows=len(raw))))


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('run_name');main(parser.parse_args().run_name)
