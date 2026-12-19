# Fluentia

매일 오전 6시에 새 Day가 추가되는 영어·일본어 통합 학습 앱 **Fluentia**의 웹앱과 안드로이드 설치 파일(APK)입니다.

- **웹앱(GitHub Pages)**: https://byultaeng.github.io/Apuri/ (통합)
  - 영어 전용: https://byultaeng.github.io/Apuri/en/
  - 일본어 전용: https://byultaeng.github.io/Apuri/jp/
  - 태국인용 한국어 학습 **Hanmal(ฮันมัล)**: https://byultaeng.github.io/Apuri/kr/
- **안드로이드 APK 다운로드**: https://github.com/byultaeng/Apuri/releases/latest/download/lang-study.apk

## 구성

| 경로 | 설명 |
| --- | --- |
| `docs/` | GitHub Pages(`main` 브랜치 `/docs`)로 배포되는 정적 웹앱 (`index.html`, `audio/`, `manifest.json`, `sw.js`, `icons/`) |
| `docs/en/`, `docs/jp/` | 같은 원본에서 `sync_site.py`가 함께 만드는 영어 전용·일본어 전용 웹앱 (`index.html`, `manifest.json`). 오디오·아이콘은 `../audio/`, `../icons/`로 연결 |
| `fluentia_jp_levels.json` | 일본어 전용 **Fluentia JP**의 N5·N4·N3·N2 급수별 학습 데이터(급수별 독립 Day·단어·문법·문장·퀴즈)와 `audioClips` 타임스탬프. N1은 미니앱 `DATA.jp`를 그대로 자동 연동 |
| `fluentia_jp_audio/` | Fluentia JP N5~N2 급수별 스프라이트 mp3 (`fluentia_jp_n5_words_d1.mp3` 등). `sync_site.py`가 `docs/audio/`로 복사 |
| `docs/kr/` | 태국인용 한국어 학습 **Hanmal** 웹앱(100% 태국어 UI). `hanmal_template.html` + `hanmal_levels.json`으로 `sync_site.py`가 생성 (`index.html`, `manifest.json`) |
| `hanmal_levels.json` | Hanmal ระดับต้น·กลาง·สูง × 5일 학습 데이터(단어 150·문법 45·문장 90·퀴즈 120)와 `audioClips` 타임스탬프(240개) |
| `hanmal_audio/` | Hanmal 여성 한국어 보이스(`ko-kr-assistant-3`) 스프라이트 mp3 30개 (`hanmal_beg_words_d1.mp3` ~ `hanmal_adv_sents_d5.mp3`). `sync_site.py`가 `docs/audio/`로 복사 |
| `hanmal_template.html` | Hanmal 페이지 템플릿 (데이터·클립은 `sync_site.py`가 주입, GA4·PWA 태그 포함) |
| `android-app/` | GitHub Pages 주소를 전체화면 WebView로 여는 가벼운 안드로이드 앱 (앱 이름: `Fluentia`) |
| `.github/workflows/build-apk.yml` | `android-app/` 변경 또는 수동 실행 시 APK 빌드 후 `latest` 릴리즈에 첨부 |
| `scripts/sync_site.py` | 피클 미니앱(`mini-apps/lang-study`) → `docs/` 동기화 스크립트 (통합본과 `docs/en/`, `docs/jp/`를 한 번에 생성) |

## 업데이트 방식

- **Fluentia JP(`/Apuri/jp/`)**: 상단 `N5 | N4 | N3 | N2 | N1` 급수 탭으로 나뉩니다. `N1`은 `mini-apps/lang-study/index.html`의 `DATA.jp`(매일 오전 6시 새 Day)를 그대로 쓰고, `N5~N2`는 `fluentia_jp_levels.json` + `fluentia_jp_audio/fluentia_jp_*.mp3`에서 급수마다 독립 Day 1부터 시작합니다. 선택한 급수는 `localStorage`의 `fluentia_jp_level`에 기억됩니다(기존 `kotoba_level` 값은 첫 실행 시 자동 이전).
- **Hanmal(`/Apuri/kr/`)**: 상단 `ระดับต้น | ระดับกลาง | ระดับสูง` 3개 급수 탭 × `บทที่ 1~5` + `📑 ทั้งหมด` 전체목록. UI·해설 100% 태국어, 학습 기록은 `localStorage`의 `thai_kr_v1_*` 키에 독립 저장됩니다.
- **Fluentia(`/Apuri/`) · Fluentia EN(`/Apuri/en/`)**: 기존처럼 `mini-apps/lang-study/index.html` 원본을 그대로 동기화합니다.

APK는 앱 안에 학습 데이터를 넣지 않고 GitHub Pages 웹앱을 WebView로 표시합니다.
새 Day가 생기면 `docs/`만 갱신·푸시하면 되고, 설치된 앱은 재설치 없이 다음 실행 때 자동으로 최신 내용을 보여 줍니다.

### 새 버전 감지·업데이트 배너

- `sync_site.py` 가 빌드할 때마다 `docs/version.json` 에 `{"version": "<sw.js 캐시 이름>-<원본 지문>"}` 을 쓰고, 각 HTML(`docs/index.html`, `docs/en/`, `docs/jp/`, `docs/kr/`)의 `const APP_VERSION` 에 같은 값을 심습니다.
- 페이지는 로드 2초 후, 그리고 `visibilitychange`·`focus` 시(최소 30초 간격) `version.json` 을 `no-store` 로 확인합니다. 서버 버전이 `APP_VERSION` 과 다르면 헤더 아래에 `🔄 새 업데이트가 있어요! [지금 업데이트]` 배너(Hanmal은 태국어 `🔄 มีอัปเดตใหม่! [อัปเดตเลย]`)가 뜹니다.
- `sw.js` 의 `updatefound`·`controllerchange` 로 새 서비스워커가 활성화된 것도 감지합니다. `version.json` 요청은 `sw.js` 가 캐시하지 않고 네트워크로만 보냅니다.
- `[지금 업데이트]` 를 누르면 `caches.keys()` 로 캐시를 비우고 `registration.update()` 후 `?v=` 캐시 버스팅 리로드로 즉시 새 화면을 엽니다.
- 피클 미니앱 원본(`mini-apps/lang-study/index.html`)은 `APP_VERSION` 이 예약값(`__APP_VERSION__`)이라 이 감지 로직이 조용히 건너뛰어집니다.

```bash
# 미니앱 원본을 docs/로 복사하고 커밋·푸시
python3 scripts/sync_site.py --push
```

- 학습 기록(외운 단어, 틀린 단어, 퀴즈 상태, 마지막 Day)은 브라우저·WebView의 `localStorage`에 저장됩니다.
- 휴대폰 브라우저에서 웹앱을 열고 '홈 화면에 추가'를 하면 PWA(아이콘 단독 실행)로도 쓸 수 있습니다.
