import hashlib,importlib.util,json,unittest,threading
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
ROOT=Path(__file__).resolve().parent
def load():
 spec=importlib.util.spec_from_file_location('atproto_router',ROOT/'router.py')
 if spec is None or spec.loader is None:raise RuntimeError('router loader unavailable')
 module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module);return module
class FakePDS(BaseHTTPRequestHandler):
 records={};writes=0;redirect_followed=False
 def log_message(self,*args):pass
 def reply(self,status,obj):
  raw=json.dumps(obj).encode();self.send_response(status);self.send_header('Content-Type','application/json');self.send_header('Content-Length',str(len(raw)));self.end_headers();self.wfile.write(raw)
 def do_GET(self):
  if self.path=='/xrpc/redirect':
   self.send_response(302);self.send_header('Location','/stolen');self.send_header('Content-Length','0');self.end_headers();return
  if self.path=='/stolen':self.__class__.redirect_followed=True;return self.reply(200,{'followed':True})
  if self.path.startswith('/xrpc/com.atproto.repo.getRecord') and self.records:
   return self.reply(200,self.records['current'])
  self.reply(404,{'error':'RecordNotFound'})
 def do_POST(self):
  length=int(self.headers.get('Content-Length','0'));body=json.loads(self.rfile.read(length));self.__class__.writes+=1
  if self.path=='/xrpc/com.atproto.server.createSession' and body.get('identifier')=='did:plc:test' and body.get('password')=='FAKE-app-password':return self.reply(200,{'did':'did:plc:test','handle':'test.example','accessJwt':'FAKE-dummy-token'})
  if self.path=='/xrpc/com.atproto.repo.createRecord' and self.headers.get('Authorization')=='Bearer FAKE-dummy-token':
   if 'current' in self.records:return self.reply(409,{'error':'RecordAlreadyExists'})
   result={'uri':'at://did:plc:test/'+body['collection']+'/'+body['rkey'],'cid':'bafy-test','value':body['record']};self.__class__.records['current']=result;return self.reply(200,result)
  if self.path!='/xrpc/com.atproto.repo.putRecord' or self.headers.get('Authorization')!='Bearer FAKE-dummy-token':return self.reply(401,{'error':'Unauthorized'})
  result={'uri':'at://did:plc:test/'+body['collection']+'/'+body['rkey'],'cid':'bafy-test','value':body['record']};self.__class__.records['current']=result;self.reply(200,result)
class RacePDS(FakePDS):
 def do_POST(self):
  if 'current' not in self.records:self.__class__.records={'current':{'uri':'at://did:plc:test/app.bsky.feed.post/race','cid':'bafy-rival','value':{'$type':'app.bsky.feed.post','text':'rival'}}}
  super().do_POST()
class RouterTests(unittest.TestCase):
 def test_post_plan_utf8_facets_and_hash(self):
  r=load();sha=hashlib.sha256(b'artifact').hexdigest();url='https://pds.ein.place/drop/explore/art/full-house-cee/'
  text='Full House · cee\n'+url+'\n@listigeplaylists.bsky.social'
  plan=r.build_post_plan(url=url,sha256=sha,text=text,service='https://pds.ein.place',rkey='full-house-cee-001',mentions={'listigeplaylists.bsky.social':'did:plc:w524f2zdqikl6g7gw2n46hea'},created_at='2026-12-27T12:00:00Z')
  self.assertEqual(plan['schema'],'atproto-route/1');self.assertEqual(plan['target']['repo'],'session');self.assertEqual(plan['target']['collection'],'app.bsky.feed.post');self.assertEqual(plan['record']['text'],text)
  facets=plan['record']['facets'];self.assertEqual(len(facets),2);link,mention=facets
  self.assertEqual(text.encode('utf-8')[link['index']['byteStart']:link['index']['byteEnd']].decode(),url)
  self.assertEqual(text.encode('utf-8')[mention['index']['byteStart']:mention['index']['byteEnd']].decode(),'@listigeplaylists.bsky.social')
  self.assertEqual(mention['features'][0]['did'],'did:plc:w524f2zdqikl6g7gw2n46hea');self.assertEqual(len(plan['planSha256']),64);self.assertNotIn('accessJwt',json.dumps(plan))
 def test_apply_writes_and_verifies_without_token_leak(self):
  r=load();plan=r.build_post_plan(url='https://example.org/artifact',sha256=hashlib.sha256(b'x').hexdigest(),text='artifact https://example.org/artifact',service='https://example.org',rkey='route-001',created_at='2026-12-27T12:00:00Z')
  FakePDS.records={};FakePDS.writes=0;server=ThreadingHTTPServer(('127.0.0.1',0),FakePDS);thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
  try:
   service='http://127.0.0.1:%d'%server.server_port;plan['target']['service']=service;unsigned=dict(plan);unsigned.pop('planSha256');plan['planSha256']=hashlib.sha256(r.canonical(unsigned)).hexdigest()
   receipt=r.apply_plan(plan,{'service':service,'did':'did:plc:test','accessJwt':'FAKE-dummy-token'})
   self.assertTrue(receipt['verified']);self.assertEqual(receipt['status'],'written');self.assertEqual(receipt['cid'],'bafy-test');self.assertEqual(FakePDS.writes,1);self.assertNotIn('FAKE-dummy-token',json.dumps(receipt))
  finally:server.shutdown();server.server_close();thread.join()
 def test_repeat_apply_is_a_noop(self):
  r=load();plan=r.build_post_plan(url='https://example.org/artifact',sha256=hashlib.sha256(b'x').hexdigest(),text='artifact https://example.org/artifact',service='https://example.org',rkey='route-002',created_at='2026-12-27T12:00:00Z')
  FakePDS.records={};FakePDS.writes=0;server=ThreadingHTTPServer(('127.0.0.1',0),FakePDS);thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
  try:
   service='http://127.0.0.1:%d'%server.server_port;plan['target']['service']=service;unsigned=dict(plan);unsigned.pop('planSha256');plan['planSha256']=hashlib.sha256(r.canonical(unsigned)).hexdigest();session={'service':service,'did':'did:plc:test','accessJwt':'FAKE-dummy-token'}
   first=r.apply_plan(plan,session);second=r.apply_plan(plan,session)
   self.assertEqual(first['status'],'written');self.assertEqual(second['status'],'already-current');self.assertTrue(second['verified']);self.assertEqual(FakePDS.writes,1)
  finally:server.shutdown();server.server_close();thread.join()
 def test_typed_record_plan_preserves_native_object(self):
  r=load();record={'$type':'social.grain.gallery','title':'Aleph','tracks':['spotify:track:75wFI2uZqghZV2UjfKXiA0']}
  plan=r.build_record_plan(url='https://example.org/aleph.json',sha256=hashlib.sha256(b'aleph').hexdigest(),record=record,collection='social.grain.gallery',service='https://example.org',rkey='aleph-001')
  self.assertEqual(plan['record'],record);self.assertEqual(plan['target']['collection'],'social.grain.gallery');self.assertEqual(plan['target']['rkey'],'aleph-001');self.assertNotEqual(plan['record']['$type'],'app.bsky.feed.post')
 def test_cli_post_and_validate(self):
  import tempfile,contextlib,io
  r=load()
  with tempfile.TemporaryDirectory() as d:
   out=str(Path(d)/'plan.json');args=['post','--url','https://example.org/a','--sha256',hashlib.sha256(b'a').hexdigest(),'--text','A https://example.org/a','--service','https://example.org','--rkey','a-001','--created-at','2026-12-27T12:00:00Z','--out',out]
   stdout=io.StringIO()
   with contextlib.redirect_stdout(stdout):self.assertEqual(r.main(args),0)
   plan=json.loads(Path(out).read_text());self.assertEqual(plan['target']['rkey'],'a-001');self.assertIn(plan['planSha256'],stdout.getvalue())
   check=io.StringIO()
   with contextlib.redirect_stdout(check):self.assertEqual(r.main(['validate',out]),0)
   self.assertIn(plan['planSha256'],check.getvalue())
 def test_cli_login_writes_restricted_session_without_secret_output(self):
  import tempfile,contextlib,io,os
  r=load();server=ThreadingHTTPServer(('127.0.0.1',0),FakePDS);thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
  try:
   service='http://127.0.0.1:%d'%server.server_port
   with tempfile.TemporaryDirectory() as d:
    out=str(Path(d)/'session.json');stdout=io.StringIO();os.environ['ATPROTO_IDENTIFIER']='did:plc:test';os.environ['ATPROTO_APP_PASSWORD']='FAKE-app-password'
    with contextlib.redirect_stdout(stdout):self.assertEqual(r.main(['login','--service',service,'--out',out]),0)
    mode=Path(out).stat().st_mode&0o777;session=json.loads(Path(out).read_text());self.assertEqual(mode,0o600);self.assertEqual(session['accessJwt'],'FAKE-dummy-token');self.assertNotIn('FAKE-dummy-token',stdout.getvalue());self.assertNotIn('FAKE-app-password',stdout.getvalue())
  finally:server.shutdown();server.server_close();thread.join();os.environ.pop('ATPROTO_IDENTIFIER',None);os.environ.pop('ATPROTO_APP_PASSWORD',None)
 def test_cli_public_read_returns_native_record(self):
  import contextlib,io
  r=load();FakePDS.records={'current':{'uri':'at://did:plc:test/social.grain.gallery/aleph-001','cid':'bafy-test','value':{'$type':'social.grain.gallery','title':'Aleph'}}};server=ThreadingHTTPServer(('127.0.0.1',0),FakePDS);thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
  try:
   service='http://127.0.0.1:%d'%server.server_port;stdout=io.StringIO()
   with contextlib.redirect_stdout(stdout):self.assertEqual(r.main(['read','--service',service,'--repo','did:plc:test','--collection','social.grain.gallery','--rkey','aleph-001']),0)
   result=json.loads(stdout.getvalue());self.assertEqual(result['value']['title'],'Aleph');self.assertNotIn('FAKE-dummy-token',stdout.getvalue())
  finally:server.shutdown();server.server_close();thread.join()
 def test_xrpc_never_follows_redirects(self):
  r=load();FakePDS.redirect_followed=False;server=ThreadingHTTPServer(('127.0.0.1',0),FakePDS);thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
  try:
   service='http://127.0.0.1:%d'%server.server_port;status,_=r.xrpc(service,'redirect',token='FAKE-dummy-token');self.assertEqual(status,302);self.assertFalse(FakePDS.redirect_followed)
  finally:server.shutdown();server.server_close();thread.join()
 def test_login_refuses_plain_http_before_network(self):
  from unittest.mock import patch
  r=load()
  with patch.object(r,'xrpc',side_effect=AssertionError('network called')):
   with self.assertRaisesRegex(ValueError,'HTTPS'):r.create_session('http://example.org','did:plc:test','FAKE-app-password')
 def test_create_race_cannot_overwrite_rival(self):
  r=load();plan=r.build_post_plan(url='https://example.org/artifact',sha256=hashlib.sha256(b'x').hexdigest(),text='artifact https://example.org/artifact',service='https://example.org',rkey='race',created_at='2026-12-27T12:00:00Z')
  RacePDS.records={};RacePDS.writes=0;server=ThreadingHTTPServer(('127.0.0.1',0),RacePDS);thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
  try:
   service='http://127.0.0.1:%d'%server.server_port;plan['target']['service']=service;unsigned=dict(plan);unsigned.pop('planSha256');plan['planSha256']=hashlib.sha256(r.canonical(unsigned)).hexdigest()
   with self.assertRaises(RuntimeError):r.apply_plan(plan,{'service':service,'did':'did:plc:test','accessJwt':'FAKE-dummy-token'})
   self.assertEqual(RacePDS.records['current']['value']['text'],'rival')
  finally:server.shutdown();server.server_close();thread.join()
if __name__=='__main__':unittest.main()
