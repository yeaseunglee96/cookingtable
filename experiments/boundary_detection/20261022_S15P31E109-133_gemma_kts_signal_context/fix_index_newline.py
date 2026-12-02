"""Preserve previous bytes, normalize only our newly appended CSV row to LF."""
import pathlib
import core_snapshot as c
HERE=pathlib.Path(__file__).resolve().parent;ROOT=HERE.parents[2];out=HERE/'runs/signal_context_v1'
index=ROOT/'experiments/index.csv';before=(out/'index-before.csv').read_bytes();current=index.read_bytes()
assert current.startswith(before)
initial=c.read(out/'index_registration.json');c.dump(out/'index_registration.initial.json',initial)
index.write_bytes(before+current[len(before):].replace(b'\r\n',b'\n'))
initial['after_sha256']=c.sha(index);initial['correction']='New CSV row CRLF was flagged by git diff --check; normalized own suffix only to LF; old bytes preserved'
c.dump(out/'index_registration.json',initial)
status=c.read(out/'final_status.json');status['index_registration_sha256']=c.sha(out/'index_registration.json');c.dump(out/'final_status.json',status)
print('Only appended row newline normalized; previous index prefix unchanged.')
