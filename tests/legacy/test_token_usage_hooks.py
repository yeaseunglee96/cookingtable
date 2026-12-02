
# Resolve shared imports after the workspace folder migration.
import sys as _workspace_sys
from pathlib import Path as _WorkspacePath
_WORKSPACE_ROOT = next(p for p in _WorkspacePath(__file__).resolve().parents if (p / 'AGENTS.md').is_file())
for _directory in ["experiments/archive/legacy/scripts","tools/dataset","tools/reports","tools/handoff","tests/legacy","tools/database","presentations/tools","methods/baseline"]:
    _workspace_sys.path.insert(0, str(_WORKSPACE_ROOT / _directory))

from path_support import rebase
"""Verify durable results survive DB outages and the next sync recovers."""
import tempfile
from pathlib import Path
from unittest.mock import patch
import sync_token_usage as usage
import lfs_1fps_luna as lfs
import tracked_pipeline_experiment as tracked
import single_video_review_loop as review

def main():
 with tempfile.TemporaryDirectory(prefix='usage_hook_test_',dir=usage.ROOT/'experiments') as tmp:
  for i,writer in enumerate([lfs.save,tracked.save,review.save]):
   folder=Path(tmp)/str(i); receipt=folder/'receipt.json'
   with patch.object(usage,'sync',side_effect=RuntimeError('test DB unavailable')):
    writer(receipt,{'model':'test','exit_code':0,'usage':{'input_tokens':10,'output_tokens':2}})
   assert receipt.exists() and (folder/'database_sync_error.txt').exists()
   before=receipt.read_bytes()
   with patch.object(usage,'sync',return_value={}) as sync:
    usage.sync_saved_receipt(receipt)
    sync.assert_called_once_with(folders=[folder.resolve()])
   assert receipt.read_bytes()==before and not (folder/'database_sync_error.txt').exists()
   with patch.object(usage,'sync') as sync:
    writer(folder/'result.json',{'frames':[]})
    sync.assert_not_called()
 print('PASS: 3 shared receipt writers, outage preservation, recovery, non-receipt exclusion')

if __name__=='__main__':main()
