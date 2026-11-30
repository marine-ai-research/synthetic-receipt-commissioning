"""Executable synthetic-only receipt publisher. Never creates/deletes a resource.
Future GitHub workflow only; no code executes on import. AWS CLI 2 is required,
not installed by this source. JWT/temporary credentials stay in process memory.
"""
import sys,pathlib
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parent))
from common import *
from publisher import GitHubTokens,NoRedirect
import os,sys,ssl,urllib.request,urllib.parse,subprocess,tempfile,shutil
class Cli:
 def __init__(self,run=subprocess.run,clock=None):self.run=run;self.clock=clock or RealClock();self.creds=None;self.exp=0
 def call(self,service,operation,body,credentials=None,output=None):
  need(service in('sts','lambda')and operation in('assume-role-with-web-identity','invoke'),'SCHEMA')
  env={k:v for k,v in os.environ.items()if k in('PATH','HOME','LANG','LC_ALL')}
  env.update(AWS_SHARED_CREDENTIALS_FILE='/dev/null',AWS_CONFIG_FILE='/dev/null',AWS_EC2_METADATA_DISABLED='true',AWS_MAX_ATTEMPTS='1',AWS_RETRY_MODE='standard',AWS_REGION='eu-west-2',AWS_DEFAULT_REGION='eu-west-2',AWS_PAGER='',AWS_CLI_AUTO_PROMPT='off')
  if credentials:env.update(AWS_ACCESS_KEY_ID=credentials['AccessKeyId'],AWS_SECRET_ACCESS_KEY=credentials['SecretAccessKey'],AWS_SESSION_TOKEN=credentials['SessionToken'])
  argv=['aws',service,operation,'--region','eu-west-2','--endpoint-url','https://'+service+'.eu-west-2.amazonaws.com','--cli-connect-timeout','2','--cli-read-timeout','5','--cli-input-json','file:///dev/stdin','--output','json','--no-cli-pager']
  if service=='lambda':argv+=['--cli-binary-format','raw-in-base64-out',output]
  try:out=self.run(argv,input=canonical(body),text=True,stdout=subprocess.PIPE,stderr=subprocess.PIPE,env=env,timeout=10,check=False)
  except Exception:raise Reject('TRANSPORT')from None
  need(out.returncode==0 and len(out.stdout.encode())<=65536,'TRANSPORT');return strict(out.stdout)
 def federate(self,tokens,role):
  if self.creds is not None and self.clock.time()+30<self.exp:return
  proof=tokens.get('sts.amazonaws.com')
  data=self.call('sts','assume-role-with-web-identity',dict(RoleArn=role,RoleSessionName='synthetic-receipt',WebIdentityToken=proof,DurationSeconds=900))
  c=data.get('Credentials');need(type(c)is dict and all(type(c.get(k))is str and 0<len(c[k])<=8192 for k in('AccessKeyId','SecretAccessKey','SessionToken')),'SCHEMA')
  # Deliberately shorter than STS session lifetime; no stale credential reuse.
  self.creds=c;self.exp=self.clock.time()+840
 def invoke(self,arn,event):
  need(self.creds is not None and self.clock.time()<self.exp,'STALE')
  need(re.fullmatch(r'arn:aws:lambda:eu-west-2:[0-9]{12}:function:[A-Za-z0-9_-]+:[1-9][0-9]*',arn),'APPROVAL')
  # Lambda payload result only; no tokens are returned by reviewed endpoints.
  # Anonymous temporary output is closed immediately; never a persistent file.
  try:
   with tempfile.TemporaryFile('w+b')as f:
    # AWS CLI inherits only this anonymous descriptor for response output.
    output='/dev/fd/'+str(f.fileno())
    wrapped=self.run
    def inherit(argv,**kwargs):return wrapped(argv,pass_fds=(f.fileno(),),**kwargs)
    self.run=inherit
    try:meta=self.call('lambda','invoke',dict(FunctionName=arn,InvocationType='RequestResponse',Payload=canonical(event)),self.creds,output)
    finally:self.run=wrapped
    need(meta.get('StatusCode')==200 and 'FunctionError'not in meta,'TRANSPORT')
    f.seek(0);data=f.read(65537);need(len(data)<=65536,'SIZE');return strict(data.decode())
  except Reject:raise
  except Exception:raise Reject('TRANSPORT')from None

def context(env,fetch):
 need(env.get('GITHUB_REF')=='refs/heads/main'and env.get('GITHUB_EVENT_NAME')=='workflow_dispatch','APPROVAL')
 commit=env.get('GITHUB_SHA','');need(re.fullmatch('[0-9a-f]{40}',commit)and commit==env.get('REVIEWED_SYNTHETIC_RECEIPT_COMMIT'),'APPROVAL')
 repo=env.get('GITHUB_REPOSITORY','');need(re.fullmatch('[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+',repo),'SCHEMA')
 run=env.get('GITHUB_RUN_ID','');attempt=env.get('GITHUB_RUN_ATTEMPT','');need(re.fullmatch('[1-9][0-9]*',run)and re.fullmatch('[1-9][0-9]*',attempt),'SCHEMA')
 data=fetch('https://api.github.com/repos/'+repo+'/actions/runs/'+run+'/attempts/'+attempt+'/jobs?per_page=100',env['GH_READ_TOKEN'])
 need(type(data)is dict and data.get('total_count')==1 and type(data.get('jobs'))is list and len(data['jobs'])==1,'IDENTITY')
 job=data['jobs'][0];need(job.get('name')=='synthetic-receipts'and job.get('status')=='in_progress'and type(job.get('id'))is int and job['id']>0,'IDENTITY')
 check=job.get('check_run_url','');match=re.fullmatch('https://api.github.com/repos/'+re.escape(repo)+'/check-runs/([1-9][0-9]*)',check);need(match is not None,'IDENTITY')
 rid=env.get('SYNTHETIC_REPOSITORY_ID','');oid=env.get('SYNTHETIC_OWNER_ID','');need(re.fullmatch('[1-9][0-9]*',rid)and re.fullmatch('[1-9][0-9]*',oid),'APPROVAL')
 visibility=env.get('SYNTHETIC_VISIBILITY','');need(visibility in('public','private'),'APPROVAL')
 return dict(visibility=visibility,repository=repo,repository_id=rid,owner_id=oid,commit=env['GITHUB_SHA'],workflow_ref=repo+'/.github/workflows/synthetic-receipts.yml@refs/heads/main',environment='watchdog-approval',run_id=run,run_attempt=attempt,job_id=str(job['id']),check_run_id=match[1],audience_prefix=env['SYNTHETIC_AUDIENCE_PREFIX'])

def get_json(url,token):
 need(url.startswith('https://api.github.com/repos/'),'APPROVAL')
 opener=urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect,urllib.request.HTTPSHandler(context=ssl.create_default_context()))
 try:
  with opener.open(urllib.request.Request(url,headers={'Authorization':'Bearer '+token,'Accept':'application/vnd.github+json','X-GitHub-Api-Version':'2022-11-28'}),timeout=5)as response:
   need(response.status==200,'TRANSPORT');raw=response.read(65537);need(len(raw)<=65536,'SIZE');return strict(raw.decode())
 except Reject:raise
 except Exception:raise Reject('TRANSPORT')from None

def validate_observation(answer,expected,attempt,phase,now):
 need(type(answer)is dict and answer.get('event')==('OBSERVED_EMPTY'if phase=='ready'else'OBSERVED_BOUND')and answer.get('live_authorised')is False,'SCHEMA')
 s=answer.get('spec');approved(s)
 for k,v in expected.items():need(s.get(k)==v,'IDENTITY')
 need(s['attempt']==attempt and s['issued']<=now<=s['expires'],'APPROVAL')
 need(integer(answer.get('at'))and 0<=now-answer['at']+1<=5,'STALE')
 if phase=='ready':need(answer.get('inventory')=={k:0 for k in COUNTS}and all(integer(v)for v in answer['inventory'].values()),'SCHEMA')
 else:
  binding=answer.get('binding');need(type(binding)is dict and set(binding)=={'pod_id','created_at','config_sha'},'SCHEMA')
  need(type(binding['pod_id'])is str and re.fullmatch('pod_mock_[0-9a-f]{16}',binding['pod_id'])and integer(binding['created_at'])and 0<=now-binding['created_at']<60 and re.fullmatch('[0-9a-f]{64}',binding['config_sha']),'CONFIG')
 return s

def receipt(s,answer,previous=None):
 phase='ready'if previous is None else'bound'
 return dict(schema=1,event='READY_EMPTY_ACCOUNT'if phase=='ready'else'TARGET_BOUND',attempt=s['attempt'],nonce=s['nonce'],seq=1 if phase=='ready'else 2,previous=previous,at=answer['at'],repository=s['repository'],workflow_sha=s['commit'],run_id=s['run_id'],run_attempt=s['run_attempt'],job_id=s['job_id'],check_run_id=s['check_run_id'],policy_sha=s['policy_sha'],request_sha=s['request_sha'],inventory=answer.get('inventory')if phase=='ready'else None,binding=answer.get('binding')if phase=='bound'else None)

def execute(env,cli,tokens,fetch=get_json,clock=None,emit=print):
 clock=clock or RealClock();expected=context(env,fetch);attempt=env.get('SYNTHETIC_ATTEMPT','');need(re.fullmatch('[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}',attempt),'SCHEMA')
 role=env['SYNTHETIC_GUARDIAN_ROLE_ARN'];broker=env['SYNTHETIC_BROKER_VERSION_ARN'];observer=env['SYNTHETIC_OBSERVER_VERSION_ARN'];account=env['SYNTHETIC_AWS_ACCOUNT_ID']
 need(re.fullmatch('[0-9]{12}',account)and re.fullmatch('arn:aws:iam::'+account+':role/[A-Za-z0-9_/-]+',role),'ACCOUNT')
 for arn in(broker,observer):need(re.fullmatch('arn:aws:lambda:eu-west-2:'+account+':function:[A-Za-z0-9_-]+:[1-9][0-9]*',arn),'ACCOUNT')
 emit(canonical(dict(event='PREPARE_CONTEXT',attempt=attempt,**expected))) # reviewed identifiers only; never tokens
 start,mono=clock.time(),clock.mono()
 while True:
  budget(clock,start,mono,600);cli.federate(tokens,role)
  answer=cli.invoke(observer,{'attempt':attempt,'phase':'ready'})
  budget(clock,start,mono,600)
  if answer.get('event')!='WAIT_FOR_PREPARE':break
  clock.sleep(5)
 s=validate_observation(answer,expected,attempt,'ready',int(clock.time()));p=receipt(s,answer)
 def send(p):
  cli.federate(tokens,role);jwt=tokens.get(s['audience_prefix']+digest(p))
  answer=cli.invoke(broker,{'document':canonical({'receipt':p,'oidc_token':jwt})})
  need(answer.get('event')in('RECEIPT_ACCEPTED','RECEIPT_DUPLICATE')and answer.get('body_hash')==digest(p),'TRANSPORT')
 send(p);emit(canonical({'event':'READY_RECEIPT_ACCEPTED','at':p['at'],'live_authorised':False}))
 ready_at=p['at']
 while True:
  budget(clock,start,mono,720);need(0<=int(clock.time())-ready_at+1<=90,'STALE')
  answer=cli.invoke(observer,{'attempt':attempt,'phase':'bound'})
  need(0<=int(clock.time())-ready_at+1<=90,'STALE')
  if answer.get('event')!='WAIT_FOR_CREATION':break
  clock.sleep(2)
 validate_observation(answer,expected,attempt,'bound',int(clock.time()));bound=receipt(s,answer,digest(p));send(bound)
 need(0<=int(clock.time())-bound['at']+1<=60,'STALE')
 emit(canonical({'event':'BOUND_RECEIPT_ACCEPTED','at':bound['at'],'live_authorised':False}))
 return {'event':'SYNTHETIC_RECEIPTS_COMPLETE','live_authorised':False}

def main():
 try:
  need(shutil.which('aws')is not None,'APPROVAL')
  # No installations, hidden downloads, ambient AWS keys or credential files.
  version=subprocess.run(['aws','--version'],text=True,capture_output=True,timeout=5)
  need(version.returncode==0 and version.stdout.startswith('aws-cli/2.'),'APPROVAL')
  print(canonical(execute(dict(os.environ),Cli(),GitHubTokens(os.environ['ACTIONS_ID_TOKEN_REQUEST_URL'],os.environ['ACTIONS_ID_TOKEN_REQUEST_TOKEN']))))
  return 0
 except Reject as e:print(canonical({'event':'STOP','reason':e.code,'live_authorised':False}));return 1
 except Exception:print(canonical({'event':'STOP','reason':'INTERNAL','live_authorised':False}));return 1
if __name__=='__main__':sys.exit(main())
