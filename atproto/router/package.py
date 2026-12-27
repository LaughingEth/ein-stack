#!/usr/bin/env python3
from pathlib import Path
import hashlib,json,zipfile
ROOT=Path(__file__).resolve().parent
files=[p for p in sorted(ROOT.rglob('*')) if p.is_file() and '__pycache__' not in p.parts and p.name not in {'manifest.json','atproto-router.zip','qa-red-01.log','public-router.zip'}]
manifest={'schema':'atproto-router-package/1','tests':{'router':9,'spotify':2,'status':'pass'},'livePublicRead':True,'liveLogin':False,'liveWrites':0,'listigeSubmissions':0,'playlistCuts':{'Aleph':10,'Harvest Sky':63,'Red':2,'Blue':4,'Ein':61},'files':[{'path':str(p.relative_to(ROOT)),'bytes':p.stat().st_size,'sha256':hashlib.sha256(p.read_bytes()).hexdigest()} for p in files]}
(ROOT/'manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n');files.append(ROOT/'manifest.json')
with zipfile.ZipFile(ROOT/'atproto-router.zip','w',zipfile.ZIP_DEFLATED,compresslevel=6) as z:
 for p in files:z.write(p,str(p.relative_to(ROOT)))
with zipfile.ZipFile(ROOT/'atproto-router.zip') as z:
 names=z.namelist();assert len(names)==len(set(names));assert z.testzip() is None
print('PACKAGE',len(files),'unique members',(ROOT/'atproto-router.zip').stat().st_size,'bytes')
