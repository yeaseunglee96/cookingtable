import assert from 'node:assert/strict';
import test from 'node:test';
import {boundaryMetrics, assertIndependentReference, tagSummary, intervalOrder,
  omissionDecision, countOccurrences} from './evaluation_oracle.mjs';

const boundaries = (times, prefix) => times.map((time_s, i) => ({id: `${prefix}${i}`, time_s, truncated: false}));
const referenceMetadata = {origin: 'independent_human', review_mode: 'manual_from_scratch',
  parent_set_id: null, run_id: null, proposals_seen: false, full_video_reviewed: true,
  annotation_complete: true, sealed: true};

test('one prediction cannot match two real boundaries', () => {
  const result = boundaryMetrics(boundaries([10, 11], 'r'), boundaries([10.5], 'p'), 1);
  assert.equal(result.matched_count, 1);
  assert.equal(result.missed_count, 1);
  assert.equal(result.recall, 0.5);
});

test('maximum cardinality takes precedence over nearest single pair', () => {
  const result = boundaryMetrics(boundaries([0, 1.8], 'r'), boundaries([1, 2.8], 'p'), 1);
  assert.equal(result.matched_count, 2);
  assert.ok(Math.abs(result.matched_mae_s - 1) < 1e-12);
});

test('equal cardinality minimizes total error', () => {
  const result = boundaryMetrics(boundaries([0, 5, 8], 'r'), boundaries([4, 7], 'p'), 5);
  assert.equal(result.matched_count, 2);
  assert.equal(result.matched_mae_s, 1);
  assert.deepEqual(result.pairs.map(item => item.reference_id), ['r1', 'r2']);
});

test('matched-only error does not hide missing boundaries', () => {
  const result = boundaryMetrics(boundaries([10, 20, 30], 'r'), boundaries([10], 'p'), 1);
  assert.equal(result.matched_mae_s, 0);
  assert.equal(result.missed_count, 2);
  assert.equal(result.f1, 0.5);
});

test('truncation edges are excluded explicitly', () => {
  const result = boundaryMetrics([
    {id: 'start', time_s: 0, truncated: true}, {id: 'middle', time_s: 10, truncated: false}
  ], [{id: 'prediction', time_s: 10, truncated: false}], 0);
  assert.equal(result.reference_count, 1);
  assert.equal(result.f1, 1);
  assert.equal(result.excluded_truncation_edges.reference, 1);
});

test('no matches and empty inputs never invent a finite MAE', () => {
  const result = boundaryMetrics(boundaries([10], 'r'), boundaries([30], 'p'), 1);
  assert.equal(result.matched_mae_s, null);
  assert.equal(result.f1, 0);
  assert.equal(boundaryMetrics([], [], 1).f1, null);
  assert.equal(boundaryMetrics(boundaries([10], 'r'), [], 1).precision, null);
});

test('duplicate boundary identity fails rather than inflates a score', () => {
  assert.throws(() => boundaryMetrics([
    {id: 'same', time_s: 10, truncated: false}, {id: 'same', time_s: 10, truncated: false}
  ], [], 1), /duplicate/);
});

test('time, tolerance and truncation metadata are validated', () => {
  assert.throws(() => boundaryMetrics(boundaries([NaN], 'r'), [], 1), /invalid time/);
  assert.throws(() => boundaryMetrics(boundaries([-1], 'r'), [], 1), /invalid time/);
  assert.throws(() => boundaryMetrics([], [], -1), /invalid tolerance/);
  assert.throws(() => boundaryMetrics([{id:'r',time_s:2}], [], 1), /truncation/);
});

test('independent GT cannot be model draft correction', () => {
  assert.equal(assertIndependentReference(referenceMetadata), true);
  for (const change of [
    {origin:'model'}, {review_mode:'draft_correction'}, {parent_set_id:'draft'},
    {run_id:'vlm-run'}, {proposals_seen:true}, {full_video_reviewed:false},
    {annotation_complete:false}, {sealed:false}
  ]) assert.throws(() => assertIndependentReference({...referenceMetadata,...change}), /ineligible/);
});

test('abstention accuracy is accompanied by coverage', () => {
  const result = tagSummary([
    {reference:'add',predicted:'add'}, {reference:'mix',predicted:'unknown'},
    {reference:'out',predicted:'unknown'}, {reference:'mix',predicted:'unknown'}
  ]);
  assert.equal(result.answered_accuracy, 1);
  assert.equal(result.coverage, 0.25);
  assert.equal(tagSummary([{reference:'add',predicted:'unknown'}]).answered_accuracy, null);
});

test('uncertain overlap does not prove recipe order', () => {
  assert.equal(intervalOrder([10,12], [11,13]), 'indeterminate');
  assert.equal(intervalOrder([10,11], [12,13]), 'before');
  assert.equal(intervalOrder([12,13], [10,11]), 'after');
  assert.throws(() => intervalOrder([13,12], [10,11]), /invalid/);
});

test('unobserved sparse frames do not prove an omitted recipe step', () => {
  const input = {window:[10,20],expectedCondition:'applicable',humanConfirmed:true,alignedFacts:[],
    coverage:[{kind:'sparse',visible:true,interval:[10,20]}]};
  assert.equal(omissionDecision(input), 'indeterminate');
  assert.equal(omissionDecision({...input,coverage:[{kind:'continuous',visible:true,interval:[10,20]}]}), 'not_performed');
  assert.equal(omissionDecision({...input,coverage:[{kind:'continuous',visible:false,interval:[10,20]}]}), 'indeterminate');
  assert.equal(omissionDecision({...input,humanConfirmed:false}), 'indeterminate');
  assert.equal(omissionDecision({...input,expectedCondition:'unknown'}), 'indeterminate');
});

test('continuous coverage must cover the entire eligible window without a gap', () => {
  const input = {window:[10,20],expectedCondition:'applicable',humanConfirmed:true,alignedFacts:[],
    coverage:[{kind:'continuous',visible:true,interval:[10,15]}, {kind:'continuous',visible:true,interval:[16,20]}]};
  assert.equal(omissionDecision(input), 'indeterminate');
  input.coverage[1].interval = [15,20];
  assert.equal(omissionDecision(input), 'not_performed');
});

test('invalid coverage intervals cannot establish an omission', () => {
  const input = {window:[10,20],expectedCondition:'applicable',humanConfirmed:true,alignedFacts:[],
    coverage:[{kind:'continuous',visible:true,interval:[20,10]}]};
  assert.throws(() => omissionDecision(input), /invalid coverage/);
});

test('positive accepted observation can establish performance despite sparse coverage', () => {
  assert.equal(omissionDecision({window:[10,20],expectedCondition:'unknown',humanConfirmed:false,
    alignedFacts:[{observed:true,accepted:true}],coverage:[]}), 'performed');
});

test('multiple evidence rows for one recipe occurrence do not inflate repetition count', () => {
  assert.equal(countOccurrences([
    {step_id:'stir',occurrence_no:1,status:'confirmed',fact_id:'f1'},
    {step_id:'stir',occurrence_no:1,status:'confirmed',fact_id:'f2'},
    {step_id:'stir',occurrence_no:2,status:'confirmed',fact_id:'f3'},
    {step_id:'stir',occurrence_no:3,status:'proposed',fact_id:'f4'},
    {step_id:'other',occurrence_no:1,status:'confirmed',fact_id:'f5'}
  ], 'stir'), 2);
});

test('boundary matching oracle agrees with exhaustive assignment on small cases', () => {
  const arrays = [[]];
  const visit = (values, next, remaining) => {
    if (!remaining) {arrays.push(values); return;}
    for (let value = next; value <= 3; value++) visit([...values,value], value, remaining - 1);
  };
  for (let length = 1; length <= 3; length++) visit([], 0, length);
  const exhaustive = (truth, proposals, tolerance) => {
    let best = {count:0,error:0};
    const recur = (index, used, count, error) => {
      if (index === truth.length) {
        if (count > best.count || (count === best.count && error < best.error)) best = {count,error};
        return;
      }
      recur(index + 1, used, count, error);
      proposals.forEach((value, j) => {
        const delta = Math.abs(truth[index] - value);
        if (!used.has(j) && delta <= tolerance) recur(index + 1, new Set([...used,j]), count + 1, error + delta);
      });
    };
    recur(0,new Set(),0,0);
    return best;
  };
  for (const truth of arrays) for (const proposals of arrays) for (const tolerance of [0,1,2]) {
    const expected = exhaustive(truth,proposals,tolerance);
    const actual = boundaryMetrics(boundaries(truth,'r'), boundaries(proposals,'p'), tolerance);
    assert.equal(actual.matched_count, expected.count);
    assert.equal(actual.matched_mae_s, expected.count ? expected.error / expected.count : null);
  }
});
