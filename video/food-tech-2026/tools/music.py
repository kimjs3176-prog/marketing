import numpy as np, wave, json
w=wave.open('orig.wav');sr=w.getframerate()
x=np.frombuffer(w.readframes(w.getnframes()),np.int16).reshape(-1,2).astype(np.float32)/32768
OFF=0.112;BAR=2.0
def T(b): return OFF+b*BAR   # bar start time
# 원곡 마디: 인트로 0-3, A 4-11, B 12-19, C 20-27, 꼬리 28~
xf=int(0.012*sr)
def seg(b0,b1): return x[int(round(T(b0)*sr)):int(round(T(b1)*sr))]
def join(a,b):
    r=np.linspace(0,1,xf)[:,None]
    return np.concatenate([a[:-xf],a[-xf:]*(1-r)+b[:xf]*r,b[xf:]])
parts=[x[:int(round(T(12)*sr))], seg(8,12), seg(12,20),   # 인트로+A, A 후반 반복, B  → 24마디(드롭 48.1초)
       seg(20,28), seg(12,20), seg(20,28), seg(16,20), seg(20,28), x[int(round(T(28)*sr)):]]
y=parts[0]
for p_ in parts[1:]: y=join(y,p_)
print('len',len(y)/sr)
o=wave.open('music.wav','wb');o.setnchannels(2);o.setsampwidth(2);o.setframerate(sr)
o.writeframes((np.clip(y,-1,1)*32767).astype(np.int16).tobytes());o.close()
# features @30fps
FPS=30;m=y.mean(1);n=4096
N=int(len(m)/sr*FPS)
win=np.hanning(n)
NB=32
freqs=np.fft.rfftfreq(n,1/sr)
edges=np.geomspace(55,12000,NB+1)
bands=[];rms=[]
for i in range(N):
    c=int(i/FPS*sr);s=m[max(0,c-n//2):c+n//2]
    if len(s)<n: s=np.pad(s,(0,n-len(s)))
    S=np.abs(np.fft.rfft(s*win))
    bands.append([S[(freqs>=edges[k])&(freqs<edges[k+1])].mean() for k in range(NB)])
    rms.append(np.sqrt((s**2).mean()))
bands=np.log1p(np.array(bands)*4)
bands=bands/np.percentile(bands,98,axis=0)
bands=np.clip(bands,0,1.3)
# smooth: fast attack slow release
sm=np.zeros_like(bands)
for i in range(N):
    p=sm[i-1] if i else bands[0]
    sm[i]=np.where(bands[i]>p,p+(bands[i]-p)*.7,p+(bands[i]-p)*.18)
rms=np.array(rms);rms=rms/np.percentile(rms,98)
low=sm[:,:6].mean(1)
# kick onset from low band flux
fl=np.maximum(0,np.diff(bands[:,:6].mean(1),prepend=0));fl=fl/np.percentile(fl,99)
json.dump({'fps':FPS,'n':N,'nb':NB,'bands':np.round(sm,3).tolist(),'rms':np.round(rms,3).tolist(),'low':np.round(low,3).tolist(),'kick':np.round(np.clip(fl,0,1.5),3).tolist(),'off':OFF,'bpm':120},open('site/audio.json','w'))
print(N)
