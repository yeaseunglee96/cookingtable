"""Reproduce offline agreed POST-versus-GET record checks, without API calls."""
import copy
import hashlib
import json
import math
from pathlib import Path
from jsonschema import Draft202012Validator

HERE=Path(__file__).resolve().parent
ROOT=HERE/'runs/metric-wire1'


def read(path):return json.loads(path.read_text(encoding='utf-8'))


def verify():
    protocol=read(ROOT/'protocol.json')
    api_path=(ROOT/protocol['source_API_snapshot']).resolve()
    assert api_path.is_relative_to(HERE)
    assert hashlib.sha256(api_path.read_bytes()).hexdigest()==protocol['source_API_snapshot_sha256']
    api=read(api_path)
    assert api['observation_id']==protocol['source_observation_id']
    inputs=read(ROOT/'input-records.json')
    outputs=read(ROOT/'expected-get-records.OFFLINE.json')
    agreement=read(ROOT/'service-agreement.json')
    assert hashlib.sha256((ROOT/'service-agreement.json').read_bytes()).hexdigest()==protocol['frozen_service_agreement_copy_sha256']
    assert inputs==agreement['body']['exact_six_wire_records_after_ref_rename']
    assert len(inputs)==len(outputs)==6
    input_schema=read(ROOT/'producer-input-record.schema.json')
    output_schema=read(ROOT/'consumer-get-record.schema.json')
    assert len(input_schema['properties'])==15 and 'right_minus_left' not in input_schema['properties']
    assert set(output_schema['properties'])==set(input_schema['properties'])|{'right_minus_left'}
    assert set(input_schema['properties'])==set(agreement['body']['strict_record_field_names'])
    iv=Draft202012Validator(input_schema);ov=Draft202012Validator(output_schema)
    lookup={}
    for group in api['groups']:
        for run in group['runs']:
            key=(group['comparison_group_id'],run['run_id'])
            assert key not in lookup
            lookup[key]=run
    pairs=set();checks=[]
    for i,(candidate,expected) in enumerate(zip(inputs,outputs)):
        assert not list(iv.iter_errors(candidate));checks.append('accept_POST_'+str(i))
        assert not list(ov.iter_errors(expected));checks.append('accept_GET_output_delta_'+str(i))
        assert list(iv.iter_errors(expected));checks.append('POST_reject_output_only_delta_'+str(i))
        assert list(ov.iter_errors(candidate));checks.append('GET_requires_delta_'+str(i))
        assert {k:v for k,v in expected.items() if k!='right_minus_left'}==candidate
        assert expected['right_minus_left']==expected['right_value']-expected['left_value']
        for side in ('left','right'):
            ref=candidate[side]
            assert isinstance(ref['group_id'],str) and isinstance(ref['run_id'],str)
            actual=lookup[(ref['group_id'],ref['run_id'])]
            assert math.isfinite(candidate[side+'_value'])
            assert candidate[side+'_value']==actual['quality']['value']
        pair=tuple(sorted((candidate['left']['run_id'],candidate['right']['run_id'])))
        assert pair[0]!=pair[1] and pair not in pairs
        pairs.add(pair)
    bad=copy.deepcopy(inputs[0]);bad['unknown_field']='reject'
    assert list(iv.iter_errors(bad));checks.append('POST_reject_unknown')
    bad=copy.deepcopy(outputs[0]);bad['unknown_field']='reject'
    assert list(ov.iter_errors(bad));checks.append('GET_reject_unknown')
    assert len(checks)==26 and len(pairs)==6
    return {'status':'PASS','exact_service_ACK_rows':6,'closed_record_checks':26,
            'current_saved_key_value_bindings':12,'POST_fields':15,
            'GET_output_only_field':'right_minus_left:Number|null',
            'root_consumer_requirement':'Optional ROOT metric_comparisons must be allowed in closed GET response schema.',
            'scope':'Offline saved metadata/schema fixtures only; not live backend/consumer verdicts or rollout readiness.',
            'new_model_calls':0,'HTTP_requests':0,'HTTP_POSTs':0,'new_runs':0,
            'wire_source_code_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest()}


if __name__=='__main__':print(json.dumps(verify()))
