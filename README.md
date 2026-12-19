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
| `kotoba_levels.json` | 일본어 전용 **Kotoba**의 N5·N4·N3·N2 급수별 학습 데이터(급수별 독립 Day·단어·문법·문장·퀴즈)와 `audioClips` 타임스탬프. N1은 미니앱 `DATA.jp`를 그대로 자동 연동 |
| `kotoba_audio/` | Kotoba N5~N2 급수별 스프라이트 mp3 (`kotoba_n5_words_d1.mp3` 등). `sync_site.py`가 `docs/audio/`로 복사 |
| `docs/kr/` | 태국인용 한국어 학습 **Hanmal** 웹앱(100% 태국어 UI). `hanmal_template.html` + `hanmal_levels.json`으로 `sync_site.py`가 생성 (`index.html`, `manifest.json`) |
| `hanmal_levels.json` | Hanmal ระดับต้น·กลาง·สูง × 5일 학습 데이터(단어 150·문법 45·문장 90·퀴즈 120)와 `audioClips` 타임스탬프(240개) |
| `hanmal_audio/` | Hanmal 여성 한국어 보이스(`ko-kr-assistant-3`) 스프라이트 mp3 30개 (`hanmal_beg_words_d1.mp3` ~ `hanmal_adv_sents_d5.mp3`). `sync_site.py`가 `docs/audio/`로 복사 |
| `hanmal_template.html` | Hanmal 페이지 템플릿 (데이터·클립은 `sync_site.py`가 주입, GA4·PWA 태그 포함) |
| `android-app/` | GitHub Pages 주소를 전체화면 WebView로 여는 가벼운 안드로이드 앱 (앱 이름: `Fluentia`) |
| `.github/workflows/build-apk.yml` | `android-app/` 변경 또는 수동 실행 시 APK 빌드 후 `latest` 릴리즈에 첨부 |
| `scripts/sync_site.py` | 피클 미니앱(`mini-apps/lang-study`) → `docs/` 동기화 스크립트 (통합본과 `docs/en/`, `docs/jp/`를 한 번에 생성) |

## 업데이트 방식

- **Kotoba(`/Apuri/jp/`)**: 상단 `N5 | N4 | N3 | N2 | N1` 급수 탭으로 나뉩니다. `N1`은 `mini-apps/lang-study/index.html`의 `DATA.jp`(매일 오전 6시 새 Day)를 그대로 쓰고, `N5~N2`는 `kotoba_levels.json` + `kotoba_audio/kotoba_*.mp3`에서 급수마다 독립 Day 1부터 시작합니다. 선택한 급수는 `localStorage`의 `kotoba_level`에 기억됩니다.
- **Hanmal(`/Apuri/kr/`)**: 상단 `ระดับต้น | ระดับกลาง | ระดับสูง` 3개 급수 탭 × `บทที่ 1~5` + `📑 ทั้งหมด` 전체목록. UI·해설 100% 태국어, 학습 기록은 `localStorage`의 `thai_kr_v1_*` 키에 독립 저장됩니다.
- **Fluentia(`/Apuri/`) · Fluentia EN(`/Apuri/en/`)**: 기존처럼 `mini-apps/lang-study/index.html` 원본을 그대로 동기화합니다.

APK는 앱 안에 학습 데이터를 넣지 않고 GitHub Pages 웹앱을 WebView로 표시합니다.
새 Day가 생기면 `docs/`만 갱신·푸시하면 되고, 설치된 앱은 재설치 없이 다음 실행 때 자동으로 최신 내용을 보여 줍니다.

```bash
# 미니앱 원본을 docs/로 복사하고 커밋·푸시
python3 scripts/sync_site.py --push
```

- 학습 기록(외운 단어, 틀린 단어, 퀴즈 상태, 마지막 Day)은 브라우저·WebView의 `localStorage`에 저장됩니다.
- 휴대폰 브라우저에서 웹앱을 열고 '홈 화면에 추가'를 하면 PWA(아이콘 단독 실행)로도 쓸 수 있습니다.
