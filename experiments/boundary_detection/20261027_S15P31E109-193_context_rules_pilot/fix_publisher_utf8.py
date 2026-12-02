"""Replace the damaged shell-generated MR prose with a direct UTF8 template."""
from pathlib import Path
import hashlib
import json
from datetime import datetime, timezone
h=Path(__file__).resolve().parent
path=h/'publish_until1740.py'
text=path.read_text('utf8')
before=hashlib.sha256(path.read_bytes()).hexdigest()
backup=h/'runs/until1740-v1/publisher-before-utf8-fix.py'
if not backup.exists():backup.write_bytes(path.read_bytes())
start=text.index('    description=f')
end=text.index("    (b.HERE/'MR.md')",start)
text=text[:start]+"    description=(b.HERE/'MR_until1740.template.md').read_text('utf8').format(**summary,pending_count=len(summary['pending_or_rejected_requests']))\n"+text[end:]
path.write_bytes(text.encode('utf8'))
receipt={'at':datetime.now(timezone.utc).isoformat(),'before_sha256':before,
  'after_sha256':hashlib.sha256(path.read_bytes()).hexdigest(),
  'cause':'PowerShell stdin conversion damaged non-ASCII generated publisher prose; UTF8 template now read directly.',
  'raw_labels_changed':False,'model_requests_changed':False,'failed_shell_edit_before_mutation':True}
(h/'runs/until1740-v1/publisher-utf8-fix.json').write_bytes((json.dumps(receipt,indent=2)+'\n').encode('utf8'))
print('Fixed publisher UTF8 prose; previous source and receipt preserved')
