# 마케팅 홍보 페이지

한국농업기술진흥원(KOAT) 기술이전 마케팅용 정적 웹페이지 모음입니다.

- 페이지 소스는 `docs/`에 있습니다. 빌드 도구 없이 HTML 파일만으로 동작합니다.
- `main` 브랜치의 `docs/`가 바뀌면 GitHub Pages에 자동 배포됩니다(`.github/workflows/pages.yml`).
- 페이지 목록과 수정 방법은 [`docs/README.md`](docs/README.md)를 참고하세요.

현재 작업 중인 페이지는 특허 홍보 페이지(`docs/patents.html`)입니다.

## 동영상 편집기 (IMG.LY)

`video-editor/` — IMG.LY CE.SDK 1.88.0 동영상 편집기 스타터 키트(TypeScript·Vite)에 다크 테마와 민트 강조색, 브랜드 색 견본을 넣은 웹 앱입니다. `cd video-editor && npm install && npm run dev` 후 http://localhost:5173 을 엽니다.
라이선스 키가 없어도 동작하지만 내보낸 영상에 워터마크가 들어갑니다. 키는 `video-editor/.env.local`에 `VITE_CESDK_LICENSE=…`로 넣습니다.

## 옮겨 간 작업

이 저장소에는 홍보 페이지만 둡니다. 다른 작업은 아래 저장소로 옮겼습니다.

- 문서의달인(사내 문서 서식 도구): [kimjs3176-prog/docmaster](https://github.com/kimjs3176-prog/docmaster)
- 모아 키보드(태블릿용 안드로이드 키보드): [kimjs3176-prog/moa-keyboard](https://github.com/kimjs3176-prog/moa-keyboard)
- 홍보 영상 제작 소스: [kimjs3176-prog/video-production](https://github.com/kimjs3176-prog/video-production)
