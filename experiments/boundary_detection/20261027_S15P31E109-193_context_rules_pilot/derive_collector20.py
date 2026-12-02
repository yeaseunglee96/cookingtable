"""Derive the scoped collector, preserving original v3/v4 collection code."""
from pathlib import Path
import inspect
import run as original

HERE=Path(__file__).resolve().parent
header='''"""Public-response collector with explicit supplied-image re-read accounting.

Derived from the historical collector by derive_collector20.py. Keeps raw
responses and receipts even when schema validation fails. Never accepts an
unprovided image or substitutes confidence for visibility.
"""
from run import *

def put(path,value):
    path=Path(path)
    if path.exists():
        assert read(path)==value, 'Existing evidence differs; never overwrite'
    else:dump(path,value)

def verify_reads(observed,expected):
    actual=[os.path.normcase(os.path.normpath(p)) for p in observed]
    expected=[os.path.normcase(os.path.normpath(p)) for p in expected]
    first=[]
    for path in actual:
        assert path in expected, 'Unexpected image outside supplied input'
        if path not in first:first.append(path)
    assert first==expected, 'Missing or out-of-order first image reads'
    return len(actual)-len(first)

'''
text=inspect.getsource(original.collect)
changes={
  'def collect(index):':'def collect(ROOT,index,validate):',
  'value=json.loads(raw);manifest=read(folder/\'input.json\');validate(value,manifest)':"value=json.loads(raw);manifest=read(folder/'input.json')\n    put(folder/'raw-output.json',value)",
  "assert [norm(x['path']) for x in observed]==expected,'Actual image tool order/count differs'":"rereads=verify_reads([x['path'] for x in observed],expected)",
  "'actual_image_reads':observed,'failed_image_reads':failed,'metadata_reads':metadata_reads":"'actual_image_reads':observed,'failed_image_reads':failed,'reread_count':rereads,'metadata_reads':metadata_reads",
  "dump(folder/'validated.json',value)":"try:validate(value,manifest)\n    except Exception as error:\n        put(folder/'validation-error.json',{'status':'rejected_schema','error':type(error).__name__+': '+str(error),'accepted_as_label':False})\n        raise\n    dump(folder/'validated.json',value)",
}
for old,new in changes.items():
    assert text.count(old)==1, old
    text=text.replace(old,new)
text=text.replace('dump(', 'put(')
(HERE/'collect20.py').write_bytes((header+text).encode('utf8'))
print('derived evidence-first collector with duplicate read accounting')
