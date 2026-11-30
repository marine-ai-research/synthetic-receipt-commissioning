"""Strict protocol and fixed reason codes; no provider credentials or transport."""
import json,hashlib,math,re,time,copy
CODES=set('DISABLED MODE SCHEMA SIZE JSON ACCOUNT APPROVAL STATE CONFLICT STORE_UNAVAILABLE SECRET_UNAVAILABLE SECRET_MODE STALE CLOCK DEADLINE IDENTITY CONFIG OWNERSHIP TRANSPORT RECONCILIATION SCHEDULER_UNAVAILABLE SCHEDULER_MISMATCH INTERNAL LIVE_DISABLED'.split())
class Reject(Exception):
 def __init__(self,code):self.code=code if code in CODES else 'INTERNAL';super().__init__(self.code)
def need(ok,code):
 if not ok:raise Reject(code)
def strict(text):
 need(type(text)is str and len(text.encode())<=65536,'SIZE')
 def pairs(rows):
  out={}
  for k,v in rows:need(k not in out,'JSON');out[k]=v
  return out
 try:return json.loads(text,object_pairs_hook=pairs,parse_constant=lambda _:need(False,'JSON'))
 except Reject:raise
 except Exception:raise Reject('JSON')from None
def canonical(v):return json.dumps(v,sort_keys=True,separators=(',',':'),allow_nan=False)
def digest(v):return hashlib.sha256(canonical(v).encode()).hexdigest()
def integer(v):return type(v)is int
def epoch(clock):return int(clock.time())
def budget(clock,wall,mono,seconds):
 w,m=clock.time()-wall,clock.mono()-mono
 need(0<=w<=seconds and 0<=m<=seconds and abs(w-m)<=2,'DEADLINE')
class RealClock:
 def time(self):return time.time()
 def mono(self):return time.monotonic()
 def sleep(self,s):time.sleep(s)
COUNTS={'pods','queued','network_volumes','global_volumes','serverless','clusters'}
TERMINAL={'RECONCILED','REJECTED','EXPIRED','UNKNOWN'}

def approved(spec):
 need(type(spec)is dict and spec.get('mode')=='SYNTHETIC_COMMISSIONING','MODE')
 required={'mode','attempt','nonce','repository','repository_id','owner_id','environment','commit','workflow_ref','visibility','run_id','run_attempt','job_id','check_run_id','policy_sha','request_sha','audience_prefix','issued','expires'}
 need(set(spec)==required,'SCHEMA')
 need(re.fullmatch(r'[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}',spec['attempt'])is not None,'SCHEMA')
 for f in ('nonce','policy_sha','request_sha'):need(type(spec[f])is str and re.fullmatch('[0-9a-f]{64}',spec[f]),'SCHEMA')
 need(type(spec['commit'])is str and re.fullmatch('[0-9a-f]{40}',spec['commit']),'SCHEMA')
 for f in ('repository_id','owner_id','run_id','run_attempt','job_id','check_run_id'):need(type(spec[f])is str and re.fullmatch('[1-9][0-9]{0,19}',spec[f]),'SCHEMA')
 for f in ('issued','expires'):need(integer(spec[f]),'SCHEMA')
 need(0<spec['expires']-spec['issued']<=1800,'APPROVAL')
 need(spec['policy_sha']==POLICY_SHA and spec['request_sha']==REQUEST_SHA,'APPROVAL')
 return spec
# Imported from unchanged accepted policy/request artifacts at build time.
import os
POLICY_SHA=os.environ.get('SYNTHETIC_POLICY_SHA','')
REQUEST_SHA=os.environ.get('SYNTHETIC_REQUEST_SHA','')
# No private image, command, deployment request or policy body in this package.
