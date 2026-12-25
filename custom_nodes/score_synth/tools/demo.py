"""Menu demos without the LLM: fixed plans, placeholder melodies. For judging beats and sound.

  python tools/demo.py OUTPUT_FOLDER djent deep_house ...   (no names: list them)
"""
import json, time
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[2]))
from score_synth import nodes,score,synth,cover,tags
from score_synth.master import loudness
O=sys.argv[1]+'/' if len(sys.argv)>1 else ''
# name: prompt, bpm, key, verse chords, chorus chords, lead, extra sounds, melody in verse?, break
P={
'deep_house':('deep house',122,'Am','Am9 Am9 Fmaj7 Em7','Dm9 Em7 Am9 Am9','voice',{'keys':'epiano'},0,0),
'minimal_techno':('minimal techno',126,'Fm','Fm Fm Fm Fm','Fm Fm Gb Fm','pluck',{},0,0),
'hard_techno':('hard techno',148,'Dm','Dm Dm Dm Eb','Dm Dm Eb Dm','saw',{},0,0),
'deep_dubstep':('deep dubstep',140,'Dm','Dm Dm Eb Dm','Dm Bbm Dm Eb','voice',{},0,0),
'bluegrass':('bluegrass',138,'G','G G C D','C G D G','banjo',{'guitar':'steel_guitar','bass':'upright_bass','keys':'accordion'},1,0),
'indie_folk':('indie folk',104,'D','D G Bm A','G A D Bm','voice',{'keys':'piano','bass':'upright_bass'},1,0),
'dark_folk':('dark folk',80,'Em','Em Em C Bm','Am Em F Em','cello',{'keys':'harpsichord'},1,0),
'footwork':('footwork',160,'Cm','Cm7 Cm7 Abmaj7 Gm7','Abmaj7 Gm7 Cm7 Cm7','voice',{'keys':'epiano'},0,0),
'djent':('djent',116,'Em','Em Em F Em','Em Em C F','voice',{},0,1),
'crabcore':('crabcore',150,'Dm','Dm Dm Bb C','Dm Bb F C','saw',{},0,1),
'dubstep':('dubstep',140,'Fm','Fm Fm Db Eb','Fm Fm Db C','bell',{},1,1),
'uk_garage':('uk garage',132,'Am','Am9 Dm9 Fmaj7 Em7','Fmaj7 Em7 Am9 G','voice',{'keys':'organ'},1,0),
'reggaeton':('reggaeton',94,'Bm','Bm G D A','G A Bm F#','pluck',{},1,0),
'afrobeats':('afrobeats',106,'F#m','F#m7 D E C#m7','D E F#m7 A','marimba',{'keys':'epiano'},1,0),
'funk':('funk',104,'Em','E9 E9 A9 E9','C9 B7 E9 E9','brass',{'keys':'clavinet'},0,0),
'country':('country',112,'G','G C G D','C G D G','fiddle',{'keys':'piano'},1,0),
'blues':('blues',92,'A','A7 D7 A7 A7','D7 D7 A7 E7','harmonica',{'keys':'organ'},1,0),
'ska':('ska',152,'C','C Am F G','F G C Am','brass',{},1,0),
'salsa':('salsa',96,'Dm','Dm7 Gm7 A7 Dm7','Gm7 C7 Fmaj7 A7','trumpet',{'keys':'piano'},1,0),
'surf_rock':('surf rock',160,'Em','Em Em Am B7','Am Em C B7','saw',{},0,0),
'krautrock':('krautrock',142,'D','D D D G','D D Bm G','organ',{},1,0),
'sea_shanty':('sea shanty',104,'Dm','Dm C Dm A','F C Dm A','accordion',{'keys':'accordion','bass':'tuba'},1,0),
}
if len(sys.argv)<3: print(*P)
for n in sys.argv[2:]:
    t=time.time(); style,bpm,key,v,c,lead,snd,sing,brk=P[n]; v,c=v.split(),c.split()
    sec=[dict(name='intro',chords=v,energy=3,lead_role='none'),dict(name='verse',chords=v+v,energy=6,lead_role='sing' if sing else 'none',keys='offbeat' if snd else 'none'),dict(name='chorus',chords=c*2,energy=9,lead_role='sing',keys='block' if snd else 'none',pad=.12)]
    if brk: sec.append(dict(name='breakdown',chords=v,energy=10 if n!='dubstep' else 3,lead_role='none'))
    raw=dict(title=style.title(),genre=style,bpm=bpm,key=key,sounds=dict(lead=lead,**snd),sections=sec,order=['intro','verse','chorus']+(['breakdown'] if brk else [])+['chorus'])
    s=nodes.finish_song(score.to_json(nodes.plan_song(json.dumps(raw),0,0,'','auto','',4,style)),'',4)[0]
    a=synth.Arranger(s); a.arrange(); x=a.mix(); abc,f=nodes.package(s,nodes.jpeg(cover.draw_cover(s,a.notes)))
    open(O+n+'.mp3','wb').write(tags.tag_mp3(nodes.encode_mp3(x.T,44100,'V0'),artist='Parascene',year='2026',**f))
    print(n,'%.0fs LUFS %.1f took %.0f'%(len(x)/44100,loudness(x),time.time()-t),s['bpm'],s['sounds']['kit'],s['sounds']['bass'],{m:list(q.get('riff',{})) for m,q in s['sections'].items()},{m:q.get('tempo') for m,q in s['sections'].items() if q.get('tempo')},flush=True)
