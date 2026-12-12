import sys, re, json, numpy as np, subprocess
from supertonic import TTS
tts=TTS(model='supertonic-3'); st=tts.get_voice_style('F1')
SR=44100; OUT=sys.argv[2]
def trim(y,th=0.004):
    nz=np.where(np.abs(y)>th)[0]; return y[max(0,nz[0]-int(.02*SR)):nz[-1]+int(.08*SR)]
res=[]
for line in open(sys.argv[1],encoding='utf-8'):
    if not line.strip(): continue
    id,s0,s1,txt=line.rstrip('\n').split('|')
    chunks=[c for c in txt.split('//')]
    parts=[]
    for c in chunks:
        t=c.replace('[','').replace(']','')
        t=re.sub(r'\s*/\s*',', ',t); t=re.sub(r',\s*,',',',t); t=re.sub(r'\.\s*,','.',t); t=re.sub(r'\s+',' ',t).strip()
        w,d=tts.synthesize(t,voice_style=st,lang='ko',total_steps=40,speed=1.0)
        parts.append(trim(w[0].astype(np.float32))); parts.append(np.zeros(int(.6*SR),np.float32))
        print(id,'|',t)
    y=np.concatenate(parts[:-1]); y=y/np.abs(y).max()*0.89
    np.save(f'{OUT}/{id}.npy',y); res.append((id,float(s0),float(s1),len(y)/SR))
json.dump(res,open(f'{OUT}/durs.json','w'))
for r in res: print(r[0],round(r[3],2),'room',round(r[2]-r[1]-r[3],2))
