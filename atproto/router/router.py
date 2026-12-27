#!/usr/bin/env python3
import hashlib,json,re,argparse,os
from datetime import datetime,timezone
from pathlib import Path
from urllib.parse import urlparse,urlencode
from urllib.request import Request,build_opener,HTTPRedirectHandler
from urllib.error import HTTPError

def canonical(value):
 return json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode('utf-8')

def _https(value,label):
 if not isinstance(value,str) or urlparse(value).scheme!='https' or not urlparse(value).netloc:raise ValueError(label+' must be an HTTPS URL')

def facets_for(text,mentions):
 facets=[]
 for match in re.finditer(r'https?://[^\s]+',text):
  url=match.group(0).rstrip('.,;)');start=len(text[:match.start()].encode('utf-8'));end=start+len(url.encode('utf-8'))
  facets.append({'index':{'byteStart':start,'byteEnd':end},'features':[{'$type':'app.bsky.richtext.facet#link','uri':url}]})
 for match in re.finditer(r'(?<![\w@])@([A-Za-z0-9.-]+\.[A-Za-z]{2,})',text):
  handle=match.group(1).lower()
  if handle not in mentions:raise ValueError('unresolved mention: '+handle)
  did=mentions[handle]
  if not isinstance(did,str) or not did.startswith('did:'):raise ValueError('invalid mention DID')
  start=len(text[:match.start()].encode('utf-8'));end=start+len(match.group(0).encode('utf-8'))
  facets.append({'index':{'byteStart':start,'byteEnd':end},'features':[{'$type':'app.bsky.richtext.facet#mention','did':did}]})
 return sorted(facets,key=lambda f:f['index']['byteStart'])

def build_post_plan(*,url,sha256,text,service,rkey,mentions=None,created_at):
 _https(url,'source URL');_https(service,'service URL')
 if not re.fullmatch(r'[0-9a-f]{64}',sha256 or ''):raise ValueError('source sha256 must be 64 lowercase hex characters')
 if not isinstance(text,str) or not text or len(text)>300:raise ValueError('post text must contain 1–300 characters')
 if not re.fullmatch(r'[A-Za-z0-9._~-]+',rkey or ''):raise ValueError('invalid rkey')
 mentions={k.lower():v for k,v in (mentions or {}).items()}
 plan={'schema':'atproto-route/1','source':{'kind':'public-artifact','url':url,'sha256':sha256},'target':{'service':service.rstrip('/'),'repo':'session','collection':'app.bsky.feed.post','rkey':rkey},'record':{'$type':'app.bsky.feed.post','text':text,'createdAt':created_at,'facets':facets_for(text,mentions)},'policy':{'public':True,'overwrite':False}}
 plan['planSha256']=hashlib.sha256(canonical(plan)).hexdigest();return plan

def build_record_plan(*,url,sha256,record,collection,service,rkey):
 _https(url,'source URL');_https(service,'service URL')
 if not re.fullmatch(r'[0-9a-f]{64}',sha256 or ''):raise ValueError('source sha256 must be 64 lowercase hex characters')
 if not isinstance(record,dict) or record.get('$type')!=collection:raise ValueError('record $type must equal collection')
 if not re.fullmatch(r'[A-Za-z0-9._~-]+',rkey or ''):raise ValueError('invalid rkey')
 plan={'schema':'atproto-route/1','source':{'kind':'public-artifact','url':url,'sha256':sha256},'target':{'service':service.rstrip('/'),'repo':'session','collection':collection,'rkey':rkey},'record':record,'policy':{'public':True,'overwrite':False}}
 plan['planSha256']=hashlib.sha256(canonical(plan)).hexdigest();return plan

class NoRedirect(HTTPRedirectHandler):
 def redirect_request(self,req,fp,code,msg,headers,newurl):return None

def require_credential_service(service):
 parsed=urlparse(service);loopback=parsed.hostname in {'127.0.0.1','localhost','::1'}
 if parsed.scheme!='https' and not (parsed.scheme=='http' and loopback):raise ValueError('credential service must use HTTPS (loopback HTTP only)')

def xrpc(service,method,*,token=None,params=None,body=None,timeout=15):
 if token or method=='com.atproto.server.createSession':require_credential_service(service)
 url=service.rstrip('/')+'/xrpc/'+method
 if params is not None:url+='?'+urlencode(params)
 data=None if body is None else canonical(body)
 headers={'Content-Type':'application/json'}
 if token:headers['Authorization']='Bearer '+token
 request=Request(url,data=data,method='GET' if body is None else 'POST',headers=headers)
 try:
  with build_opener(NoRedirect).open(request,timeout=timeout) as response:return response.status,json.load(response)
 except HTTPError as error:
  try:
   try:payload=json.loads(error.read())
   except Exception:payload={}
   return error.code,payload
  finally:error.close()

def create_session(service,identifier,password):
 require_credential_service(service)
 status,result=xrpc(service,'com.atproto.server.createSession',body={'identifier':identifier,'password':password})
 if status!=200 or not result.get('accessJwt') or not result.get('did'):raise RuntimeError('createSession failed with HTTP '+str(status))
 return {'service':service.rstrip('/'),'did':result['did'],'handle':result.get('handle'),'accessJwt':result['accessJwt']}

def apply_plan(plan,session):
 unsigned=dict(plan);claimed=unsigned.pop('planSha256',None)
 if claimed!=hashlib.sha256(canonical(unsigned)).hexdigest():raise ValueError('plan hash mismatch')
 target=plan['target'];service=target['service'].rstrip('/')
 if session.get('service','').rstrip('/')!=service:raise ValueError('session service does not match plan')
 did=session.get('did','');token=session.get('accessJwt','')
 if not did.startswith('did:') or not token:raise ValueError('session lacks DID or access token')
 if target.get('repo') not in ('session',did):raise ValueError('plan repo does not match session DID')
 params={'repo':did,'collection':target['collection'],'rkey':target['rkey']}
 status,existing=xrpc(service,'com.atproto.repo.getRecord',token=token,params=params)
 if status==200:
  if existing.get('value')!=plan['record']:raise RuntimeError('target record differs; refusing overwrite')
  return {'schema':'atproto-receipt/1','status':'already-current','verified':True,'uri':existing['uri'],'cid':existing['cid'],'planSha256':claimed,'source':plan['source']}
 if status!=404:raise RuntimeError('getRecord refused with HTTP '+str(status))
 body={'repo':did,'collection':target['collection'],'rkey':target['rkey'],'record':plan['record'],'swapRecord':None}
 status,written=xrpc(service,'com.atproto.repo.putRecord',token=token,body=body)
 if status!=200 or not written.get('uri') or not written.get('cid'):raise RuntimeError('putRecord failed with HTTP '+str(status))
 status,readback=xrpc(service,'com.atproto.repo.getRecord',token=token,params=params)
 if status!=200 or readback.get('value')!=plan['record'] or readback.get('uri')!=written['uri'] or readback.get('cid')!=written['cid']:raise RuntimeError('write readback did not match plan')
 return {'schema':'atproto-receipt/1','status':'written','verified':True,'uri':written['uri'],'cid':written['cid'],'planSha256':claimed,'source':plan['source']}

def validate_plan(plan):
 unsigned=dict(plan);claimed=unsigned.pop('planSha256',None)
 if plan.get('schema')!='atproto-route/1' or claimed!=hashlib.sha256(canonical(unsigned)).hexdigest():raise ValueError('invalid plan or hash')
 if not isinstance(plan.get('record'),dict) or not isinstance(plan.get('target'),dict):raise ValueError('plan lacks record or target')
 return plan

def emit_json(value,out=None):
 raw=json.dumps(value,ensure_ascii=False,indent=2)+'\n'
 if out:Path(out).write_text(raw)
 print(raw,end='')

def main(argv=None):
 parser=argparse.ArgumentParser(description='Dry-run-first ATProto artifact router');sub=parser.add_subparsers(dest='command',required=True)
 login=sub.add_parser('login');login.add_argument('--service',required=True);login.add_argument('--out',required=True)
 post=sub.add_parser('post');post.add_argument('--url',required=True);post.add_argument('--sha256',required=True);post.add_argument('--text',required=True);post.add_argument('--service',required=True);post.add_argument('--rkey',required=True);post.add_argument('--created-at');post.add_argument('--mention',action='append',default=[]);post.add_argument('--out')
 record=sub.add_parser('record');record.add_argument('--url',required=True);record.add_argument('--sha256',required=True);record.add_argument('--record-file',required=True);record.add_argument('--collection',required=True);record.add_argument('--service',required=True);record.add_argument('--rkey',required=True);record.add_argument('--out')
 validate=sub.add_parser('validate');validate.add_argument('plan')
 read=sub.add_parser('read');read.add_argument('--service',required=True);read.add_argument('--repo',required=True);read.add_argument('--collection',required=True);read.add_argument('--rkey',required=True);read.add_argument('--out')
 apply=sub.add_parser('apply');apply.add_argument('plan');apply.add_argument('--session',required=True);apply.add_argument('--receipt')
 args=parser.parse_args(argv)
 if args.command=='login':
  identifier=os.environ.get('ATPROTO_IDENTIFIER');password=os.environ.get('ATPROTO_APP_PASSWORD')
  if not identifier or not password:raise ValueError('set ATPROTO_IDENTIFIER and ATPROTO_APP_PASSWORD in the environment')
  session=create_session(args.service,identifier,password);fd=os.open(args.out,os.O_WRONLY|os.O_CREAT|os.O_TRUNC,0o600)
  with os.fdopen(fd,'w') as file:json.dump(session,file,ensure_ascii=False,indent=2);file.write('\n')
  os.chmod(args.out,0o600);emit_json({'did':session['did'],'service':session['service'],'sessionFile':args.out});return 0
 if args.command=='post':
  mentions=dict(item.split('=',1) for item in args.mention);created=args.created_at or datetime.now(timezone.utc).isoformat().replace('+00:00','Z');plan=build_post_plan(url=args.url,sha256=args.sha256,text=args.text,service=args.service,rkey=args.rkey,mentions=mentions,created_at=created);emit_json(plan,args.out);return 0
 if args.command=='record':
  native=json.loads(Path(args.record_file).read_text());plan=build_record_plan(url=args.url,sha256=args.sha256,record=native,collection=args.collection,service=args.service,rkey=args.rkey);emit_json(plan,args.out);return 0
 if args.command=='validate':emit_json(validate_plan(json.loads(Path(args.plan).read_text())));return 0
 if args.command=='read':
  status,result=xrpc(args.service,'com.atproto.repo.getRecord',params={'repo':args.repo,'collection':args.collection,'rkey':args.rkey})
  if status!=200:raise RuntimeError('getRecord failed with HTTP '+str(status))
  emit_json(result,args.out);return 0
 if args.command=='apply':
  plan=validate_plan(json.loads(Path(args.plan).read_text()));session=json.loads(Path(args.session).read_text());receipt=apply_plan(plan,session);emit_json(receipt,args.receipt);return 0
 return 2

if __name__=='__main__':
 try:raise SystemExit(main())
 except Exception as error:
  print(type(error).__name__+': '+str(error));raise SystemExit(2)
