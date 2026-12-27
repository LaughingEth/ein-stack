import importlib.util,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parent
def load():
 spec=importlib.util.spec_from_file_location('spotify_adapter',ROOT/'spotify_adapter.py')
 if spec is None or spec.loader is None:raise RuntimeError('adapter loader unavailable')
 m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m
class SpotifyTests(unittest.TestCase):
 def test_four_playlist_cuts(self):
  r=load();expected={'3R1MlouOEjTtW2c4k5sWcn':('Aleph',10),'49BKzgX6mxXQaqkTKZ8pET':('Red',2),'5vhgB7s407RI2WbZ8bSDmP':('Blue',4),'24qNvIblain0fxZZNqspzw':('Ein',61)}
  for pid,(name,count) in expected.items():
   with self.subTest(name=name):
    cut=r.parse_embed((ROOT/'sources'/f'{pid}.html').read_bytes(),'https://open.spotify.com/playlist/'+pid)
    self.assertEqual(cut['id'],pid);self.assertEqual(cut['title'],name);self.assertEqual(len(cut['tracks']),count);self.assertEqual([t['position'] for t in cut['tracks']],list(range(1,count+1)))
  aleph=r.parse_embed((ROOT/'sources/3R1MlouOEjTtW2c4k5sWcn.html').read_bytes(),'https://open.spotify.com/playlist/3R1MlouOEjTtW2c4k5sWcn')
  self.assertEqual(aleph['tracks'][0]['spotify_track_id'],'75wFI2uZqghZV2UjfKXiA0')
 def test_listige_basic_duration_rule(self):
  r=load();cut=r.parse_embed((ROOT/'sources/24qNvIblain0fxZZNqspzw.html').read_bytes(),'https://open.spotify.com/playlist/24qNvIblain0fxZZNqspzw')
  long=next(t for t in cut['tracks'] if t['title']=='Garden Extra wet');short=cut['tracks'][0]
  self.assertFalse(r.basic_listige_candidate(long)['duration_ok']);self.assertFalse(r.basic_listige_candidate(long)['candidate'])
  self.assertTrue(r.basic_listige_candidate(short)['candidate'])
if __name__=='__main__':unittest.main()
