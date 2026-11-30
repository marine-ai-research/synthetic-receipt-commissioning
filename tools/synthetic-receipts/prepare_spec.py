"""Offline immutable spec generator from actual future PREPARE_CONTEXT JSON.
No AWS client, credentials, arbitrary template fields or invented account/repo IDs.
"""
import sys,pathlib,time,secrets
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parent))
from common import *
def make(context,now,nonce):
 expected={'event','attempt','visibility','repository','repository_id','owner_id','commit','workflow_ref','environment','run_id','run_attempt','job_id','check_run_id','audience_prefix'}
 need(type(context)is dict and set(context)==expected and context['event']=='PREPARE_CONTEXT','SCHEMA')
 s={k:v for k,v in context.items()if k!='event'}
 s.update(mode='SYNTHETIC_COMMISSIONING',nonce=nonce,policy_sha=POLICY_SHA,request_sha=REQUEST_SHA,issued=now,expires=now+1800)
 s.pop('event',None)
 approved(s)
 return {'operation':'prepare','spec':s}
if __name__=='__main__':
 try:print(canonical(make(strict(sys.stdin.read(65537)),int(time.time()),secrets.token_hex(32))))
 except Exception:print('{"event":"STOP","reason":"SCHEMA"}');sys.exit(1)
