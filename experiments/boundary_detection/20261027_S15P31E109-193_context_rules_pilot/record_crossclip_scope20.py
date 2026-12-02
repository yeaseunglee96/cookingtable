"""Record contamination without inferring accuracy or changing raw responses."""
import pilot20 as p
import run as base
backup=p.ROOT/'collector-before-crossclip-quarantine'
p.write(p.ROOT/'crossclip-scope-amendment.json',{
  'at':p.now(),'request_id':'cf4244c3-8a8a-4b0d-9a2d-604b2334544c',
  'clip_sha256':'fd0e75427a54d8969098ea025963cb6d7c501caa5fa538fea1a7f378c37e2efd',
  'observed_unexpected_reads':['95baae1cfdfba93f6dc9a88d1dd03cab5272076dd67e2796f78cf5bcc326d970/chunks/002/input.json','95baae1cfdfba93f6dc9a88d1dd03cab5272076dd67e2796f78cf5bcc326d970/chunks/003/input.json'],
  'meaning':'Prior-clip AI context inputs were read after new-clip reset. Current output is quarantined; cannot claim independent clip context. No human GT access established.',
  'protocol_compliant':False,'replacement_reference_eligible':False,'human_reviewed':False,
  'additional_labeling_requests':0,'rules_or_raw_observations_modified':False,
  'collector_policy':'w0 only: quarantine these two exact observed prior-input paths and own public transcript; reject all other external files. w1/w2/w3 strict collectors unchanged.',
  'source_hashes':{name:{'before':base.sha(backup/name),'after':base.sha(p.HERE/name)} for name in ['derive_scope20.py','collect_scope20.py']}})
