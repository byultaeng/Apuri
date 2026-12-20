# Fluentia

매일 오전 6시에 새 Day가 추가되는 언어 학습 앱 **Fluentia**의 공개 웹앱과 안드로이드 APK 4종입니다.

- **웹앱 허브(GitHub Pages)**: https://byultaeng.github.io/Apuri/
  - 영어 전용 **Fluentia EN**: https://byultaeng.github.io/Apuri/en/
  - 일본어 전용 **Fluentia JP** (N5~N1): https://byultaeng.github.io/Apuri/jp/
- **안드로이드 APK 4종** (모두 앱 안에 HTML·JSON·mp3를 번들해 오프라인에서도 동작)
  - 통합 `Fluentia.apk`: https://github.com/byultaeng/Apuri/releases/latest/download/Fluentia.apk
  - 영어 `Fluentia-EN.apk`: https://github.com/byultaeng/Apuri/releases/latest/download/Fluentia-EN.apk
  - 일본어 `Fluentia-JP.apk`: https://github.com/byultaeng/Apuri/releases/latest/download/Fluentia-JP.apk
  - 태국인용 한국어 `Fluentia-TH.apk`: https://github.com/byultaeng/Apuri/releases/latest/download/Fluentia-TH.apk

## 구성

| 경로 | 설명 |
| --- | --- |
| `docs/index.html` | **언어 선택 허브**. `Fluentia EN`(`./en/`) · `Fluentia JP`(`./jp/`) 바로가기와 APK 다운로드 안내, GA4(`G-KFX2BFR69G`) |
| `docs/en/`, `docs/jp/` | `sync_site.py`가 만드는 영어 전용·일본어 전용 웹앱 (`index.html`, `manifest.json`). 오디오·아이콘은 `../audio/`, `../icons/`로 연결 |
| `docs/audio/` | EN·JP 웹앱이 쓰는 mp3 (메인 오디오 36개 + Fluentia JP 급수별 48개) |
| `docs/fluentia_en_banks.json`, `docs/fluentia_jp_banks.json` | 검수 완료 문법·단어 뱅크 JSON (EN·JP 앱이 fetch) |
| `fluentia_jp_levels.json`, `fluentia_jp_audio/` | Fluentia JP N5~N2 급수별 학습 데이터와 스프라이트 mp3. N1은 미니앱 `DATA.jp` 연동 |
| `hanmal_template.html`, `hanmal_levels.json`, `hanmal_audio/` | 태국인용 한국어 학습 Fluentia TH 데이터. 공개 웹앱(`/Apuri/kr/`)에서는 제외했고 `Fluentia-TH.apk` 와 `apk-src/th/index.html` 용으로만 쓴다 |
| `apk-src/fluentia/index.html`, `apk-src/th/index.html` | APK 번들용 HTML (`sync_site.py`가 생성). 통합 Fluentia·태국어 앱은 웹에 공개하지 않고 APK 로만 배포 |
| `android-4apps/` | 4종 APK 빌드용 Gradle 프로젝트 (product flavor: `fluentia` · `english` · `japanese` · `thai`). WebView 가 `https://appassets.androidplatform.net/assets/...` 요청을 `shouldInterceptRequest` 로 앱 assets 에서 직접 응답한다 |
| `android-app/` | 예전 단일 APK(`lang-study.apk`, GitHub Pages 주소를 여는 껍데기) 소스 — 더 이상 사용하지 않음 |
| `scripts/sync_site.py` | 피클 미니앱(`mini-apps/lang-study`) → `docs/`(허브·EN·JP) + `apk-src/` 생성 스크립트 |
| `scripts/prepare_apk_assets.py` | 4종 APK 각각의 `android-4apps/app/src/<flavor>/assets/` 를 채운다 (gitignore 대상) |

## 웹앱 업데이트

- `docs/index.html` 은 통합앱이 아니라 **허브**다. 통합 Fluentia는 `Fluentia.apk` 에만 있다.
- `Fluentia EN`(`/Apuri/en/`)과 `Fluentia JP`(`/Apuri/jp/`)는 `mini-apps/lang-study/index.html` 원본을 `sync_site.py`가 동기화한다. `docs/kr/` 은 더 이상 만들지 않는다.
- `Fluentia JP`(`/Apuri/jp/`)는 상단 `N5 | N4 | N3 | N2 | N1` 급수 탭으로 나뉜다. `N1`은 `DATA.jp`, `N5~N2`는 `fluentia_jp_levels.json` + `fluentia_jp_audio/`.
- 영어 도감의 급수는 `A2 · 기초`, `B1 · 초중급`, `B2 · 중상급`, `C1 · 고급` 처럼 한국어 난이도 설명을 함께 표시한다(`BANK_LEVEL_LABEL`).

```bash
# 미니앱 원본을 docs/(허브·EN·JP)와 apk-src/ 로 반영하고 커밋·푸시
python3 scripts/sync_site.py --push
```

### 새 버전 감지·업데이트 배너

- `sync_site.py` 가 빌드할 때마다 `docs/version.json` 에 `{"version": "<sw.js 캐시 이름>-<원본 지문>"}` 을 쓰고, 각 HTML의 `const APP_VERSION` 에 같은 값을 심습니다.
- `sw.js` 는 `lang-study-v22` 캐시를 쓰며, `version.json` 요청은 캐시하지 않습니다.

## 안드로이드 APK 4종 빌드

4개 앱은 서로 다른 `applicationId` 라서 한 폰에 동시에 설치할 수 있습니다.

| 파일 | flavor | applicationId | 앱 이름 | 앱 안 진입 HTML |
| --- | --- | --- | --- | --- |
| `Fluentia.apk` | `fluentia` | `io.github.byultaeng.fluentia` | Fluentia | `assets/index.html` (통합) |
| `Fluentia-EN.apk` | `english` | `io.github.byultaeng.fluentia.en` | Fluentia EN | `assets/en/index.html` |
| `Fluentia-JP.apk` | `japanese` | `io.github.byultaeng.fluentia.jp` | Fluentia JP | `assets/jp/index.html` |
| `Fluentia-TH.apk` | `thai` | `io.github.byultaeng.fluentia.th` | Fluentia TH | `assets/kr/index.html` |

```bash
# 1) docs/ · apk-src/ 최신화 후 flavor 별 assets 준비
python3 scripts/sync_site.py
python3 scripts/prepare_apk_assets.py

# 2) JDK 17 + Android SDK(platforms;android-34, build-tools;34.0.0) + Gradle 8.7 로 빌드
cd android-4apps
gradle assembleFluentiaDebug assembleEnglishDebug assembleJapaneseDebug assembleThaiDebug

# 3) 결과물을 릴리즈 이름으로 복사
cp app/build/outputs/apk/fluentia/debug/app-fluentia-debug.apk ../Fluentia.apk
cp app/build/outputs/apk/english/debug/app-english-debug.apk ../Fluentia-EN.apk
cp app/build/outputs/apk/japanese/debug/app-japanese-debug.apk ../Fluentia-JP.apk
cp app/build/outputs/apk/thai/debug/app-thai-debug.apk ../Fluentia-TH.apk
gh release upload latest ../Fluentia.apk ../Fluentia-EN.apk ../Fluentia-JP.apk ../Fluentia-TH.apk -R byultaeng/Apuri --clobber
```

- 학습 기록(외운 단어, 틀린 단어, 퀴즈 상태, 마지막 Day)은 브라우저·WebView의 `localStorage`에 저장됩니다.
- APK는 빌드 시점의 학습 데이터와 오디오를 번들하므로, 새 Day가 생기면 재빌드·재배포해야 합니다. (웹앱은 `docs/` 푸시만으로 자동 반영)
