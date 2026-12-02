"""Independent ID lineage and matched operating-point census;no detector scores."""
from collections import Counter,defaultdict
import itertools
import json
from pathlib import Path
import subprocess
from search import HERE,ROOT,sha,dump,config_id
from multiscale_fusion_grid import configurations,condition
from gated_appearance_grid import configurations as old_configurations
from multiscale_score_fusion import channel_keys


def main():
    target=HERE/'pipeline_receipts/20261021_multiscale_fusion_grid_v1.json';assert not target.exists()
    names=['probe_multiscale_fusion_grid.py','multiscale_fusion_grid.py','multiscale_fusion_model.py','config_multiscale_fusion_search.json','MULTISCALE_FUSION_SEARCH_PROTOCOL.md','multiscale_score_fusion.py','gated_appearance_grid.py','config_gated_appearance_search.json']
    for n in names:
        relative=(HERE/n).relative_to(ROOT).as_posix();assert subprocess.check_output(['git','rev-parse','HEAD:'+relative],cwd=ROOT).strip()==subprocess.check_output(['git','hash-object',relative],cwd=ROOT).strip()
    cfg=json.loads((HERE/'config_multiscale_fusion_search.json').read_text(encoding='utf-8'));old_cfg=json.loads((HERE/cfg['source_config']).read_text(encoding='utf-8'));old=old_configurations(old_cfg);current=configurations(cfg)
    assert len(old)==6068 and all(current[k]==v for k,v in old.items())
    new={k:v for k,v in current.items() if k not in old};assert len(new)==4536 and len(current)==10604
    buckets=defaultdict(list)
    for ident,spec in current.items():assert ident==config_id(spec)
    expected=set(itertools.product(['paired','content'],['contrast','profile','both'],['mean','median','maximum'],['exact','augmented'],['uniform','proposals']))
    for spec in new.values():
        assert spec['family']=='multiscale_fusion' and spec['cap_per_min'] is None
        key=tuple(spec[k] for k in ['raw_view','form','operator','positive_mode','negative_mode']);buckets[key].append(spec)
        assert len(channel_keys(spec['raw_view'],spec['form']))==(6 if spec['form']=='both' else 3)
    assert set(buckets)==expected and len(buckets)==72
    choices={(None,1.)}|set(itertools.product(['boundary_f1','interval_iou'],[.25,.5,.75]));expected_points={(objective,weight,floor,spacing) for (objective,weight),floor,spacing in itertools.product(choices,[.35,.5,.65],[.5,1,2])}
    for specs in buckets.values():assert len(specs)==63 and {(s['base_objective'],s['cue_weight'],s['score_floor'],s['spacing_s']) for s in specs}==expected_points
    assert len({condition(s) for s in current.values() if s['family']!='frozen_joint75'})==105
    dump(target,dict(status='passed_grid_preparation_only',execution_code_commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),source_hashes={n:sha(HERE/n) for n in names},configurations=10604,inherited_configuration_dicts_and_ids_exact=6068,new_configurations=4536,new_restrictions=72,settings_per_new_restriction=63,all_nonfrozen_restrictions=105,heldout_prediction_rows_expected=339328,outer_query_evaluations_expected=1357312,selected_family_rows_expected=6720,selected_main_rows_expected=64,training_ranks_expected=84832,selected_choices_expected=848,selected_summaries_expected=212,detector_metrics_computed=False,paid_calls=0))
    print(json.dumps(dict(status='passed_grid_preparation_only',configs=10604,exact_old=6068,new=4536)),flush=True)


if __name__=='__main__':main()
