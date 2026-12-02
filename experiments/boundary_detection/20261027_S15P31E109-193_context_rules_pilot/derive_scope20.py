"""Preserve self-history scope deviations as quarantined test results.

Never classify them as protocol-clean or eligible replacement references.
Two explicitly observed prior-clip inputs are also quarantined; all other
unexpected files remain rejected. No transcript content is copied.
"""
from pathlib import Path
import collect20
HERE=Path(__file__).resolve().parent
text=(HERE/'collect20.py').read_text('utf8')
old="assert all(norm(p)==norm(str(folder/'input.json')) for p in metadata_reads),'Unexpected metadata/reference read'"
assert text.count(old)==1
new="""unexpected_metadata=[p for p in metadata_reads if norm(p)!=norm(str(folder/'input.json'))]
    prior_clip=ROOT.parent/'95baae1cfdfba93f6dc9a88d1dd03cab5272076dd67e2796f78cf5bcc326d970'
    quarantined_paths={norm(s['transcript']),norm(str(prior_clip/'chunks/002/input.json')),norm(str(prior_clip/'chunks/003/input.json'))}
    assert all(norm(p) in quarantined_paths for p in unexpected_metadata), 'Unexpected external metadata/reference file'
    if unexpected_metadata:
        put(folder/'scope-violation.json',{'request_id':dispatch['id'],'status':'quarantined_input_scope_deviation',
          'unexpected_metadata_paths':unexpected_metadata,'protocol_compliant':False,'replacement_reference_eligible':False,
          'transcript_contents_not_copied':True,'additional_labeling_requests':0})"""
text=text.replace(old,new)
old="try:validate(value,manifest)"
assert text.count(old)==1
text=text.replace(old,"value['protocol_compliant']=not bool(unexpected_metadata)\n    value['replacement_reference_eligible']=False\n    "+old)
text=text.replace("'actual_image_reads':observed,","'protocol_compliant':not bool(unexpected_metadata),'unexpected_metadata_paths':unexpected_metadata,'actual_image_reads':observed,")
(HERE/'collect_scope20.py').write_bytes(text.encode('utf8'))
print('derived quarantine collector; external reference files still prohibited')
