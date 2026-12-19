# Fluentia

매일 오전 6시에 새 Day가 추가되는 영어·일본어 통합 학습 앱 **Fluentia**의 웹앱과 안드로이드 설치 파일(APK)입니다.

- **웹앱(GitHub Pages)**: https://byultaeng.github.io/Apuri/ (통합)
  - 영어 전용: https://byultaeng.github.io/Apuri/en/
  - 일본어 전용: https://byultaeng.github.io/Apuri/jp/
- **안드로이드 APK 다운로드**: https://github.com/byultaeng/Apuri/releases/latest/download/lang-study.apk

## 구성

| 경로 | 설명 |
| --- | --- |
| `docs/` | GitHub Pages(`main` 브랜치 `/docs`)로 배포되는 정적 웹앱 (`index.html`, `audio/`, `manifest.json`, `sw.js`, `icons/`) |
| `docs/en/`, `docs/jp/` | 같은 원본에서 `sync_site.py`가 함께 만드는 영어 전용·일본어 전용 웹앱 (`index.html`, `manifest.json`). 오디오·아이콘은 `../audio/`, `../icons/`로 연결 |
| `android-app/` | GitHub Pages 주소를 전체화면 WebView로 여는 가벼운 안드로이드 앱 (앱 이름: `Fluentia`) |
| `.github/workflows/build-apk.yml` | `android-app/` 변경 또는 수동 실행 시 APK 빌드 후 `latest` 릴리즈에 첨부 |
| `scripts/sync_site.py` | 피클 미니앱(`mini-apps/lang-study`) → `docs/` 동기화 스크립트 (통합본과 `docs/en/`, `docs/jp/`를 한 번에 생성) |

## 업데이트 방식

APK는 앱 안에 학습 데이터를 넣지 않고 GitHub Pages 웹앱을 WebView로 표시합니다.
새 Day가 생기면 `docs/`만 갱신·푸시하면 되고, 설치된 앱은 재설치 없이 다음 실행 때 자동으로 최신 내용을 보여 줍니다.

```bash
# 미니앱 원본을 docs/로 복사하고 커밋·푸시
python3 scripts/sync_site.py --push
```

- 학습 기록(외운 단어, 틀린 단어, 퀴즈 상태, 마지막 Day)은 브라우저·WebView의 `localStorage`에 저장됩니다.
- 휴대폰 브라우저에서 웹앱을 열고 '홈 화면에 추가'를 하면 PWA(아이콘 단독 실행)로도 쓸 수 있습니다.
