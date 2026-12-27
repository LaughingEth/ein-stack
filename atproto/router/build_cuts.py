#!/usr/bin/env python3
from pathlib import Path
import json
from spotify_adapter import parse_embed,basic_listige_candidate
ROOT=Path(__file__).resolve().parent
sources=[
 {'name':'Aleph','id':'3R1MlouOEjTtW2c4k5sWcn','supplied_url':'https://open.spotify.com/playlist/3R1MlouOEjTtW2c4k5sWcn?si=778b23e864eb419d'},
 {'name':'Harvest Sky','id':'2ddrH3fPsiCClCX6tP7wSq','supplied_url':'https://open.spotify.com/playlist/2ddrH3fPsiCClCX6tP7wSq'},
 {'name':'Red','id':'49BKzgX6mxXQaqkTKZ8pET','supplied_url':'https://open.spotify.com/playlist/49BKzgX6mxXQaqkTKZ8pET?si=b2b5b25642584b8b'},
 {'name':'Blue','id':'5vhgB7s407RI2WbZ8bSDmP','supplied_url':'https://open.spotify.com/playlist/5vhgB7s407RI2WbZ8bSDmP?si=4d1cfaa657b2467e'},
 {'name':'Ein','id':'24qNvIblain0fxZZNqspzw','supplied_url':'https://open.spotify.com/playlist/24qNvIblain0fxZZNqspzw?si=82e434f7f0e74f3e'},
]
(ROOT/'cuts').mkdir(exist_ok=True);queue=[];summary=[]
for source in sources:
 raw=(ROOT/'sources'/f"{source['id']}.html").read_bytes();canonical='https://open.spotify.com/playlist/'+source['id'];cut=parse_embed(raw,canonical);cut['name']=source['name'];cut['suppliedUrl']=source['supplied_url'];cut['captureFile']='sources/'+source['id']+'.html'
 (ROOT/'cuts'/f"{source['name'].lower().replace(' ','-')}.json").write_text(json.dumps(cut,ensure_ascii=False,indent=2)+'\n')
 eligible=0
 for track in cut['tracks']:
  rule=basic_listige_candidate(track);eligible+=int(rule['candidate']);queue.append({'playlist':cut['name'],'playlist_id':cut['id'],'position':track['position'],'track':track,'basic_listige':rule,'status':'candidate-only-not-posted'})
 summary.append({'name':cut['name'],'tracks':len(cut['tracks']),'basicCandidates':eligible,'sourceSha256':cut['source']['sha256']})
(ROOT/'sources/index.json').write_text(json.dumps(sources,ensure_ascii=False,indent=2)+'\n')
(ROOT/'listige-candidates.json').write_text(json.dumps({'schema':'listige-candidate-queue/1','status':'no posts created','rules':'Basic playability/type/duration only; current-playlist artist and recent-history checks remain','items':queue},ensure_ascii=False,indent=2)+'\n')
print(json.dumps({'playlists':summary,'totalTracks':len(queue),'basicCandidates':sum(x['basicCandidates'] for x in summary),'postsCreated':0},indent=2))
