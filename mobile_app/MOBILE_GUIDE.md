# 📱 Music Searcher DJ Mobile (iPhone & Android PWA)

AI 플레이리스트 생성(Beatport·DJcity·Soundeo 실시간 차트 + 69개 장르 + Groq/Gemini 최신 모델 자동 갱신)과 DJ 아카데미(테크닉 튜토리얼 영상 검색·시청·AI 코치·스킬 체크리스트)를 **아이폰·안드로이드 홈 화면 앱**으로 사용할 수 있는 모바일 전용 버전입니다.

---

## 방법 1. 지금 바로 집 Wi-Fi에서 사용하기 (가장 빠름)
1. PC에서 **Music Searcher**를 실행하고 상단 **`📱 모바일 앱`** 버튼을 누릅니다.
2. 화면에 표시된 **QR코드**를 아이폰/안드로이드 카메라로 스캔합니다.
3. 폰 브라우저에서 열리면 홈 화면에 추가합니다:
   - **아이폰 (Safari)**: 하단 `공유(□↑)` → **`홈 화면에 추가`** → **`추가`**
   - **안드로이드 (Chrome)**: 우측 상단 `⋮` → **`앱 설치`** 또는 **`홈 화면에 추가`**

> 같은 Wi-Fi에서 접속이 안 되면 PC 앱의 `📱 모바일 앱` 안내에 따라 Windows 방화벽 `8502` 포트를 허용해 주세요.

---

## 방법 2. PC가 꺼져 있어도 24시간 어디서나 사용하기 (무료 클라우드 배포)
무거운 오디오 추출 엔진 없이 경량 서버로 구성되어 있어 **Render / Railway / Koyeb** 무료 플랜에 2분 만에 배포할 수 있습니다.

1. 이 `Music-Searcher` 폴더를 본인 GitHub 저장소에 업로드합니다.
2. [Render.com](https://render.com) → **New + → Blueprint** (또는 **Web Service**) → GitHub 저장소 선택.
3. 저장소 루트의 `render.yaml`이 자동 인식되어 Docker(`mobile_app/Dockerfile`)로 빌드됩니다.
4. 발급된 `https://music-searcher-mobile.onrender.com` 주소를 아이폰/안드로이드에서 열고 **홈 화면에 추가**하면, PC가 꺼져 있어도 24시간 네이티브 앱처럼 사용할 수 있습니다!

---

## PC 앱과 플레이리스트 연동
- 모바일에서 생성한 플레이리스트에서 **`📥 PC용 JSON 저장`**을 누르고 PC로 옮긴 뒤, PC **Music Searcher → AI STUDIO → AI 히스토리 복원**으로 불러오면 하모닉 믹스 분석 및 `01_~25_` 번호순 MP3 일괄 다운로드를 바로 이어서 할 수 있습니다.
