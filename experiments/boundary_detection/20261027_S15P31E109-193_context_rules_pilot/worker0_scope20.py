"""Old console only: quarantine own-history deviations, retain all raw evidence."""
import os
import sys
import pilot20 as p
assert os.environ.get('PILOT20_WORKER')=='w0'
p.configure_worker()
import collect_scope20
sys.modules['collect20']=collect_scope20
try:p.run()
except BaseException as error:
    p.worker_state(status='failed',error=type(error).__name__+': '+str(error))
    raise
