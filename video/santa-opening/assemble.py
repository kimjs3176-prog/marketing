"""산타 오프닝(서울 명동) 30초 영상 조립 스크립트.

clips/ 폴더에 장면별 영상(s1~s5)을 넣고 실행하면 final.mp4가 만들어진다.
없는 장면은 '장면 이름' 카드로 대신 채워서, 클립을 모으는 중에도 미리보기가 가능하다.

    python3 assemble.py            # → final.mp4 (1920x1080, 30fps, 30초)

장면 타이밍은 soundtrack.wav(make_soundtrack.py)와 맞춰져 있다.
각 장면의 시작 지점을 바꾸려면 clips/s3.mp4 대신 SHOTS의 'start' 값을 고친다.
"""
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
CLIPS = HERE / "clips"
FONT_BIG = HERE / "fonts" / "BlackHanSans-Regular.ttf"
FONT_SMALL = HERE / "fonts" / "Jua-Regular.ttf"
W, H, FPS = 1920, 1080, 30
CUT = 28.0      # 암전 시점 — 실제 산타 등장 큐
TOTAL = 30.0

# name, 시작(초), 길이(초), 클립 안에서 쓸 시작 지점(초), 설명
SHOTS = [
    ("s1", 0.0, 4.5, 0.0, "서울 야경 / 남산서울타워"),
    ("s2", 4.5, 5.6, 0.0, "보름달 앞을 나는 산타 썰매"),
    ("s3", 10.1, 4.9, 0.0, "명동성당 크리스마스"),
    ("s4", 15.0, 7.0, 0.0, "명동 거리 야경 / 크리스마스 불빛"),
    ("s5", 22.0, 6.0, 0.0, "산타가 정면으로 걸어와 화면을 채움"),
]
GREETING = ("MERRY CHRISTMAS", "명동에 산타가 왔어요", 17.5, 21.6)
FADE = 0.35


def find_clip(name):
    for ext in (".mp4", ".mov", ".webm", ".mkv", ".m4v"):
        p = CLIPS / f"{name}{ext}"
        if p.exists():
            return p
    return None


def probe_duration(p):
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(p)],
                         capture_output=True, text=True).stdout.strip()
    return float(out or 0)


def esc(s):
    return s.replace("\\", "\\\\").replace(":", "\\:").replace("'", "\\'")


def main():
    inputs, chains, labels = [], [], []
    missing = []
    for i, (name, t0, dur, offset, desc) in enumerate(SHOTS):
        clip = find_clip(name)
        fade = (f",fade=t=in:st=0:d={FADE},fade=t=out:st={dur - FADE:.3f}:d={FADE}")
        if clip:
            cd = probe_duration(clip)
            # 클립이 짧으면 끝 프레임을 늘려서 채운다(slow-mo 대신 freeze).
            pad = max(0.0, dur - (cd - offset))
            inputs += ["-ss", f"{offset}", "-i", str(clip)]
            chains.append(
                f"[{i}:v]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},fps={FPS},"
                f"tpad=stop_mode=clone:stop_duration={pad + 0.1:.2f},trim=duration={dur},setpts=PTS-STARTPTS,"
                f"eq=contrast=1.05:saturation=1.08,format=yuv420p{fade}[v{i}]")
        else:
            missing.append(f"{name} ({desc})")
            inputs += ["-f", "lavfi", "-t", f"{dur}", "-i", f"color=c=0x101830:s={W}x{H}:r={FPS}"]
            chains.append(
                f"[{i}:v]drawtext=fontfile='{FONT_SMALL}':text='{esc(name.upper() + '  ' + desc)}':"
                f"fontcolor=white:fontsize=64:x=(w-tw)/2:y=(h-th)/2,format=yuv420p{fade}[v{i}]")
        labels.append(f"[v{i}]")
    n = len(SHOTS)
    # 장면 사이의 빈틈(s2→s3)은 검정으로 메운다.
    concat_parts = []
    t = 0.0
    k = n
    for i, (name, t0, dur, *_r) in enumerate(SHOTS):
        if t0 > t + 1e-3:
            inputs += ["-f", "lavfi", "-t", f"{t0 - t:.3f}", "-i", f"color=c=black:s={W}x{H}:r={FPS}"]
            chains.append(f"[{k}:v]format=yuv420p[g{k}]")
            concat_parts.append(f"[g{k}]")
            k += 1
        concat_parts.append(labels[i])
        t = t0 + dur
    tail = TOTAL - t
    inputs += ["-f", "lavfi", "-t", f"{tail:.3f}", "-i", f"color=c=black:s={W}x{H}:r={FPS}"]
    chains.append(f"[{k}:v]format=yuv420p[g{k}]")
    concat_parts.append(f"[g{k}]")
    k += 1
    big, small, g0, g1 = GREETING
    alpha = f"if(lt(t,{g0}),0,if(lt(t,{g0 + 0.6}),(t-{g0})/0.6,if(lt(t,{g1 - 0.5}),1,if(lt(t,{g1}),({g1}-t)/0.5,0))))"
    chains.append(
        "".join(concat_parts) + f"concat=n={len(concat_parts)}:v=1:a=0[cat];"
        f"[cat]drawbox=x=0:y=120:w=iw:h=330:color=black@0.35:t=fill:enable='between(t,{g0},{g1})',"
        f"drawtext=fontfile='{FONT_BIG}':text='{esc(big)}':fontsize=150:fontcolor=0xFFF4D6:"
        f"shadowcolor=0xB3122B:shadowx=0:shadowy=8:x=(w-tw)/2:y=150:alpha='{alpha}',"
        f"drawtext=fontfile='{FONT_SMALL}':text='{esc(small)}':fontsize=66:fontcolor=white:"
        f"shadowcolor=black@0.7:shadowx=0:shadowy=4:x=(w-tw)/2:y=340:alpha='{alpha}',"
        f"drawbox=x=0:y=0:w=iw:h=ih:color=black:t=fill:enable='gte(t,{CUT})'[vout]")
    inputs += ["-i", str(HERE / "soundtrack.wav")]
    cmd = ["ffmpeg", "-y", "-v", "error", *inputs, "-filter_complex", ";".join(chains),
           "-map", "[vout]", "-map", f"{k}:a", "-t", f"{TOTAL}",
           "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-pix_fmt", "yuv420p",
           "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(HERE / "final.mp4")]
    subprocess.run(cmd, check=True)
    print("wrote", HERE / "final.mp4")
    if missing:
        print("아직 없는 장면(자리표시 카드로 채움):", ", ".join(missing))


if __name__ == "__main__":
    sys.exit(main())
