// Independent test oracle for a sorted, scalar boundary evaluation contract.
export function boundaryMetrics(reference, prediction, toleranceS) {
  if (!Number.isFinite(toleranceS) || toleranceS < 0) throw new Error('invalid tolerance');
  const clean = (items, role) => {
    const ids = new Set();
    for (const item of items) {
      if (!item.id || ids.has(item.id)) throw new Error(`${role}: duplicate or missing boundary id`);
      ids.add(item.id);
      if (!Number.isFinite(item.time_s) || item.time_s < 0) throw new Error(`${role}: invalid time`);
      if (typeof item.truncated !== 'boolean') throw new Error(`${role}: explicit truncation flag required`);
    }
    return items.filter(item => !item.truncated).toSorted((a, b) => a.time_s - b.time_s);
  };
  const truth = clean(reference, 'reference');
  const proposals = clean(prediction, 'prediction');
  const better = (left, right) => left.count > right.count ||
    (left.count === right.count && left.error < right.error) ? left : right;
  const cells = Array.from({length: truth.length + 1}, () => Array(proposals.length + 1));
  cells[0][0] = {count: 0, error: 0, pairs: []};
  for (let i = 0; i <= truth.length; i++) {
    for (let j = 0; j <= proposals.length; j++) {
      if (i === 0 && j === 0) continue;
      let best = i ? cells[i - 1][j] : cells[i][j - 1];
      if (j && i) best = better(best, cells[i][j - 1]);
      if (i && j) {
        const delta = Math.abs(truth[i - 1].time_s - proposals[j - 1].time_s);
        if (delta <= toleranceS + 1e-10) {
          const prior = cells[i - 1][j - 1];
          best = better(best, {count: prior.count + 1, error: prior.error + delta,
            pairs: [...prior.pairs, {reference_id: truth[i - 1].id,
              prediction_id: proposals[j - 1].id, absolute_error_s: delta}]});
        }
      }
      cells[i][j] = best;
    }
  }
  const match = cells[truth.length][proposals.length];
  return {
    reference_count: truth.length, prediction_count: proposals.length,
    matched_count: match.count, missed_count: truth.length - match.count,
    false_count: proposals.length - match.count,
    precision: proposals.length ? match.count / proposals.length : null,
    recall: truth.length ? match.count / truth.length : null,
    f1: truth.length + proposals.length ? 2 * match.count / (truth.length + proposals.length) : null,
    matched_mae_s: match.count ? match.error / match.count : null,
    pairs: match.pairs,
    excluded_truncation_edges: {
      reference: reference.length - truth.length,
      prediction: prediction.length - proposals.length
    }
  };
}

export function assertIndependentReference(metadata) {
  const errors = [];
  if (metadata.origin !== 'independent_human') errors.push('origin');
  if (metadata.review_mode !== 'manual_from_scratch') errors.push('review_mode');
  if (metadata.parent_set_id !== null) errors.push('derived_reference');
  if (metadata.run_id !== null) errors.push('model_run');
  if (metadata.proposals_seen !== false) errors.push('proposal_exposure');
  if (metadata.full_video_reviewed !== true) errors.push('full_video_review');
  if (metadata.annotation_complete !== true) errors.push('annotation_complete');
  if (metadata.sealed !== true) errors.push('sealed_reference');
  if (errors.length) throw new Error(`ineligible independent reference: ${errors.join(', ')}`);
  return true;
}

export function tagSummary(items) {
  if (!items.length) return {total: 0, answered: 0, coverage: null, answered_accuracy: null};
  const answered = items.filter(item => item.predicted !== 'unknown');
  return {total: items.length, answered: answered.length,
    coverage: answered.length / items.length,
    answered_accuracy: answered.length ? answered.filter(item => item.predicted === item.reference).length / answered.length : null};
}

export function intervalOrder(first, second) {
  for (const interval of [first, second]) {
    if (interval.length !== 2 || !interval.every(Number.isFinite) || interval[0] > interval[1]) {
      throw new Error('invalid uncertainty interval');
    }
  }
  if (first[1] < second[0]) return 'before';
  if (first[0] > second[1]) return 'after';
  return 'indeterminate';
}

export function omissionDecision({window, expectedCondition, coverage, humanConfirmed, alignedFacts}) {
  const validInterval = value => Array.isArray(value) && value.length === 2 &&
    value.every(Number.isFinite) && value[0] >= 0 && value[0] < value[1];
  if (!validInterval(window) || coverage.some(item => !validInterval(item.interval))) {
    throw new Error('invalid coverage or opportunity interval');
  }
  if (alignedFacts.some(fact => fact.observed === true && fact.accepted === true)) return 'performed';
  if (expectedCondition !== 'applicable' || humanConfirmed !== true) return 'indeterminate';
  const spans = coverage.filter(item => item.kind === 'continuous' && item.visible === true)
    .map(item => item.interval).toSorted((a, b) => a[0] - b[0]);
  let coveredTo = window[0];
  for (const span of spans) {
    if (span[1] <= coveredTo) continue;
    if (span[0] > coveredTo) return 'indeterminate';
    coveredTo = span[1];
    if (coveredTo >= window[1]) return 'not_performed';
  }
  return 'indeterminate';
}

export function countOccurrences(alignments, stepId) {
  const occurrences = new Set();
  for (const item of alignments) {
    if (item.step_id !== stepId || item.status !== 'confirmed') continue;
    if (!Number.isInteger(item.occurrence_no) || item.occurrence_no < 1) throw new Error('invalid occurrence');
    occurrences.add(item.occurrence_no);
  }
  return occurrences.size;
}
