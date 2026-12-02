"""Signal correctness checks, not evidence that motion proxies equal semantic changes."""
import numpy as np
import persistence_gate as p
t=np.arange(80,dtype=np.float64);i={'times':t,'mask':np.ones(80,bool),'meta':{'segments':[{'start_s':0,'end_s':79}],'unknown_intervals_closed_s':[]}}
e=np.zeros((80,2));e[:,0]=1;d=np.ones((80,45))
stable=p.signal(i,40,{'embedding':e,'difference':d});assert stable['valid'] and stable['persistent_cosine_distance']<1e-9 and stable['motion_regime_change']==0
jump=e.copy();jump[40:]=[0,1];state=p.signal(i,40,{'embedding':jump,'difference':d});assert state['persistent_cosine_distance']>.99
transient=e.copy();transient[39:42]=[0,1];pulse=p.signal(i,40,{'embedding':transient,'difference':d});assert pulse['persistent_cosine_distance']<1e-9
motion=d.copy();motion[40:]*=10;activity=p.signal(i,40,{'embedding':e,'difference':motion});assert activity['motion_regime_change']>.8
assert not p.signal(i,3,{'embedding':e,'difference':d})['valid']
gap={**i,'meta':{'segments':[{'start_s':0,'end_s':35},{'start_s':36,'end_s':79}],'unknown_intervals_closed_s':[]}}
assert not p.signal(gap,40,{'embedding':e,'difference':d})['valid']
p.core.dump(p.core.H/'verification_gate_signal.json',{'status':'PASS','source_sha256':p.core.sha(__file__),'checks':['constant state/motion nearzero','persistent orthogonal state distance>0.99','center transient excluded by delayed windows','sustained motionregime ratio>0.8','clipedge context rejected','annotationgap fullspan rejected'],'scope':'synthetic signal/math and support logic only; not semantic video quality'})
print('GATE_SIGNAL_PASS')
