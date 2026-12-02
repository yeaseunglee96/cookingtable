"""Conservative, local grouping suggestions; events and unknown labels are barriers."""
import copy
import re
import unicodedata

GROUPING_VERSION = 'recipe-synonym-groups-v1'

# An explicit method/condition is evidence to retain, never a stop-word to erase.
CONDITIONS = re.compile(r'\b(?:heat|temperature|flame|stove|burner|gas|lid|cover(?:ed|ing)?|uncover\w*|boil\w*|simmer\w*|steam\w*|deep|sear\w*|bak\w*|roast\w*|grill\w*)\b|\bpan[ -]fry\w*|불|화력|뚜껑|끓|찜|튀기|오븐')
ACTIONS = re.compile(r'^(stir[ -]?fry(?:ing)?|saute(?:ing)?|fry(?:ing)?|cook(?:ing)?|stir(?:ring)?|mix(?:ing)?|toss(?:ing)?|turn(?:ing)?|flip(?:ping)?)(?:\s+(.*))?$')
EVENTS = re.compile(r'\b(?:add\w*|pour\w*|sprinkl\w*|season\w*|transfer\w*|remov\w*|drain\w*|tak\w*|put\w*|switch\w*|adjust\w*|operat\w*|start\w*|stop\w*|without|until|after|before|while|then|now|into|onto)\b|\b(?:stir(?:ring)?|mix(?:ing)?|fold(?:ing)?)\s+in\b|\bturn(?:ing)?\s+(?:\S+\s+){0,3}(?:on|off|up|down)\b|투입|넣|추가|붓|옮|덜|꺼내|조절|켜|끄')
GENERIC = {'', 'ingredient', 'ingredients', 'content', 'contents', 'food', 'the food', '재료', '내용물'}
FORMS = re.compile(r'\b(?:the|chopped|diced|minced|sliced|shredded)\b')
PLURALS = {'onion':'onions', 'pepper':'peppers', 'mushroom':'mushrooms', 'noodle':'noodles'}


def action(label):
    text=unicodedata.normalize('NFC',''.join(c for c in unicodedata.normalize('NFKD',label.lower()) if not unicodedata.combining(c))).strip(' .')
    if CONDITIONS.search(text) or EVENTS.search(text): return None
    match=ACTIONS.fullmatch(text)
    if match:
        verb,target=match.group(1),match.group(2) or ''
        strong=verb.startswith(('fry','stir-fry','stir fry','stirfry','saute','cook'))
        mix_only=verb.startswith(('stir','mix'))
    else:
        match=re.fullmatch(r'(?:(.+?)\s+)?(볶기|젓기|섞기|뒤집기|저어주기)',text)
        if not match: return None
        target=(match.group(1) or '').rstrip('을를');verb=match.group(2)
        strong=verb=='볶기';mix_only=verb in ('젓기','섞기','저어주기')
    target=re.sub(r'\s+',' ',FORMS.sub('',target)).strip()
    if target in GENERIC: target=None
    elif target in PLURALS: target=PLURALS[target]
    return dict(target=target,strong=strong,mix_only=mix_only)


def propose(segments):
    """Adjacent action aliases with at most one specific ingredient target per group."""
    proposals=[];i=0
    while i<len(segments):
        first=action(segments[i]['label'])
        if not first: i+=1;continue
        parts=[first];target=first['target'];j=i+1
        while j<len(segments):
            if abs(segments[j-1]['end_s']-segments[j]['start_s'])>1e-6: break
            part=action(segments[j]['label'])
            if not part or (target and part['target'] and target!=part['target']): break
            target=target or part['target'];parts.append(part);j+=1
        strong=any(p['strong'] for p in parts)
        if j-i>=2 and (strong or all(p['mix_only'] for p in parts)):
            # Korean targets remain visible for review instead of inventing a translation.
            label=('Cooking' if strong else 'Mixing')+' '+(target or 'ingredients')
            rows=copy.deepcopy(segments[i:j])
            proposals.append(dict(source_ids=[r['id'] for r in rows],source_segments=rows,
                start_s=rows[0]['start_s'],end_s=rows[-1]['end_s'],label=label,
                reason='인접한 반복 조리 동작 · 같은 대상 또는 재료 일반명'))
        i=j
    return proposals
