# Fluentia

매일 오전 6시에 새 Day가 추가되는 언어 학습 앱 **Fluentia**의 공개 웹앱과 안드로이드 APK 4종입니다.

- **웹앱(GitHub Pages)**: https://byultaeng.github.io/Apuri/
  - 루트(`docs/index.html`)는 별도 허브 페이지 없이 **Fluentia JP**(`./jp/`)로 바로 이동하는 리다이렉트다
  - 영어 전용 **Fluentia EN**: https://byultaeng.github.io/Apuri/en/
  - 일본어 전용 **Fluentia JP** (N5~N1): https://byultaeng.github.io/Apuri/jp/
  - 공개 되고 있는 독립 실행형 웹앱은 `/en/`과 `/jp/` 두 개다
- **안드로이드 APK 4종** (앱을 열면 GitHub Pages 웹앱을 실시간으로 불러옴, 인터넷 필요)
  - 통합 `Fluentia.apk`: https://github.com/byultaeng/Apuri/releases/latest/download/Fluentia.apk
  - 영어 `Fluentia-EN.apk`: https://github.com/byultaeng/Apuri/releases/latest/download/Fluentia-EN.apk
  - 일본어 `Fluentia-JP.apk`: https://github.com/byultaeng/Apuri/releases/latest/download/Fluentia-JP.apk
  - 태국인용 한국어 `Fluentia-TH.apk`: https://github.com/byultaeng/Apuri/releases/latest/download/Fluentia-TH.apk

## 구성

| 경로 | 설명 |
| --- | --- |
| `docs/index.html` | 루트 주소 — `./jp/`로 바로 이동하는 리다이렉트(JP OG 메타 포함). 허브 목록은 없앴다 |
| `docs/en/`, `docs/jp/` | `sync_site.py`가 만드는 영어 전용·일본어 전용 웹앱 (`index.html`, `manifest.json`). 오디오·아이콘은 `../audio/`, `../icons/`로 연결 |
| `docs/audio/` | EN·JP 웹앱이 쓰는 mp3 (메인 오디오 36개 + Fluentia JP 급수별 48개) |
| `docs/fluentia_en_banks.json`, `docs/fluentia_jp_banks.json` | 검수 완료 문법·단어 뱅크 JSON (EN·JP 앱이 fetch) |
| `fluentia_jp_levels.json`, `fluentia_jp_audio/` | Fluentia JP N5~N2 급수별 학습 데이터와 스프라이트 mp3. N1은 미니앱 `DATA.jp` 연동 |
| `hanmal_template.html`, `hanmal_levels.json`, `hanmal_audio/` | 태국인용 한국어 학습 Fluentia TH 데이터. 루트 페이지에는 노출하지 않고 `docs/th/`(APK 실시간 로딩)와 `apk-src/th/index.html` 원본으로 쓴다 |
| `docs/th-ios/` | **Fluentia TH 아이폰 전용 PWA** (`https://byultaeng.github.io/Apuri/th-ios/`). `sync_site.py`가 같은 hanmal 템플릿에 iOS 메타·Safe Area·태국어 '홈 화면에 추가' 배너를 입혀 만든다. 루트 페이지에는 노출하지 않는다 |
| `apk-src/fluentia/index.html`, `apk-src/th/index.html` | 통합·태국어 원본 HTML (`sync_site.py`가 생성). 실제 배포본은 `docs/all/`·`docs/th/`이며 루트 페이지에는 노출하지 않는다 |
| `android-4apps/` | 4종 APK 빌드용 Gradle 프로젝트 (product flavor: `fluentia` · `english` · `japanese` · `thai`). WebView 가 flavor별 GitHub Pages 주소(`/all/`·`/en/`·`/jp/`·`/th/`)를 실시간으로 불러온다 |
| `android-app/` | 예전 단일 APK(`lang-study.apk`, GitHub Pages 주소를 여는 껍데기) 소스 — 더 이상 사용하지 않음 |
| `scripts/sync_site.py` | 피클 미니앱(`mini-apps/lang-study`) → `docs/`(루트 리다이렉트·EN·JP·all·th) + `apk-src/` 생성 스크립트 |

## 웹앱 업데이트

- `docs/index.html` 은 통합앱도 허브도 아니고 **Fluentia JP**(`./jp/`)로 바로 이동하는 리다이렉트 페이지다. 공개 웹앱은 독립 실행형 `docs/en/`(Fluentia EN)과 `docs/jp/`(Fluentia JP) 두 개이며, 통합 Fluentia는 `docs/all/`을 APK가 실시간으로 불러온다.
- `Fluentia EN`(`/Apuri/en/`)·`Fluentia JP`(`/Apuri/jp/`)·통합(`/Apuri/all/`)·`Fluentia TH`(`/Apuri/th/`)는 `sync_site.py`가 동기화한다. `docs/kr/` 은 더 이상 만들지 않는다.
- 아이폰 전용 `Fluentia TH`(`/Apuri/th-ios/`)는 `docs/th/`와 같은 소스에서 iOS Safari 홈 화면 PWA 전용 설정만 추가해 `sync_site.py`가 함께 만든다.
- `Fluentia JP`(`/Apuri/jp/`)는 상단 `N5 | N4 | N3 | N2 | N1` 급수 탭으로 나뉜다. `N1`은 `DATA.jp`, `N5~N2`는 `fluentia_jp_levels.json` + `fluentia_jp_audio/`.
- 영어 도감의 급수는 `A2 · 기초`, `B1 · 초중급`, `B2 · 중상급`, `C1 · 고급` 처럼 한국어 난이도 설명을 함께 표시한다(`BANK_LEVEL_LABEL`).

```bash
# 미니앱 원본을 docs/(루트 리다이렉트·EN·JP)와 apk-src/ 로 반영하고 커밋·푸시
python3 scripts/sync_site.py --push
```

### 새 버전 감지·업데이트 배너

- `sync_site.py` 가 빌드할 때마다 `docs/version.json` 에 `{"version": "<sw.js 캐시 이름>-<원본 지문>"}` 을 쓰고, 각 HTML의 `const APP_VERSION` 에 같은 값을 심습니다.
- `sw.js` 는 `lang-study-v130` 캐시를 쓰며, `version.json` 요청은 캐시하지 않습니다.

## 안드로이드 APK 4종 빌드

4개 앱은 서로 다른 `applicationId` 라서 한 폰에 동시에 설치할 수 있습니다.

| 파일 | flavor | applicationId | 앱 이름 | 실시간 로딩 주소 |
| --- | --- | --- | --- | --- |
| `Fluentia.apk` | `fluentia` | `io.github.byultaeng.fluentia` | Fluentia | `https://byultaeng.github.io/Apuri/all/` |
| `Fluentia-EN.apk` | `english` | `io.github.byultaeng.fluentia.en` | Fluentia EN | `https://byultaeng.github.io/Apuri/en/` |
| `Fluentia-JP.apk` | `japanese` | `io.github.byultaeng.fluentia.jp` | Fluentia JP | `https://byultaeng.github.io/Apuri/jp/` |
| `Fluentia-TH.apk` | `thai` | `io.github.byultaeng.fluentia.th` | Fluentia TH | `https://byultaeng.github.io/Apuri/th/` |

```bash
# 1) docs/ · apk-src/ 최신화 (APK는 웹앱을 실시간으로 불러오므로 assets 준비 없음)
python3 scripts/sync_site.py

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
- APK는 웹앱을 실시간으로 불러오므로 새 Day가 생겨도 재빌드할 필요가 없습니다. `docs/` 푸시만으로 반영됩니다.
