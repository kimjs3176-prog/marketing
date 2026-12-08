const {chromium}=require('playwright');const {spawn}=require('child_process');
// 사용: node tools/render.js <시작프레임> <끝프레임> <출력.mp4>  (site/ 를 http://localhost:8765 로 띄운 상태)
const [,,startS,endS,out]=process.argv;const FPS=30;const a=+startS,b=+endS;
(async()=>{const br=await chromium.launch({args:['--use-gl=angle','--use-angle=swiftshader','--enable-unsafe-swiftshader','--ignore-gpu-blocklist']});
const p=await br.newPage({viewport:{width:1920,height:1080}});
p.on('pageerror',e=>console.log('ERR',e.message));
await p.goto('http://localhost:8765/index.html?cap');
await p.waitForFunction(()=>window.__ready,null,{timeout:60000});
const ff=spawn('ffmpeg',['-v','error','-y','-f','image2pipe','-framerate',''+FPS,'-c:v','mjpeg','-i','-','-c:v','libx264','-preset','medium','-crf','16','-pix_fmt','yuv420p',out]);
const t0=Date.now();
for(let f=a;f<b;f++){await p.evaluate(t=>window.renderAt(t),f/FPS);const buf=await p.screenshot({type:'jpeg',quality:94});
 if(!ff.stdin.write(buf))await new Promise(r=>ff.stdin.once('drain',r));
 if((f-a)%150===0)console.log(out,f,((Date.now()-t0)/1000).toFixed(0)+'s');}
ff.stdin.end();await new Promise(r=>ff.on('close',r));await br.close();console.log('done',out);})();
