"""Facts about finished songs: tempo, key, length, loudness, instruments, melody variety.

  python tools/summarise.py FOLDER_OF_MP3S   (each .mp3 needs its .abc beside it)
"""
import collections, glob, os, re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[2]))
import av,numpy as np
from score_synth import abc_io,theory
from score_synth.master import loudness
for f in sorted(glob.glob(sys.argv[1] + '/*.mp3'),key=os.path.getmtime):
    c=av.open(f); m=c.metadata; x=np.concatenate([a.to_ndarray() for a in c.decode(audio=0)],1).T.astype(np.float32)
    t=open(f[:-3]+'abc').read() if os.path.exists(f[:-3]+'abc') else m['ABC']; a=abc_io.read_abc(t) if re.search(r'[A-Ga-g]\d',re.sub('".*?"','',t[t.index('V:'):])) else None
    print('==',os.path.basename(f)[:-4],'|',m['title'],'|',m['genre'],'|',m['TBPM'],'bpm',m.get('TKEY'),'%.0fs'%(len(x)/44100),'LUFS %.1f pk %.2f'%(loudness(x),abs(x).max()),'| swing',m['Swing'],'feel',m['Feel']); print('  ',m['Instruments'])
    if a:
        b=a['beats']; B=collections.defaultdict(list)
        for s,d,p in a['notes']: B[int(s//b)].append((s%b,d,p))
        ps=[p for *_,p in a['notes']]
        print('   sections',re.findall(r'^% (.*)$',t,re.M),'rhythms',len({tuple((s,d) for s,d,_ in v) for v in B.values()}),'distinct %d/%d'%(len({tuple(v) for v in B.values()}),len(B)),'in key %.0f%%'%(100*np.mean([p%12 in a['key'].scale for p in ps])),'range',min(ps),max(ps))
    print('   chords',' '.join(re.findall(r'"(.*?)"',t)[:24]))
