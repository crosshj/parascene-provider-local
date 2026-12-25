"""Loudness in dB per band: 30-90, 90-250, 250-800, 800-2500, 2500-6000, 6000-14000 Hz.   python tools/tone.py a.mp3 b.mp3"""
import sys

import av
import numpy as np
from scipy.signal import butter,sosfilt
for f in sys.argv[1:]:
    c=av.open(f);x=np.concatenate([a.to_ndarray() for a in c.decode(audio=0)],1).mean(0);sr=44100
    print(f.split('/')[-2:],[round(float(20*np.log10(np.sqrt((sosfilt(butter(2,b,'bandpass',fs=sr,output='sos'),x)**2).mean())+1e-9)),1) for b in ((30,90),(90,250),(250,800),(800,2500),(2500,6000),(6000,14000))])
