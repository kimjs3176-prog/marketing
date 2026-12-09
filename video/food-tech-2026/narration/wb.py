import sys, asyncio, certifi, json, os
certifi.where = lambda: "/root/.ccr/ca-bundle.crt"
import edge_tts
async def main(text, out, rate, pitch):
    c = edge_tts.Communicate(text, "ko-KR-SunHiNeural", rate=rate, pitch=pitch, boundary="WordBoundary", proxy=os.environ.get("HTTPS_PROXY"))
    words=[]
    with open(out,'wb') as f:
        async for ch in c.stream():
            if ch["type"]=="audio": f.write(ch["data"])
            elif ch["type"]=="WordBoundary": words.append([ch["offset"]/1e7, ch["duration"]/1e7, ch["text"]])
    json.dump(words, open(out+'.json','w'), ensure_ascii=False)
asyncio.run(main(*sys.argv[1:5]))
