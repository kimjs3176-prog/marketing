# 산타 오프닝 영상 (서울 명동 · 30초 · 16:9)

행사 오프닝용 30초 영상입니다. 마지막에 산타가 정면으로 걸어와 화면을 채운 뒤 **28초에 암전**됩니다. 이 순간 무대에 실제 산타가 등장하면 됩니다.

무료로 실사 영상을 만들기 위해 두 가지 재료를 섞습니다.

- **무료 스톡 실사 영상**: Pexels/Pixabay(상업적 이용 무료)에서 받은 서울·명동 야경
- **무료 AI 영상 크레딧**: Kling·Hailuo·Dreamina 등 웹 서비스의 무료 크레딧으로 만든 산타 장면

음악과 효과음(`soundtrack.wav`)은 코드로 직접 합성한 창작곡이라 저작권 걱정이 없습니다.

## 장면 구성

| 장면 | 시간 | 내용 | 재료 | 파일 이름 |
|---|---|---|---|---|
| S1 | 0:00–0:04.5 | 서울 야경, 남산서울타워 | 스톡 | `clips/s1.mp4` |
| S2 | 0:04.5–0:10 | 보름달 앞을 나는 산타 썰매 | **AI** | `clips/s2.mp4` |
| S3 | 0:10–0:15 | 크리스마스 밤의 명동성당 | 스톡(없으면 AI) | `clips/s3.mp4` |
| S4 | 0:15–0:22 | 명동 거리 야경 + "MERRY CHRISTMAS" 문구 | 스톡 | `clips/s4.mp4` |
| S5 | 0:22–0:28 | 산타가 정면으로 걸어와 얼굴이 화면을 채움 | **AI** | `clips/s5.mp4` |
| — | 0:28–0:30 | **암전** (실제 산타 등장 큐) | — | — |

## 1. AI 영상 프롬프트 (무료 크레딧용)

Kling, Hailuo(MiniMax), Dreamina(CapCut), Vidu 중 아무 곳에서나 **16:9, 5~10초, 최고 화질**로 생성하세요. 영어 프롬프트가 결과가 더 안정적입니다.

### S5 — 산타가 정면으로 걸어옴 (가장 중요)

```text
Cinematic live-action shot, 16:9, photorealistic. A jolly Santa Claus in a classic red velvet suit with white fur trim, a long full white beard, black leather belt with a gold buckle and black boots walks slowly straight toward the camera down a snowy shopping street in Myeongdong, Seoul at night. Glowing Korean neon signboards and colorful Christmas string lights form soft bokeh behind him, light snow is falling, warm street-food stall lights on both sides. He smiles warmly and waves with one hand. Static camera at eye level; he keeps walking closer until his face and chest fill the frame. Shallow depth of field, 35mm film look, natural skin texture. No text, no logos.
```

한국어 버전:

```text
실사 영화 같은 장면, 16:9. 흰 털 장식이 달린 빨간 벨벳 옷, 풍성한 흰 수염, 금색 버클 검은 벨트와 검은 부츠를 신은 인자한 산타클로스가 밤의 서울 명동 거리에서 카메라를 향해 정면으로 천천히 걸어온다. 뒤로 한글 네온 간판과 크리스마스 전구가 부드럽게 번지고, 눈이 조금씩 내리며 양옆 포장마차 불빛이 따뜻하다. 산타는 미소 지으며 한 손을 흔든다. 카메라는 눈높이에 고정, 산타가 계속 다가와 얼굴과 가슴이 화면을 가득 채운다. 얕은 심도, 필름 질감. 글자·로고 없음.
```

### S2 — 보름달 앞을 나는 썰매

```text
Cinematic night sky over Seoul, 16:9, photorealistic. A huge glowing full moon; Santa's sleigh pulled by flying reindeer crosses in front of the moon from left to right as a dark silhouette, leaving a trail of sparkling golden stardust. Light snow falling, N Seoul Tower and the city lights of Seoul visible far below. Slow camera tilt up. Magical but realistic, no text.
```

### S3 — 명동성당 (스톡 영상이 없을 때)

```text
Cinematic live-action shot, 16:9. Myeongdong Cathedral in Seoul, a red-brick gothic church with a tall pointed spire, on a snowy Christmas night. Warm lights glow through arched windows, a large Christmas tree with golden lights in the courtyard, gentle snowfall. Slow crane shot rising toward the spire. Photorealistic, no text.
```

### S4 — 명동 거리 (스톡 영상이 마땅치 않을 때)

```text
Cinematic live-action shot, 16:9. Myeongdong shopping street in Seoul at night during Christmas: glowing Korean neon signboards, colorful string lights hanging across the street, street-food stalls with steam, people in winter coats strolling, light snow falling. Slow forward dolly down the middle of the street. Photorealistic, no text, no brand logos.
```

**생성 팁**
- 마음에 드는 결과가 나올 때까지 2~3번 다시 생성하세요(무료 크레딧 범위 안에서).
- 산타 얼굴이 어색하면 "photorealistic, natural face" 문구를 앞에 한 번 더 넣어 보세요.
- 결과 파일 이름을 위 표대로 `s2.mp4`, `s5.mp4`처럼 바꿔 `clips/` 폴더에 넣으면 됩니다.

## 2. 스톡 실사 영상 (S1, S3, S4)

Pexels(https://www.pexels.com/videos)에서 아래 검색어로 받거나, Pexels API 키를 주면 Claude가 직접 찾아 받습니다.

- S1: `seoul night`, `seoul skyline night`, `namsan tower`
- S3: `myeongdong cathedral`, `church christmas night`
- S4: `myeongdong`, `seoul street night`, `christmas lights street`

Pexels API 키(무료): https://www.pexels.com/api 에서 가입하면 바로 나옵니다. 클라우드 환경 설정 → Default → Edit → **환경 변수**에 `PEXELS_API_KEY=<키>`로 넣고 새 세션을 열면 됩니다.

## 3. 합치기

```bash
python3 make_soundtrack.py soundtrack.wav   # (필요 시) 음악 다시 만들기
python3 assemble.py                         # clips/ → final.mp4
```

- 아직 없는 장면은 장면 이름이 적힌 카드로 채워집니다. 그래서 클립을 모으는 중에도 전체 흐름을 미리 볼 수 있습니다.
- 클립에서 쓰고 싶은 구간이 따로 있으면 `assemble.py`의 `SHOTS`에서 해당 장면의 세 번째 숫자(클립 안 시작 지점, 초)를 바꾸세요.
- 출력: `final.mp4` (1920×1080, 30fps, 30초, AAC 음성)

## 음악 타이밍 (soundtrack.wav)

| 시간 | 소리 |
|---|---|
| 0–4.5초 | 잔잔한 패드, 반짝이는 소리, 2.2초 별똥별 |
| 4.5–21.5초 | 썰매 방울 + 120BPM 크리스마스풍 창작 멜로디 |
| 10.2초 | 성당 종소리, 11초 썰매 바람 소리 |
| 16초 | 착지음, 16–17.5초 불빛이 켜지는 아르페지오 |
| 17.5초 | "MERRY CHRISTMAS" 반짝 효과 |
| 22–28초 | 눈 밟는 발소리(0.5초 간격) + 고조되는 드럼롤 |
| 28초 | **음악 정지 + 낮은 종/붐 한 번 → 무음** (암전, 실제 산타 등장) |
