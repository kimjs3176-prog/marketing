import json, re, subprocess, sys, numpy as np, os
SR=48000; TOOLS=os.path.dirname(__file__)
PAUSE={'/':0.28,'//':0.6}
def dec(p):
    r=subprocess.run(['ffmpeg','-nostdin','-v','error','-i',p,'-f','f32le','-ac','1','-ar',str(SR),'-'],capture_output=True,check=True)
    return np.frombuffer(r.stdout,np.float32).copy()
def stretch(x,f):
    r=subprocess.run(['ffmpeg','-nostdin','-v','error','-f','f32le','-ar',str(SR),'-ac','1','-i','-','-af',f'atempo={f}','-f','f32le','-'],input=x.tobytes(),capture_output=True,check=True)
    return np.frombuffer(r.stdout,np.float32).copy()
norm=lambda s: re.sub(r'[^\w]','',s)
out=[]
for line in open(sys.argv[1],encoding='utf-8'):
    if not line.strip(): continue
    id,s0,s1,txt=line.rstrip('\n').split('|')
    toks=txt.split()
    words=[];marks=[];emph=False  # marks[i]=pause after word i
    for t in toks:
        if t in PAUSE: marks[-1]=PAUSE[t]; continue
        if t=='[': emph=True; continue
        if t==']': emph=False; continue
        words.append((t,emph)); marks.append(0)
    plain=' '.join(w for w,_ in words)
    subprocess.run(['uvx','-q','--with','edge-tts','python',f'{TOOLS}/wb.py',plain,f'{id}.mp3','-3%','+0Hz'],check=True,stdin=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    a=dec(f'{id}.mp3'); wb=json.load(open(f'{id}.mp3.json'))
    # align: tts words -> script words (tts may merge/split; greedy by concatenated text)
    bnd=[]; j=0; acc=''
    for k,(w,_) in enumerate(words):
        target=norm(w); st=None; acc=''
        while j<len(wb) and len(acc)<len(target):
            if st is None: st=wb[j][0]
            acc+=norm(wb[j][2]); en=wb[j][0]+wb[j][1]; j+=1
        assert acc==target,(id,w,acc)
        bnd.append((st,en))
    # cut points between words (midpoint of gap)
    cuts=[0]+[ (bnd[k][1]+bnd[k+1][0])/2 for k in range(len(bnd)-1)]+[len(a)/SR]
    segs=[]
    for k in range(len(words)):
        seg=a[int(cuts[k]*SR):int(cuts[k+1]*SR)]
        if words[k][1]: seg=stretch(seg,0.92)*1.22
        segs.append(seg)
        if marks[k]:
            fade=int(0.012*SR)
            segs.append(np.zeros(int(marks[k]*SR),np.float32))
    y=np.concatenate(segs)
    # trim leading/trailing silence
    nz=np.where(np.abs(y)>0.004)[0]; y=y[max(0,nz[0]-480):nz[-1]+2400]
    # smooth any hard edges around inserted silence with tiny fades: apply 5ms crossfade by lowpassing envelope (simple)
    y=y/ max(1e-6,np.abs(y).max())*0.89
    np.save(f'{id}.npy',y); out.append((id,float(s0),float(s1),len(y)/SR))
json.dump(out,open('durs.json','w'))
for o in out: print(o[0],o[1],o[2],round(o[3],2),'room',round(o[2]-o[1]-o[3],2))
