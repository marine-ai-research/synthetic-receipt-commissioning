from common import *
import os,urllib.request,urllib.parse,ssl
class NoRedirect(urllib.request.HTTPRedirectHandler):
 def redirect_request(self,*args,**kw):return None
class GitHubTokens:
 def __init__(self,url,bearer):
  u=urllib.parse.urlsplit(url)
  need(u.scheme=='https'and u.hostname is not None and u.hostname.endswith('.actions.githubusercontent.com')and not u.username and not u.password and u.port in(None,443),'APPROVAL')
  self.url,self.bearer=url,bearer
 def get(self,audience):
  need(type(audience)is str and len(audience)<=512,'SCHEMA')
  u=urllib.parse.urlsplit(self.url);query=urllib.parse.parse_qsl(u.query,keep_blank_values=True)
  query=[(k,v)for k,v in query if k!='audience']+[('audience',audience)]
  url=urllib.parse.urlunsplit((u.scheme,u.netloc,u.path,urllib.parse.urlencode(query),''))
  request=urllib.request.Request(url,headers={'Authorization':'Bearer '+self.bearer,'Accept':'application/json'})
  # No environment proxy, redirects, retry, shell, token persistence or raw error.
  opener=urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect,urllib.request.HTTPSHandler(context=ssl.create_default_context()))
  try:
   with opener.open(request,timeout=3)as response:
    need(response.status==200,'TRANSPORT');raw=response.read(65537);need(len(raw)<=65536,'SIZE');data=strict(raw.decode())
   need(type(data)is dict and type(data.get('value'))is str,'SCHEMA');return data['value']
  except Reject:raise
  except Exception:raise Reject('TRANSPORT')from None
