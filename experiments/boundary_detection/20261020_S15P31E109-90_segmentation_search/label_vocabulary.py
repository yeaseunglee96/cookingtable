"""Frozen text prototypes from eligible reference groups only; no fitted head."""
import unicodedata


def normalize(text):
    return ' '.join(unicodedata.normalize('NFKC',text).casefold().split())


def manifest(items,folds):
    labels=sorted({normalize(s['label']) for item in items for s in item['segments']})
    assert labels and all(labels)
    indices={label:index for index,label in enumerate(labels)}
    pools=[]
    for fold in range(4):
        for query in items:
            refs=[item for item in items if folds[item['id']]!=fold and item['source_group']!=query['source_group']]
            allowed=sorted({normalize(s['label']) for item in refs for s in item['segments']})
            assert len(allowed)>=2
            pools.append(dict(outer_fold=fold,query_video=query['id'],reference_videos=[item['id'] for item in refs],
                              label_indices=[indices[label] for label in allowed],labels=allowed))
    return dict(labels=labels,pools=pools,normalization='NFKC,casefold,collapse whitespace;exact strings,no semantic merging')
