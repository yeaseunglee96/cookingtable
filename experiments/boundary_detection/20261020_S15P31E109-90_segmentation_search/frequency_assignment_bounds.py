"""Target-group hit bounds over all maximum-cardinality bipartite matchings."""
import networkx as nx


def assignment_bounds(n_predictions, n_truth, edges, target_indices):
    assert n_predictions >= 0 and n_truth >= 0
    edges = sorted(set(edges));targets = set(target_indices)
    assert all(0 <= i < n_truth for i in targets)
    assert all(0 <= p < n_predictions and 0 <= g < n_truth for p, g in edges)
    results = []
    for sign in [-1, 1]:
        graph = nx.Graph()
        for p, g in edges:
            graph.add_edge(('prediction', p), ('truth', g), weight=sign*int(g in targets))
        matched = nx.max_weight_matching(graph, maxcardinality=True, weight='weight')
        pairs = []
        for a, b in matched:
            p, g = (a[1], b[1]) if a[0] == 'prediction' else (b[1], a[1])
            pairs.append((p, g))
        pairs.sort()
        assert len({p for p, _ in pairs}) == len({g for _, g in pairs}) == len(pairs)
        assert set(pairs) <= set(edges)
        results.append((len(pairs), sum(g in targets for _, g in pairs), pairs))
    low, high = results
    assert low[0] == high[0] and 0 <= low[1] <= high[1] <= low[0]
    return dict(tp=low[0], minimum_hits=low[1], maximum_hits=high[1],
                minimum_witness=low[2], maximum_witness=high[2])
