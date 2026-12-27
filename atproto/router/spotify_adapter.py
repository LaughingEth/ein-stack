#!/usr/bin/env python3
import hashlib,json,re

def parse_embed(html_bytes,source_url):
 source_sha=hashlib.sha256(html_bytes).hexdigest();text=html_bytes.decode('utf-8')
 match=re.search(r'<script id="__NEXT_DATA__" type="application/json">(.*?)</script>',text,re.S)
 if not match:raise ValueError('Spotify embed has no __NEXT_DATA__')
 data=json.loads(match.group(1));entity=data['props']['pageProps']['state']['data']['entity'];pid=entity.get('id') or entity['uri'].split(':')[-1]
 tracks=[]
 for position,item in enumerate(entity['trackList'],1):
  uri=item['uri'];match=re.fullmatch(r'spotify:track:([A-Za-z0-9]{22})',uri)
  if not match:raise ValueError('unexpected track URI at position '+str(position))
  track_id=match.group(1)
  tracks.append({'position':position,'title':item['title'],'artists':item['subtitle'],'spotify_track_id':track_id,'spotify_uri':uri,'spotify_url':'https://open.spotify.com/track/'+track_id,'duration_ms':item['duration'],'explicit':bool(item.get('isExplicit')),'playable':bool(item.get('isPlayable')),'entityType':item.get('entityType')})
 return {'schema':'spotify-playlist-cut/1','id':pid,'title':entity.get('title') or entity.get('name'),'owner':entity.get('subtitle'),'source':{'url':source_url,'sha256':source_sha},'trackCount':len(tracks),'tracks':tracks}

def basic_listige_candidate(track):
 duration_ok=isinstance(track.get('duration_ms'),int) and 0<track['duration_ms']<=480000;playable=track.get('playable') is True;entity_ok=track.get('entityType')=='track'
 return {'candidate':duration_ok and playable and entity_ok,'duration_ok':duration_ok,'playable':playable,'entity_ok':entity_ok,'requiresCurrentPlaylistCheck':True,'unchecked':['one track per artist in the current 50','recent-track history','banned artists','hourly selection priority']}
