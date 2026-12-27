#!/usr/bin/env python3
"""피클 미니앱(mini-apps/lang-study) → GitHub Pages(docs/) 동기화 스크립트.

- mini-apps/lang-study/index.html 원본은 건드리지 않고 복사본에만 PWA 태그를 주입한다.
- 한 번의 동기화로 GitHub Pages 공개 웹앱을 만든다. 공개 웹앱은 두 개뿐이다.
    docs/index.html      언어 선택 허브 (Fluentia EN · Fluentia JP 바로가기 + APK 안내)
    docs/en/index.html   영어 전용  (+ docs/en/manifest.json)
    docs/jp/index.html   일본어 전용 (+ docs/jp/manifest.json)
  전용 페이지는 한 단계 하위 경로(/Apuri/en/, /Apuri/jp/)에서 열리므로
  오디오(audio/ → ../audio/), 아이콘(icons/ → ../icons/),
  manifest(./manifest.json), 서비스워커(../sw.js) 경로를 전용 경로에 맞추고,
  다른 언어 데이터(DATA.xx)는 스크립트에서 제거하고 복습함도 한 언어만 보여 준다.
- 통합 Fluentia 는 docs/all/, 태국인용 한국어 학습 Fluentia TH 는 docs/th/ 로 만든다.
  허브(docs/index.html)에는 EN·JP 만 노출하고, 통합·TH 는 APK 가 실시간으로 불러온다.
  원본 HTML 은 apk-src/fluentia/index.html · apk-src/th/index.html 에도 남긴다.
  아이폰 Safari '홈 화면에 추가' 전용 PWA 인 docs/th-ios/ (https://byultaeng.github.io/Apuri/th-ios/) 도
  같은 hanmal 템플릿에서 iOS 전용 메타·Safe Area·안내 배너만 덧입혀 함께 만든다(허브에는 노출하지 않음).
  통합·영어·일본어 아이폰 전용 docs/all-ios/ · docs/en-ios/ · docs/jp-ios/ 도 같은 방식으로
  docs/all · docs/en · docs/jp 생성물에 iOS 전용 요소만 덧입혀 함께 만든다(허브에는 노출하지 않음).
  예전 docs/kr/ 은 지우고 다시 만들지 않는다.
- audio/*.mp3 (및 fluentia_jp_audio/) 를 docs/audio/ 로 복사한다(hanmal_audio 는 APK 용으로만 사용).
- docs/version.json 에 배포 버전({"version": "<SW 캐시 이름>-<원본 지문>"})을 기록하고,
  각 HTML 의 APP_VERSION 상수에 같은 값을 심는다(새 버전 감지 배너가 version.json 과 비교).
- docs/source.sha256 에 원본 지문을 저장해, 변경 여부를 빠르게 비교할 수 있게 한다.
- --push 를 주면 git add/commit/push 까지 수행한다.

사용법:
  python3 github-lang-study/scripts/sync_site.py            # 파일만 갱신
  python3 github-lang-study/scripts/sync_site.py --push     # 갱신 후 커밋·푸시
  python3 github-lang-study/scripts/sync_site.py --check    # 변경 여부만 확인 (0=변경 있음, 1=변경 없음, 2=오류)
"""
import argparse
import hashlib
import html
import json
import os
import re
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WORKSPACE = os.path.dirname(ROOT)
SRC_DIR = os.path.join(WORKSPACE, "mini-apps", "lang-study")
SRC_HTML = os.path.join(SRC_DIR, "index.html")
SRC_AUDIO = os.path.join(SRC_DIR, "audio")
DOCS = os.path.join(ROOT, "docs")
DOCS_HTML = os.path.join(DOCS, "index.html")
DOCS_AUDIO = os.path.join(DOCS, "audio")
HASH_FILE = os.path.join(DOCS, "source.sha256")
VERSION_FILE = os.path.join(DOCS, "version.json")
SW_FILE = os.path.join(DOCS, "sw.js")
APP_VERSION_MARKER = "const APP_VERSION = '__APP_VERSION__';"
FLUENTIA_JP_JSON = os.path.join(ROOT, "fluentia_jp_levels.json")
FLUENTIA_JP_AUDIO_SRC = os.path.join(ROOT, "fluentia_jp_audio")
HANMAL_TEMPLATE = os.path.join(ROOT, "hanmal_template.html")
HANMAL_JSON = os.path.join(ROOT, "hanmal_levels.json")
HANMAL_AUDIO_SRC = os.path.join(ROOT, "hanmal_audio")
HANMAL_LEVEL_ORDER = ["beg", "mid", "adv"]
# v34 Day 10 오디오: EN(US/GB) 200 + JP N1 20 클립(스프라이트 3개·클립 JSON). 피클 미니앱 원본은 건드리지 않고
# sync_site 가 docs/audio 로 복사하고 배포본 AUDIO_CLIPS 에 주입한다.
D10_AUDIO_SRC = os.path.join(ROOT, "d10_audio")
D10_CLIPS_JSON = os.path.join(D10_AUDIO_SRC, "d10_clips.json")
# v39 Day 11: 콘텐츠(day11_content.json) + 오디오(d11_audio/). 피클 미니앱 원본은 건드리지 않고
# sync_site 가 배포본에 Day 11(EN 5단계·JP N1) 데이터와 EN 200+JP N1 20 클립을 주입한다.
# (JP N5~N2 는 fluentia_jp_levels.json 에 반영)
DAY11_JSON = os.path.join(ROOT, "day11_content.json")
D11_AUDIO_SRC = os.path.join(ROOT, "d11_audio")
D11_CLIPS_JSON = os.path.join(D11_AUDIO_SRC, "d11_clips.json")
# v44 Day 12: 콘텐츠(day12_content.json) + 오디오(d12_audio/). 피클 미니앱 원본은 건드리지 않고
# sync_site 가 배포본에 Day 12(EN 5단계·JP N1) 데이터와 EN 200+JP N1 20+정답 문장 듣기 클립을 주입한다.
# (JP N5~N2 는 fluentia_jp_levels.json 에 반영)
DAY12_JSON = os.path.join(ROOT, "day12_content.json")
D12_AUDIO_SRC = os.path.join(ROOT, "d12_audio")
D12_CLIPS_JSON = os.path.join(D12_AUDIO_SRC, "d12_clips.json")
# v53 Day 13: 콘텐츠(day13_content.json) + 오디오(d13_audio/). 피클 미니앱 원본은 건드리지 않고
# sync_site 가 배포본에 Day 13(EN 5단계·JP N1) 데이터와 EN 200+JP N1 20+정답 문장 듣기 클립을 주입한다.
# (JP N5~N2 는 fluentia_jp_levels.json 에 반영)
DAY13_JSON = os.path.join(ROOT, "day13_content.json")
D13_AUDIO_SRC = os.path.join(ROOT, "d13_audio")
D13_CLIPS_JSON = os.path.join(D13_AUDIO_SRC, "d13_clips.json")
# v? Day 14: 콘텐츠(day14_content.json) + 오디오(d14_audio/). 피클 미니앱 원본은 건드리지 않고
# sync_site 가 배포본에 Day 14(EN 5단계·JP N1) 데이터와 EN 200+JP N1 20+정답 문장 듣기 클립을 주입한다.
# (JP N5~N2 는 fluentia_jp_levels.json 에 반영)
DAY14_JSON = os.path.join(ROOT, "day14_content.json")
D14_AUDIO_SRC = os.path.join(ROOT, "d14_audio")
D14_CLIPS_JSON = os.path.join(D14_AUDIO_SRC, "d14_clips.json")
# v46 단어 난이도 교체분 오디오(v45_audio/): add=새 bank_* 키, replace=교체된 단어 id 클립 값(JP·EN US/GB)
V45_AUDIO_SRC = os.path.join(ROOT, "v45_audio")
V45_CLIPS_JSON = os.path.join(V45_AUDIO_SRC, "v45_clips.json")
# v39 퀴즈 정답 문장 듣기 보완: 퀴즈 해설의 '정답 문장 듣기'가 v31 문장 정규화 이후
# 기존 qlx 키와 어긋나 무음이 되던 문제를 별칭 키 + 누락 클립으로 메운다.
QUIZFIX_AUDIO_SRC = os.path.join(ROOT, "quizfix_audio")
QUIZFIX_CLIPS_JSON = os.path.join(QUIZFIX_AUDIO_SRC, "quizfix_clips.json")
# v35 📰 뉴스 탭: NHK 실제 뉴스 레벨별 재작성 데이터(jp_news.json) + 뉴스 오디오 스프라이트
# (jp_news_audio/jp_news_20261225.mp3 · jp_news_clips.json). sync_site 가 docs/audio 로 복사하고
# docs/jp·jp-ios 는 N5~N1, docs/all·all-ios·apk-src/fluentia 는 일본어 선택(N1) 시 뉴스 탭을 보여 준다.
NEWS_JSON = os.path.join(ROOT, "jp_news.json")
NEWS_AUDIO_SRC = os.path.join(ROOT, "jp_news_audio")
NEWS_CLIPS_JSON = os.path.join(NEWS_AUDIO_SRC, "jp_news_clips.json")
# v37 📰 영어 뉴스 탭: BBC 실제 뉴스 5단계 재작성(en_news.json) + 뉴스 오디오 스프라이트
# (en_news_audio/en_news_20261225.mp3 · en_news_clips.json). docs/en·en-ios 는 영어 5단계,
# docs/all·all-ios·apk-src/fluentia 는 일본어 선택 시 JP 뉴스(N1), 영어 선택 시 EN 뉴스(현재 영어 급수)를 보여 준다.
EN_NEWS_JSON = os.path.join(ROOT, "en_news.json")
EN_NEWS_AUDIO_SRC = os.path.join(ROOT, "en_news_audio")
EN_NEWS_CLIPS_JSON = os.path.join(EN_NEWS_AUDIO_SRC, "en_news_clips.json")
APK_SRC_DIR = os.path.join(ROOT, "apk-src")
APK_FLUENTIA_HTML = os.path.join(APK_SRC_DIR, "fluentia", "index.html")
APK_TH_HTML = os.path.join(APK_SRC_DIR, "th", "index.html")

# 전용 앱이 배포되는 GitHub Pages 경로 (manifest 의 start_url/scope 기준)
SITE_BASE = "/Apuri"

ICON_SPECS = [
    ("icon-192.png", "192x192", "any"),
    ("icon-512.png", "512x512", "any"),
    ("icon-maskable-512.png", "512x512", "maskable"),
]

# 앱 이름 3종 (docs/index.html · docs/en · docs/jp)
APP_NAME = "Fluentia"

# Google 애널리틱스(GA4) 측정 ID — GitHub Pages 사이트 3곳에만 주입한다.
# (피클 미니앱 원본 mini-apps/lang-study/index.html 은 외부 네트워크가 차단돼 있어 건드리지 않는다)
GA_MEASUREMENT_ID = "G-KFX2BFR69G"

GA_BLOCK = """<!-- Google tag (gtag.js) -->
<script async src="https://www.googletagmanager.com/gtag/js?id=%(id)s"></script>
<script>
  window.dataLayer = window.dataLayer || [];
  function gtag(){dataLayer.push(arguments);}
  gtag('js', new Date());
  gtag('config', '%(id)s');
</script>
""" % {"id": GA_MEASUREMENT_ID}

# 서비스워커 등록 + 새 SW 감지(updatefound / controllerchange) → 페이지의 업데이트 배너 함수 호출.
# 최초 방문(컨트롤러 없음) 때 clients.claim() 으로 생기는 controllerchange 는 업데이트가 아니므로
# hadSwController 로 걸러낸다.
SW_WATCH_JS = """<script>
  if ('serviceWorker' in navigator) {
    var hadSwController = !!navigator.serviceWorker.controller;
    var notifySwUpdate = function () {
      if (typeof window.__fluentiaOnSwUpdate === 'function') window.__fluentiaOnSwUpdate();
    };
    window.addEventListener('load', function () {
      navigator.serviceWorker.register('%(sw)s').then(function (reg) {
        if (reg.waiting && hadSwController) notifySwUpdate();
        reg.addEventListener('updatefound', function () {
          var nw = reg.installing;
          if (!nw) return;
          nw.addEventListener('statechange', function () {
            if (nw.state === 'activated' && hadSwController) notifySwUpdate();
          });
        });
      }).catch(function () {});
    });
    navigator.serviceWorker.addEventListener('controllerchange', function () {
      if (hadSwController) notifySwUpdate();
    });
  }
</script>
"""

PWA_BLOCK = """<!-- PWA-INJECT-START -->
<link rel="manifest" href="./manifest.json">
<link rel="icon" type="image/png" sizes="192x192" href="./icons/icon-192.png">
<link rel="icon" type="image/png" sizes="512x512" href="./icons/icon-512.png">
<link rel="apple-touch-icon" sizes="180x180" href="./icons/apple-touch-icon.png">
<meta name="application-name" content="%(app)s">
<meta name="apple-mobile-web-app-title" content="%(app)s">
<meta name="mobile-web-app-capable" content="yes">
%(sw_js)s
%(ga)s<!-- PWA-INJECT-END -->
""" % {"app": APP_NAME, "sw_js": SW_WATCH_JS % {"sw": "./sw.js"}, "ga": GA_BLOCK}

# 전용 앱(docs/en, docs/jp) 설정. 렌더 순서 = docs/index.html → en → jp
VARIANTS = {
    "en": {
        "lang": "en",
        "label": "영어",
        "title": "Fluentia EN",
        "h1": "📚 Fluentia EN",
        "short_name": "Fluentia EN",
        "manifest_name": "Fluentia EN",
        "manifest_desc": "매일 오전 6시에 새 Day가 추가되는 영어 전용 공부 앱. Day별 단어 10개, 문법 3~5개, 문장 6~10개, 퀴즈 10문제와 복습함을 제공합니다.",
        "theme_color": "#2563EB",
        "review_tag": "복습 (영어)",
        "sub": "B2~C1 실전 단어 · 문법 · 퀴즈",
    },
    "jp": {
        "lang": "jp",
        "label": "일본어",
        "title": "Fluentia JP",
        "h1": "📚 Fluentia JP",
        "short_name": "Fluentia JP",
        "manifest_name": "Fluentia JP",
        "manifest_desc": "매일 오전 6시에 새 Day가 추가되는 일본어 전용 공부 앱. Day별 단어 10개, 문법 3~5개, 문장 6~10개, 퀴즈 10문제와 복습함을 제공합니다.",
        "theme_color": "#2563EB",
        "review_tag": "복습 (일본어)",
        "sub": "N5~N1 단어 · 문법 · 퀴즈",
    },
}

# 태국인용 한국어 학습 앱 Fluentia TH (/kr/, 예전 이름 Hanmal — 주소·localStorage 키는 그대로) — 템플릿(hanmal_template.html) + hanmal_levels.json
KR_CFG = {
    "lang": "th",
    "title": "Fluentia TH — เรียนภาษาเกาหลี",
    "short_name": "Fluentia TH",
    "manifest_name": "Fluentia TH",
    "manifest_desc": "แอปเรียนภาษาเกาหลีสำหรับคนไทย บทละ 10 คำ ไวยากรณ์ 3 ข้อ ประโยค 6 ประโยค และแบบทดสอบ 8 ข้อ",
    "theme_color": "#0D9488",
}

KR_IOS_SLUG = "th-ios"

# docs/th-ios/ (아이폰 Safari '홈 화면에 추가' 전용 PWA) 용 iOS 메타·Safe Area·안내 배너.
# docs/th/ 와 같은 hanmal 템플릿에서 만들되 iOS 전용 요소만 덧입힌다.
KR_IOS_PWA_STYLE = """  /* iOS Safe Area (노치·다이나믹 아일랜드 · 홈 인디케이터) — th-ios 전용 */
  .wrap {
    padding-top: max(14px, env(safe-area-inset-top));
    padding-bottom: calc(32px + env(safe-area-inset-bottom));
    padding-left: max(16px, env(safe-area-inset-left));
    padding-right: max(16px, env(safe-area-inset-right));
  }
  body.has-ios-install-banner .wrap { padding-bottom: calc(110px + env(safe-area-inset-bottom)); }
  /* 태국어 '홈 화면에 추가' 안내 배너 (iOS Safari 일반 브라우저에서만 표시) */
  .ios-install-banner {
    position: fixed; left: 12px; right: 12px; bottom: calc(12px + env(safe-area-inset-bottom));
    z-index: 9999; display: flex; align-items: center; gap: 10px;
    max-width: 656px; margin: 0 auto;
    padding: 12px 10px 12px 14px;
    border: 1.5px solid var(--kr); border-radius: 16px;
    background: var(--surface); color: var(--ink);
    box-shadow: 0 6px 24px rgba(0, 0, 0, 0.18);
  }
  .ios-install-banner .ib-text { flex: 1 1 auto; min-width: 0; font-size: 13.5px; font-weight: 700; line-height: 1.45; word-break: keep-all; }
  .ios-install-banner .ib-close {
    flex: 0 0 auto; width: 40px; height: 40px; border: none; border-radius: 999px;
    background: var(--surface-sub); color: var(--ink);
    font-family: inherit; font-size: 20px; font-weight: 800; line-height: 1;
    cursor: pointer; display: flex; align-items: center; justify-content: center;
  }
  .ios-install-banner .ib-close:active { filter: brightness(0.94); }
  .ios-install-banner .ib-close:focus-visible { outline: none; box-shadow: 0 0 0 3px var(--kr-soft); }
"""

KR_IOS_PWA_BLOCK = """<!-- PWA-INJECT-START -->
<link rel="manifest" href="./manifest.json">
<link rel="icon" type="image/png" sizes="192x192" href="../icons/icon-192.png">
<link rel="icon" type="image/png" sizes="512x512" href="../icons/icon-512.png">
<link rel="apple-touch-icon" href="../icons/icon-192.png">
<meta name="application-name" content="__APP_TITLE__">
<meta name="apple-mobile-web-app-capable" content="yes">
<meta name="apple-mobile-web-app-status-bar-style" content="default">
<meta name="apple-mobile-web-app-title" content="__APP_TITLE__">
<meta name="mobile-web-app-capable" content="yes">
<style>
__STYLE__</style>
__SW_JS__
__GA__<!-- PWA-INJECT-END -->
"""

KR_IOS_BANNER_HTML = """<script>
/* ---- iPhone '홈 화면에 추가' 안내 배너 (th-ios 전용) ----
   - iOS Safari 일반 브라우저(window.navigator.standalone !== true 이고 display-mode: standalone 도 아닐 때)에서만 표시
   - 홈 화면 앱 모드로 열면 숨김. 닫기(×) 누르면 localStorage 에 기억해 다시 뜨지 않음. ---- */
(function () {
  var DISMISS_KEY = 'fluentia_th_ios_install_banner_v1';
  function isStandalone() {
    try {
      if (window.navigator.standalone === true) return true;
      if (window.matchMedia && window.matchMedia('(display-mode: standalone)').matches) return true;
    } catch (e) {}
    return false;
  }
  function isIOS() {
    var ua = navigator.userAgent || '';
    if (/iPhone|iPad|iPod/i.test(ua)) return true;
    // iPadOS 13+ (Macintosh UA + 터치 맥)
    if (/Macintosh/i.test(ua) && (navigator.maxTouchPoints || 0) > 1) return true;
    return false;
  }
  function isDismissed() {
    try { return localStorage.getItem(DISMISS_KEY) === '1'; } catch (e) { return false; }
  }
  function showInstallBanner() {
    if (isStandalone() || isDismissed() || !isIOS()) return;
    if (document.getElementById('iosInstallBanner')) return;
    var bar = document.createElement('div');
    bar.id = 'iosInstallBanner';
    bar.className = 'ios-install-banner';
    bar.setAttribute('role', 'note');
    var text = document.createElement('span');
    text.className = 'ib-text';
    text.textContent = 'แตะปุ่มแชร์ (□↑) ด้านล่าง แล้วเลือก "เพิ่มไปยังหน้าจอโฮม" เพื่อใช้งานเหมือนแอป';
    var close = document.createElement('button');
    close.type = 'button';
    close.id = 'iosInstallBannerClose';
    close.className = 'ib-close';
    close.setAttribute('aria-label', 'ปิด');
    close.textContent = '×';
    close.addEventListener('click', function () {
      try { localStorage.setItem(DISMISS_KEY, '1'); } catch (e) {}
      document.body.classList.remove('has-ios-install-banner');
      if (bar.parentNode) bar.parentNode.removeChild(bar);
    });
    bar.appendChild(text);
    bar.appendChild(close);
    document.body.appendChild(bar);
    document.body.classList.add('has-ios-install-banner');
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', showInstallBanner);
  else showInstallBanner();
})();
</script>
"""


# docs/all-ios/ · docs/en-ios/ · docs/jp-ios/ (아이폰 Safari '홈 화면에 추가' 전용 PWA) 용
# iOS 메타·Safe Area·안내 배너. th-ios 와 같은 구성이되 색 변수는 EN·JP·통합 공용
# --accent/--accent-soft 를 쓰고, 배너 문구·닫기 기억 키는 앱별로 나눈다.
IOS_SLUGS = {"all": "all-ios", "en": "en-ios", "jp": "jp-ios"}

IOS_PWA_STYLE = """  /* iOS Safe Area (노치·다이나믹 아일랜드 · 홈 인디케이터) — *-ios 전용 */
  .wrap {
    padding-top: max(14px, env(safe-area-inset-top));
    padding-bottom: calc(32px + env(safe-area-inset-bottom));
    padding-left: max(16px, env(safe-area-inset-left));
    padding-right: max(16px, env(safe-area-inset-right));
  }
  body.has-ios-install-banner .wrap { padding-bottom: calc(110px + env(safe-area-inset-bottom)); }
  /* '홈 화면에 추가' 안내 배너 (iOS Safari 일반 브라우저에서만 표시) */
  .ios-install-banner {
    position: fixed; left: 12px; right: 12px; bottom: calc(12px + env(safe-area-inset-bottom));
    z-index: 9999; display: flex; align-items: center; gap: 10px;
    max-width: 656px; margin: 0 auto;
    padding: 12px 10px 12px 14px;
    border: 1.5px solid var(--accent); border-radius: 16px;
    background: var(--surface); color: var(--ink);
    box-shadow: 0 6px 24px rgba(0, 0, 0, 0.18);
  }
  .ios-install-banner .ib-text { flex: 1 1 auto; min-width: 0; font-size: 13.5px; font-weight: 700; line-height: 1.45; word-break: keep-all; }
  .ios-install-banner .ib-close {
    flex: 0 0 auto; width: 40px; height: 40px; border: none; border-radius: 999px;
    background: var(--surface-sub); color: var(--ink);
    font-family: inherit; font-size: 20px; font-weight: 800; line-height: 1;
    cursor: pointer; display: flex; align-items: center; justify-content: center;
  }
  .ios-install-banner .ib-close:active { filter: brightness(0.94); }
  .ios-install-banner .ib-close:focus-visible { outline: none; box-shadow: 0 0 0 3px var(--accent-soft); }
"""

IOS_PWA_BLOCK = """<!-- PWA-INJECT-START -->
<link rel="manifest" href="./manifest.json">
<link rel="icon" type="image/png" sizes="192x192" href="../icons/icon-192.png">
<link rel="icon" type="image/png" sizes="512x512" href="../icons/icon-512.png">
<link rel="apple-touch-icon" sizes="180x180" href="../icons/apple-touch-icon.png">
<meta name="application-name" content="__APP_TITLE__">
<meta name="apple-mobile-web-app-capable" content="yes">
<meta name="apple-mobile-web-app-status-bar-style" content="default">
<meta name="apple-mobile-web-app-title" content="__APP_TITLE__">
<meta name="mobile-web-app-capable" content="yes">
<style>
__STYLE__</style>
__SW_JS__
__GA__<!-- PWA-INJECT-END -->
"""

IOS_BANNER_HTML = """<script>
/* ---- iPhone '홈 화면에 추가' 안내 배너 (__SLUG__ 전용) ----
   - iOS Safari 일반 브라우저(window.navigator.standalone !== true 이고 display-mode: standalone 도 아닐 때)에서만 표시
   - 홈 화면 앱 모드로 열면 숨김. 닫기(×) 누르면 localStorage 에 기억해 다시 뜨지 않음. ---- */
(function () {
  var DISMISS_KEY = 'fluentia___SLUG_KEY___ios_install_banner_v1';
  function isStandalone() {
    try {
      if (window.navigator.standalone === true) return true;
      if (window.matchMedia && window.matchMedia('(display-mode: standalone)').matches) return true;
    } catch (e) {}
    return false;
  }
  function isIOS() {
    var ua = navigator.userAgent || '';
    if (/iPhone|iPad|iPod/i.test(ua)) return true;
    // iPadOS 13+ (Macintosh UA + 터치 맥)
    if (/Macintosh/i.test(ua) && (navigator.maxTouchPoints || 0) > 1) return true;
    return false;
  }
  function isDismissed() {
    try { return localStorage.getItem(DISMISS_KEY) === '1'; } catch (e) { return false; }
  }
  function showInstallBanner() {
    if (isStandalone() || isDismissed() || !isIOS()) return;
    if (document.getElementById('iosInstallBanner')) return;
    var bar = document.createElement('div');
    bar.id = 'iosInstallBanner';
    bar.className = 'ios-install-banner';
    bar.setAttribute('role', 'note');
    var text = document.createElement('span');
    text.className = 'ib-text';
    text.textContent = '아래 공유 버튼(□↑)을 누르고 "홈 화면에 추가"를 선택하면 앱처럼 쓸 수 있어요';
    var close = document.createElement('button');
    close.type = 'button';
    close.id = 'iosInstallBannerClose';
    close.className = 'ib-close';
    close.setAttribute('aria-label', '닫기');
    close.textContent = '×';
    close.addEventListener('click', function () {
      try { localStorage.setItem(DISMISS_KEY, '1'); } catch (e) {}
      document.body.classList.remove('has-ios-install-banner');
      if (bar.parentNode) bar.parentNode.removeChild(bar);
    });
    bar.appendChild(text);
    bar.appendChild(close);
    document.body.appendChild(bar);
    document.body.classList.add('has-ios-install-banner');
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', showInstallBanner);
  else showInstallBanner();
})();
</script>
"""


INJECT_RE = re.compile(r"<!-- PWA-INJECT-START -->.*?<!-- PWA-INJECT-END -->\n?", re.S)
# 피클 미니앱 원본에만 들어 있는 인라인 뱅크 데이터 블록(오프라인용). docs 배포본에서는 걷어내고
# 같은 내용을 docs/fluentia_jp_banks.json · docs/fluentia_en_banks.json 에서 fetch 한다.
BANKS_INLINE_RE = re.compile(r"<!-- FLUENTIA-BANKS-INLINE-START -->.*?<!-- FLUENTIA-BANKS-INLINE-END -->\n?", re.S)

# ---- 링크 미리보기(Open Graph / Twitter Card) 메타 ------------------------------------------
# 카카오톡·디스코드·커뮤니티에 공유할 때 docs/assets/og-{jp,en,all}.png (1200×630) 가 뜨게 한다.
# docs/jp · en · all 과 대응 *-ios 페이지에만 넣는다. (/th · th-ios 에는 넣지 않는다)
OG_META_RE = re.compile(r"<!-- OG-META-START -->.*?<!-- OG-META-END -->\n?", re.S)
OG_SITE_URL = "https://byultaeng.github.io/Apuri"
OG_SITE_NAME = "Fluentia"
OG_IMAGE_VERSION = "1"
OG_META = {
    "jp": {
        "title": "Fluentia JP — 무료 일본어 학습 앱",
        "description": "매일 업데이트되는 NHK 뉴스 청해 · JLPT N5~N1. 후리가나 토글, 배속 조절, 스크립트 숨김을 지원하는 무료 웹 & 안드로이드 APK.",
        "image": "og-jp.png",
        "image_alt": "Fluentia JP — 매일 업데이트되는 NHK 뉴스 청해 · JLPT N5~N1",
    },
    "en": {
        "title": "Fluentia EN — 무료 영어 학습 앱",
        "description": "매일 업데이트되는 BBC 뉴스 리스닝 · 5단계 레벨(왕초보~고급). 배속 조절, 스크립트 숨김을 지원하는 무료 웹 & 안드로이드 APK.",
        "image": "og-en.png",
        "image_alt": "Fluentia EN — 매일 업데이트되는 BBC 뉴스 리스닝 · 5단계 레벨",
    },
    "all": {
        "title": "Fluentia — 무료 영어·일본어 학습 앱",
        "description": "영어 · 일본어 매일 뉴스 듣기 & 단어·문법 복습. 실제 음성 재생, 무료 웹앱과 안드로이드 APK.",
        "image": "og-all.png",
        "image_alt": "Fluentia — 영어 · 일본어 매일 뉴스 듣기 & 단어·문법 복습",
    },
}
OG_SLUG_TO_KEY = {
    "jp": "jp", "jp-ios": "jp",
    "en": "en", "en-ios": "en",
    "all": "all", "all-ios": "all",
}


def og_meta_block(slug, page_url=None):
    """og:* · twitter:* 메타 태그 블록. slug 는 jp/en/all 또는 jp-ios/en-ios/all-ios.
    page_url 을 주면 og:url 만 그 주소로 바꾼다(루트 /Apuri/ 는 OG-META 의 jp 문구·이미지를 그대로 쓴다)."""
    key = OG_SLUG_TO_KEY[slug]
    meta = OG_META[key]
    if page_url is None:
        page_url = "%s/%s/" % (OG_SITE_URL, slug)
    image_url = "%s/assets/%s?v=%s" % (OG_SITE_URL, meta["image"], OG_IMAGE_VERSION)
    e = lambda v: html.escape(v, quote=True)
    lines = [
        "<!-- OG-META-START -->",
        '<meta property="og:type" content="website">',
        '<meta property="og:site_name" content="%s">' % OG_SITE_NAME,
        '<meta property="og:locale" content="ko_KR">',
        '<meta property="og:title" content="%s">' % e(meta["title"]),
        '<meta property="og:description" content="%s">' % e(meta["description"]),
        '<meta property="og:url" content="%s">' % e(page_url),
        '<meta property="og:image" content="%s">' % e(image_url),
        '<meta property="og:image:width" content="1200">',
        '<meta property="og:image:height" content="630">',
        '<meta property="og:image:type" content="image/png">',
        '<meta property="og:image:alt" content="%s">' % e(meta["image_alt"]),
        '<meta name="twitter:card" content="summary_large_image">',
        '<meta name="twitter:title" content="%s">' % e(meta["title"]),
        '<meta name="twitter:description" content="%s">' % e(meta["description"]),
        '<meta name="twitter:image" content="%s">' % e(image_url),
        '<meta name="twitter:image:alt" content="%s">' % e(meta["image_alt"]),
        "<!-- OG-META-END -->",
    ]
    return "\n".join(lines) + "\n"


def source_hash():
    """원본 mini-app 콘텐츠(HTML + 오디오)와 Fluentia JP 급수 데이터·오디오의 지문."""
    h = hashlib.sha256()
    with open(SRC_HTML, "rb") as f:
        h.update(f.read())
    h.update(b"\0audio\0")
    names = sorted(n for n in os.listdir(SRC_AUDIO) if n.lower().endswith(".mp3"))
    for name in names:
        p = os.path.join(SRC_AUDIO, name)
        with open(p, "rb") as f:
            h.update(name.encode("utf-8"))
            h.update(b":")
            h.update(hashlib.sha256(f.read()).digest())
    h.update(b"\0fluentia_jp\0")
    if os.path.isfile(FLUENTIA_JP_JSON):
        with open(FLUENTIA_JP_JSON, "rb") as f:
            h.update(f.read())
    knames = []
    if os.path.isdir(FLUENTIA_JP_AUDIO_SRC):
        knames = sorted(n for n in os.listdir(FLUENTIA_JP_AUDIO_SRC) if n.lower().endswith(".mp3"))
        for name in knames:
            p = os.path.join(FLUENTIA_JP_AUDIO_SRC, name)
            with open(p, "rb") as f:
                h.update(name.encode("utf-8"))
                h.update(b":")
                h.update(hashlib.sha256(f.read()).digest())
    h.update(b"\0hanmal\0")
    if os.path.isfile(HANMAL_TEMPLATE):
        with open(HANMAL_TEMPLATE, "rb") as f:
            h.update(f.read())
    if os.path.isfile(HANMAL_JSON):
        with open(HANMAL_JSON, "rb") as f:
            h.update(f.read())
    hnames = []
    if os.path.isdir(HANMAL_AUDIO_SRC):
        hnames = sorted(n for n in os.listdir(HANMAL_AUDIO_SRC) if n.lower().endswith(".mp3"))
        for name in hnames:
            p = os.path.join(HANMAL_AUDIO_SRC, name)
            with open(p, "rb") as f:
                h.update(name.encode("utf-8"))
                h.update(b":")
                h.update(hashlib.sha256(f.read()).digest())
    h.update(b"\0d10\0")
    d10names = []
    if os.path.isdir(D10_AUDIO_SRC):
        d10names = sorted(n for n in os.listdir(D10_AUDIO_SRC) if n.lower().endswith(".mp3"))
        for name in d10names:
            p = os.path.join(D10_AUDIO_SRC, name)
            with open(p, "rb") as f:
                h.update(name.encode("utf-8"))
                h.update(b":")
                h.update(hashlib.sha256(f.read()).digest())
    if os.path.isfile(D10_CLIPS_JSON):
        with open(D10_CLIPS_JSON, "rb") as f:
            h.update(b"clips:")
            h.update(f.read())
    # 뱅크 JSON(검수 완료 데이터)도 지문에 넣어, 데이터가 바뀌면 배포 버전이 올라가게 한다.
    h.update(b"\0banks\0")
    for name in ("fluentia_jp_banks.json", "fluentia_en_banks.json"):
        p = os.path.join(DOCS, name)
        if os.path.isfile(p):
            with open(p, "rb") as f:
                h.update(name.encode("utf-8"))
                h.update(b":")
                h.update(hashlib.sha256(f.read()).digest())
    h.update(b"\0jpnews\0")
    jpnews_names = []
    if os.path.isfile(NEWS_JSON):
        with open(NEWS_JSON, "rb") as f:
            h.update(f.read())
    if os.path.isdir(NEWS_AUDIO_SRC):
        jpnews_names = sorted(n for n in os.listdir(NEWS_AUDIO_SRC) if n.lower().endswith(".mp3"))
        for name in jpnews_names:
            p = os.path.join(NEWS_AUDIO_SRC, name)
            with open(p, "rb") as f:
                h.update(name.encode("utf-8"))
                h.update(b":")
                h.update(hashlib.sha256(f.read()).digest())
    if os.path.isfile(NEWS_CLIPS_JSON):
        with open(NEWS_CLIPS_JSON, "rb") as f:
            h.update(b"clips:")
            h.update(f.read())
    h.update(b"\0ennews\0")
    ennews_names = []
    if os.path.isfile(EN_NEWS_JSON):
        with open(EN_NEWS_JSON, "rb") as f:
            h.update(f.read())
    if os.path.isdir(EN_NEWS_AUDIO_SRC):
        ennews_names = sorted(n for n in os.listdir(EN_NEWS_AUDIO_SRC) if n.lower().endswith(".mp3"))
        for name in ennews_names:
            p = os.path.join(EN_NEWS_AUDIO_SRC, name)
            with open(p, "rb") as f:
                h.update(name.encode("utf-8"))
                h.update(b":")
                h.update(hashlib.sha256(f.read()).digest())
    if os.path.isfile(EN_NEWS_CLIPS_JSON):
        with open(EN_NEWS_CLIPS_JSON, "rb") as f:
            h.update(b"clips:")
            h.update(f.read())
    h.update(b"\0d11\0")
    d11names = []
    if os.path.isfile(DAY11_JSON):
        with open(DAY11_JSON, "rb") as f:
            h.update(f.read())
    if os.path.isdir(D11_AUDIO_SRC):
        d11names = sorted(n for n in os.listdir(D11_AUDIO_SRC) if n.lower().endswith(".mp3"))
        for name in d11names:
            p = os.path.join(D11_AUDIO_SRC, name)
            with open(p, "rb") as f:
                h.update(name.encode("utf-8"))
                h.update(b":")
                h.update(hashlib.sha256(f.read()).digest())
    if os.path.isfile(D11_CLIPS_JSON):
        with open(D11_CLIPS_JSON, "rb") as f:
            h.update(b"clips:")
            h.update(f.read())
    h.update(b"\0d12\0")
    d12names = []
    if os.path.isfile(DAY12_JSON):
        with open(DAY12_JSON, "rb") as f:
            h.update(f.read())
    if os.path.isdir(D12_AUDIO_SRC):
        d12names = sorted(n for n in os.listdir(D12_AUDIO_SRC) if n.lower().endswith(".mp3"))
        for name in d12names:
            p = os.path.join(D12_AUDIO_SRC, name)
            with open(p, "rb") as f:
                h.update(name.encode("utf-8"))
                h.update(b":")
                h.update(hashlib.sha256(f.read()).digest())
    if os.path.isfile(D12_CLIPS_JSON):
        with open(D12_CLIPS_JSON, "rb") as f:
            h.update(b"clips:")
            h.update(f.read())
    h.update(b"\0d13\0")
    d13names = []
    if os.path.isfile(DAY13_JSON):
        with open(DAY13_JSON, "rb") as f:
            h.update(f.read())
    if os.path.isdir(D13_AUDIO_SRC):
        d13names = sorted(n for n in os.listdir(D13_AUDIO_SRC) if n.lower().endswith(".mp3"))
        for name in d13names:
            p = os.path.join(D13_AUDIO_SRC, name)
            with open(p, "rb") as f:
                h.update(name.encode("utf-8"))
                h.update(b":")
                h.update(hashlib.sha256(f.read()).digest())
    if os.path.isfile(D13_CLIPS_JSON):
        with open(D13_CLIPS_JSON, "rb") as f:
            h.update(b"clips:")
            h.update(f.read())
    h.update(b"\0d14\0")
    d14names = []
    if os.path.isfile(DAY14_JSON):
        with open(DAY14_JSON, "rb") as f:
            h.update(f.read())
    if os.path.isdir(D14_AUDIO_SRC):
        d14names = sorted(n for n in os.listdir(D14_AUDIO_SRC) if n.lower().endswith(".mp3"))
        for name in d14names:
            p = os.path.join(D14_AUDIO_SRC, name)
            with open(p, "rb") as f:
                h.update(name.encode("utf-8"))
                h.update(b":")
                h.update(hashlib.sha256(f.read()).digest())
    if os.path.isfile(D14_CLIPS_JSON):
        with open(D14_CLIPS_JSON, "rb") as f:
            h.update(b"clips:")
            h.update(f.read())
    h.update(b"\0quizfix\0")
    quizfixnames = []
    if os.path.isdir(QUIZFIX_AUDIO_SRC):
        quizfixnames = sorted(n for n in os.listdir(QUIZFIX_AUDIO_SRC) if n.lower().endswith(".mp3"))
        for name in quizfixnames:
            p = os.path.join(QUIZFIX_AUDIO_SRC, name)
            with open(p, "rb") as f:
                h.update(name.encode("utf-8"))
                h.update(b":")
                h.update(hashlib.sha256(f.read()).digest())
    if os.path.isfile(QUIZFIX_CLIPS_JSON):
        with open(QUIZFIX_CLIPS_JSON, "rb") as f:
            h.update(b"clips:")
            h.update(f.read())
    h.update(b"\0v45\0")
    v45names = []
    if os.path.isdir(V45_AUDIO_SRC):
        v45names = sorted(n for n in os.listdir(V45_AUDIO_SRC) if n.lower().endswith(".mp3"))
        for name in v45names:
            p = os.path.join(V45_AUDIO_SRC, name)
            with open(p, "rb") as f:
                h.update(name.encode("utf-8"))
                h.update(b":")
                h.update(hashlib.sha256(f.read()).digest())
    if os.path.isfile(V45_CLIPS_JSON):
        with open(V45_CLIPS_JSON, "rb") as f:
            h.update(b"clips:")
            h.update(f.read())
    return h.hexdigest(), names, knames, hnames, d10names, jpnews_names, ennews_names, d11names, quizfixnames, d12names, v45names, d13names, d14names


_NEWS_MOD = None


def _jp_news_module():
    """scripts/jp_news_inject.py 모듈 (뉴스 탭 CSS·HTML·JS·AUDIO_CLIPS 주입)."""
    global _NEWS_MOD
    if _NEWS_MOD is None:
        import importlib.util
        path = os.path.join(ROOT, "scripts", "jp_news_inject.py")
        spec = importlib.util.spec_from_file_location("jp_news_inject", path)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        _NEWS_MOD = mod
    return _NEWS_MOD


def apply_jp_news_html(s, mode, audio_prefix):
    """v35: 📰 뉴스 탭(CSS·HTML·JS·AUDIO_CLIPS)을 생성물 HTML 에 주입한다."""
    if not os.path.isfile(NEWS_JSON) or not os.path.isfile(NEWS_CLIPS_JSON):
        raise RuntimeError("뉴스 데이터(jp_news.json / jp_news_audio/jp_news_clips.json)가 없습니다")
    mod = _jp_news_module()
    news = mod.load_news(ROOT)
    clips = mod.load_news_clips(ROOT)
    return mod.apply_jp_news(s, news, clips, mode, audio_prefix)


_EN_NEWS_MOD = None


def _en_news_module():
    """scripts/en_news_inject.py 모듈 (영어·통합 뉴스 탭 CSS·HTML·JS·AUDIO_CLIPS 주입)."""
    global _EN_NEWS_MOD
    if _EN_NEWS_MOD is None:
        import importlib.util
        path = os.path.join(ROOT, "scripts", "en_news_inject.py")
        spec = importlib.util.spec_from_file_location("en_news_inject", path)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        _EN_NEWS_MOD = mod
    return _EN_NEWS_MOD


def apply_en_news_html(s, mode, audio_prefix):
    """v37: 📰 뉴스 탭을 주입한다. mode 'en' → 영어 전용, 'all' → 통합(JP·EN 공용)."""
    if not os.path.isfile(EN_NEWS_JSON) or not os.path.isfile(EN_NEWS_CLIPS_JSON):
        raise RuntimeError("영어 뉴스 데이터(en_news.json / en_news_audio/en_news_clips.json)가 없습니다")
    mod = _en_news_module()
    en_news = mod.load_news(ROOT)
    en_clips = mod.load_news_clips(ROOT)
    if mode == "all":
        jp_mod = _jp_news_module()
        if not os.path.isfile(NEWS_JSON) or not os.path.isfile(NEWS_CLIPS_JSON):
            raise RuntimeError("뉴스 데이터(jp_news.json / jp_news_audio/jp_news_clips.json)가 없습니다")
        jp_news = jp_mod.load_news(ROOT)
        jp_clips = jp_mod.load_news_clips(ROOT)
        return mod.apply_news_all(s, jp_news, jp_clips, en_news, en_clips, audio_prefix)
    return mod.apply_en_news(s, en_news, en_clips, mode, audio_prefix)


TAB_REORDER_ORDER = ["words", "study", "quiz", "record", "index"]


def reorder_tabs_news_last(s):
    """v37: 하단 탭 바 DOM 순서를 단어·문법·퀴즈·복습·목록 으로 맞춘다(뉴스는 뒤에서 복습 다음에 끼움).

    모든 하위 앱(EN·JP·ALL·TH)이 '목록'을 맨 오른쪽에 두도록 순서를 통일한다.
    탭 id·클릭 이벤트·마지막 탭 복원은 그대로 두고 DOM 순서만 바꾼다.
    """
    m = re.search(r'(  <div class="tabs[^"]*">\n)((?:    <button class="tab-btn[^\n]*data-tab="[a-z]+"[^\n]*\n)+)(  </div>\n)', s)
    if not m:
        raise RuntimeError("탭 바 재정렬 실패: 탭 블록을 찾지 못했습니다")
    lines = m.group(2).rstrip("\n").split("\n")
    by_tab = {}
    for ln in lines:
        mm = re.search(r'data-tab="([a-z]+)"', ln)
        if mm:
            by_tab[mm.group(1)] = ln
    if set(by_tab) != set(TAB_REORDER_ORDER):
        raise RuntimeError("탭 바 재정렬 실패: 예상과 다른 탭 구성 %s" % sorted(by_tab))
    new_block = m.group(1) + "\n".join(by_tab[t] for t in TAB_REORDER_ORDER) + "\n" + m.group(3)
    return s[:m.start()] + new_block + s[m.end():]


HUB_TEMPLATE = """<!DOCTYPE html>
<html lang="ko" data-wide>
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0, viewport-fit=cover">
<meta name="theme-color" content="#2563EB">
<title>Fluentia — 언어 학습</title>
<link rel="manifest" href="./manifest.json">
<link rel="icon" type="image/png" sizes="192x192" href="./icons/icon-192.png">
<link rel="icon" type="image/png" sizes="512x512" href="./icons/icon-512.png">
<link rel="apple-touch-icon" sizes="180x180" href="./icons/apple-touch-icon.png">
<meta name="application-name" content="Fluentia">
<meta name="apple-mobile-web-app-title" content="Fluentia">
<meta name="mobile-web-app-capable" content="yes">
<meta name="description" content="Day 1~9 · 매일 오전 6시에 새 Day가 추가되는 언어 학습 앱 Fluentia. 영어 Fluentia EN과 일본어 Fluentia JP를 웹에서 바로 열거나 안드로이드 APK로 내려받으세요.">
__SW_WATCH__
__GA__
<style>
  :root {
    --bg: #F6F4EE;
    --surface: #FFFFFF;
    --surface-sub: #EFECE3;
    --ink: #1B1A17;
    --ink-muted: #6B675E;
    --line: #E2DDD2;
    --en: #2563EB;
    --en-soft: #DBEAFE;
    --en-ink: #1E40AF;
    --jp: #2563EB;
    --jp-soft: #DBEAFE;
    --jp-ink: #1E40AF;
    --th: #0D9488;
    --th-soft: #CCFBF1;
    --shadow: 0 2px 10px rgba(27, 26, 23, 0.06);
  }
  @media (prefers-color-scheme: dark) {
    :root {
      --bg: #121418;
      --surface: #1B1E24;
      --surface-sub: #252932;
      --ink: #F2F3F5;
      --ink-muted: #9CA3AF;
      --line: #2E333E;
      --en: #60A5FA;
      --en-soft: #1E3A5F;
      --en-ink: #BFDBFE;
      --jp: #60A5FA;
      --jp-soft: #1E3A5F;
      --jp-ink: #BFDBFE;
      --th: #2DD4BF;
      --th-soft: #134E4A;
      --shadow: 0 2px 12px rgba(0, 0, 0, 0.3);
    }
  }
  * { box-sizing: border-box; -webkit-tap-highlight-color: transparent; }
  html, body {
    margin: 0; padding: 0;
    background: var(--bg); color: var(--ink);
    font-family: 'Pretendard', -apple-system, BlinkMacSystemFont, 'Apple SD Gothic Neo', sans-serif;
    line-height: 1.5; overflow-x: hidden;
  }
  .wrap {
    max-width: 760px; margin: 0 auto;
    padding: 22px 16px calc(32px + env(safe-area-inset-bottom));
  }
  .hero {
    display: flex; align-items: center; gap: 14px; margin: 6px 2px 20px;
  }
  .logo {
    width: 58px; height: 58px; border-radius: 16px; box-shadow: var(--shadow); flex: 0 0 auto;
  }
  .hero h1 { margin: 0; font-size: 26px; font-weight: 800; letter-spacing: -0.3px; }
  .hero p { margin: 2px 0 0; font-size: 13.5px; color: var(--ink-muted); }
  .cards {
    display: grid; grid-template-columns: 1fr; gap: 14px; margin-bottom: 22px;
  }
  @media (min-width: 620px) { .cards { grid-template-columns: 1fr 1fr; } }
  .card {
    display: flex; flex-direction: column; gap: 8px;
    background: var(--surface); border: 1.5px solid var(--line); border-radius: 18px;
    padding: 18px 18px 16px; box-shadow: var(--shadow);
  }
  .card-en:hover { border-color: var(--en); }
  .card-jp:hover { border-color: var(--jp); }
  .badge {
    align-self: flex-start; font-size: 11px; font-weight: 800; letter-spacing: 0.6px;
    padding: 4px 9px; border-radius: 999px;
  }
  .card-en .badge { background: var(--en-soft); color: var(--en-ink); }
  .card-jp .badge { background: var(--jp-soft); color: var(--jp-ink); }
  .card h2 { margin: 2px 0 0; font-size: 21px; font-weight: 800; }
  .card .desc { margin: 0; font-size: 13.5px; color: var(--ink-muted); }
  .feats { display: flex; flex-wrap: wrap; gap: 6px; margin: 4px 0 0; padding: 0; list-style: none; }
  .feats li {
    font-size: 11.5px; font-weight: 700; padding: 4px 8px; border-radius: 9px;
    background: var(--surface-sub); color: var(--ink-muted);
  }
  .actions { display: flex; flex-direction: column; gap: 8px; margin-top: 8px; }
  @media (min-width: 420px) { .actions { flex-direction: row; } }
  .action {
    flex: 1 1 0; display: flex; align-items: center; justify-content: center; gap: 4px;
    min-height: 44px; padding: 8px 12px; border-radius: 12px;
    border: 1.5px solid var(--line); background: var(--bg); color: var(--ink);
    font-size: 14px; font-weight: 800; text-decoration: none; text-align: center;
  }
  .action:active { background: var(--surface-sub); }
  .card-en .action.primary { background: var(--en-soft); border-color: var(--en); color: var(--en-ink); }
  .card-jp .action.primary { background: var(--jp-soft); border-color: var(--jp); color: var(--jp-ink); }
  .action:focus-visible { outline: none; box-shadow: 0 0 0 3px var(--en-soft); }
  .apk {
    background: var(--surface); border: 1.5px solid var(--line); border-radius: 18px;
    padding: 16px 16px 14px; box-shadow: var(--shadow);
  }
  .apk h3 { margin: 0 0 4px; font-size: 16px; font-weight: 800; }
  .apk > p { margin: 0 0 12px; font-size: 12.5px; color: var(--ink-muted); }
  .dl-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 8px; }
  .dl-grid a {
    display: flex; flex-direction: column; gap: 1px;
    border: 1.5px solid var(--line); border-radius: 13px; padding: 10px 12px;
    color: var(--ink); text-decoration: none; background: var(--bg);
  }
  .dl-grid a:active { background: var(--surface-sub); }
  .dl-grid b { font-size: 13.5px; font-weight: 800; }
  .dl-grid span { font-size: 11.5px; color: var(--ink-muted); }
  footer { margin-top: 18px; text-align: center; font-size: 11.5px; color: var(--ink-muted); }
</style>
</head>
<body>
<main class="wrap">
  <header class="hero">
    <img class="logo" src="./icons/icon-192.png" alt="Fluentia" width="58" height="58">
    <div>
      <h1>Fluentia</h1>
      <p>Day 1~9 · 매일 오전 6시, 새로운 Day가 추가되는 언어 학습 앱</p>
    </div>
  </header>

  <section class="cards" aria-label="언어 선택">
    <div class="card card-en">
      <span class="badge">ENGLISH</span>
      <h2>Fluentia EN</h2>
      <p class="desc">영어 전용 학습 앱. 왕초보~고급 5단계 · Day 1~9에서 단어·문법·문장·퀴즈로 공부하고, '다시 보기' 단어만 모아 푸는 퀴즈로 복습해요.</p>
      <ul class="feats"><li>단어 10</li><li>문법 3~5</li><li>문장 6~10</li><li>퀴즈 10</li><li>복습함</li><li>다시 보기 퀴즈</li></ul>
      <div class="actions">
        <a class="action primary" href="./en/" data-ga-kind="app" data-ga-app="en">웹에서 바로 열기 →</a>
        <a class="action" href="https://github.com/byultaeng/Apuri/releases/latest/download/Fluentia-EN.apk" data-ga-kind="apk" data-ga-app="en">📱 APK 내려받기</a>
      </div>
    </div>
    <div class="card card-jp">
      <span class="badge">日本語 · JLPT N5~N1</span>
      <h2>Fluentia JP</h2>
      <p class="desc">일본어 전용 학습 앱. N5·N4·N3·N2·N1 급수별 Day 1~9에서 단어·문법·문장·퀴즈로 공부하고, '다시 보기' 단어만 모아 푸는 퀴즈로 복습해요.</p>
      <ul class="feats"><li>N5~N1 급수</li><li>단어 10</li><li>문법 3~5</li><li>문장 6~10</li><li>퀴즈 10</li><li>복습함</li><li>다시 보기 퀴즈</li></ul>
      <div class="actions">
        <a class="action primary" href="./jp/" data-ga-kind="app" data-ga-app="jp">웹에서 바로 열기 →</a>
        <a class="action" href="https://github.com/byultaeng/Apuri/releases/latest/download/Fluentia-JP.apk" data-ga-kind="apk" data-ga-app="jp">📱 APK 내려받기</a>
      </div>
    </div>
  </section>

  <section class="apk" aria-label="안드로이드 앱 다운로드">
    <h3>📱 안드로이드 앱 (APK) 4종</h3>
    <p>앱을 열면 최신 웹앱을 실시간으로 불러옵니다. 인터넷 연결이 필요합니다.</p>
    <div class="dl-grid">
      <a href="https://github.com/byultaeng/Apuri/releases/latest/download/Fluentia.apk" data-ga-kind="apk" data-ga-app="all"><b>Fluentia</b><span>영어·일본어 통합</span></a>
      <a href="https://github.com/byultaeng/Apuri/releases/latest/download/Fluentia-EN.apk" data-ga-kind="apk" data-ga-app="en"><b>Fluentia EN</b><span>영어 전용</span></a>
      <a href="https://github.com/byultaeng/Apuri/releases/latest/download/Fluentia-JP.apk" data-ga-kind="apk" data-ga-app="jp"><b>Fluentia JP</b><span>일본어 전용 (N5~N1)</span></a>
      <a href="https://github.com/byultaeng/Apuri/releases/latest/download/Fluentia-TH.apk" data-ga-kind="apk" data-ga-app="th"><b>Fluentia TH</b><span>태국인용 한국어 학습</span></a>
    </div>
  </section>

  <footer>학습 기록은 이 기기에만 저장됩니다.</footer>
</main>
<script>
  /* 허브 클릭 GA4 이벤트: 웹 열기 = hub_app_open, APK 내려받기 = hub_apk_click (app만 전송, gtag 미로드 시 무시) */
  (function () {
    function hubGa(name, app) {
      try {
        if (typeof gtag !== 'function') return;
        gtag('event', name, { app: app || '' });
      } catch (e) {}
    }
    var links = document.querySelectorAll('[data-ga-kind]');
    for (var i = 0; i < links.length; i++) {
      (function (el) {
        el.addEventListener('click', function () {
          var kind = el.getAttribute('data-ga-kind');
          var app = el.getAttribute('data-ga-app') || '';
          if (kind === 'apk') hubGa('hub_apk_click', app);
          else if (kind === 'app') hubGa('hub_app_open', app);
        });
      })(links[i]);
    }
  })();
</script>
</body>
</html>"""



# ---- 설정창 + 공지사항 (원본 mini-apps/lang-study 에 역반영된 설정창을 생성물에 맞춰 준다) ----
# 공지 데이터는 docs/notices.json 한 파일. 작성 권한은 저장소 쓰기 권한자(라스·피스·뮤즈)로 통제되며,
# 앱 안에는 입력칸을 두지 않는다(정적 페이지에서는 작성자 인증이 불가능하기 때문).
# 운영자는 notices.json 의 notices 배열에 {id, date, title, body, audience?, pinned?} (작성자는 표시하지 않음) 를 추가해 커밋한다.
# audience 를 생략하면 전 앱, "en"/"jp"/"th"/"all" 이면 해당 앱에만 표시된다.
# pinned: true 인 공지는 날짜와 관계없이 맨 위에 고정되고, 나머지는 최신순(날짜 내림차순)으로 그 아래에 쌓인다.
# 원본에는 설정창이 __NOTICES_URL__·__APP_KEY__ 자리표시자와 함께 들어 있고, 여기서 대상별 값만 치환한다.
# 설정창이 없는 템플릿(hanmal_template.html)에는 아래 상수로 그대로 주입한다.
SETTINGS_CSS = """  /* 설정창 + 공지사항 */
  .settings-btn { flex: 0 0 auto; width: 44px; height: 44px; border-radius: 999px; border: 1.5px solid var(--line);
    background: var(--surface); color: var(--ink); font-size: 20px; cursor: pointer; }
  .settings-btn:focus-visible { outline: none; box-shadow: 0 0 0 3px var(--accent-soft); }
  .settings-overlay { position: fixed; inset: 0; z-index: 10000; background: rgba(0,0,0,.45);
    display: flex; align-items: flex-end; justify-content: center; }
  .settings-overlay.hidden { display: none; }
  .settings-sheet { width: 100%; max-width: 560px; max-height: 88vh; overflow-y: auto;
    background: var(--surface); color: var(--ink); border-radius: 20px 20px 0 0;
    padding: 18px 18px calc(18px + env(safe-area-inset-bottom)); }
  @media (min-width: 620px) { .settings-overlay { align-items: center; } .settings-sheet { border-radius: 20px; } }
  .settings-head { display: flex; align-items: center; justify-content: space-between; margin-bottom: 6px; }
  .settings-head h2 { margin: 0; font-size: 19px; font-weight: 800; }
  .settings-close { width: 40px; height: 40px; border: none; border-radius: 999px; background: var(--surface-sub);
    color: var(--ink); font-size: 20px; font-weight: 800; cursor: pointer; }
  .settings-sec { padding: 12px 0; border-top: 1px solid var(--line); }
  .settings-sec h3 { margin: 0 0 8px; font-size: 14px; font-weight: 800; }
  .settings-sec p { margin: 0; font-size: 12.5px; color: var(--ink-muted); }
  .settings-row { display: flex; gap: 8px; flex-wrap: wrap; }
  .settings-opt { min-height: 44px; padding: 0 16px; border-radius: 12px; border: 1.5px solid var(--line);
    background: var(--surface); color: var(--ink-muted); font-family: inherit; font-size: 14px; font-weight: 800; cursor: pointer; }
  .settings-opt.active { border-color: var(--accent); background: var(--accent-soft); color: var(--accent); }
  .settings-danger { min-height: 44px; padding: 0 16px; border-radius: 12px; border: 1.5px solid var(--line);
    background: var(--surface); color: #DC2626; font-family: inherit; font-size: 14px; font-weight: 800; cursor: pointer; }
  .settings-danger.armed { border-color: var(--bad); box-shadow: 0 0 0 2px var(--bad); }
  .notice-item { padding: 10px 0; border-top: 1px dashed var(--line); }
  .notice-item:first-child { border-top: none; padding-top: 0; }
  .notice-meta { font-size: 11.5px; color: var(--ink-muted); font-weight: 700; }
  .notice-title { margin: 2px 0 4px; font-size: 14.5px; font-weight: 800; }
  .notice-body { margin: 0; font-size: 13.5px; line-height: 1.55; white-space: pre-wrap; word-break: break-word; }
  .notice-tabs { display: flex; gap: 6px; margin-bottom: 8px; }
  .notice-tab { flex: 1 1 0; min-height: 38px; padding: 0 12px; border-radius: 10px; border: 1.5px solid var(--line);
    background: var(--surface); color: var(--ink-muted); font-family: inherit; font-size: 13px; font-weight: 800; cursor: pointer; }
  .notice-tab.active { border-color: var(--accent); background: var(--accent-soft); color: var(--accent); }
"""

SETTINGS_JS = """<script>
/* ---- 설정창 + 공지사항. 공지는 notices.json 을 읽어 표시만 한다.
   작성은 저장소 쓰기 권한자(라스·피스·뮤즈)만 파일 커밋으로 한다.
   피클 미니앱·오프라인에서는 아래 INLINE_NOTICES 기본 공지를 보여 준다. ---- */
(function () {
  var NOTICES_URL = '__NOTICES_URL__';
  var APP_KEY = '__APP_KEY__';
  var INLINE_NOTICES = [];
  var overlay = document.getElementById('settingsOverlay');
  var openBtn = document.getElementById('settingsBtn');
  var closeBtn = document.getElementById('settingsCloseBtn');
  if (!overlay || !openBtn) return;
  var lastFocus = null;
  var noticesLoaded = false;
  function open() {
    lastFocus = document.activeElement;
    overlay.classList.remove('hidden');
    var v = document.getElementById('settingsVersion');
    if (v && typeof APP_VERSION !== 'undefined') {
      var deployed = (typeof isDeployedAppVersion === 'function')
        ? isDeployedAppVersion()
        : String(APP_VERSION).indexOf('__APP_VERSION__') === -1;
      v.textContent = deployed ? ('앱 버전 ' + APP_VERSION) : '앱 버전 피클 미니앱';
    }
    if (!noticesLoaded) { noticesLoaded = true; loadNotices(); }
    if (closeBtn) closeBtn.focus();
  }
  function close() {
    overlay.classList.add('hidden');
    if (lastFocus && lastFocus.focus) lastFocus.focus();
  }
  openBtn.addEventListener('click', open);
  if (closeBtn) closeBtn.addEventListener('click', close);
  overlay.addEventListener('click', function (e) { if (e.target === overlay) close(); });
  document.addEventListener('keydown', function (e) {
    if (e.key === 'Escape' && !overlay.classList.contains('hidden')) close();
  });

  var noticeCat = 'guide';
  var noticeAll = [];
  var noticeTabBtns = Array.prototype.slice.call(document.querySelectorAll('[data-notice-cat]'));
  function noticeCatOf(n) { return (n && n.category === 'update') ? 'update' : 'guide'; }
  function paintNoticeTabs() {
    noticeTabBtns.forEach(function (b) {
      var on = b.getAttribute('data-notice-cat') === noticeCat;
      b.classList.toggle('active', on);
      b.setAttribute('aria-selected', on ? 'true' : 'false');
    });
  }
  /* fluentia-notice-accordion-v1: 업데이트 탭은 날짜 + 제목 링크만 접어 보여 주고, 제목을 누르면 본문이 펼쳐진다. 안내 탭은 그대로 펼쳐 둔다. */
  function renderNoticeList() {
    var box = document.getElementById('noticeList');
    if (!box) return;
    var list = noticeAll.filter(function (n) { return noticeCatOf(n) === noticeCat; });
    box.textContent = '';
    if (!list.length) {
      var empty = document.createElement('p');
      empty.textContent = noticeCat === 'update' ? '아직 업데이트 소식이 없어요.' : '아직 안내가 없어요.';
      box.appendChild(empty);
      return;
    }
    list.forEach(function (n) {
      var item = document.createElement('article');
      item.className = 'notice-item';
      var meta = document.createElement('div');
      meta.className = 'notice-meta';
      meta.textContent = n.date || '';
      var body = document.createElement('p');
      body.className = 'notice-body';
      body.textContent = n.body || '';
      if (noticeCat === 'update') {
        item.className += ' collapsed';
        var toggle = document.createElement('button');
        toggle.type = 'button';
        toggle.className = 'notice-title notice-toggle';
        toggle.setAttribute('aria-expanded', 'false');
        toggle.textContent = n.title || '';
        toggle.addEventListener('click', function () {
          var open = !item.classList.contains('open');
          item.classList.toggle('open', open);
          item.classList.toggle('collapsed', !open);
          toggle.setAttribute('aria-expanded', open ? 'true' : 'false');
        });
        item.appendChild(meta); item.appendChild(toggle); item.appendChild(body);
      } else {
        var title = document.createElement('div');
        title.className = 'notice-title';
        title.textContent = n.title || '';
        item.appendChild(meta); item.appendChild(title); item.appendChild(body);
      }
      box.appendChild(item);
    });
  }
  noticeTabBtns.forEach(function (b) {
    b.addEventListener('click', function () {
      noticeCat = b.getAttribute('data-notice-cat') === 'update' ? 'update' : 'guide';
      paintNoticeTabs();
      renderNoticeList();
    });
  });
  function renderNotices(list) {
    noticeAll = list || [];
    var hasGuide = noticeAll.some(function (n) { return noticeCatOf(n) === 'guide'; });
    var hasUpdate = noticeAll.some(function (n) { return noticeCatOf(n) === 'update'; });
    if (noticeCat === 'guide' && !hasGuide && hasUpdate) noticeCat = 'update';
    else if (noticeCat === 'update' && !hasUpdate && hasGuide) noticeCat = 'guide';
    paintNoticeTabs();
    renderNoticeList();
  }
  function pickNotices(data) {
    var seenNotice = {};
    return (data && Array.isArray(data.notices) ? data.notices : [])
      .filter(function (n) { return n && (!n.audience || n.audience === 'all' || APP_KEY === 'all' || n.audience === APP_KEY); })
      .sort(function (a, b) {
        var pa = (a && a.pinned) ? 1 : 0, pb = (b && b.pinned) ? 1 : 0;
        if (pa !== pb) return pb - pa;
        return String(b.date || '').localeCompare(String(a.date || ''));
      })
      /* v45: 통합 앱(/all/)에서 영어·일본어 공지가 같은 제목·본문으로 두 번 보이던 중복 제거 */
      .filter(function (n) {
        var k = [n.category || 'guide', n.date || '', n.title || '', n.body || ''].join('\u0001');
        if (seenNotice[k]) return false;
        seenNotice[k] = true;
        return true;
      });
  }
  function inlineNotices() { return pickNotices({ notices: INLINE_NOTICES }); }
  function loadNotices() {
    var box = document.getElementById('noticeList');
    if (box) box.textContent = '공지사항을 불러오는 중이에요…';
    if (!NOTICES_URL || NOTICES_URL.indexOf('__') === 0) { renderNotices(inlineNotices()); return; }
    fetch(NOTICES_URL + '?t=' + Date.now(), { cache: 'no-store' })
      .then(function (r) { if (!r.ok) throw new Error(r.status); return r.json(); })
      .then(function (data) { renderNotices(pickNotices(data)); })
      .catch(function () {
        var fallback = inlineNotices();
        if (fallback.length) { renderNotices(fallback); return; }
        if (box) box.textContent = '공지사항을 불러오지 못했어요. 네트워크를 확인해 주세요.';
        noticesLoaded = false;
      });
  }

  var FONT_KEY = 'fluentia_font_size';
  var fontBtns = Array.prototype.slice.call(document.querySelectorAll('[data-font-size]'));
  function applyFont(size) {
    var wrap = document.getElementById('appRoot');
    if (wrap) wrap.style.zoom = size === 'large' ? '1.12' : '';
    fontBtns.forEach(function (b) {
      var on = b.getAttribute('data-font-size') === size;
      b.classList.toggle('active', on);
      b.setAttribute('aria-pressed', on ? 'true' : 'false');
    });
  }
  var savedFont = 'normal';
  try { if (localStorage.getItem(FONT_KEY) === 'large') savedFont = 'large'; } catch (e) {}
  applyFont(savedFont);
  fontBtns.forEach(function (b) {
    b.addEventListener('click', function () {
      var size = b.getAttribute('data-font-size');
      try {
        if (size === 'large') localStorage.setItem(FONT_KEY, 'large');
        else localStorage.removeItem(FONT_KEY);
      } catch (e) {}
      applyFont(size);
    });
  });

  var resetBtn = document.getElementById('settingsResetBtn');
  var resetArmed = false;
  var resetTimer = null;
  function resetLabel() {
    if (resetBtn) resetBtn.textContent = resetArmed ? '정말 초기화할까요? 다시 누르세요' : '학습 기록 초기화';
    if (resetBtn) resetBtn.classList.toggle('armed', resetArmed);
  }
  if (resetBtn) resetBtn.addEventListener('click', function () {
    if (!resetArmed) {
      resetArmed = true;
      resetLabel();
      if (resetTimer) clearTimeout(resetTimer);
      resetTimer = setTimeout(function () { resetArmed = false; resetLabel(); }, 4000);
      return;
    }
    resetArmed = false;
    if (resetTimer) clearTimeout(resetTimer);
    try {
      Object.keys(localStorage).forEach(function (k) {
        if (/^(lang_|quiz_|fluentia_favs_|fluentia_jp_level|fluentia_en_level|fluentia_today_count|fluentia_daily_goal)/.test(k)) localStorage.removeItem(k);
      });
    } catch (e) {}
    location.reload();
  });
})();
</script>
"""


SETTINGS_EXTRA_HTML = '      <div class="settings-sec" id="settingsExtraSec">\n        <h3>🔊 음성 속도</h3>\n        <div class="settings-row" role="group" aria-label="음성 속도 선택">\n          <button type="button" class="settings-opt" data-audio-rate="0.8" aria-pressed="false">느리게</button>\n          <button type="button" class="settings-opt" data-audio-rate="1" aria-pressed="false">보통</button>\n          <button type="button" class="settings-opt" data-audio-rate="1.2" aria-pressed="false">빠르게</button>\n        </div>\n        <p style="margin:10px 0 6px">문장 자동재생</p>\n        <div class="settings-row" role="group" aria-label="문장 자동재생 선택">\n          <button type="button" class="settings-opt" data-autoplay="off" aria-pressed="false">끄기</button>\n          <button type="button" class="settings-opt" data-autoplay="on" aria-pressed="false">켜기</button>\n        </div>\n        <h3 style="margin-top:14px">🎯 하루 목표</h3>\n        <div class="settings-row" role="group" aria-label="하루 목표 선택">\n          <button type="button" class="settings-opt" data-daily-goal="5" aria-pressed="false">5문장</button>\n          <button type="button" class="settings-opt" data-daily-goal="10" aria-pressed="false">10문장</button>\n          <button type="button" class="settings-opt" data-daily-goal="20" aria-pressed="false">20문장</button>\n        </div>\n        <p id="goalStatus" style="margin-top:8px"></p>\n      </div>\n'

SETTINGS_EXTRA_JS = "<script>\n/* ---- 설정 추가: 음성 속도·문장 자동재생·하루 목표·연속 학습일 ---- */\n(function () {\n  var RATE_KEY = 'fluentia_audio_rate';\n  var AUTO_KEY = 'fluentia_autoplay';\n  var GOAL_KEY = 'fluentia_daily_goal';\n  var COUNT_KEY = 'fluentia_today_count';\n  function lsGet(k) { try { return localStorage.getItem(k); } catch (e) { return null; } }\n  function lsSet(k, v) { try { localStorage.setItem(k, v); } catch (e) {} }\n  function getRate() {\n    var r = parseFloat(lsGet(RATE_KEY));\n    return (r === 0.8 || r === 1.2) ? r : 1;\n  }\n  function getGoal() {\n    var g = parseInt(lsGet(GOAL_KEY), 10);\n    return (g === 5 || g === 20) ? g : 10;\n  }\n  function todayStr2() {\n    var d = new Date();\n    return d.getFullYear() + '-' + String(d.getMonth() + 1).padStart(2, '0') + '-' + String(d.getDate()).padStart(2, '0');\n  }\n  function getTodayCount() {\n    try {\n      var o = JSON.parse(lsGet(COUNT_KEY) || 'null');\n      if (o && o.date === todayStr2() && typeof o.count === 'number') return o.count;\n    } catch (e) {}\n    return 0;\n  }\n  function getStreak() {\n    var streak = 0;\n    var now = new Date();\n    for (var i = 0; i < 365; i++) {\n      var d = new Date(now); d.setDate(now.getDate() - i);\n      var k = 'lang_day_' + d.getFullYear() + '-' + String(d.getMonth() + 1).padStart(2, '0') + '-' + String(d.getDate()).padStart(2, '0');\n      if (lsGet(k) === '1') streak++;\n      else if (i === 0) continue;\n      else break;\n    }\n    return streak;\n  }\n  function markBtns(attr, val) {\n    Array.prototype.forEach.call(document.querySelectorAll('[' + attr + ']'), function (b) {\n      var on = b.getAttribute(attr) === String(val);\n      b.classList.toggle('active', on);\n      b.setAttribute('aria-pressed', on ? 'true' : 'false');\n    });\n  }\n  function updateGoalStatus() {\n    var el = document.getElementById('goalStatus');\n    if (!el) return;\n    var count = getTodayCount(), goal = getGoal(), streak = getStreak();\n    el.textContent = '오늘 ' + count + ' / ' + goal + '문장' + (count >= goal ? ' · 목표 달성 🎉' : '');\n  }\n  function applyAll() {\n    markBtns('data-audio-rate', getRate());\n    markBtns('data-autoplay', lsGet(AUTO_KEY) === '1' ? 'on' : 'off');\n    markBtns('data-daily-goal', getGoal());\n    updateGoalStatus();\n  }\n  Array.prototype.forEach.call(document.querySelectorAll('[data-audio-rate]'), function (b) {\n    b.addEventListener('click', function () {\n      lsSet(RATE_KEY, b.getAttribute('data-audio-rate'));\n      try { if (typeof curAudio !== 'undefined' && curAudio) curAudio.playbackRate = getRate(); } catch (e) {}\n      try { if (typeof laAudio !== 'undefined' && laAudio) laAudio.playbackRate = getRate(); } catch (e) {}\n      applyAll();\n    });\n  });\n  Array.prototype.forEach.call(document.querySelectorAll('[data-autoplay]'), function (b) {\n    b.addEventListener('click', function () {\n      lsSet(AUTO_KEY, b.getAttribute('data-autoplay') === 'on' ? '1' : '0');\n      applyAll();\n    });\n  });\n  Array.prototype.forEach.call(document.querySelectorAll('[data-daily-goal]'), function (b) {\n    b.addEventListener('click', function () {\n      lsSet(GOAL_KEY, b.getAttribute('data-daily-goal'));\n      applyAll();\n    });\n  });\n  var openBtn2 = document.getElementById('settingsBtn');\n  if (openBtn2) openBtn2.addEventListener('click', updateGoalStatus);\n\n  /* 모든 오디오 재생에 속도 적용 (문장 카드·전체 듣기·단어) */\n  if (window.HTMLMediaElement && !HTMLMediaElement.prototype.__fluentiaRatePatched) {\n    var origPlay = HTMLMediaElement.prototype.play;\n    HTMLMediaElement.prototype.play = function () {\n      try { this.playbackRate = getRate(); } catch (e) {}\n      return origPlay.apply(this, arguments);\n    };\n    HTMLMediaElement.prototype.__fluentiaRatePatched = true;\n  }\n  if ('speechSynthesis' in window && !window.speechSynthesis.__fluentiaRatePatched) {\n    var origSpeak = window.speechSynthesis.speak.bind(window.speechSynthesis);\n    window.speechSynthesis.speak = function (u) {\n      try { u.rate = (u.rate || 1) * getRate(); } catch (e) {}\n      return origSpeak(u);\n    };\n    try { window.speechSynthesis.__fluentiaRatePatched = true; } catch (e) {}\n  }\n\n  /* 학습 활동(문장 외움/다시) 시 오늘 진행량 기록. 연속일은 기존 lang_day_ 기록 재사용 */\n  if (typeof window.setState === 'function' && !window.setState.__fluentiaGoalPatched) {\n    var origSetState = window.setState;\n    var wrapped = function (id, val) {\n      var r = origSetState.apply(this, arguments);\n      if (val) {\n        lsSet(COUNT_KEY, JSON.stringify({ date: todayStr2(), count: getTodayCount() + 1 }));\n        updateGoalStatus();\n      }\n      return r;\n    };\n    wrapped.__fluentiaGoalPatched = true;\n    window.setState = wrapped;\n  }\n\n  /* 문장 카드가 바뀔 때 자동재생 (사용자가 한 번 조작한 뒤부터, 전체 듣기 중 제외) */\n  var interacted = false;\n  ['pointerdown', 'keydown'].forEach(function (ev) {\n    document.addEventListener(ev, function () { interacted = true; }, { once: true, passive: true });\n  });\n  var counter = document.getElementById('sentCounter');\n  if (counter && window.MutationObserver) {\n    var lastText = counter.textContent;\n    var timer = null;\n    new MutationObserver(function () {\n      if (counter.textContent === lastText) return;\n      lastText = counter.textContent;\n      if (!interacted || lsGet(AUTO_KEY) !== '1') return;\n      var overlay = document.getElementById('settingsOverlay');\n      if (overlay && !overlay.classList.contains('hidden')) return;\n      var listenBtn = document.getElementById('listenAllBtn');\n      if (listenBtn && listenBtn.textContent.indexOf('정지') > -1) return;\n      if (timer) clearTimeout(timer);\n      timer = setTimeout(function () {\n        var btn = document.getElementById('listenCurrentBtn') || document.getElementById('sentTtsBtn');\n        if (btn) btn.click();\n      }, 350);\n    }).observe(counter, { childList: true, characterData: true, subtree: true });\n  }\n  applyAll();\n})();\n</script>\n"


def fix_en_quiz_minor(s):
    """영어 추가 문항 마이너 3건 수정(복수 정답·어색한 오답 제거). 멱등."""
    s = s.replace('"q": "I can\'t open the door. Do you have ___ key?"', '"q": "This is ___ best day of my life."')
    s = s.replace('"exp": "특정한 그 열쇠를 말하므로 the예요."', '"exp": "최상급 best 앞에는 the를 써요."')
    s = s.replace('"q": "I have worked here ___ 2021.",\n      "choices": [\n        "since",\n        "from",', '"q": "I have worked here ___ 2021.",\n      "choices": [\n        "since",\n        "by",')
    s = s.replace('"more big"', '"more bigger"')
    return s


# ---- 동적 단어 퀴즈 주입 (EN/JP/TH 오늘의 퀴즈 10문제 = 문법 5~6 + 동적 4~5) ----
DYNAMIC_QUIZ_HELPERS_JS = r"""
/* ---- 동적 단어 퀴즈 (fluentia-dynamic-quiz-v1): 단어→뜻 / 뜻→단어 / 예문 빈칸 ---- */
function dynNorm(x) { return String(x == null ? '' : x).trim().toLowerCase(); }
function dynWordPool(lang) {
  const out = []; const seen = new Set();
  const days = (DATA[lang] && DATA[lang].days) || {};
  Object.values(days).forEach(d => {
    (d.words || []).forEach(w => {
      if (!w || !w.w || !w.m) return;
      const k = dynNorm(w.w) + '|' + dynNorm(w.m);
      if (seen.has(k)) return;
      seen.add(k); out.push(w);
    });
  });
  return out;
}
function dynRecentKey(lang) { return 'quiz_dyn_recent_' + lang; }
function dynLoadRecent(lang) {
  try { const a = JSON.parse(localStorage.getItem(dynRecentKey(lang)) || '[]'); return Array.isArray(a) ? a : []; }
  catch (e) { return []; }
}
function dynSaveRecent(lang, ids) {
  try {
    const merged = dynLoadRecent(lang).concat(ids);
    localStorage.setItem(dynRecentKey(lang), JSON.stringify(merged.slice(-30)));
  } catch (e) {}
}
function dynCharClass(ch) {
  if (!ch) return '';
  if (/[A-Za-z]/.test(ch)) return 'latin';
  if (/[\u3040-\u309f]/.test(ch)) return 'hira';
  if (/[\u30a0-\u30ff]/.test(ch)) return 'kata';
  if (/[\u4e00-\u9fff]/.test(ch)) return 'kanji';
  if (/[\uac00-\ud7a3]/.test(ch)) return 'hangul';
  if (/[\u0e00-\u0e7f]/.test(ch)) return 'thai';
  if (/[0-9]/.test(ch)) return 'digit';
  return 'other';
}
/* 예문(ex)에 단어가 독립 토큰으로 있을 때만 빈칸으로 바꾼 텍스트를 돌려준다.
   앞뒤 문자가 같은 문자 종류로 이어지면 활용형·합성어의 일부로 보고 출제하지 않는다.
   단, 일본어 한자 단어 뒤 조사(히라가나)는 독립 토큰으로 인정한다. */
function dynBlankText(word) {
  if (!word || !word.ex || !word.w) return null;
  const ex = String(word.ex); const w = String(word.w).trim();
  if (!w) return null;
  const lower = ex.toLowerCase(); const wl = w.toLowerCase();
  let from = 0;
  while (true) {
    const i = lower.indexOf(wl, from);
    if (i < 0) return null;
    const before = i > 0 ? ex[i - 1] : '';
    const after = i + w.length < ex.length ? ex[i + w.length] : '';
    const fc = dynCharClass(w[0]); const lc = dynCharClass(w[w.length - 1]);
    const beforeOk = !before || dynCharClass(before) !== fc;
    const afterOk = !after || dynCharClass(after) !== lc || (lc === 'kanji' && dynCharClass(after) === 'hira');
    if (beforeOk && afterOk) return ex.slice(0, i) + '___' + ex.slice(i + w.length);
    from = i + 1;
  }
}
function dynExMeaning(word) {
  if (word && word.exm) return String(word.exm);
  const m = String((word && word.ex) || '').match(/[（(]([^（()）]*)[)）]\s*$/);
  return m ? m[1].trim() : '';
}
function dynStripExMeaning(ex) {
  return String(ex || '').replace(/\s*[（(][^（()）]*[)）]\s*$/, '').trim();
}
/* 현재 레벨 단어 풀에서 동적 문제 count개를 만든다. 최근 출제 단어는 뒤로 미루고,
   오답 보기는 같은 레벨에서 정답과 단어·뜻이 겹치지 않게 고른다. 풀이 부족하면 적게 돌려준다. */
function dynMakeQuestions(lang, count) {
  const pool = dynWordPool(lang);
  if (pool.length < 4 || count <= 0) return [];
  const th = (lang === 'beg' || lang === 'mid' || lang === 'adv');
  const recent = new Set(dynLoadRecent(lang));
  const ordered = shuffleArr(pool.filter(w => !recent.has(w.id)))
    .concat(shuffleArr(pool.filter(w => recent.has(w.id))));
  const types = shuffleArr(['w2m', 'm2w', 'blank']);
  const out = []; const used = new Set();
  for (const word of ordered) {
    if (out.length >= count) break;
    if (used.has(word.id)) continue;
    let type = types[out.length % types.length];
    let blank = null;
    if (type === 'blank') {
      blank = dynBlankText(word);
      if (!blank) type = out.length % 2 ? 'm2w' : 'w2m';
    }
    const answerText = type === 'w2m' ? String(word.m) : String(word.w);
    const distractors = []; const seenChoice = new Set([dynNorm(answerText)]);
    for (const cand of shuffleArr(pool)) {
      if (distractors.length >= 3) break;
      if (cand.id === word.id) continue;
      if (dynNorm(cand.w) === dynNorm(word.w) || dynNorm(cand.m) === dynNorm(word.m)) continue;
      const text = type === 'w2m' ? String(cand.m) : String(cand.w);
      if (seenChoice.has(dynNorm(text))) continue;
      seenChoice.add(dynNorm(text)); distractors.push(text);
    }
    if (distractors.length < 3) continue;
    const choices = shuffleArr([answerText].concat(distractors));
    let q; let exp;
    if (type === 'w2m') {
      q = th ? ('「' + word.w + '」 แปลว่าอะไร?') : ('「' + word.w + '」의 뜻은?');
      exp = word.w + ' = ' + word.m;
    } else if (type === 'm2w') {
      q = th ? ('คำใดแปลว่า「' + word.m + '」?') : ('「' + word.m + '」에 해당하는 단어는?');
      exp = word.w + ' = ' + word.m;
    } else {
      q = (th ? 'เติมคำในช่องว่าง\n' : '빈칸에 알맞은 단어는?\n') + dynStripExMeaning(blank);
      const em = dynExMeaning(word);
      exp = (em ? em + ' · ' : '') + word.w + ' = ' + word.m;
    }
    if (word.ex && type !== 'blank') {
      const em2 = dynExMeaning(word);
      exp += ' · ' + dynStripExMeaning(word.ex) + (em2 ? ' (' + em2 + ')' : '');
    }
    out.push({
      id: 'dyn_' + lang + '_' + word.id + '_' + type, q: q, choices: choices,
      ans: choices.indexOf(answerText), exp: exp, dyn: 1, wordId: word.id
    });
    used.add(word.id);
  }
  return out;
}
"""


def _dyn_replace_once(s, old, new, what):
    if s.count(old) != 1:
        raise RuntimeError("동적 퀴즈 주입 실패: %s 앵커 %d개" % (what, s.count(old)))
    return s.replace(old, new, 1)


def _upgrade_quiz_10(s):
    """이미 동적 퀴즈가 주입된 생성물의 오늘의 퀴즈를 10문제로 올린다(멱등).

    EN/JP/통합(5문제)과 TH(5문제 또는 중간 8문제) 모두 문법 5~6 + 동적 4~5.
    상태 마커를 dyn:2 로 올려, 저장된 구 세트는 버려지고 새 10문제 세트로 교체된다.
    도감 비교 퀴즈 5문제는 그대로 둔다.
    """
    if "Math.random() < 0.5 ? 4 : 5" in s:
        return s
    if "function quizPoolById(lang)" in s:
        s = _dyn_replace_once(
            s,
            "    // 오늘의 퀴즈 5문제 = 문법(quizPool) 2~3 + 동적 단어 퀴즈 2~3 혼합. 다시 풀기마다 새 조합.\n"
            "    // 틀린 문법 문제는 문법 자리 안에서 우선 재출제한다.\n"
            "    const dynCount = Math.random() < 0.5 ? 2 : 3;\n"
            "    const grammarCount = 5 - dynCount;",
            "    // 오늘의 퀴즈 10문제 = 문법(quizPool) 5~6 + 동적 단어 퀴즈 4~5 혼합. 다시 풀기마다 새 조합.\n"
            "    // 틀린 문법 문제는 문법 자리 안에서 우선 재출제한다.\n"
            "    const dynCount = Math.random() < 0.5 ? 4 : 5;\n"
            "    const grammarCount = 10 - dynCount;",
            "EN/JP newQuizSet 10문제")
        s = _dyn_replace_once(
            s,
            "    if (ids.length + dynItems.length < 5) {\n"
            "      // 동적 풀이 부족하면 문법 문제로 채운다(fallback)\n"
            "      const extra = shuffleArr(pool.filter(q => ids.indexOf(q.id) < 0))\n"
            "        .slice(0, 5 - ids.length - dynItems.length);",
            "    if (ids.length + dynItems.length < 10) {\n"
            "      // 동적 풀이 부족하면 문법 문제로 채운다(fallback)\n"
            "      const extra = shuffleArr(pool.filter(q => ids.indexOf(q.id) < 0))\n"
            "        .slice(0, 10 - ids.length - dynItems.length);",
            "EN/JP fallback 10")
        s = _dyn_replace_once(s, "    dyn: 1,\n    items: picked,",
                              "    dyn: 2,\n    items: picked,", "EN/JP dyn 마커")
        s = _dyn_replace_once(
            s,
            "  if (!st || st.day !== quizDayKey() || st.dyn !== 1) st = newQuizSet(lang);",
            "  if (!st || st.day !== quizDayKey() || st.dyn !== 2) st = newQuizSet(lang);",
            "EN/JP renderQuiz dyn2")
        s = s.replace("랜덤 5문제 · 문법 + 단어 동적 퀴즈 혼합",
                      "랜덤 10문제 · 문법 + 단어 동적 퀴즈 혼합")
        s = s.replace("랜덤 5문제 · 틀린 문제", "랜덤 10문제 · 틀린 문제")
        return s
    if "function quizPool() {" in s:
        # TH 구 5문제(dyn:1) 또는 중간 8문제(dyn:2) 모두 10문제로
        s = s.replace(
            "    if (!st || !Array.isArray(st.ids) || !st.ids.length || st.dyn !== 1) return null;",
            "    if (!st || !Array.isArray(st.ids) || !st.ids.length || st.dyn !== 2) return null;")
        old_blocks = [
            ("  // 오늘의 퀴즈 5문제 = Day 문법 퀴즈 2~3 + 동적 단어 퀴즈 2~3 혼합. 다시 풀기마다 새 조합.\n"
             "  const grammarPool = quizPool();\n"
             "  const dynCount = grammarPool.length ? (Math.random() < 0.5 ? 2 : 3) : 5;\n"
             "  const dynItems = dynMakeQuestions(curLang, dynCount);\n"
             "  const grammarCount = Math.max(0, Math.min(grammarPool.length, 5 - dynItems.length));"),
            ("  // 태국어 오늘의 퀴즈 8문제 = Day 문법 퀴즈 4~5 + 동적 단어 퀴즈 3~4 혼합. 다시 풀기마다 새 조합.\n"
             "  const grammarPool = quizPool();\n"
             "  const dynCount = grammarPool.length ? (Math.random() < 0.5 ? 3 : 4) : 8;\n"
             "  const dynItems = dynMakeQuestions(curLang, dynCount);\n"
             "  const grammarCount = Math.max(0, Math.min(grammarPool.length, 8 - dynItems.length));"),
        ]
        new_block = ("  // 태국어 오늘의 퀴즈 10문제 = Day 문법 퀴즈 5~6 + 동적 단어 퀴즈 4~5 혼합. 다시 풀기마다 새 조합.\n"
                     "  const grammarPool = quizPool();\n"
                     "  const dynCount = grammarPool.length ? (Math.random() < 0.5 ? 4 : 5) : 10;\n"
                     "  const dynItems = dynMakeQuestions(curLang, dynCount);\n"
                     "  const grammarCount = Math.max(0, Math.min(grammarPool.length, 10 - dynItems.length));")
        hit = [b for b in old_blocks if b in s]
        if len(hit) != 1:
            raise RuntimeError("동적 퀴즈 주입 실패: TH 10문제 업그레이드 앵커 %d개" % len(hit))
        s = s.replace(hit[0], new_block, 1)
        s = s.replace("    dyn: 1,\n    items: picked,", "    dyn: 2,\n    items: picked,")
        return s
    return s


def inject_dynamic_quiz(s):
    """오늘의 퀴즈를 동적 단어 퀴즈 혼합으로 바꾼다(멱등).

    EN/JP/통합(quizPoolById 방식)과 TH(Day 퀴즈 quizPool() 방식) 모두
    10문제 = 문법 5~6 + 동적 4~5.
    동적 문제는 상태(st.items)에 함께 저장돼 다시 풀기마다 새 조합으로 교체되고,
    틀린 문제 기록·진도·XP·북마크 키는 기존 그대로 유지된다.
    """
    if "fluentia-dynamic-quiz-v1" in s:
        return _upgrade_quiz_10(s)
    if "function quizPoolById(lang)" in s:
        helpers = DYNAMIC_QUIZ_HELPERS_JS + (
            "function quizItemsById(lang, st) {\n"
            "  const byId = quizPoolById(lang);\n"
            "  ((st && st.items) || []).forEach(q => { if (q && q.id) byId[q.id] = q; });\n"
            "  return byId;\n"
            "}\n\n"
        )
        s = _dyn_replace_once(s, "function quizStateKey(lang) {",
                              helpers + "function quizStateKey(lang) {", "헬퍼 삽입")
        s = _dyn_replace_once(
            s,
            "    const byId = quizPoolById(lang);\n"
            "    if (!st.ids.every(id => byId[id])) return null;",
            "    const byId = quizItemsById(lang, st);\n"
            "    if (!st.ids.every(id => byId[id])) return null;",
            "loadQuizState items")
        s = _dyn_replace_once(s, "  let ids = [];\n",
                              "  let ids = [];\n  let dynItems = [];\n", "dynItems 선언")
        s = _dyn_replace_once(
            s,
            "  } else {\n"
            "    // 틀린 문제를 맨 앞에 우선 배치하고, 남은 자리는 새 문제로 채운다\n"
            "    ids = wrongIds.slice(0, 5);\n"
            "    const avoid = new Set(oldIds.concat(ids));\n"
            "    let candidates = pool.filter(q => !avoid.has(q.id));\n"
            "    if (candidates.length < 5 - ids.length) candidates = pool.filter(q => ids.indexOf(q.id) < 0);\n"
            "    ids = ids.concat(shuffleArr(candidates).slice(0, Math.max(0, 5 - ids.length)).map(q => q.id));\n"
            "  }\n"
            "  ids = ids.filter(id => byId[id]);\n"
            "  const picked = ids.map(id => byId[id]);\n"
            "  const st = {\n"
            "    day: quizDayKey(),\n",
            "  } else {\n"
            "    // 오늘의 퀴즈 10문제 = 문법(quizPool) 5~6 + 동적 단어 퀴즈 4~5 혼합. 다시 풀기마다 새 조합.\n"
            "    // 틀린 문법 문제는 문법 자리 안에서 우선 재출제한다.\n"
            "    const dynCount = Math.random() < 0.5 ? 4 : 5;\n"
            "    const grammarCount = 10 - dynCount;\n"
            "    ids = wrongIds.slice(0, grammarCount);\n"
            "    const avoid = new Set(oldIds.concat(ids));\n"
            "    let candidates = pool.filter(q => !avoid.has(q.id));\n"
            "    if (candidates.length < grammarCount - ids.length) candidates = pool.filter(q => ids.indexOf(q.id) < 0);\n"
            "    ids = ids.concat(shuffleArr(candidates).slice(0, Math.max(0, grammarCount - ids.length)).map(q => q.id));\n"
            "    dynItems = dynMakeQuestions(lang, dynCount);\n"
            "    if (ids.length + dynItems.length < 10) {\n"
            "      // 동적 풀이 부족하면 문법 문제로 채운다(fallback)\n"
            "      const extra = shuffleArr(pool.filter(q => ids.indexOf(q.id) < 0))\n"
            "        .slice(0, 10 - ids.length - dynItems.length);\n"
            "      ids = ids.concat(extra.map(q => q.id));\n"
            "    }\n"
            "    if (dynItems.length) dynSaveRecent(lang, dynItems.map(q => q.wordId));\n"
            "  }\n"
            "  ids = ids.filter(id => byId[id]);\n"
            "  const picked = opts.wrongOnly ? ids.map(id => byId[id])\n"
            "    : shuffleArr(ids.map(id => byId[id]).concat(dynItems));\n"
            "  const st = {\n"
            "    day: quizDayKey(),\n"
            "    dyn: 2,\n"
            "    items: picked,\n",
            "newQuizSet 혼합")
        s = _dyn_replace_once(
            s,
            "  if (!st || st.day !== quizDayKey()) st = newQuizSet(lang);\n"
            "  const byId = quizPoolById(lang);",
            "  if (!st || st.day !== quizDayKey() || st.dyn !== 2) st = newQuizSet(lang);\n"
            "  const byId = quizItemsById(lang, st);",
            "renderQuiz items")
        s = _dyn_replace_once(
            s,
            "    num.textContent = wrongSet.has(qid) ? `Q${qi + 1} · 🔁 틀린 문제 다시 풀기` : `Q${qi + 1}`;",
            "    num.textContent = q.dyn ? `Q${qi + 1} · 🔤 단어 퀴즈`\n"
            "      : (wrongSet.has(qid) ? `Q${qi + 1} · 🔁 틀린 문제 다시 풀기` : `Q${qi + 1}`);",
            "단어 퀴즈 라벨")
        s = _dyn_replace_once(s, "  const q = quizPoolById(lang)[qid];",
                              "  const q = quizItemsById(lang, st)[qid];", "answerQuiz items")
        s = _dyn_replace_once(s, "  if (q) recordQuizResult(lang, qid, origIdx === q.ans);",
                              "  if (q && !q.dyn) recordQuizResult(lang, qid, origIdx === q.ans);",
                              "동적 문제 틀린 기록 제외")
        s = s.replace("랜덤 5문제 · 문법·뉘앙스·문장 구조",
                      "랜덤 10문제 · 문법 + 단어 동적 퀴즈 혼합")
        s = s.replace("랜덤 5문제 · 틀린 문제", "랜덤 10문제 · 틀린 문제")
        return s
    if "function quizPool() {" in s:
        helpers = DYNAMIC_QUIZ_HELPERS_JS + (
            "function quizItemsById(st) {\n"
            "  const byId = {};\n"
            "  quizPool().forEach(q => { byId[q.id] = q; });\n"
            "  ((st && st.items) || []).forEach(q => { if (q && q.id) byId[q.id] = q; });\n"
            "  return byId;\n"
            "}\n\n"
        )
        s = _dyn_replace_once(s, "function quizStateKey() {",
                              helpers + "function quizStateKey() {", "TH 헬퍼 삽입")
        s = _dyn_replace_once(
            s,
            "    if (!st || !Array.isArray(st.ids) || st.ids.length !== quizPool().length) return null;\n"
            "    const byId = {};\n"
            "    quizPool().forEach(q => { byId[q.id] = q; });",
            "    if (!st || !Array.isArray(st.ids) || !st.ids.length || st.dyn !== 2) return null;\n"
            "    const byId = quizItemsById(st);",
            "TH loadQuizState items")
        s = _dyn_replace_once(
            s,
            "function newQuizSet() {\n"
            "  const picked = shuffleArr(quizPool());\n"
            "  const st = {\n",
            "function newQuizSet() {\n"
            "  // 태국어 오늘의 퀴즈 10문제 = Day 문법 퀴즈 5~6 + 동적 단어 퀴즈 4~5 혼합. 다시 풀기마다 새 조합.\n"
            "  const grammarPool = quizPool();\n"
            "  const dynCount = grammarPool.length ? (Math.random() < 0.5 ? 4 : 5) : 10;\n"
            "  const dynItems = dynMakeQuestions(curLang, dynCount);\n"
            "  const grammarCount = Math.max(0, Math.min(grammarPool.length, 10 - dynItems.length));\n"
            "  const picked = shuffleArr(shuffleArr(grammarPool).slice(0, grammarCount).concat(dynItems));\n"
            "  if (dynItems.length) dynSaveRecent(curLang, dynItems.map(q => q.wordId));\n"
            "  const st = {\n"
            "    dyn: 2,\n"
            "    items: picked,\n",
            "TH newQuizSet 혼합")
        s = _dyn_replace_once(
            s,
            "  if (!st) st = newQuizSet();\n"
            "  const byId = {};\n"
            "  quizPool().forEach(q => { byId[q.id] = q; });",
            "  if (!st) st = newQuizSet();\n"
            "  const byId = quizItemsById(st);",
            "TH renderQuiz items")
        s = _dyn_replace_once(
            s,
            "    num.textContent = `ข้อ ${qi + 1}`;",
            "    num.textContent = q.dyn ? `ข้อ ${qi + 1} · 🔤 คำศัพท์` : `ข้อ ${qi + 1}`;",
            "TH 단어 퀴즈 라벨")
        return s
    raise RuntimeError("동적 퀴즈 주입 실패: 퀴즈 구조를 찾지 못했습니다")


# ---- 자동 새로고침 (새 버전 감지 시 유휴 상태면 자동 적용) ----
AUTO_REFRESH_JS = r"""
<script>
/* ---- 자동 업데이트 (fluentia-auto-refresh-v2) ----
   새 버전이 감지되면 배너를 띄우지 않고 즉시 자동 적용한다
   (기존 업데이트 버튼 경로: SKIP_WAITING → controllerchange → 1회 새로고침).
   단, 퀴즈를 일부만 답한 상태에서는 보류했다가 퀴즈 종료·탭 이동 시 적용한다.
   무한 새로고침 방지: 5분 안에 자동 적용은 1회만(sessionStorage 가드). */
(function () {
  if (typeof APP_VERSION !== 'string' || !APP_VERSION || APP_VERSION.indexOf('__APP_VERSION__') > -1) return;
  var GUARD_KEY = 'fluentia_auto_refresh_guard';
  var CHECK_INTERVAL = 30 * 60 * 1000;
  var autoApplying = false;
  var pendingTimer = null;
  // 업데이트 배너는 화면에 띄우지 않는다(적용 버튼은 내부적으로만 사용)
  var hideStyle = document.createElement('style');
  hideStyle.textContent = '#updateBanner { display: none !important; }';
  (document.head || document.documentElement).appendChild(hideStyle);
  function updateReady() {
    var bar = document.getElementById('updateBanner');
    return !!(bar && !bar.classList.contains('hidden'));
  }
  function quizInProgress() {
    var cards = document.querySelectorAll('#quizList .quiz-card, #bankQuizCards .quiz-card');
    if (!cards.length) return false;
    var answered = 0;
    cards.forEach(function (c) { if (c.querySelector('.quiz-choice.correct, .quiz-choice.wrong')) answered++; });
    return answered > 0 && answered < cards.length;
  }
  function guardAllows() {
    try {
      var at = parseInt(sessionStorage.getItem(GUARD_KEY) || '0', 10);
      return !(at && Date.now() - at < 5 * 60 * 1000);
    } catch (e) { return true; }
  }
  function maybeAutoApply() {
    if (autoApplying || !updateReady()) return;
    if (quizInProgress()) return; // 퀴즈 진행 중이면 배너 없이 보류, 종료·탭 이동 시 적용
    if (!guardAllows()) return;
    var btn = document.getElementById('updateBannerBtn');
    if (!btn || btn.disabled) return;
    autoApplying = true;
    try { sessionStorage.setItem(GUARD_KEY, String(Date.now())); } catch (e) {}
    btn.click();
  }
  function scheduleMaybeAutoApply(delay) {
    if (pendingTimer) clearTimeout(pendingTimer);
    pendingTimer = setTimeout(maybeAutoApply, delay || 500);
  }
  function checkSwUpdate() {
    try {
      if (navigator.serviceWorker && typeof navigator.serviceWorker.getRegistration === 'function') {
        navigator.serviceWorker.getRegistration().then(function (reg) {
          if (!reg) return;
          if (reg.waiting && typeof window.__fluentiaOnSwUpdate === 'function') window.__fluentiaOnSwUpdate();
          if (typeof reg.update === 'function') reg.update().catch(function () {});
        }).catch(function () {});
      }
    } catch (e) {}
    if (typeof window.fluentiaCheckForUpdate === 'function') window.fluentiaCheckForUpdate(false);
    scheduleMaybeAutoApply(3000);
  }
  var bar = document.getElementById('updateBanner');
  if (bar && window.MutationObserver) {
    new MutationObserver(function () { if (updateReady()) scheduleMaybeAutoApply(300); })
      .observe(bar, { attributes: true, attributeFilter: ['class'] });
  }
  if (typeof window.switchTab === 'function' && !window.switchTab.__fluentiaAutoRefresh) {
    var origSwitchTab = window.switchTab;
    var wrappedSwitchTab = function (t) {
      var r = origSwitchTab.apply(this, arguments);
      scheduleMaybeAutoApply(300);
      return r;
    };
    wrappedSwitchTab.__fluentiaAutoRefresh = true;
    window.switchTab = wrappedSwitchTab;
  }
  if (typeof window.answerQuiz === 'function' && !window.answerQuiz.__fluentiaAutoRefresh) {
    var origAnswerQuiz = window.answerQuiz;
    var wrappedAnswerQuiz = function () {
      var r = origAnswerQuiz.apply(this, arguments);
      if (!quizInProgress()) scheduleMaybeAutoApply(800);
      return r;
    };
    wrappedAnswerQuiz.__fluentiaAutoRefresh = true;
    window.answerQuiz = wrappedAnswerQuiz;
  }
  setTimeout(checkSwUpdate, 5000);
  setInterval(checkSwUpdate, CHECK_INTERVAL);
  document.addEventListener('visibilitychange', function () {
    if (document.visibilityState === 'visible') checkSwUpdate();
  });
  // 보류 중이던 업데이트(퀴즈 종료·가드 만료)를 주기적으로 다시 시도한다
  setInterval(function () { if (updateReady()) maybeAutoApply(); }, 5000);
})();
</script>
"""


def inject_auto_refresh(s):
    """자동 업데이트 스크립트를 </body> 앞에 주입한다(멱등, v1은 v2로 교체)."""
    if "fluentia-auto-refresh-v2" in s:
        return s
    if "fluentia-auto-refresh-v1" in s:
        s2 = re.sub(r"<script>\n/\* ---- 자동 새로고침 \(fluentia-auto-refresh-v1\).*?\n</script>",
                    lambda m: AUTO_REFRESH_JS.strip(), s, flags=re.S)
        if "fluentia-auto-refresh-v2" not in s2:
            raise RuntimeError("자동 업데이트 v2 교체 실패")
        return s2
    if "</body>" not in s:
        raise RuntimeError("자동 새로고침 주입 실패: </body> 없음")
    return s.replace("</body>", AUTO_REFRESH_JS + "</body>", 1)


# ---- Day 표기 → 번호+주제 (fluentia-day-rename-v1) ----
# 사용자에게 보이는 "Day N" / 태국어 "บทที่ N" 을 "01 주제" 형식으로 바꾼다.
# 내부 데이터 키·localStorage 키·진도/XP/북마크는 건드리지 않는다(표기만 교체).
DAY_TOPICS = {"enz": ["자기소개·빈도", "원하다·필요하다", "묻고 답하기", "하루 일과", "장소·위치", "할 수 있다·상태", "과거·지난 일", "미래·제안·초대", "many·much·some·any", "in·on·at·to·for"], "eni": ["의무·계획·부탁", "과거 습관·경험", "목적·이유", "비교·선호", "충고·금지·추측", "존재·수량·묻기", "현재완료·이미/아직", "수동태·되어야 한다", "another·other·each·every", "both·either·a few"], "en": ["예정·임박·계획", "익숙함·과거 습관", "의무·금지·충고", "가능성·추측", "선호·습관·목적", "양보·대조", "-ing vs to부정사", "too vs enough", "say·tell·speak·talk", "advise·notify·prohibit"], "enm": ["~하자마자·비로소", "조건 표현", "수동·사역·필요", "관계대명사", "과거 조동사", "제안·요구 that절", "가정·조건·결과", "양보·대조·상관접속사", "by·until·during·while", "manufacture·assemble·utilize"], "ena": ["강조구문", "부정·only 도치", "분사구문", "명사절·양보", "미래완료·과거의 미래", "가정법·소망", "양보·우려·관계부사", "조건·비교·성향", "but for·were it not for", "ascertain·disclose·bolster"], "n5": ["조사 は·が·に·で·を", "진행·형용사·시간", "형용사 활용·허가·부탁", "희망·비교·이동 목적", "수량·가격·권유", "존재·전후·방향", "나열 조사 と·や·か", "형용사 부사형·변화", "だけ·しか·ばかり", "これ·それ·どれ"], "n4": ["시도·준비·동시 동작", "완료·양태·쉬움/어려움", "목적·조건·막 ~한 참", "경험·설명·가정", "충고·의무·추측", "이유·역접·의지", "추측 표현 비교", "수동·사역·사역수동", "てあげる·てくれる·てもらう", "ていく·てから·までに"], "n3": ["결심·당연·기준", "한정·원인 평가", "기간·부분 부정·반복", "대상·이후·대신/반면", "동시·경향·~답다", "비례·조건·겸사", "당연·충고·금지", "次第 표현 비교", "ことにする·ことになる", "わりに·にしては·さえ"], "n2": ["어쩔 수 없음·양보·변화", "불가능·확신·정반대", "역접·동반·가능성", "우려·범위·계기", "어려움·한정·필연", "무관·대응·관련", "앞서서 표현 비교", "なり·だの·やら", "限り·限りでは·に限り", "てたまらない·てからでないと"], "jp": ["わけ 표현", "かねる·ようがない", "부정 조건·어쩔 수 없음", "확신·한정·최선", "진행·대조·역접", "동반·변화·따름", "기준에 따라", "ずくめ·だらけ·まみれ·めく", "んばかり·とばかりに", "んがため·を禁じ得ない"], "beg": ["หัวข้อ·ประธาน·คำว่า เป็น", "สถานที่·อดีต·อยาก", "กรรม·ขอร้อง·ห้าม", "เชื่อมประโยค·ก็/เท่านั้น·จาก-ถึง", "กับ·ไม่/ทำไม่ได้·ต้อง/ได้", "อนาคต·ความตั้งใจ·สัญญา", "เคยทำ·ระหว่าง·ก่อน-หลัง", "ความรู้สึก·สิ่งที่พบ·การยืนยัน", "เงื่อนไข·ตอนที่·ระหว่างทำ", "할 수 있어요·고 있어요·놓다"], "mid": ["นิสัย·เหตุผล·ดูเหมือน", "เพราะ·ถ้าในอดีต·น่าลอง/เกือบ", "ไม่ต้องพูดถึง·ตรงข้าม·เพื่อให้", "ก็จริงแต่·อาจจะ·หลังจาก", "กลัวว่า·ไม่มีทาง·ระหว่าง", "สังเกตแล้ว·เหตุที่พบ·มากเท่าที่", "แกล้งทำ·จบลง·ยิ่งกว่านั้น", "พอลองดู·ทำไปเรื่อย·ยังดีกว่า", "ถือโอกาส·ระหว่างทาง·จังหวะที่", "나 보다·간접화법·든지"], "adv": ["ขึ้นอยู่กับ·ถือว่า·ไม่เพียงแต่", "เหตุไม่คาดคิด·โอกาส·ถึงขั้น", "สมมติในอดีต·ถึงแม้", "มักจะ·ในขณะที่·จำเป็น", "ทำบ้างไม่ทำบ้าง·ธรรมดา·แม้ว่า", "สุดขีด·แน่นอน·ไม่ต้องพูดถึง", "ดูราว·เจตนา·คาดว่า", "แนวโน้ม·แม้จะ·เพียงเท่านั้น", "ในเมื่อ·ถ้าจะทำ·ตราบเท่าที่", "을 법하다·는 마당에·고서야"]}

DAY_RENAME_HEAD = """
<style>
/* day-rename: 번호 배지 + 주제 */
.day-select { font-weight: 700; }
.idx-day-title { display: inline-flex; align-items: center; gap: 8px; min-width: 0; }
.idx-day-title .num-badge { flex: none; font-size: 12px; font-weight: 800; letter-spacing: .04em; color: var(--muted, #8a8f98); background: var(--surface-sub, rgba(127,127,127,.14)); border-radius: 999px; padding: 2px 8px; }
.idx-day-title .topic { font-weight: 800; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.idx-day-headtext { min-width: 0; display: inline-flex; flex-direction: column; align-items: flex-start; gap: 2px; }
.idx-day-meta { white-space: nowrap; font-size: 12px; margin-left: 40px; }
.idx-day-toggle { min-width: 0; }
</style>
<script>
/* fluentia-day-rename-v1 */
var DAY_TOPICS = {"enz": ["자기소개·빈도", "원하다·필요하다", "묻고 답하기", "하루 일과", "장소·위치", "할 수 있다·상태", "과거·지난 일", "미래·제안·초대", "many·much·some·any", "in·on·at·to·for"], "eni": ["의무·계획·부탁", "과거 습관·경험", "목적·이유", "비교·선호", "충고·금지·추측", "존재·수량·묻기", "현재완료·이미/아직", "수동태·되어야 한다", "another·other·each·every", "both·either·a few"], "en": ["예정·임박·계획", "익숙함·과거 습관", "의무·금지·충고", "가능성·추측", "선호·습관·목적", "양보·대조", "-ing vs to부정사", "too vs enough", "say·tell·speak·talk", "advise·notify·prohibit"], "enm": ["~하자마자·비로소", "조건 표현", "수동·사역·필요", "관계대명사", "과거 조동사", "제안·요구 that절", "가정·조건·결과", "양보·대조·상관접속사", "by·until·during·while", "manufacture·assemble·utilize"], "ena": ["강조구문", "부정·only 도치", "분사구문", "명사절·양보", "미래완료·과거의 미래", "가정법·소망", "양보·우려·관계부사", "조건·비교·성향", "but for·were it not for", "ascertain·disclose·bolster"], "n5": ["조사 は·が·に·で·を", "진행·형용사·시간", "형용사 활용·허가·부탁", "희망·비교·이동 목적", "수량·가격·권유", "존재·전후·방향", "나열 조사 と·や·か", "형용사 부사형·변화", "だけ·しか·ばかり", "これ·それ·どれ"], "n4": ["시도·준비·동시 동작", "완료·양태·쉬움/어려움", "목적·조건·막 ~한 참", "경험·설명·가정", "충고·의무·추측", "이유·역접·의지", "추측 표현 비교", "수동·사역·사역수동", "てあげる·てくれる·てもらう", "ていく·てから·までに"], "n3": ["결심·당연·기준", "한정·원인 평가", "기간·부분 부정·반복", "대상·이후·대신/반면", "동시·경향·~답다", "비례·조건·겸사", "당연·충고·금지", "次第 표현 비교", "ことにする·ことになる", "わりに·にしては·さえ"], "n2": ["어쩔 수 없음·양보·변화", "불가능·확신·정반대", "역접·동반·가능성", "우려·범위·계기", "어려움·한정·필연", "무관·대응·관련", "앞서서 표현 비교", "なり·だの·やら", "限り·限りでは·に限り", "てたまらない·てからでないと"], "jp": ["わけ 표현", "かねる·ようがない", "부정 조건·어쩔 수 없음", "확신·한정·최선", "진행·대조·역접", "동반·변화·따름", "기준에 따라", "ずくめ·だらけ·まみれ·めく", "んばかり·とばかりに", "んがため·を禁じ得ない"], "beg": ["หัวข้อ·ประธาน·คำว่า เป็น", "สถานที่·อดีต·อยาก", "กรรม·ขอร้อง·ห้าม", "เชื่อมประโยค·ก็/เท่านั้น·จาก-ถึง", "กับ·ไม่/ทำไม่ได้·ต้อง/ได้", "อนาคต·ความตั้งใจ·สัญญา", "เคยทำ·ระหว่าง·ก่อน-หลัง", "ความรู้สึก·สิ่งที่พบ·การยืนยัน", "เงื่อนไข·ตอนที่·ระหว่างทำ", "할 수 있어요·고 있어요·놓다"], "mid": ["นิสัย·เหตุผล·ดูเหมือน", "เพราะ·ถ้าในอดีต·น่าลอง/เกือบ", "ไม่ต้องพูดถึง·ตรงข้าม·เพื่อให้", "ก็จริงแต่·อาจจะ·หลังจาก", "กลัวว่า·ไม่มีทาง·ระหว่าง", "สังเกตแล้ว·เหตุที่พบ·มากเท่าที่", "แกล้งทำ·จบลง·ยิ่งกว่านั้น", "พอลองดู·ทำไปเรื่อย·ยังดีกว่า", "ถือโอกาส·ระหว่างทาง·จังหวะที่", "나 보다·간접화법·든지"], "adv": ["ขึ้นอยู่กับ·ถือว่า·ไม่เพียงแต่", "เหตุไม่คาดคิด·โอกาส·ถึงขั้น", "สมมติในอดีต·ถึงแม้", "มักจะ·ในขณะที่·จำเป็น", "ทำบ้างไม่ทำบ้าง·ธรรมดา·แม้ว่า", "สุดขีด·แน่นอน·ไม่ต้องพูดถึง", "ดูราว·เจตนา·คาดว่า", "แนวโน้ม·แม้จะ·เพียงเท่านั้น", "ในเมื่อ·ถ้าจะทำ·ตราบเท่าที่", "을 법하다·는 마당에·고서야"]};
function dayLabel(lang, d) {
  var t = (DAY_TOPICS[lang] || [])[Number(d) - 1] || '';
  return String(d).padStart(2, '0') + (t ? ' ' + t : '');
}
</script>
"""

# v39 Day 11 주제를 DAY_TOPICS(파이썬 dict)와 DAY_RENAME_HEAD(JS)에 반영한다. TH(업데이트 중단)는 그대로 둔다.
DAY11_TOPICS = {
    "enz": "at·on·in·What·Who",
    "eni": "if·late·by·make·spend",
    "en": "arrive·get on·in time",
    "enm": "put off·carry out·look into",
    "ena": "in that·entitled to·in light of",
    "n5": "ない·ました·から·けど",
    "n4": "ようになる·てほしい·かどうか",
    "n3": "に反して·をはじめ·くらいなら",
    "n2": "とはいえ·からこそ·余儀なく",
    "jp": "や否や·だに·まじき",
}
for _k, _v in DAY11_TOPICS.items():
    if _v not in DAY_TOPICS[_k]:
        DAY_TOPICS[_k].append(_v)
# v44 Day 12 주제를 DAY_TOPICS(파이썬 dict)와 DAY_RENAME_HEAD(JS)에 반영한다. TH(업데이트 중단)는 그대로 둔다.
DAY12_TOPICS = {
    "enz": "wear·look at·listen to",
    "eni": "take·bring·look for·turn on",
    "en": "hard·nearly·most·interested",
    "enm": "figure out·turn down·set up",
    "ena": "comprise·precede·affect",
    "n5": "ができる·のが上手·たり",
    "n4": "させてください·し〜し·そうな",
    "n3": "うちは·かと思ったら·ことなく",
    "n2": "とあって·あげく·はともかく",
    "jp": "ともなく·の至り·に足る",
}
for _k, _v in DAY12_TOPICS.items():
    if _v not in DAY_TOPICS[_k]:
        DAY_TOPICS[_k].append(_v)
# v53 Day 13 주제를 DAY_TOPICS(파이썬 dict)와 DAY_RENAME_HEAD(JS)에 반영한다. TH(업데이트 중단)는 그대로 둔다.
DAY13_TOPICS = {
    "enz": "Please·Let's·Can I·Here you are",
    "eni": "its·their·your·then·lose",
    "en": "result in·consist of·made from",
    "enm": "back up·bring up·cut back on",
    "ena": "impending·reticent·mitigate",
    "n5": "なに·だれ·いくつ·どうして·どこ",
    "n4": "ばよかった·てよかった·のに",
    "n3": "とおりに·まま·において·ばかりに",
    "n2": "以上は·からといって·といっても·にしろ",
    "jp": "ずにはおかない·をよそに·相まって·にひきかえ",
}
for _k, _v in DAY13_TOPICS.items():
    if _v not in DAY_TOPICS[_k]:
        DAY_TOPICS[_k].append(_v)

# 20일 확장: TH Day 11~20 주제를 DAY_TOPICS(파이썬 dict)에 이어 붙인다.
TH_DAY11_20_TOPICS = {"beg": ["보다·처럼·만큼", "이유·서·니까·테니까", "옷·입어 보세요·밖에", "음식·주문·드릴까요", "전화·는 중이에요·때마다", "계절·겠어요·거나", "집·는 게 어때요·줄 알다", "건강·않으면 안 돼요·은 지", "기분·는데·보이다", "총정리·는 것·는다면"], "mid": ["습관·곤 하다·을걸요·셈이다", "조건·는다면·고자·않을까 싶다", "정도·지경이다·기에는·필요가 있다", "목적·기 위해·데 반해·치고", "회상·았던·더라고요·던", "태도·고서도·기는 한데·는데도", "비교·만 못하다·비하면·을수록", "권유·주시겠어요·지 그래요·야겠어요", "불가피·수밖에 없다·도록 하다", "총정리·는다고 해서·기로 하다·고 해서"], "adv": ["고용·는 대신·방침이다·추세다", "도시·을 계기로·우려가 크다·가운데", "의료·기에는 역부족·도록·필요가 있다", "기술·로 인해·데 그치지 않다·우려가 커지다", "예술·는 동시에·이라는 평가·에 힘입어", "교육·기에 앞서·고자 하다·전제로", "소비·은 물론이고·데 더해·다는 점에서", "복지·와 달리·를 막론하고·여부", "산업·감안하면·에 비추어·사실이나", "총정리·바람직하다·불가피하게·여지"]}
for _k, _v in TH_DAY11_20_TOPICS.items():
    DAY_TOPICS[_k] = (DAY_TOPICS.get(_k) or []) + _v
DAY_RENAME_HEAD = re.sub(
    r"var DAY_TOPICS = \{.*?\};",
    lambda _m: "var DAY_TOPICS = " + json.dumps(DAY_TOPICS, ensure_ascii=False) + ";",
    DAY_RENAME_HEAD, count=1)

DAY_RENAME_REPS = [
    # EN/JP/통합
    ("opt.textContent = d === latest ? `Day ${d} (최신)` : `Day ${d}`;",
     "opt.textContent = d === latest ? dayLabel(curLang, d) + ' (최신)' : dayLabel(curLang, d);"),
    ("? `🔁 Day ${w.originDay} 복습 · ${wordIdx + 1} / ${list.length}`",
     "? `🔁 ${dayLabel(curLang, w.originDay)} 복습 · ${wordIdx + 1} / ${list.length}`"),
    (": `Day ${curDay} · ${wordIdx + 1} / ${list.length}`;",
     ": `${dayLabel(curLang, curDay)} · ${wordIdx + 1} / ${list.length}`;"),
    ("document.getElementById('sentTag').textContent = `Day ${curDay} · 문장 ${sentIdx + 1} / ${d.sents.length}`;",
     "document.getElementById('sentTag').textContent = `${dayLabel(curLang, curDay)} · 문장 ${sentIdx + 1} / ${d.sents.length}`;"),
    ("title.textContent = 'Day ' + dk;",
     "title.innerHTML = '<span class=\"num-badge\">' + String(dk).padStart(2, '0') + '</span><span class=\"topic\">' + ((DAY_TOPICS[curLang] || [])[dk - 1] || '') + '</span>';"),
    ("openBtn.textContent = '이 Day 열기 →';", "openBtn.textContent = '열기 →';"),
    ("sumEl.textContent = `Day ${dayKeys[0]}~Day ${dayKeys[dayKeys.length - 1]} · 문법 ${totalGrammar}개 · 단어 ${totalWords}개`;",
     "sumEl.textContent = `${String(dayKeys[0]).padStart(2, '0')}~${String(dayKeys[dayKeys.length - 1]).padStart(2, '0')} · 문법 ${totalGrammar}개 · 단어 ${totalWords}개`;"),
    ('aria-label="Day 선택"', 'aria-label="학습 선택"'),
    ('aria-label="이전 Day" title="이전 Day"', 'aria-label="이전" title="이전"'),
    ('aria-label="다음 Day" title="다음 Day"', 'aria-label="다음" title="다음"'),
    ('title="최신 Day로 이동"', 'title="최신으로 이동"'),
    ('placeholder="Day 문법·단어·뜻 검색..."', 'placeholder="문법·단어·뜻 검색..."'),
    ('aria-label="Day 문법·단어·뜻 검색"', 'aria-label="문법·단어·뜻 검색"'),
    ("'모든 Day 접기'", "'모두 접기'"),
    ("'모든 Day 펼치기'", "'모두 펼치기'"),
    ("'Day 문법·단어·뜻 검색...'", "'문법·단어·뜻 검색...'"),
    ("'Day 문법·단어·뜻 검색'", "'문법·단어·뜻 검색'"),
    ('📅 Day별', '📅 순서별'),
    ('Day별 목록에서도', '순서별 목록에서도'),
    ('눌러서 Day별 목록 보기', '눌러서 순서별 목록 보기'),
    ('Day별 목록 보기 →', '순서별 목록 보기 →'),
    ('<span class="tag" id="wordDayTag">Day 1 · 1 / 10</span>',
     '<span class="tag" id="wordDayTag">01 · 1 / 10</span>'),
    # 태국어 บทที่ N → 번호+주제
    ("opt.textContent = d === latest ? `บทที่ ${d} (ล่าสุด)` : `บทที่ ${d}`;",
     "opt.textContent = d === latest ? dayLabel(curLang, d) + ' (ล่าสุด)' : dayLabel(curLang, d);"),
    ("? `🔁 ทบทวน บทที่ ${w.originDay} · ${wordIdx + 1} / ${list.length}`",
     "? `🔁 ทบทวน ${dayLabel(curLang, w.originDay)} · ${wordIdx + 1} / ${list.length}`"),
    (": `บทที่ ${curDay} · ${wordIdx + 1} / ${list.length}`;",
     ": `${dayLabel(curLang, curDay)} · ${wordIdx + 1} / ${list.length}`;"),
    ("document.getElementById('sentTag').textContent = `บทที่ ${curDay} · ประโยค ${sentIdx + 1} / ${d.sents.length}`;",
     "document.getElementById('sentTag').textContent = `${dayLabel(curLang, curDay)} · ประโยค ${sentIdx + 1} / ${d.sents.length}`;"),
    ("document.getElementById('dayProgLabel').textContent = `ความคืบหน้า บทที่ ${curDay} (${pct}%)`;",
     "document.getElementById('dayProgLabel').textContent = `ความคืบหน้า ${dayLabel(curLang, curDay)} (${pct}%)`;"),
    ("title.textContent = 'บทที่ ' + dk;",
     "title.innerHTML = '<span class=\"num-badge\">' + String(dk).padStart(2, '0') + '</span><span class=\"topic\">' + ((DAY_TOPICS[curLang] || [])[dk - 1] || '') + '</span>';"),
    ("openBtn.textContent = 'เปิดบทนี้ →';", "openBtn.textContent = 'เปิด →';"),
    ("sumEl.textContent = `บทที่ ${dayKeys[0]}–บทที่ ${dayKeys[dayKeys.length - 1]} · ไวยากรณ์ ${totalGrammar} ข้อ · คำศัพท์ ${totalWords} คำ`;",
     "sumEl.textContent = `${String(dayKeys[0]).padStart(2, '0')}–${String(dayKeys[dayKeys.length - 1]).padStart(2, '0')} · ไวยากรณ์ ${totalGrammar} ข้อ · คำศัพท์ ${totalWords} คำ`;"),
    ('aria-label="บทก่อนหน้า" title="บทก่อนหน้า"', 'aria-label="ก่อนหน้า" title="ก่อนหน้า"'),
    ('aria-label="บทถัดไป" title="บทถัดไป"', 'aria-label="ถัดไป" title="ถัดไป"'),
    ('title="ไปยังบทล่าสุด"', 'title="ไปยังล่าสุด"'),
    ('aria-label="เลือกบทเรียน"', 'aria-label="เลือกหัวข้อ"'),
    ("'ย่อทุกบท'", "'ย่อทั้งหมด'"),
    ("'ขยายทุกบท'", "'ขยายทั้งหมด'"),
    ('บทที่เลือกมี 8 ข้อ', 'หัวข้อที่เลือกมี 10 ข้อ'),
    ('<span id="dayProgLabel">ความคืบหน้า บทที่ 1</span>',
     '<span id="dayProgLabel">ความคืบหน้า 01</span>'),
    ('<span class="tag" id="wordDayTag">บทที่ 1 · 1 / 10</span>',
     '<span class="tag" id="wordDayTag">01 · 1 / 10</span>'),
    ('<span class="tag" id="sentTag">บทที่ 1 · ประโยค 1 / 6</span>',
     '<span class="tag" id="sentTag">01 · ประโยค 1 / 6</span>'),
]


def inject_day_rename(s):
    """Day/บทที่ 표기를 번호+주제로 바꾼다(멱등)."""
    if "fluentia-day-rename-v1" in s:
        return s
    if "</head>" not in s:
        raise RuntimeError("Day 표기 교체 실패: </head> 없음")
    hits = 0
    for a, b in DAY_RENAME_REPS:
        if a in s:
            hits += s.count(a)
            s = s.replace(a, b)
    if hits < 5:
        raise RuntimeError("Day 표기 교체 실패: 앵커 %d개만 찾음" % hits)
    return s.replace("</head>", DAY_RENAME_HEAD + "</head>", 1)


# ---- 설정 버전 + 업데이트 상태 표시 (fluentia-version-status-v1) ----
VERSION_STATUS_JS = r"""
<script>
/* fluentia-version-status-v1: 설정 열 때 version.json(no-store) 확인해
   "v61 · 최신 버전이에요" / "v60 · 새 버전 v61 업데이트 중…" 표시. 실패 시 버전만. */
(function () {
  function shortVer(v) {
    var m = String(v || '').match(/-v(\d+)/);
    if (!m) return String(v || ''); var n = parseInt(m[1], 10); return 'v' + (n >= 68 ? n - 67 : n);
  }
  function verNum(v) {
    var m = String(v || '').match(/-v(\d+)/);
    return m ? parseInt(m[1], 10) : 0;
  }
  function isThai() {
    return (document.documentElement.lang || '').toLowerCase().indexOf('th') === 0;
  }
  function render(remote) {
    var el = document.getElementById('settingsVersion');
    if (!el || typeof APP_VERSION !== 'string' || APP_VERSION.indexOf('__APP_VERSION__') > -1) return;
    var cur = shortVer(APP_VERSION);
    if (!remote) { el.textContent = cur; return; }
    if (verNum(remote) > verNum(APP_VERSION)) {
      el.textContent = isThai()
        ? cur + ' · กำลังอัปเดตเป็นเวอร์ชันใหม่ ' + shortVer(remote) + '…'
        : cur + ' · 새 버전 ' + shortVer(remote) + ' 업데이트 중…';
    } else {
      el.textContent = isThai() ? cur + ' · เป็นเวอร์ชันล่าสุด' : cur + ' · 최신 버전이에요';
    }
  }
  function check() {
    if (typeof APP_VERSION !== 'string' || APP_VERSION.indexOf('__APP_VERSION__') > -1) return;
    render(null);
    var url = (typeof UPDATE_VERSION_URL === 'string' && UPDATE_VERSION_URL)
      ? UPDATE_VERSION_URL : '../version.json';
    try {
      fetch(url + '?t=' + Date.now(), { cache: 'no-store' })
        .then(function (res) { return res && res.ok ? res.json() : null; })
        .then(function (data) { render(data && typeof data.version === 'string' ? data.version : null); })
        .catch(function () { render(null); });
    } catch (e) { render(null); }
  }
  var btn = document.getElementById('settingsBtn');
  if (btn) btn.addEventListener('click', function () { setTimeout(check, 0); });
  var overlay = document.getElementById('settingsOverlay');
  if (overlay && window.MutationObserver) {
    new MutationObserver(function () {
      if (!overlay.classList.contains('hidden')) check();
    }).observe(overlay, { attributes: true, attributeFilter: ['class'] });
  }
})();
</script>
"""


def inject_version_status(s):
    """설정 버전 상태 표시 스크립트를 </body> 앞에 주입한다(멱등)."""
    if "fluentia-version-status-v1" in s:
        return s
    if "</body>" not in s:
        raise RuntimeError("버전 상태 주입 실패: </body> 없음")
    return s.replace("</body>", VERSION_STATUS_JS + "</body>", 1)


# fluentia-th-settings-v1: 태국어판 설정 라벨 전부 태국어로 (멱등)
_TH_SETTINGS_PAIRS = [
    # 설정 버튼/제목/닫기
    ('id="settingsBtn" aria-label="설정 열기"', 'id="settingsBtn" aria-label="เปิดการตั้งค่า"'),
    ('<h2 id="settingsTitle">⚙️ 설정</h2>', '<h2 id="settingsTitle">⚙️ การตั้งค่า</h2>'),
    ('id="settingsCloseBtn" aria-label="설정 닫기"', 'id="settingsCloseBtn" aria-label="ปิดการตั้งค่า"'),
    # 공지
    ('<h3>📢 공지사항</h3>', '<h3>📢 ประกาศ</h3>'),
    ('<div id="noticeList"><p>공지사항을 불러오는 중이에요…</p></div>',
     '<div id="noticeList"><p>กำลังโหลดประกาศ…</p></div>'),
    ('aria-label="공지 분류"', 'aria-label="ประเภทประกาศ"'),
    ('data-notice-cat="guide">안내</button>', 'data-notice-cat="guide">ข้อมูล</button>'),
    ('data-notice-cat="update">업데이트</button>', 'data-notice-cat="update">อัปเดต</button>'),
    ("empty.textContent = noticeCat === 'update' ? '아직 업데이트 소식이 없어요.' : '아직 안내가 없어요.';",
     "empty.textContent = noticeCat === 'update' ? 'ยังไม่มีอัปเดต' : 'ยังไม่มีข้อมูล';"),
    ("empty.textContent = '아직 공지사항이 없어요.';", "empty.textContent = 'ยังไม่มีประกาศ';"),
    ("box.textContent = '공지사항을 불러오는 중이에요…';", "box.textContent = 'กำลังโหลดประกาศ…';"),
    ("box.textContent = '공지사항을 불러오지 못했어요. 네트워크를 확인해 주세요.';",
     "box.textContent = 'โหลดประกาศไม่สำเร็จ โปรดตรวจสอบเครือข่าย';"),
    # 글자 크기
    ('<h3>글자 크기</h3>', '<h3>ขนาดตัวอักษร</h3>'),
    ('aria-label="글자 크기 선택"', 'aria-label="เลือกขนาดตัวอักษร"'),
    ('data-font-size="normal" aria-pressed="false">보통</button>',
     'data-font-size="normal" aria-pressed="false">ปกติ</button>'),
    ('data-font-size="large" aria-pressed="false">크게</button>',
     'data-font-size="large" aria-pressed="false">ใหญ่</button>'),
    # 음성 속도
    ('<h3>🔊 음성 속도</h3>', '<h3>🔊 ความเร็วเสียง</h3>'),
    ('aria-label="음성 속도 선택"', 'aria-label="เลือกความเร็วเสียง"'),
    ('data-audio-rate="0.8" aria-pressed="false">느리게</button>',
     'data-audio-rate="0.8" aria-pressed="false">ช้า</button>'),
    ('data-audio-rate="1" aria-pressed="false">보통</button>',
     'data-audio-rate="1" aria-pressed="false">ปกติ</button>'),
    ('data-audio-rate="1.2" aria-pressed="false">빠르게</button>',
     'data-audio-rate="1.2" aria-pressed="false">เร็ว</button>'),
    # 문장 자동재생
    ('<p style="margin:10px 0 6px">문장 자동재생</p>',
     '<p style="margin:10px 0 6px">เล่นเสียงอัตโนมัติ</p>'),
    ('aria-label="문장 자동재생 선택"', 'aria-label="เลือกการเล่นเสียงอัตโนมัติ"'),
    ('data-autoplay="off" aria-pressed="false">끄기</button>',
     'data-autoplay="off" aria-pressed="false">ปิด</button>'),
    ('data-autoplay="on" aria-pressed="false">켜기</button>',
     'data-autoplay="on" aria-pressed="false">เปิด</button>'),
    # 하루 목표
    ('<h3 style="margin-top:14px">🎯 하루 목표</h3>',
     '<h3 style="margin-top:14px">🎯 เป้าหมายรายวัน</h3>'),
    ('aria-label="하루 목표 선택"', 'aria-label="เลือกเป้าหมายรายวัน"'),
    ('data-daily-goal="5" aria-pressed="false">5문장</button>',
     'data-daily-goal="5" aria-pressed="false">5 ประโยค</button>'),
    ('data-daily-goal="10" aria-pressed="false">10문장</button>',
     'data-daily-goal="10" aria-pressed="false">10 ประโยค</button>'),
    ('data-daily-goal="20" aria-pressed="false">20문장</button>',
     'data-daily-goal="20" aria-pressed="false">20 ประโยค</button>'),
    ("el.textContent = '오늘 ' + count + ' / ' + goal + '문장' + (count >= goal ? ' · 목표 달성 🎉' : '');",
     "el.textContent = 'วันนี้ ' + count + ' / ' + goal + ' ประโยค' + (count >= goal ? ' · ถึงเป้าหมายแล้ว 🎉' : '') + ;"),
    # 학습 기록 초기화
    ('<h3>학습 기록</h3>', '<h3>บันทึกการเรียน</h3>'),
    ('<p>이 기기에 저장된 진도·퀴즈·즐겨찾기를 지웁니다. 테마와 글자 크기는 유지돼요.</p>',
     '<p>ลบความคืบหน้า แบบทดสอบ และรายการโปรดที่บันทึกในเครื่องนี้ ธีมและขนาดตัวอักษรจะยังคงอยู่</p>'),
    ('id="settingsResetBtn">학습 기록 초기화</button>',
     'id="settingsResetBtn">ล้างบันทึกการเรียน</button>'),
    ("resetBtn.textContent = resetArmed ? '정말 초기화할까요? 다시 누르세요' : '학습 기록 초기화';",
     "resetBtn.textContent = resetArmed ? 'ล้างจริงหรือไม่? กดอีกครั้ง' : 'ล้างบันทึกการเรียน';"),
    # 버전 (상태 표시는 이미 태국어, 기본 문구만)
    ("v.textContent = deployed ? ('앱 버전 ' + APP_VERSION) : '앱 버전 피클 미니앱';",
     "v.textContent = deployed ? ('เวอร์ชันแอป ' + APP_VERSION) : 'เวอร์ชันแอป (มินิแอป)';"),
]


def inject_th_settings(s):
    """태국어판(APP_KEY='th') 설정창 라벨을 전부 태국어로 바꾼다(멱등).

    영어·일본어·통합앱은 건드리지 않고, 학습 콘텐츠(한국어 문장·단어)도
    설정 마크업/문자열의 정확한 맥락으로만 치환해 건드리지 않는다.
    """
    if "APP_KEY = 'th'" not in s and 'Fluentia TH' not in s:
        return s
    for old, new in _TH_SETTINGS_PAIRS:
        s = s.replace(old, new)
    return s


import re

# fluentia-notice-close-v1 + fluentia-settings-bgclose-v3: 옛 기본 공지 제거 + 설정창 빈 곳 탭 닫기 (멱등)
_SETTINGS_BGCLOSE_JS = """<script>
/* fluentia-settings-bgclose-v3: 설정창 빈 곳을 누르면 닫힌다. */
(function () {
  if (window.__fluentiaBgCloseV3) return;
  window.__fluentiaBgCloseV3 = true;
  function overlay() { return document.getElementById('settingsOverlay'); }
  function isOpen(o) { return !!o && !o.classList.contains('hidden'); }
  var lastClose = null;
  function close(o, e) {
    o.classList.add('hidden');
    lastClose = { t: Date.now(), x: e ? e.clientX : -999, y: e ? e.clientY : -999 };
  }
  function isInteractive(t, o) {
    if (!t || t.nodeType !== 1) return false;
    if (t.closest && t.closest('button, a, input, select, textarea, label, summary, [role="button"], [onclick]')) return true;
    for (var el = t; el && el !== o; el = el.parentElement) {
      if (el.onclick) return true;
    }
    return false;
  }
  var down = null;
  document.addEventListener('pointerdown', function (e) {
    var o = overlay();
    if (!isOpen(o)) { down = null; return; }
    if (e.target === o || !o.contains(e.target)) { close(o, e); down = null; return; }
    if (isInteractive(e.target, o)) { down = null; return; }
    var sheet = o.querySelector('.settings-sheet');
    down = { x: e.clientX, y: e.clientY, scroll: sheet ? sheet.scrollTop : 0 };
  }, true);
  document.addEventListener('pointerup', function (e) {
    if (!down) return;
    var d = down; down = null;
    var o = overlay();
    if (!isOpen(o)) return;
    var sheet = o.querySelector('.settings-sheet');
    if (Math.abs(e.clientX - d.x) < 10 && Math.abs(e.clientY - d.y) < 10 &&
        (!sheet || sheet.scrollTop === d.scroll) && !isInteractive(e.target, o)) {
      close(o, e);
    }
  }, true);
  document.addEventListener('pointercancel', function () { down = null; }, true);
  document.addEventListener('click', function (e) {
    if (lastClose && Date.now() - lastClose.t < 600 &&
        Math.abs(e.clientX - lastClose.x) < 40 && Math.abs(e.clientY - lastClose.y) < 40) {
      lastClose = null;
      e.preventDefault();
      e.stopPropagation();
      return;
    }
    var o = overlay();
    if (!isOpen(o)) return;
    if (e.target === o || !o.contains(e.target)) close(o, e);
  }, true);
})();
</script>
"""

_SETTINGS_BGCLOSE_OLD = re.compile(
    r"<script>\n/\* fluentia-settings-bgclose-v[12]:.*?</script>\n", re.S)


def inject_notice_close(s):
    """기본 공지 폴백에서 삭제된 공지 항목을 빼고, 빈 곳 탭 닫기 v3를 보장한다(멱등)."""
    s = re.sub(r"[ \t]*\{ id: '2026-12-21-settings-notice'[^\n]*\}\n", "", s)
    if "fluentia-settings-bgclose-v3" in s:
        return s
    if "fluentia-settings-bgclose-v1" in s or "fluentia-settings-bgclose-v2" in s:
        s, n = _SETTINGS_BGCLOSE_OLD.subn(lambda m: _SETTINGS_BGCLOSE_JS, s, count=1)
        if n != 1:
            raise RuntimeError("bgclose 구버전 블록 교체 실패")
        return s
    if 'id="settingsOverlay"' in s:
        if "</body>" not in s:
            raise RuntimeError("설정 빈 곳 닫기 주입 실패: </body> 없음")
        s = s.replace("</body>", _SETTINGS_BGCLOSE_JS + "</body>", 1)
    return s


# fluentia-theme-color-v1: 언어 강조색 테마 연동 + 새 테마 5종 (멱등)
_THEME_COLOR_CSS = '<style>\n/* fluentia-theme-color-v1: 언어 강조색(--jp/--kr)은 고정색이 아니라 선택 테마 accent를 따른다. */\nhtml[data-theme="ocean"] { --bg:#E6F2FB; --surface:#FFFFFF; --surface-sub:#D2E7F7; --ink:#102A43; --ink-muted:#3D5A73; --line:#A9CDE8; --accent:#0369A1; --accent-soft:#CFEAFB; --accent-ink:#075985; --shadow:0 2px 10px rgba(16,42,67,.09); }\nhtml[data-theme="sunset"] { --bg:#FFF1E6; --surface:#FFFDF9; --surface-sub:#FFE3CC; --ink:#3A2113; --ink-muted:#6E4A33; --line:#F2C49B; --accent:#C2410C; --accent-soft:#FFE0CC; --accent-ink:#9A3412; --shadow:0 2px 10px rgba(58,33,19,.09); }\nhtml[data-theme="lavender"] { --bg:#F1EDFB; --surface:#FFFFFF; --surface-sub:#E3DBF7; --ink:#241B3A; --ink-muted:#554A73; --line:#C6B9E8; --accent:#6D28D9; --accent-soft:#E4DBFB; --accent-ink:#5B21B6; --shadow:0 2px 10px rgba(36,27,58,.09); }\nhtml[data-theme="mint"] { --bg:#E7F8F0; --surface:#FFFFFF; --surface-sub:#CFEFE0; --ink:#12312A; --ink-muted:#3F6055; --line:#A7DCC6; --accent:#047857; --accent-soft:#CFF3E2; --accent-ink:#065F46; --shadow:0 2px 10px rgba(18,49,42,.09); }\nhtml[data-theme="mono"] { --bg:#F4F4F5; --surface:#FFFFFF; --surface-sub:#E4E4E7; --ink:#18181B; --ink-muted:#52525B; --line:#C9C9CF; --accent:#3F3F46; --accent-soft:#E4E4E7; --accent-ink:#27272A; --shadow:0 2px 10px rgba(24,24,27,.09); }\n@media (prefers-color-scheme: dark) {\n  html[data-theme="ocean"] { --bg:#081826; --surface:#10283D; --surface-sub:#173650; --ink:#EAF4FC; --ink-muted:#A8C6DE; --line:#2A4A66; --accent:#38BDF8; --accent-soft:#0C3A56; --accent-ink:#BAE6FD; }\n  html[data-theme="sunset"] { --bg:#241207; --surface:#331A0B; --surface-sub:#452610; --ink:#FFF3E8; --ink-muted:#E3BFA3; --line:#5F3A20; --accent:#FB923C; --accent-soft:#4A2408; --accent-ink:#FED7AA; }\n  html[data-theme="lavender"] { --bg:#171126; --surface:#221840; --surface-sub:#2E2154; --ink:#F3EFFF; --ink-muted:#C4B8E8; --line:#46356E; --accent:#A78BFA; --accent-soft:#33235E; --accent-ink:#DDD6FE; }\n  html[data-theme="mint"] { --bg:#07211A; --surface:#0E3026; --surface-sub:#164033; --ink:#E9FBF3; --ink-muted:#A9D6C2; --line:#265444; --accent:#34D399; --accent-soft:#0B3D2C; --accent-ink:#A7F3D0; }\n  html[data-theme="mono"] { --bg:#101012; --surface:#1C1C1F; --surface-sub:#29292E; --ink:#F4F4F5; --ink-muted:#B8B8C0; --line:#3A3A40; --accent:#D4D4D8; --accent-soft:#2E2E33; --accent-ink:#FAFAFA; }\n}\n:root, html[data-theme] {\n  --jp: var(--accent); --jp-soft: var(--accent-soft);\n  --kr: var(--accent); --kr-soft: var(--accent-soft);\n}\n.lang-btn.active-jp, .jp-mode .grammar-banner, .jp-mode .quiz-banner,\n.jp-mode .day-latest-btn, .kr-mode .grammar-banner, .kr-mode .quiz-banner,\n.kr-mode .day-latest-btn { color: var(--accent-ink); }\n.jp-mode .card.playing, .kr-mode .card.playing {\n  box-shadow: 0 0 0 3px var(--accent-soft), 0 6px 18px color-mix(in srgb, var(--accent) 18%, transparent);\n}\n</style>\n'
_NEW_THEMES = [('ocean', '#38BDF8', '🐠 바다', '🐠 ทะเล'), ('sunset', '#FB923C', '🌇 노을', '🌇 ยามเย็น'), ('lavender', '#A78BFA', '🪻 라벤더', '🪻 ลาเวนเดอร์'), ('mint', '#34D399', '🍃 민트', '🍃 มินต์'), ('mono', '#A1A1AA', '⚫ 모노', '⚫ โมโน')]


def inject_theme_color(s):
    """언어 강조색 테마 연동 + 새 테마 5종(바다·노을·라벤더·민트·모노)을 보장한다(멱등)."""
    if "fluentia-theme-color-v1" in s:
        return s
    if "</head>" not in s:
        raise RuntimeError("테마 색상 주입 실패: </head> 없음")
    s = s.replace("</head>", _THEME_COLOR_CSS + "</head>", 1)
    # 저장된 테마 복원 허용 목록 + 테마 선택 JS 목록에 새 테마 추가
    s = s.replace(
        "['snow','spring','summer','autumn','nature']",
        "['snow','spring','summer','autumn','nature','ocean','sunset','lavender','mint','mono']",
    )
    s = s.replace(
        "['snow', 'spring', 'summer', 'autumn', 'nature']",
        "['snow', 'spring', 'summer', 'autumn', 'nature', 'ocean', 'sunset', 'lavender', 'mint', 'mono']",
    )
    # 테마 선택 버튼 추가 (태국어판은 태국어 라벨)
    thai = "ธรรมชาติ" in s or "APP_KEY = 'th'" in s or "Fluentia TH" in s
    m = re.search(
        r'(?P<indent>[ \t]*)<button type="button" class="theme-btn" '
        r'data-theme-option="nature"[^>]*>.*?</button>',
        s,
    )
    if m and 'data-theme-option="ocean"' not in s:
        indent = m.group("indent")
        btns = "".join(
            '\n%s<button type="button" class="theme-btn" data-theme-option="%s" '
            'aria-pressed="false"><span class="theme-dot" style="background:%s"></span>%s</button>'
            % (indent, key, dot, label_th if thai else label_ko)
            for key, dot, label_ko, label_th in _NEW_THEMES
        )
        s = s[: m.end()] + btns + s[m.end() :]
    return s


# fluentia-wordbank-v1: 단어 도감 확장 연동 (멱등)
def inject_wordbank(s):
    """단어 도감(뱅크) 확장 연동(멱등): 동적 퀴즈 풀에 도감 단어 포함,
    품사·영역 표시/검색, TTS 듣기 버튼, 검색 결과 그룹당 100개 상한."""
    if "fluentia-wordbank-v1" in s:
        return s
    if "function dynWordPool(lang) {" not in s:
        return s
    # 1) 동적 퀴즈 풀에 도감 단어 추가 (레벨에 맞는 급수만)
    old = """  Object.values(days).forEach(d => {
    (d.words || []).forEach(w => {
      if (!w || !w.w || !w.m) return;
      const k = dynNorm(w.w) + '|' + dynNorm(w.m);
      if (seen.has(k)) return;
      seen.add(k); out.push(w);
    });
  });
  return out;
}"""
    new = """  Object.values(days).forEach(d => {
    (d.words || []).forEach(w => {
      if (!w || !w.w || !w.m) return;
      const k = dynNorm(w.w) + '|' + dynNorm(w.m);
      if (seen.has(k)) return;
      seen.add(k); out.push(w);
    });
  });
  /* fluentia-wordbank-v1: 단어 도감 단어도 동적 퀴즈 풀에 포함(현재 레벨 급수만) */
  try {
    const bankLevels = { enz: ['A2'], eni: ['A2', 'B1'], en: ['B1', 'B2'], enm: ['B2', 'C1'], ena: ['C1'],
      n5: ['N5'], n4: ['N4'], n3: ['N3'], n2: ['N2'], n1: ['N1'], jp: ['N5', 'N4', 'N3', 'N2', 'N1'] }[lang];
    const bankLang = (lang === 'jp' || /^n[1-5]$/.test(lang)) ? 'jp'
      : (['enz', 'eni', 'en', 'enm', 'ena'].indexOf(lang) >= 0 ? 'en' : null);
    if (bankLevels && bankLang && typeof BANK_VOCAB !== 'undefined') {
      (BANK_VOCAB[bankLang] || []).forEach((w, i) => {
        if (!w || !w.w || !w.m || bankLevels.indexOf(w.level) < 0) return;
        const k = dynNorm(w.w) + '|' + dynNorm(w.m);
        if (seen.has(k)) return;
        seen.add(k);
        out.push({ id: 'bank_' + bankLang + '_' + i, w: w.w, m: w.m, ex: w.ex || '' });
      });
    }
  } catch (e) {}
  return out;
}"""
    assert old in s, "dynWordPool anchor"
    s = s.replace(old, new, 1)
    # 2) 검색 hay에 품사·영역 포함
    s = s.replace(
        "const hay = idxNorm([groupName || '', item.w, item.r, item.m, item.ex, item.level].join(' '));",
        "const hay = idxNorm([groupName || '', item.w, item.r, item.m, item.ex, item.level, item.pos, item.cat].join(' '));", 1)
    # 3) 검색 결과 그룹당 100개 상한(렌더링 성능)
    s = s.replace(
        "const pageItems = searching ? items : items.slice(vPage * BANK_PAGE_SIZE, vPage * BANK_PAGE_SIZE + BANK_PAGE_SIZE);",
        "const pageItems = searching ? items.slice(0, 100) : items.slice(vPage * BANK_PAGE_SIZE, vPage * BANK_PAGE_SIZE + BANK_PAGE_SIZE);", 1)
    # 4) 상세: 품사·영역 표시 + TTS 듣기 버튼(음원 없는 단어 폴백)
    old_detail = """        const mean = document.createElement('p');
        mean.className = 'idx-word-mean';
        mean.textContent = item.r ? `${item.r} — ${item.m}` : item.m;
        detail.appendChild(mean);"""
    new_detail = """        const mean = document.createElement('p');
        mean.className = 'idx-word-mean';
        mean.textContent = (item.pos ? item.pos + ' · ' : '') + (item.r ? `${item.r} — ${item.m}` : item.m)
          + (item.cat ? ' (' + item.cat + ')' : '');
        detail.appendChild(mean);
        const speakBtn = document.createElement('button');
        speakBtn.type = 'button';
        speakBtn.className = 'btn';
        speakBtn.textContent = '🔊 듣기';
        speakBtn.onclick = () => {
          if (typeof playItemAudio === 'function') {
            playItemAudio('bank_' + bankLangKey() + '_' + item.w, item.w,
              bankLangKey() === 'jp' ? 'ja-JP' : 'en-US', speakBtn, '🔊 듣기');
          }
        };
        detail.appendChild(speakBtn);"""
    if old_detail in s:
        s = s.replace(old_detail, new_detail, 1)
    return s


# fluentia-wrongnote-v1: 오답노트 자동생성+해설 (멱등)
WRONGNOTE_JS = r"""
<style>
/* fluentia-wrongnote-v1 */
.wn-entry{border:1px solid var(--border,#e5e7eb);border-radius:12px;padding:12px 14px;margin:10px 0;background:var(--surface,#fff)}
.wn-entry.resolved{opacity:.65}
.wn-meta{font-size:12px;color:var(--ink-muted,#6b7280);margin-bottom:6px;font-weight:700}
.wn-q{font-size:15px;font-weight:700;line-height:1.55;margin:0 0 8px;white-space:pre-wrap}
.wn-line{font-size:14px;line-height:1.6;margin:2px 0}
.wn-my{color:var(--bad,#dc2626);font-weight:700}
.wn-ans{color:var(--ok,#15803d);font-weight:800}
.wn-exp{font-size:14px;line-height:1.65;margin:8px 0 0;padding:10px 12px;border-radius:10px;background:var(--surface-sub,#f3f4f6)}
.wn-head{display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap}
.wn-actions{display:flex;gap:8px;flex-wrap:wrap;margin:10px 0}
.wn-empty{font-size:14px;color:var(--ink-muted,#6b7280);line-height:1.6}
.wn-toggle{font-size:13px;display:flex;align-items:center;gap:6px}
#wnQuizBtn{margin:0 0 12px}
</style>
<script>
/* fluentia-wrongnote-v1: 오답노트 자동생성 + 해설 보강.
   틀린 문제(오늘의 퀴즈 문법·동적, 도감 비교퀴즈)를 언어별 localStorage에 자동 기록.
   같은 문제는 횟수·최근일 갱신, 다시 맞히면 해결 표시. 기존 quiz_wrong_* 기록 마이그레이션. */
(function () {
  var TH = (document.documentElement.lang || '').toLowerCase().indexOf('th') === 0;
  var L = TH ? {
    title: '📓 สมุดข้อที่ตอบผิด', retry: 'ทำข้อที่ผิดอีกครั้ง', clear: 'ล้างสมุด',
    empty: 'ยังไม่มีข้อที่ตอบผิด ข้อที่ตอบผิดจะถูกบันทึกที่นี่อัตโนมัติ',
    my: 'คำตอบของฉัน', ans: 'คำตอบที่ถูก', exp: 'คำอธิบาย', times: 'ผิด {n} ครั้ง',
    resolved: '✅ แก้ได้แล้ว', showResolved: 'แสดงข้อที่แก้ได้แล้ว', more: 'ดูเพิ่มเติม',
    confirmClear: 'ล้างสมุดข้อที่ตอบผิดทั้งหมดไหม?', old: 'บันทึกเดิม', view: '📓 สมุดข้อที่ตอบผิด {n} ข้อ'
  } : {
    title: '📓 오답노트', retry: '오답만 다시 풀기', clear: '오답노트 초기화',
    empty: '아직 틀린 문제가 없어요. 퀴즈에서 틀리면 여기에 자동으로 기록돼요.',
    my: '내 답', ans: '정답', exp: '해설', times: '{n}번 틀림',
    resolved: '✅ 해결했어요', showResolved: '해결한 문제도 보기', more: '더 보기',
    confirmClear: '오답노트를 전부 지울까요?', old: '기존 기록', view: '📓 오답노트 {n}개 보기'
  };
  function normLang(lang) {
    lang = String(lang || '');
    if (TH) return 'th';
    if (lang === 'jp' || /^n[1-5]$/.test(lang)) return 'jp';
    return 'en';
  }
  function curNorm() {
    if (TH) return 'th';
    try { return normLang(typeof curLang !== 'undefined' ? curLang : 'en'); } catch (e) { return 'en'; }
  }
  function key(lang) { return 'fluentia_wrongnote_' + normLang(lang); }
  function load(lang) {
    try {
      var arr = JSON.parse(localStorage.getItem(key(lang)) || '[]');
      return Array.isArray(arr) ? arr : [];
    } catch (e) { return []; }
  }
  function save(lang, arr) {
    try { localStorage.setItem(key(lang), JSON.stringify(arr.slice(0, 300))); } catch (e) {}
  }
  function today() {
    var d = new Date();
    return d.getFullYear() + '-' + String(d.getMonth() + 1).padStart(2, '0') + '-' + String(d.getDate()).padStart(2, '0');
  }
  window.wnExp = function (q) {
    if (!q) return '';
    if (q.exp) return q.exp;
    var ans = q.choices && q.choices[q.ans];
    if (q.wnWord) {
      var s = q.wnWord + ' = ' + (q.wnMeaning || '');
      if (q.wnPos) s += ' (' + q.wnPos + ')';
      if (q.wnEx) s += ' · ' + q.wnEx;
      return s;
    }
    return TH ? ('คำตอบที่ถูกคือ «' + ans + '»') : ('정답은 「' + ans + '」이에요.');
  };
  window.wnRecord = function (lang, q, chosen) {
    if (!q || !q.id || typeof chosen !== 'number') return;
    var nl = normLang(lang);
    var arr = load(nl);
    var i = -1;
    for (var k = 0; k < arr.length; k++) if (arr[k].id === q.id) { i = k; break; }
    if (chosen === q.ans) {
      if (i >= 0 && !arr[i].resolved) { arr[i].resolved = true; arr[i].resolvedDate = today(); save(nl, arr); }
    } else {
      var entry = {
        id: q.id, q: q.q, choices: q.choices, ans: q.ans, my: chosen,
        exp: window.wnExp(q), date: today(), count: 1, resolved: false
      };
      if (i >= 0) { entry.count = (arr[i].count || 1) + 1; entry.firstDate = arr[i].firstDate || arr[i].date; arr.splice(i, 1); }
      arr.unshift(entry);
      save(nl, arr);
    }
    renderNote();
  };
  function migrate() {
    if (TH) return;
    ['en', 'jp'].forEach(function (nl) {
      var flag = 'fluentia_wrongnote_migrated_' + nl;
      try { if (localStorage.getItem(flag)) return; } catch (e) { return; }
      var ids = [];
      try {
        Object.keys(localStorage).forEach(function (k) {
          if (k.indexOf('quiz_wrong_') === 0 && normLang(k.slice(11)) === nl) {
            (JSON.parse(localStorage.getItem(k) || '[]') || []).forEach(function (id) {
              if (ids.indexOf(id) < 0) ids.push(id);
            });
          }
        });
      } catch (e) {}
      if (ids.length && typeof DATA !== 'undefined') {
        var byId = {};
        Object.values(DATA).forEach(function (d) {
          ((d && d.quizPool) || []).forEach(function (q) { if (q && q.id) byId[q.id] = q; });
        });
        var arr = load(nl);
        ids.forEach(function (id) {
          var q = byId[id];
          if (!q || arr.some(function (e) { return e.id === id; })) return;
          arr.push({ id: id, q: q.q, choices: q.choices, ans: q.ans, my: -1,
                     exp: window.wnExp(q), date: '', count: 1, resolved: false });
        });
        save(nl, arr);
      }
      try { localStorage.setItem(flag, '1'); } catch (e) {}
    });
  }
  var showResolved = false, showCount = 20;
  function unresolved(lang) { return load(lang).filter(function (e) { return !e.resolved; }); }
  function retry() {
    var lang = curNorm();
    var items = unresolved(lang).slice(0, 10).map(function (e) {
      return { id: e.id, q: e.q, choices: e.choices, ans: e.ans, exp: e.exp, dyn: 1 };
    });
    if (!items.length) return;
    var st = {
      day: (typeof quizDayKey === 'function') ? quizDayKey() : today(),
      dyn: 2, items: items, ids: items.map(function (q) { return q.id; }),
      orders: items.map(function (q) {
        var o = q.choices.map(function (_, i) { return i; });
        return (typeof shuffleArr === 'function') ? shuffleArr(o) : o;
      }),
      answers: {}, prevIds: []
    };
    if (TH) { if (typeof saveQuizState === 'function') saveQuizState(st); }
    else if (typeof saveQuizState === 'function') saveQuizState(curLang, st);
    if (typeof setQuizMode === 'function') setQuizMode('daily');
    if (typeof switchTab === 'function') switchTab('quiz');
    if (typeof renderQuiz === 'function') renderQuiz();
  }
  function el(tag, cls, text) {
    var e = document.createElement(tag);
    if (cls) e.className = cls;
    if (text != null) e.textContent = text;
    return e;
  }
  function renderNote() {
    var host = document.getElementById('wnSection');
    var lang = curNorm();
    var all = load(lang);
    var open = all.filter(function (e) { return !e.resolved; });
    var qb = document.getElementById('wnQuizBtn');
    if (qb) qb.textContent = L.view.replace('{n}', open.length);
    if (!host) return;
    host.innerHTML = '';
    var head = el('div', 'wn-head');
    head.appendChild(el('h3', '', L.title + ' (' + open.length + ')'));
    var tog = el('label', 'wn-toggle');
    var cb = document.createElement('input'); cb.type = 'checkbox'; cb.checked = showResolved;
    cb.onchange = function () { showResolved = cb.checked; renderNote(); };
    tog.appendChild(cb); tog.appendChild(document.createTextNode(L.showResolved));
    head.appendChild(tog);
    host.appendChild(head);
    var actions = el('div', 'wn-actions');
    var rb = el('button', 'btn', '🔁 ' + L.retry); rb.type = 'button';
    rb.disabled = !open.length; rb.onclick = retry;
    var clr = el('button', 'btn', L.clear); clr.type = 'button';
    clr.disabled = !all.length;
    clr.onclick = function () {
      if (!window.confirm(L.confirmClear)) return;
      save(lang, []);
      if (!TH) { try { localStorage.removeItem('quiz_wrong_' + (typeof curLang !== 'undefined' ? curLang : lang)); } catch (e) {} }
      renderNote();
      if (typeof updateQuizRetryBar === 'function') updateQuizRetryBar();
    };
    actions.appendChild(rb); actions.appendChild(clr);
    host.appendChild(actions);
    var list = showResolved ? all : open;
    if (!list.length) { host.appendChild(el('p', 'wn-empty', L.empty)); return; }
    list.slice(0, showCount).forEach(function (e) {
      var card = el('div', 'wn-entry' + (e.resolved ? ' resolved' : ''));
      var meta = (e.date || L.old) + ' · ' + L.times.replace('{n}', e.count || 1)
        + (e.resolved ? ' · ' + L.resolved : '');
      card.appendChild(el('div', 'wn-meta', meta));
      card.appendChild(el('p', 'wn-q', e.q));
      if (typeof e.my === 'number' && e.my >= 0 && e.choices[e.my] != null) {
        var my = el('p', 'wn-line');
        my.appendChild(document.createTextNode('❌ ' + L.my + ': '));
        my.appendChild(el('span', 'wn-my', e.choices[e.my]));
        card.appendChild(my);
      }
      var an = el('p', 'wn-line');
      an.appendChild(document.createTextNode('⭕ ' + L.ans + ': '));
      an.appendChild(el('span', 'wn-ans', e.choices[e.ans]));
      card.appendChild(an);
      card.appendChild(el('p', 'wn-exp', '💡 ' + L.exp + ' — ' + (e.exp || '')));
      host.appendChild(card);
    });
    if (list.length > showCount) {
      var more = el('button', 'btn', L.more + ' (' + (list.length - showCount) + ')');
      more.type = 'button';
      more.onclick = function () { showCount += 20; renderNote(); };
      host.appendChild(more);
    }
  }
  function init() {
    migrate();
    var record = document.getElementById('tab-record');
    if (record && !document.getElementById('wnSection')) {
      var sec = document.createElement('div');
      sec.className = 'card'; sec.id = 'wnSection';
      record.insertBefore(sec, record.firstChild);
    }
    var quiz = document.getElementById('tab-quiz');
    if (quiz && !document.getElementById('wnQuizBtn')) {
      var b = document.createElement('button');
      b.type = 'button'; b.className = 'btn'; b.id = 'wnQuizBtn';
      b.onclick = function () { if (typeof switchTab === 'function') switchTab('record'); renderNote(); };
      var sw = document.getElementById('quizModeSwitch');
      if (sw && sw.nextSibling) quiz.insertBefore(b, sw.nextSibling);
      else quiz.insertBefore(b, quiz.firstChild);
    }
    document.querySelectorAll('.tab-btn').forEach(function (t) {
      t.addEventListener('click', function () { setTimeout(renderNote, 0); });
    });
    ['langEnBtn', 'langJpBtn'].forEach(function (id) {
      var b = document.getElementById(id);
      if (b) b.addEventListener('click', function () { setTimeout(renderNote, 0); });
    });
    renderNote();
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init);
  else init();
})();
</script>
"""

def inject_wrongnote(s):
    """오답노트 자동생성+해설 보강+표시버전 v1 리셋 주입(멱등)."""
    if "fluentia-wrongnote-v1" in s:
        return s
    # 1) 오늘의 퀴즈 답 기록 훅 (EN/JP/all)
    old = "if (q && !q.dyn) recordQuizResult(lang, qid, origIdx === q.ans);"
    if old in s:
        s = s.replace(old, old + "\n  if (q && window.wnRecord) wnRecord(lang, q, origIdx);", 1)
    else:
        # 태국어판: answerQuiz 안에 훅
        old_th = "st.answers[qid] = origIdx;\n  saveQuizState(st);\n  renderQuiz();"
        if old_th not in s:
            raise RuntimeError("오답노트 주입 실패: answerQuiz 앵커 없음")
        s = s.replace(old_th,
                      "st.answers[qid] = origIdx;\n  saveQuizState(st);\n"
                      "  var _wq = quizItemsById(st)[qid];\n"
                      "  if (_wq && window.wnRecord) wnRecord('th', _wq, origIdx);\n"
                      "  renderQuiz();", 1)
    # 2) 도감 비교퀴즈: 문제 id 부여 + 답 기록 훅
    old_bank = "return { q: src.q, choices: order.map(i => src.choices[i]), ans: order.indexOf(src.ans), exp: src.exp };"
    if old_bank not in s:
        raise RuntimeError("오답노트 주입 실패: 비교퀴즈 앵커 없음")
    s = s.replace(old_bank,
                  "return { id: 'bankq_' + key + '_' + idx, q: src.q, choices: order.map(i => src.choices[i]), ans: order.indexOf(src.ans), exp: src.exp };", 1)
    old_click = "b.onclick = () => { bankQuizAnswers[curLang + qi] = ci; renderBankQuiz(); };"
    if old_click not in s:
        raise RuntimeError("오답노트 주입 실패: 비교퀴즈 클릭 앵커 없음")
    s = s.replace(old_click,
                  "b.onclick = () => { bankQuizAnswers[curLang + qi] = ci; "
                  "if (window.wnRecord) wnRecord(bankLangKey(), q, ci); renderBankQuiz(); };", 1)
    # 3) 해설 표시: exp 없으면 자동 생성 + 해설 라벨
    s = s.replace("`❌ 오답 · 정답: ${q.choices[q.ans]} — `) + q.exp;",
                  "`❌ 오답 · 정답: ${q.choices[q.ans]} — 해설: `) + (q.exp || (window.wnExp ? wnExp(q) : ''));")
    s = s.replace("'⭕ 정답! ' : `❌ 오답",
                  "'⭕ 정답! 해설: ' : `❌ 오답")
    s = s.replace("`❌ ผิด · คำตอบที่ถูก: ${q.choices[q.ans]} — `) + q.exp;",
                  "`❌ ผิด · คำตอบที่ถูก: ${q.choices[q.ans]} — คำอธิบาย: `) + (q.exp || (window.wnExp ? wnExp(q) : ''));")
    s = s.replace("'⭕ ถูกต้อง! ' : `❌ ผิด",
                  "'⭕ ถูกต้อง! คำอธิบาย: ' : `❌ ผิด")
    # 4) 동적 단어 문제에 단어 정보 실어 해설 자동 생성에 사용
    old_dyn = "ans: choices.indexOf(answerText), exp: exp, dyn: 1, wordId: word.id"
    if old_dyn in s:
        s = s.replace(old_dyn,
                      "ans: choices.indexOf(answerText), exp: exp, dyn: 1, wordId: word.id, "
                      "wnWord: word.w, wnMeaning: word.m, wnPos: word.pos || '', wnEx: word.ex || ''", 1)
    # 5) 표시 버전 v1 리셋: 내부 빌드 68부터 표시 v1 (68→v1, 69→v2…)
    old_short = "return m ? 'v' + m[1] : String(v || '');"
    if old_short in s:
        s = s.replace(old_short,
                      "if (!m) return String(v || ''); var n = parseInt(m[1], 10); "
                      "return 'v' + (n >= 68 ? n - 67 : n);", 1)
    if "</body>" not in s:
        raise RuntimeError("오답노트 주입 실패: </body> 없음")
    return s.replace("</body>", WRONGNOTE_JS + "</body>", 1)


# fluentia-quiz-retry-v1: 퀴즈 답 취소·변경 (멱등)
QUIZ_RETRY_JS = r"""
<style>
/* fluentia-quiz-retry-v1 */
.quiz-retry-hint{font-size:12.5px;color:var(--ink-muted,#6b7280);margin:8px 2px 0;line-height:1.5}
#quizList .quiz-choice:not(:disabled),#bankQuizCards .quiz-choice:not(:disabled){cursor:pointer}
</style>
<script>
/* fluentia-quiz-retry-v1: 답한 보기 재클릭=취소, 다른 보기 클릭=답 변경.
   점수는 답 상태로 계산돼 최종 답 기준. 오답노트·틀린문제 기록은
   세션 첫 답 전 스냅샷으로 되돌린 뒤 최종 답만 다시 기록해 중복 방지. */
(function () {
  var TH = (document.documentElement.lang || '').toLowerCase().indexOf('th') === 0;
  var sessions = {};
  function normLang(lang) {
    lang = String(lang || '');
    if (TH) return 'th';
    if (lang === 'jp' || /^n[1-5]$/.test(lang)) return 'jp';
    return 'en';
  }
  function noteKey(lang) { return 'fluentia_wrongnote_' + normLang(lang); }
  function loadNote(lang) {
    try {
      var arr = JSON.parse(localStorage.getItem(noteKey(lang)) || '[]');
      return Array.isArray(arr) ? arr : [];
    } catch (e) { return []; }
  }
  function saveNote(lang, arr) {
    try { localStorage.setItem(noteKey(lang), JSON.stringify(arr.slice(0, 300))); } catch (e) {}
  }
  function snapshot(lang, q, trackWrong) {
    var arr = loadNote(lang);
    var idx = -1;
    for (var i = 0; i < arr.length; i++) if (arr[i].id === q.id) { idx = i; break; }
    var snap = {
      entry: idx >= 0 ? JSON.parse(JSON.stringify(arr[idx])) : null,
      index: idx,
      wasWrong: false
    };
    if (trackWrong && typeof loadWrongQuizIds === 'function') {
      try { snap.wasWrong = loadWrongQuizIds(lang).indexOf(q.id) >= 0; } catch (e) {}
    }
    return snap;
  }
  function restore(lang, q, snap, trackWrong) {
    var arr = loadNote(lang).filter(function (e) { return e.id !== q.id; });
    if (snap.entry) arr.splice(Math.min(Math.max(snap.index, 0), arr.length), 0, snap.entry);
    saveNote(lang, arr);
    if (trackWrong && typeof recordQuizResult === 'function') {
      recordQuizResult(lang, q.id, !snap.wasWrong);
    }
    if (typeof window.wnRender === 'function') window.wnRender();
  }
  window.qrRecord = function (lang, q, chosen, sessionKey, trackWrong) {
    if (!q || !q.id) return;
    var key = String(sessionKey || '') + '|' + normLang(lang) + '|' + q.id;
    var sess = sessions[key];
    if (!sess) {
      sess = sessions[key] = { snap: snapshot(lang, q, trackWrong), trackWrong: !!trackWrong };
    } else if (!(chosen === q.ans && !sess.snap.entry)) {
      /* 최종 정답이고 기존 기록이 없으면, 이번에 틀렸던 기록은 해결 표시로 남긴다.
         그 외에는 스냅샷으로 되돌린 뒤 최종 답만 기록해 횟수 중복을 막는다. */
      restore(lang, q, sess.snap, sess.trackWrong);
    }
    if (trackWrong && typeof recordQuizResult === 'function') {
      recordQuizResult(lang, q.id, chosen === q.ans);
    }
    if (typeof window.wnRecord === 'function') window.wnRecord(lang, q, chosen);
  };
  window.qrReset = function (lang, q, sessionKey, trackWrong) {
    if (!q || !q.id) return;
    var key = String(sessionKey || '') + '|' + normLang(lang) + '|' + q.id;
    var sess = sessions[key];
    if (sess) {
      restore(lang, q, sess.snap, sess.trackWrong);
      delete sessions[key];
    }
  };
})();
</script>
"""

def inject_quiz_retry(s):
    """퀴즈 답 취소·변경 주입(멱등). inject_wrongnote·inject_dynamic_quiz 뒤에 호출."""
    if "fluentia-quiz-retry-v1" in s:
        return s
    # 1) 오늘의 퀴즈: 답한 뒤에도 보기 클릭 가능
    old_daily = (
        "      if (answered) {\n"
        "        b.disabled = true;\n"
        "        if (origIdx === q.ans) b.classList.add('correct');\n"
        "        else if (origIdx === chosen) b.classList.add('wrong');\n"
        "      } else {\n"
        "        b.onclick = () => answerQuiz(qid, origIdx);\n"
        "      }"
    )
    if old_daily not in s:
        raise RuntimeError("퀴즈 다시풀기 주입 실패: 오늘의 퀴즈 보기 앵커 없음")
    s = s.replace(old_daily, (
        "      if (answered) {\n"
        "        if (origIdx === q.ans) b.classList.add('correct');\n"
        "        else if (origIdx === chosen) b.classList.add('wrong');\n"
        "      }\n"
        "      b.setAttribute('aria-pressed', answered && origIdx === chosen ? 'true' : 'false');\n"
        "      b.onclick = () => answerQuiz(qid, origIdx);"
    ), 1)
    # 2) 도감 비교퀴즈: 답한 뒤에도 보기 클릭 가능 + 같은 보기 재클릭 취소
    old_bank = (
        "      if (typeof chosen === 'number') {\n"
        "        b.disabled = true;\n"
        "        if (ci === q.ans) b.classList.add('correct');\n"
        "        else if (ci === chosen) b.classList.add('wrong');\n"
        "      } else {\n"
        "        b.onclick = () => { bankQuizAnswers[curLang + qi] = ci; "
        "if (window.wnRecord) wnRecord(bankLangKey(), q, ci); renderBankQuiz(); };\n"
        "      }"
    )
    if old_bank not in s:
        raise RuntimeError("퀴즈 다시풀기 주입 실패: 비교퀴즈 보기 앵커 없음")
    s = s.replace(old_bank, (
        "      if (typeof chosen === 'number') {\n"
        "        if (ci === q.ans) b.classList.add('correct');\n"
        "        else if (ci === chosen) b.classList.add('wrong');\n"
        "      }\n"
        "      b.setAttribute('aria-pressed', typeof chosen === 'number' && ci === chosen ? 'true' : 'false');\n"
        "      b.onclick = () => {\n"
        "        var _sk = 'bank|' + bankLangKey() + '|' + ((set.indices || []).join(','));\n"
        "        if (bankQuizAnswers[curLang + qi] === ci) {\n"
        "          delete bankQuizAnswers[curLang + qi];\n"
        "          if (window.qrReset) qrReset(bankLangKey(), q, _sk, false);\n"
        "        } else {\n"
        "          bankQuizAnswers[curLang + qi] = ci;\n"
        "          if (window.qrRecord) qrRecord(bankLangKey(), q, ci, _sk, false);\n"
        "          else if (window.wnRecord) wnRecord(bankLangKey(), q, ci);\n"
        "        }\n"
        "        renderBankQuiz();\n"
        "      };"
    ), 1)
    # 3) answerQuiz: 같은 보기 재클릭 취소, 다른 보기 답 변경
    old_ans_en = (
        "function answerQuiz(qid, origIdx) {\n"
        "  const lang = curLang;\n"
        "  const st = loadQuizState(lang);\n"
        "  if (!st || st.ids.indexOf(qid) < 0) return;\n"
        "  const q = quizItemsById(lang, st)[qid];\n"
        "  st.answers[qid] = origIdx;\n"
        "  saveQuizState(lang, st);\n"
        "  try { localStorage.setItem('quiz_' + lang + '_' + qid, String(origIdx)); } catch (e) {}\n"
        "  if (q && !q.dyn) recordQuizResult(lang, qid, origIdx === q.ans);\n"
        "  if (q && window.wnRecord) wnRecord(lang, q, origIdx);\n"
        "  renderQuiz();\n"
        "}"
    )
    old_ans_th = (
        "function answerQuiz(qid, origIdx) {\n"
        "  const st = loadQuizState();\n"
        "  if (!st || st.ids.indexOf(qid) < 0) return;\n"
        "  st.answers[qid] = origIdx;\n"
        "  saveQuizState(st);\n"
        "  var _wq = quizItemsById(st)[qid];\n"
        "  if (_wq && window.wnRecord) wnRecord('th', _wq, origIdx);\n"
        "  renderQuiz();\n"
        "}"
    )
    if old_ans_en in s:
        s = s.replace(old_ans_en, (
            "function answerQuiz(qid, origIdx) {\n"
            "  const lang = curLang;\n"
            "  const st = loadQuizState(lang);\n"
            "  if (!st || st.ids.indexOf(qid) < 0) return;\n"
            "  const q = quizItemsById(lang, st)[qid];\n"
            "  var _sk = 'daily|' + lang + '|' + (st.day || '') + '|' + st.ids.join(',');\n"
            "  if (st.answers[qid] === origIdx) {\n"
            "    delete st.answers[qid];\n"
            "    saveQuizState(lang, st);\n"
            "    try { localStorage.removeItem('quiz_' + lang + '_' + qid); } catch (e) {}\n"
            "    if (q && window.qrReset) qrReset(lang, q, _sk, !q.dyn);\n"
            "  } else {\n"
            "    st.answers[qid] = origIdx;\n"
            "    saveQuizState(lang, st);\n"
            "    try { localStorage.setItem('quiz_' + lang + '_' + qid, String(origIdx)); } catch (e) {}\n"
            "    if (q && window.qrRecord) qrRecord(lang, q, origIdx, _sk, !q.dyn);\n"
            "    else if (q) { if (!q.dyn) recordQuizResult(lang, qid, origIdx === q.ans);"
            " if (window.wnRecord) wnRecord(lang, q, origIdx); }\n"
            "  }\n"
            "  renderQuiz();\n"
            "}"
        ), 1)
    elif old_ans_th in s:
        s = s.replace(old_ans_th, (
            "function answerQuiz(qid, origIdx) {\n"
            "  const st = loadQuizState();\n"
            "  if (!st || st.ids.indexOf(qid) < 0) return;\n"
            "  var _wq = quizItemsById(st)[qid];\n"
            "  var _sk = 'daily|th|' + quizStateKey() + '|' + st.ids.join(',');\n"
            "  if (st.answers[qid] === origIdx) {\n"
            "    delete st.answers[qid];\n"
            "    saveQuizState(st);\n"
            "    if (_wq && window.qrReset) qrReset('th', _wq, _sk, false);\n"
            "  } else {\n"
            "    st.answers[qid] = origIdx;\n"
            "    saveQuizState(st);\n"
            "    if (_wq && window.qrRecord) qrRecord('th', _wq, origIdx, _sk, false);\n"
            "    else if (_wq && window.wnRecord) wnRecord('th', _wq, origIdx);\n"
            "  }\n"
            "  renderQuiz();\n"
            "}"
        ), 1)
    else:
        raise RuntimeError("퀴즈 다시풀기 주입 실패: answerQuiz 앵커 없음")
    # 4) 해설 아래 안내 문구
    hint = (
        "      card.appendChild(exp);\n"
        "      const _hint = document.createElement('p');\n"
        "      _hint.className = 'quiz-retry-hint';\n"
        "      _hint.textContent = (document.documentElement.lang || '').toLowerCase().indexOf('th') === 0\n"
        "        ? 'แตะตัวเลือกเดิมอีกครั้งเพื่อยกเลิก · แตะตัวเลือกอื่นเพื่อเปลี่ยนคำตอบ'\n"
        "        : '같은 보기를 다시 누르면 취소 · 다른 보기를 누르면 답이 바뀌어요';\n"
        "      card.appendChild(_hint);\n"
    )
    for tail in ("    }\n    listEl.appendChild(card);", "    }\n    el.appendChild(card);"):
        old = "      card.appendChild(exp);\n" + tail
        if old not in s:
            raise RuntimeError("퀴즈 다시풀기 주입 실패: 해설 앵커 없음 " + tail)
        s = s.replace(old, hint + tail, 1)
    # 5) 오답노트 렌더 함수 노출 (취소 시 목록·개수 갱신)
    old_wn = "  window.wnRecord = function (lang, q, chosen) {"
    if old_wn in s and "window.wnRender" not in s:
        s = s.replace(old_wn, "  window.wnRender = renderNote;\n" + old_wn, 1)
    if "</body>" not in s:
        raise RuntimeError("퀴즈 다시풀기 주입 실패: </body> 없음")
    return s.replace("</body>", QUIZ_RETRY_JS + "</body>", 1)


# fluentia-bank-toggle-fix-v3: 업데이트 보류 판정 수정 (멱등)
def inject_bank_toggle_fix(s):
    """fluentia-bank-toggle-fix-v3: 자동 업데이트 보류 판정 수정(멱등).
    기존 quizInProgress는 숨은 오늘의 퀴즈(10)+도감 비교퀴즈(5) 카드를 합쳐 세서,
    어느 한쪽만 일부 답해도 업데이트가 무기한 보류됐다(실기기에서 v2 토글 미적용 원인).
    보이는 퀴즈 영역의 카드만 세도록 고친다."""
    if "fluentia-bank-toggle-fix-v3" in s:
        return s
    old = (
        "  function quizInProgress() {\n"
        "    var cards = document.querySelectorAll('#quizList .quiz-card, #bankQuizCards .quiz-card');\n"
        "    if (!cards.length) return false;\n"
        "    var answered = 0;\n"
        "    cards.forEach(function (c) { if (c.querySelector('.quiz-choice.correct, .quiz-choice.wrong')) answered++; });\n"
        "    return answered > 0 && answered < cards.length;\n"
        "  }"
    )
    if old not in s:
        raise RuntimeError("bank-toggle-fix 주입 실패: quizInProgress 앵커 없음")
    new = (
        "  function quizInProgress() { /* fluentia-bank-toggle-fix-v3: 보이는 퀴즈만 판정 */\n"
        "    var wraps = [document.getElementById('quizDailyWrap'), document.getElementById('bankQuizWrap')];\n"
        "    for (var w = 0; w < wraps.length; w++) {\n"
        "      var wrap = wraps[w];\n"
        "      if (!wrap || wrap.classList.contains('hidden') || wrap.offsetParent === null) continue;\n"
        "      var cards = wrap.querySelectorAll('.quiz-card');\n"
        "      if (!cards.length) continue;\n"
        "      var answered = 0;\n"
        "      cards.forEach(function (c) { if (c.querySelector('.quiz-choice.correct, .quiz-choice.wrong')) answered++; });\n"
        "      if (answered > 0 && answered < cards.length) return true;\n"
        "    }\n"
        "    return false;\n"
        "  }"
    )
    return s.replace(old, new, 1)


# fluentia-wn-delete-v4: 오답노트 문제별 삭제 (멱등)
def inject_wn_delete(s):
    """오답노트 문제별 삭제(확인창 없이, 되돌리기 토스트). 멱등."""
    if 'fluentia-wn-delete-v4' in s:
        return s
    if 'fluentia-wrongnote-v1' not in s:
        return s
    # CSS
    css_anchor = '#wnQuizBtn{margin:0 0 12px}'
    assert css_anchor in s
    s = s.replace(css_anchor, css_anchor + """
/* fluentia-wn-delete-v4 */
.wn-entry{position:relative}
.wn-meta{padding-right:44px}
.wn-del{position:absolute;top:8px;right:8px;width:36px;height:36px;border:1px solid var(--border,#e5e7eb);border-radius:10px;background:var(--surface,#fff);color:var(--ink-muted,#6b7280);font-size:16px;line-height:1;cursor:pointer;display:flex;align-items:center;justify-content:center}
.wn-del:active{transform:scale(.94)}
.wn-toast{position:fixed;left:50%;bottom:84px;transform:translateX(-50%);z-index:9999;display:flex;align-items:center;gap:14px;background:#1f2937;color:#fff;font-size:14px;padding:12px 16px;border-radius:12px;box-shadow:0 8px 24px rgba(0,0,0,.28);max-width:92vw}
.wn-toast button{background:none;border:none;color:#7dd3fc;font-size:14px;font-weight:800;cursor:pointer;padding:2px 0}""", 1)
    # helper functions inside wrongnote closure, before renderNote
    helper_anchor = '  function renderNote() {'
    assert helper_anchor in s
    helper = '''  /* fluentia-wn-delete-v4 */
  var wnToastTimer = null;
  function wnRemoveFromWrongIds(id) {
    try {
      Object.keys(localStorage).forEach(function (k) {
        if (k.indexOf('quiz_wrong_') !== 0) return;
        var arr = JSON.parse(localStorage.getItem(k) || '[]') || [];
        var next = arr.filter(function (x) { return x !== id; });
        if (next.length !== arr.length) localStorage.setItem(k, JSON.stringify(next));
      });
    } catch (e) {}
  }
  function wnShowUndo(lang, entry, index) {
    var old = document.getElementById('wnToast');
    if (old) old.remove();
    if (wnToastTimer) clearTimeout(wnToastTimer);
    var toast = el('div', 'wn-toast'); toast.id = 'wnToast';
    toast.appendChild(el('span', '', TH ? 'ลบแล้ว' : '삭제했어요'));
    var undo = el('button', '', TH ? 'เลิกทำ' : '되돌리기'); undo.type = 'button';
    undo.onclick = function () {
      var arr = load(lang);
      if (!arr.some(function (e) { return e.id === entry.id; })) {
        arr.splice(Math.min(index, arr.length), 0, entry);
        save(lang, arr);
      }
      toast.remove();
      renderNote();
      if (typeof updateQuizRetryBar === 'function') updateQuizRetryBar();
    };
    toast.appendChild(undo);
    document.body.appendChild(toast);
    wnToastTimer = setTimeout(function () { toast.remove(); }, 5000);
  }
  function wnDeleteEntry(lang, id) {
    var arr = load(lang);
    var index = -1;
    for (var i = 0; i < arr.length; i++) if (arr[i].id === id) { index = i; break; }
    if (index < 0) return;
    var entry = arr[index];
    arr.splice(index, 1);
    save(lang, arr);
    wnRemoveFromWrongIds(id);
    renderNote();
    if (typeof updateQuizRetryBar === 'function') updateQuizRetryBar();
    wnShowUndo(lang, entry, index);
  }
'''
    s = s.replace(helper_anchor, helper + helper_anchor, 1)
    # delete button per card (incl. resolved)
    card_anchor = "      var card = el('div', 'wn-entry' + (e.resolved ? ' resolved' : ''));"
    assert card_anchor in s
    btn = card_anchor + """
      var del = el('button', 'wn-del', '🗑'); del.type = 'button';
      del.setAttribute('aria-label', TH ? 'ลบข้อนี้ออกจากสมุดข้อที่ตอบผิด' : '이 문제 오답노트에서 삭제');
      del.title = del.getAttribute('aria-label');
      (function (entryId) { del.onclick = function () { wnDeleteEntry(lang, entryId); }; })(e.id);
      card.appendChild(del);"""
    s = s.replace(card_anchor, btn, 1)
    assert 'fluentia-wn-delete-v4' in s
    return s


# fluentia-grammar-dict-v5: 알파벳/가나/가나다순 문법 사전 (멱등)
def inject_grammar_dict(s):
    """알파벳/가나/가나다순 문법 사전 (목록 탭 서브탭). 멱등."""
    if 'fluentia-grammar-dict-v5' in s:
        return s
    th = 'idx-subtab' not in s
    css = """
/* fluentia-grammar-dict-v5 */
.gd-bar{display:flex;gap:6px;overflow-x:auto;padding:2px 2px 10px;-webkit-overflow-scrolling:touch;scrollbar-width:none}
.gd-bar::-webkit-scrollbar{display:none}
.gd-chip{flex:0 0 auto;min-width:44px;min-height:44px;padding:8px 12px;border:1.5px solid var(--line,#dbe3ee);border-radius:999px;background:var(--surface,#fff);color:var(--ink,#17233b);font-family:inherit;font-size:14px;font-weight:800;cursor:pointer}
.gd-chip.active{background:var(--accent,#2563eb);border-color:var(--accent,#2563eb);color:#fff}
.gd-head{font-size:15px;font-weight:900;color:var(--accent-ink,var(--accent,#2563eb));margin:14px 2px 8px}
.gd-item{border:1px solid var(--line,#dbe3ee);border-radius:14px;background:var(--surface,#fff);margin-bottom:8px;overflow:hidden}
.gd-row{width:100%;display:flex;gap:8px;align-items:flex-start;text-align:left;border:0;background:transparent;color:var(--ink,#17233b);font-family:inherit;padding:13px 14px;cursor:pointer;min-height:44px}
.gd-main{flex:1;min-width:0}
.gd-title{display:block;font-size:16px;font-weight:800;line-height:1.45;word-break:break-word}
.gd-sub{display:block;font-size:13.5px;color:var(--ink-muted,#5b6b82);line-height:1.5;margin-top:2px}
.gd-meta{display:block;font-size:12px;font-weight:700;color:var(--accent-ink,var(--accent,#2563eb));margin-top:4px}
.gd-detail{padding:0 14px 14px;font-size:14.5px;line-height:1.65}
.gd-detail ul{margin:4px 0 10px;padding-left:18px}
.gd-ex{display:flex;gap:8px;align-items:flex-start;background:var(--accent-soft,#eaf1fe);border-radius:12px;padding:10px 12px;margin-top:8px}
.gd-ex p{flex:1;margin:0;min-width:0}
.gd-listen{flex:0 0 auto;min-height:44px;border:1px solid var(--line,#dbe3ee);border-radius:11px;background:var(--surface,#fff);color:var(--ink,#17233b);font-family:inherit;font-weight:800;cursor:pointer;padding:8px 11px}
.gd-more{width:100%;min-height:48px;margin:6px 0 14px}
"""
    assert '</style>' in s
    s = s.replace('</style>', css + '</style>', 1)
    js = r'''
<script>
/* fluentia-grammar-dict-v5 */
(function(){
var TH = !document.querySelector('.idx-subtab');
var GD = { letter:'ALL', limit:60, open:{} };
window.__gdState = GD;
function gdPlain(x){ return String(x==null?'':x).replace(/<[^>]+>/g,' '); }
function gdNorm(x){ return gdPlain(x).toLowerCase().replace(/\((?:n[1-5]|초급|중급|고급)\)/g,'').replace(/[\s〜~～\-–—·.,!?'"“”‘’()\[\]\/]/g,''); }
function gdEsc(x){ return gdPlain(x).replace(/&/g,'&amp;').replace(/</g,'&lt;'); }
function gdLang(){ if(TH) return 'th'; return (typeof curLang!=='undefined' && curLang==='jp') ? 'jp' : 'en'; }
function gdItems(){
  var map={}, out=[];
  function add(title,desc,detail,level,src){
    title=gdPlain(title).trim(); if(!title) return;
    var key=gdNorm(title); if(!key) return;
    if(map[key]){
      var e=map[key];
      if(level && e.levels.indexOf(level)<0) e.levels.push(level);
      if(src && e.srcs.indexOf(src)<0) e.srcs.push(src);
      if((detail||[]).length>(e.detail||[]).length) e.detail=detail||[];
      if(!e.desc && desc) e.desc=desc;
      return;
    }
    var it={title:title,desc:desc||'',detail:detail||[],levels:level?[level]:[],srcs:src?[src]:[]};
    map[key]=it; out.push(it);
  }
  var lang=gdLang();
  if(TH){
    var lvLabel={beg:'ระดับต้น',mid:'ระดับกลาง',adv:'ระดับสูง'};
    Object.keys(DATA).forEach(function(lv){
      var days=(DATA[lv]&&DATA[lv].days)||{};
      Object.keys(days).forEach(function(dk){
        (days[dk].grammars||[]).forEach(function(g){
          add(g.grammar,g.desc,g.detail,lvLabel[lv]||lv,String(dk).padStart(2,'0'));
        });
      });
    });
  } else if(lang==='jp'){
    var days=(DATA.jp&&DATA.jp.days)||{};
    Object.keys(days).forEach(function(dk){
      (days[dk].grammars||[]).forEach(function(g){
        var m=String(g.grammar||'').match(/\((N[1-5])\)/);
        add(g.grammar,g.desc,g.detail,m?m[1]:'',String(dk).padStart(2,'0'));
      });
    });
    ((typeof GRAMMAR_BANK!=='undefined'&&GRAMMAR_BANK.jp)||[]).forEach(function(gr){
      (gr.items||[]).forEach(function(it){ add(it.t,it.desc,it.detail,it.level,gr.group); });
    });
  } else {
    var keys={enz:'왕초보',eni:'입문',en:'초급',enm:'중급',ena:'고급'};
    Object.keys(keys).forEach(function(k){
      var days=(DATA[k]&&DATA[k].days)||{};
      Object.keys(days).forEach(function(dk){
        (days[dk].grammars||[]).forEach(function(g){
          add(g.grammar,g.desc,g.detail,keys[k],String(dk).padStart(2,'0'));
        });
      });
    });
    ((typeof GRAMMAR_BANK!=='undefined'&&GRAMMAR_BANK.en)||[]).forEach(function(gr){
      (gr.items||[]).forEach(function(it){ add(it.t,it.desc,it.detail,it.level,gr.group); });
    });
  }
  out.forEach(function(it){ var g=gdGroup(it,lang); it.group=g.group; it.sortKey=g.key; });
  out.sort(function(a,b){
    if(a.group!==b.group) return gdGroupOrder(a.group,lang)-gdGroupOrder(b.group,lang) || a.group.localeCompare(b.group);
    return a.sortKey.localeCompare(b.sortKey, lang==='jp'?'ja':(lang==='th'?'ko':'en'));
  });
  window.__gdCount = out.length;
  return out;
}
function gdGroup(it,lang){
  var t=it.title.replace(/^[〜~～\-\s]+/,'');
  if(lang==='en'){
    var m=t.match(/^[A-Za-z][A-Za-z' -]*/);
    if(m) return {group:m[0][0].toUpperCase(), key:m[0].toLowerCase()};
    return {group:'기타', key:t};
  }
  if(lang==='jp'){
    var kana=t.replace(/[ァ-ヶ]/g,function(c){return String.fromCharCode(c.charCodeAt(0)-0x60);});
    var idx=kana.search(/[ぁ-ん]/);
    if(idx<0) return {group:'その他', key:kana};
    var ch=kana[idx], rows=[['あ','あいうえおぁぃぅぇぉ'],['か','かきくけこがぎぐげご'],['さ','さしすせそこざじずぜぞ'],['た','たちつてとだぢづでどっ'],['な','なにぬねの'],['は','はひふへほばびぶべぼぱぴぷぺぽ'],['ま','まみむめも'],['や','やゆよゃゅょ'],['ら','らりるれろ'],['わ','わをんゎ']];
    for(var i=0;i<rows.length;i++) if(rows[i][1].indexOf(ch)>=0) return {group:rows[i][0]+'行', key:kana.slice(idx)};
    return {group:'その他', key:kana.slice(idx)};
  }
  var hm=t.match(/[가-힣]/);
  if(!hm) return {group:'기타', key:t};
  var jamo=['ㄱ','ㄲ','ㄴ','ㄷ','ㄸ','ㄹ','ㅁ','ㅂ','ㅃ','ㅅ','ㅆ','ㅇ','ㅈ','ㅉ','ㅊ','ㅋ','ㅌ','ㅍ','ㅎ'];
  var ini=Math.floor((hm[0].charCodeAt(0)-0xAC00)/588);
  return {group:jamo[ini]||'기타', key:t.slice(t.indexOf(hm[0]))};
}
function gdGroupOrder(g,lang){
  if(lang==='en'){ if(g==='기타') return 99; return g.charCodeAt(0); }
  if(lang==='jp'){ var o=['あ行','か行','さ行','た行','な行','は行','ま行','や行','ら行','わ行','その他']; var i=o.indexOf(g); return i<0?99:i; }
  var o2=['ㄱ','ㄲ','ㄴ','ㄷ','ㄸ','ㄹ','ㅁ','ㅂ','ㅃ','ㅅ','ㅆ','ㅇ','ㅈ','ㅉ','ㅊ','ㅋ','ㅌ','ㅍ','ㅎ','기타'];
  var j=o2.indexOf(g); return j<0?99:j;
}
function gdParts(it){
  var explain=[], examples=[];
  (it.detail||[]).forEach(function(x){
    var s=String(x);
    if(/기본\s*예문|ตัวอย่างพื้นฐาน/.test(gdPlain(s))) examples.push(s.replace(/^\s*<strong>[^<]*<\/strong>\s*[:：]?\s*/,''));
    else explain.push(s);
  });
  return {explain:explain, examples:examples};
}
window.renderGrammarDict = function(q){
  var el=document.getElementById('grammarDictList'); if(!el) return;
  ['indexList','grammarBankList','vocabBankList'].forEach(function(id){
    var n=document.getElementById(id); if(n){ n.classList.add('hidden'); }
  });
  el.classList.remove('hidden'); el.innerHTML='';
  var tg=document.getElementById('indexToggleAllBtn'); if(tg) tg.classList.add('hidden');
  var lang=gdLang(), items=gdItems();
  var groups=[]; items.forEach(function(it){ if(groups.indexOf(it.group)<0) groups.push(it.group); });
  if(GD.letter!=='ALL' && groups.indexOf(GD.letter)<0) GD.letter='ALL';
  var bar=document.createElement('div'); bar.className='gd-bar'; bar.setAttribute('role','tablist');
  bar.setAttribute('aria-label', TH?'ตัวอักษรเกาหลี':'문법 사전 인덱스');
  ['ALL'].concat(groups).forEach(function(g){
    var b=document.createElement('button'); b.type='button';
    b.className='gd-chip'+(GD.letter===g?' active':'');
    b.dataset.gdletter=g;
    b.textContent = g==='ALL' ? (TH?'ทั้งหมด':'전체') : g;
    b.setAttribute('aria-selected', GD.letter===g?'true':'false');
    b.onclick=function(){ GD.letter=g; GD.limit=60; renderGrammarDict(q); };
    bar.appendChild(b);
  });
  el.appendChild(bar);
  var nq=gdNorm(q||'');
  var shown=items.filter(function(it){
    if(GD.letter!=='ALL' && it.group!==GD.letter) return false;
    if(!nq) return true;
    return gdNorm([it.title,it.desc,it.levels.join(' ')].concat(it.detail||[]).join(' ')).indexOf(nq)>=0;
  });
  var sum=document.getElementById('indexSummary');
  if(sum) sum.textContent = TH ? ('พจนานุกรมไวยากรณ์ '+shown.length+' / '+items.length+' รายการ')
    : ('문법 사전 '+shown.length+'개 / 전체 '+items.length+'개'+(lang==='en'?' · 알파벳순':(lang==='jp'?' · 가나순':'')));
  if(!shown.length){
    var empty=document.createElement('div'); empty.className='empty-box';
    empty.textContent = TH?'ไม่พบไวยากรณ์ที่ค้นหา':'찾는 문법이 없어요';
    el.appendChild(empty); return;
  }
  var page=shown.slice(0,GD.limit), lastGroup=null;
  page.forEach(function(it){
    if(it.group!==lastGroup){
      lastGroup=it.group;
      var h=document.createElement('p'); h.className='gd-head'; h.textContent=it.group;
      el.appendChild(h);
    }
    var wrap=document.createElement('div'); wrap.className='gd-item';
    var open=!!GD.open[it.title];
    var row=document.createElement('button'); row.type='button'; row.className='gd-row';
    row.setAttribute('aria-expanded', open?'true':'false');
    var caret=document.createElement('span'); caret.textContent=open?'▼':'▶';
    var main=document.createElement('span'); main.className='gd-main';
    var meta=[it.levels.join(' · '), it.srcs.slice(0,3).join(' · ')].filter(Boolean).join(' · ');
    main.innerHTML='<span class="gd-title"></span>'+(it.desc?'<span class="gd-sub"></span>':'')+(meta?'<span class="gd-meta"></span>':'');
    main.querySelector('.gd-title').textContent=it.title;
    if(it.desc) main.querySelector('.gd-sub').textContent=gdPlain(it.desc);
    if(meta) main.querySelector('.gd-meta').textContent=meta;
    row.appendChild(caret); row.appendChild(main);
    var detail=document.createElement('div'); detail.className='gd-detail'+(open?'':' hidden');
    if(open){
      var parts=gdParts(it);
      if(parts.explain.length){
        var ul=document.createElement('ul');
        parts.explain.forEach(function(x){ var li=document.createElement('li'); li.innerHTML=x; ul.appendChild(li); });
        detail.appendChild(ul);
      }
      parts.examples.forEach(function(x){
        String(x).split(/\s+\/\s+/).forEach(function(line){
          line=gdPlain(line).trim(); if(!line) return;
          var box=document.createElement('div'); box.className='gd-ex';
          var p=document.createElement('p'); p.textContent=line; box.appendChild(p);
          var speak=line.replace(/\s*\([^)]*\)\s*$/,'').trim();
          var btn=document.createElement('button'); btn.type='button'; btn.className='gd-listen';
          btn.textContent=TH?'🔊 ฟังเสียง':'🔊 듣기';
          btn.setAttribute('aria-label', TH?'ฟังเสียงตัวอย่าง':'예문 듣기');
          btn.onclick=function(){
            var code = lang==='jp'?'ja-JP':(lang==='th'?'ko-KR':'en-US');
            if(typeof playItemAudio==='function') playItemAudio('gd-none',speak,code,btn,btn.textContent);
          };
          box.appendChild(btn); detail.appendChild(box);
        });
      });
    }
    row.onclick=function(){ GD.open[it.title]=!GD.open[it.title]; renderGrammarDict(q); };
    wrap.appendChild(row); wrap.appendChild(detail); el.appendChild(wrap);
  });
  if(shown.length>GD.limit){
    var more=document.createElement('button'); more.type='button'; more.className='btn gd-more';
    more.textContent=(TH?'ดูเพิ่มเติม':'더보기')+' ('+GD.limit+' / '+shown.length+')';
    more.onclick=function(){ GD.limit+=60; renderGrammarDict(q); };
    el.appendChild(more);
  }
};
if(TH){
  var sec=document.getElementById('tab-index');
  if(sec && !document.getElementById('gdSubtabs')){
    var tabs=document.createElement('div'); tabs.id='gdSubtabs'; tabs.className='idx-subtabs';
    tabs.style.cssText='display:grid;grid-template-columns:1fr 1fr;gap:5px;background:var(--surface-sub,#eef2f7);padding:4px;border-radius:14px;margin-bottom:10px';
    [['days','📅 ตามลำดับ'],['dict','📕 พจนานุกรมไวยากรณ์']].forEach(function(pair){
      var b=document.createElement('button'); b.type='button'; b.className='idx-subtab gd-th-tab';
      b.dataset.gdsub=pair[0]; b.textContent=pair[1];
      b.style.cssText='border:0;background:transparent;color:var(--ink-muted,#5b6b82);min-height:44px;border-radius:10px;font-family:inherit;font-size:13.5px;font-weight:800;cursor:pointer';
      b.onclick=function(){
        window.__gdMode = pair[0]==='dict';
        GD.letter='ALL'; GD.limit=60;
        var fr=document.getElementById('indexFilterRow'); if(fr) fr.classList.toggle('hidden', !!window.__gdMode);
        var se=document.getElementById('indexSearch');
        if(se) se.placeholder = window.__gdMode ? 'ค้นหาไวยากรณ์เกาหลี · ความหมาย...' : 'ค้นหาคำศัพท์ · ไวยากรณ์ · ความหมาย...';
        document.querySelectorAll('.gd-th-tab').forEach(function(x){
          var on=x.dataset.gdsub===pair[0];
          x.classList.toggle('active',on);
          x.style.background=on?'var(--surface,#fff)':'transparent';
          x.style.color=on?'var(--ink,#17233b)':'var(--ink-muted,#5b6b82)';
          x.setAttribute('aria-selected',on?'true':'false');
        });
        renderIndex();
      };
      tabs.appendChild(b);
    });
    sec.insertBefore(tabs, sec.firstChild);
    var first=tabs.querySelector('[data-gdsub="days"]');
    if(first){ first.classList.add('active'); first.style.background='var(--surface,#fff)'; first.style.color='var(--ink,#17233b)'; }
  }
}
})();
</script>
'''
    assert '</body>' in s
    s = s.replace('</body>', js + '</body>', 1)
    if th:
        anchor = '<div id="indexList"></div>'
        assert anchor in s
        s = s.replace(anchor, anchor + '\n    <div id="grammarDictList" class="hidden"></div>', 1)
        old = "function renderIndex() {\n  const listEl = document.getElementById('indexList');"
        assert old in s
        s = s.replace(old, old + "\n  if (window.__gdMode) { renderGrammarDict(indexQuery.trim().toLowerCase()); return; }\n  var gdEl=document.getElementById('grammarDictList'); if(gdEl) gdEl.classList.add('hidden'); if(listEl) listEl.classList.remove('hidden');", 1)
    else:
        # subtab button + 4-column grid
        anchor = '<button type="button" class="idx-subtab" data-idxsub="words" role="tab" aria-selected="false">📖 단어 도감</button>'
        assert anchor in s
        s = s.replace(anchor, anchor + '\n      <button type="button" class="idx-subtab" data-idxsub="dict" role="tab" aria-selected="false">📕 문법 사전</button>', 1)
        s = s.replace('grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 5px;\n    background: var(--surface-sub); padding: 4px; border-radius: 14px; margin-bottom: 10px;',
                      'grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 5px;\n    background: var(--surface-sub); padding: 4px; border-radius: 14px; margin-bottom: 10px;', 1)
        anchor2 = '<div id="vocabBankList" class="hidden"></div>'
        assert anchor2 in s
        s = s.replace(anchor2, anchor2 + '\n    <div id="grammarDictList" class="hidden"></div>', 1)
        s = s.replace("(sub === 'bank' || sub === 'words')", "(sub === 'bank' || sub === 'words' || sub === 'dict')")
        s = s.replace("(active === 'bank' || active === 'words')", "(active === 'bank' || active === 'words' || active === 'dict')")
        old = "  if (idxSub === 'words') { renderVocabBank(q); return; }"
        assert old in s
        s = s.replace(old, old + "\n  if (idxSub === 'dict') { renderGrammarDict(q); return; }\n  var gdEl2=document.getElementById('grammarDictList'); if(gdEl2) gdEl2.classList.add('hidden');", 1)
        s = s.replace("(idxSub === 'bank' || idxSub === 'words') renderIndex()",
                      "(idxSub === 'bank' || idxSub === 'words' || idxSub === 'dict') renderIndex()")
    assert 'fluentia-grammar-dict-v5' in s
    return s


# fluentia-dict-merge-v6: 문법 사전 안에 목차 보기 통합 (멱등)
def inject_dict_merge(s):
    """문법 사전 안에 목차(레벨·단원순) 보기 통합. '문법 도감' 서브탭 제거. 멱등."""
    if 'fluentia-dict-merge-v6' in s:
        return s
    th = 'data-idxsub="bank"' not in s
    css = """
/* fluentia-dict-merge-v6 */
.gd-view-switch{display:grid;grid-template-columns:1fr 1fr;gap:5px;background:var(--surface-sub,#eef2f7);padding:4px;border-radius:14px;margin-bottom:10px}
.gd-view-btn{border:0;background:transparent;color:var(--ink-muted,#5b6b82);min-height:44px;border-radius:10px;font-family:inherit;font-size:14px;font-weight:800;cursor:pointer}
.gd-view-btn.active{background:var(--surface,#fff);color:var(--ink,#17233b);box-shadow:var(--shadow,0 1px 4px rgba(0,0,0,.08))}
"""
    assert '</style>' in s
    s = s.replace('</style>', css + '</style>', 1)
    # 보기 전환 컨테이너: 목록들 위
    anchor = '<div id="indexList"></div>'
    assert anchor in s
    s = s.replace(anchor, '<div id="gdViewSwitch" class="gd-view-switch hidden" role="tablist"></div>\n    ' + anchor, 1)
    if not th:
        # '문법 도감' 서브탭 제거, 4열 -> 3열
        btn = '      <button type="button" class="idx-subtab" data-idxsub="bank" role="tab" aria-selected="false">📚 문법 도감</button>\n'
        assert btn in s
        s = s.replace(btn, '', 1)
        old_grid = 'display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 5px;'
        assert old_grid in s
        s = s.replace(old_grid, 'display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 5px;', 1)
        # 목차 보기(idxSub='bank')에서도 문법 사전 서브탭이 선택 상태로 보이게
        old_sync = "  const sub = (active === 'bank' || active === 'words' || active === 'dict') ? active : 'days';"
        assert old_sync in s
        s = s.replace(old_sync,
                      "  const sub = active === 'bank' ? 'dict' : ((active === 'words' || active === 'dict') ? active : 'days');", 1)
        # 사전 보기 검색 placeholder
        s = s.replace("      : sub === 'words' ? '필수 단어·읽기·뜻·예문 검색...'\n      : '문법·단어·뜻 검색...';",
                      "      : sub === 'words' ? '필수 단어·읽기·뜻·예문 검색...'\n      : sub === 'dict' ? '문법·뜻·설명 검색...'\n      : '문법·단어·뜻 검색...';", 1)
        s = s.replace("      : sub === 'words' ? '필수 단어·읽기·뜻·예문 검색'\n      : '문법·단어·뜻 검색';",
                      "      : sub === 'words' ? '필수 단어·읽기·뜻·예문 검색'\n      : sub === 'dict' ? '문법·뜻·설명 검색'\n      : '문법·단어·뜻 검색';", 1)
        s = s.replace("const ph = sub === 'bank'", "const ph = active === 'bank'", 1)
        s = s.replace("const al = sub === 'bank'", "const al = active === 'bank'", 1)
        # 목차 요약 이름
        s = s.replace("const langLabel = isEnLang(curLang) ? '영어 필수 문법' : '일본어 필수 문법';",
                      "const langLabel = isEnLang(curLang) ? '영어 기초문법 목차' : '일본어 기초문법 목차';", 1)
        s = s.replace("const ph = active === 'bank' ? '필수 문법·뜻·예문 검색...'",
                      "const ph = active === 'bank' ? '기초문법·뜻·예문 검색...'", 1)
        s = s.replace("const al = active === 'bank' ? '필수 문법·뜻·예문 검색'",
                      "const al = active === 'bank' ? '기초문법·뜻·예문 검색'", 1)
        # 검색 교차 힌트 라벨 (문법 쪽만, 단어 도감 유지)
        s = s.replace("`📚 문법 도감에서도 ${gramCount}개 찾았어요`, '눌러서 문법 도감 보기 →'",
                      "`📕 문법 사전 목차에서도 ${gramCount}개 찾았어요`, '눌러서 목차 보기 →'")
        s = s.replace("`📚 필수 문법 도감에서도 ${bankCount}개 찾았어요`, '눌러서 도감 보기 →'",
                      "`📕 문법 사전 목차에서도 ${bankCount}개 찾았어요`, '눌러서 목차 보기 →'")
        # 비교 퀴즈 라벨에서 도감 제거
        s = s.replace('>🔍 도감 비교 퀴즈</button>', '>🔍 비교 퀴즈</button>')
        s = s.replace('📚 도감 비교 퀴즈 5문제', '🔍 비교 퀴즈 5문제')
        s = s.replace("showToast('🔄 새 도감 비교 퀴즈 5문제를 불러왔어요')",
                      "showToast('🔄 새 비교 퀴즈 5문제를 불러왔어요')")
        s = s.replace("num.textContent = `도감 Q${qi + 1}`;", "num.textContent = `비교 Q${qi + 1}`;")
        s = s.replace("badge.textContent = '도감';", "badge.textContent = '문법';")
    # 주석 속 옛 이름도 정리 (단어 도감은 유지)
    s = s.replace('문법 도감', '문법 목차').replace('도감 비교', '비교').replace('도감 페이징', '목차 페이징')
    s = s.replace('도감 문법', '목차 문법')
    js = r'''
<script>
/* fluentia-dict-merge-v6 */
(function(){
var TH = !document.querySelector('[data-idxsub="dict"]');
var lastView = 'dict';           // 사전 안에서 마지막으로 본 보기 (dict=순서 사전, toc=목차)
var thView = 'dict';
var thOpen = {};
window.__gdView = function(){ return TH ? thView : lastView; };
function viewLabels(){
  if(TH) return ['เรียงตามอักษรเกาหลี', 'สารบัญ'];
  var jp = (typeof curLang!=='undefined' && curLang==='jp');
  return [jp ? '가나순' : '알파벳순', '목차'];
}
function buildSwitch(active){
  var sw = document.getElementById('gdViewSwitch'); if(!sw) return;
  var labels = viewLabels();
  sw.setAttribute('aria-label', TH ? 'มุมมองพจนานุกรมไวยากรณ์' : '문법 사전 보기 방식');
  sw.innerHTML = '';
  [['dict', labels[0]], ['toc', labels[1]]].forEach(function(pair){
    var b = document.createElement('button');
    b.type = 'button';
    b.className = 'gd-view-btn' + (active === pair[0] ? ' active' : '');
    b.dataset.gdview = pair[0];
    b.setAttribute('role', 'tab');
    b.setAttribute('aria-selected', active === pair[0] ? 'true' : 'false');
    b.textContent = pair[1];
    b.onclick = function(){
      if(TH){
        if(thView === pair[0]) return;
        thView = pair[0];
        renderIndex();
      } else {
        lastView = pair[0];
        setIdxSub(pair[0] === 'toc' ? 'bank' : 'dict');
      }
    };
    sw.appendChild(b);
  });
  sw.classList.remove('hidden');
}
function hideSwitch(){
  var sw = document.getElementById('gdViewSwitch');
  if(sw) sw.classList.add('hidden');
}
if(!TH){
  var origRenderIndex = renderIndex;
  window.renderIndex = function(){
    origRenderIndex();
    if(typeof idxSub !== 'undefined' && (idxSub === 'dict' || idxSub === 'bank')){
      if(idxSub === 'bank'){
        lastView = 'toc';
        var gd = document.getElementById('grammarDictList');
        if(gd){ gd.classList.add('hidden'); gd.innerHTML = ''; }
      }
      buildSwitch(idxSub === 'bank' ? 'toc' : 'dict');
    } else hideSwitch();
  };
  // 문법 사전 서브탭으로 돌아오면 마지막 보기(목차였으면 목차) 복원
  var dictTab = document.querySelector('[data-idxsub="dict"]');
  if(dictTab) dictTab.addEventListener('click', function(){
    if(lastView === 'toc' && typeof idxSub !== 'undefined' && idxSub === 'dict') setIdxSub('bank');
  });
} else {
  function thPlain(x){ return String(x==null?'':x).replace(/<[^>]+>/g,' '); }
  function thNorm(x){ return thPlain(x).toLowerCase().replace(/[\s〜~～\-–—·.,!?'"“”‘’()\[\]\/]/g,''); }
  function renderThToc(q){
    var el = document.getElementById('grammarDictList'); if(!el) return;
    var listEl = document.getElementById('indexList');
    if(listEl) listEl.classList.add('hidden');
    el.classList.remove('hidden'); el.innerHTML = '';
    var tg = document.getElementById('indexToggleAllBtn'); if(tg) tg.classList.add('hidden');
    var lvLabel = {beg:'ระดับต้น', mid:'ระดับกลาง', adv:'ระดับสูง'};
    var nq = thNorm(q || '');
    var total = 0, shown = 0;
    var frag = document.createDocumentFragment();
    Object.keys(DATA).forEach(function(lv){
      var days = (DATA[lv] && DATA[lv].days) || {};
      Object.keys(days).map(Number).sort(function(a,b){return a-b;}).forEach(function(dk){
        var grams = (days[dk] && days[dk].grammars) || [];
        var items = grams.filter(function(g){
          total++;
          if(!nq) return true;
          return thNorm([g.grammar, g.desc].concat(g.detail || []).join(' ')).indexOf(nq) >= 0;
        });
        if(!items.length) return;
        var h = document.createElement('p'); h.className = 'gd-head';
        h.textContent = (lvLabel[lv] || lv) + ' · บทที่ ' + dk;
        frag.appendChild(h);
        items.forEach(function(g){
          shown++;
          var key = lv + '-' + dk + '-' + g.grammar;
          var open = !!thOpen[key];
          var wrap = document.createElement('div'); wrap.className = 'gd-item';
          var row = document.createElement('button'); row.type = 'button'; row.className = 'gd-row';
          row.setAttribute('aria-expanded', open ? 'true' : 'false');
          var caret = document.createElement('span'); caret.textContent = open ? '▼' : '▶';
          var main = document.createElement('span'); main.className = 'gd-main';
          main.innerHTML = '<span class="gd-title"></span>' + (g.desc ? '<span class="gd-sub"></span>' : '');
          main.querySelector('.gd-title').textContent = thPlain(g.grammar).trim();
          if(g.desc) main.querySelector('.gd-sub').textContent = thPlain(g.desc);
          row.appendChild(caret); row.appendChild(main);
          var detail = document.createElement('div');
          detail.className = 'gd-detail' + (open ? '' : ' hidden');
          if(open){
            var explain = [], examples = [];
            (g.detail || []).forEach(function(x){
              if(/ตัวอย่างพื้นฐาน/.test(thPlain(x))) examples.push(String(x).replace(/^\s*<strong>[^<]*<\/strong>\s*[:：]?\s*/, ''));
              else explain.push(x);
            });
            if(explain.length){
              var ul = document.createElement('ul');
              explain.forEach(function(x){ var li = document.createElement('li'); li.innerHTML = x; ul.appendChild(li); });
              detail.appendChild(ul);
            }
            examples.forEach(function(x){
              String(x).split(/\s+\/\s+/).forEach(function(line){
                line = thPlain(line).trim(); if(!line) return;
                var box = document.createElement('div'); box.className = 'gd-ex';
                var p = document.createElement('p'); p.textContent = line; box.appendChild(p);
                var speak = line.replace(/\s*\([^)]*\)\s*$/, '').trim();
                var btn = document.createElement('button'); btn.type = 'button'; btn.className = 'gd-listen';
                btn.textContent = '🔊 ฟังเสียง';
                btn.setAttribute('aria-label', 'ฟังเสียงตัวอย่าง');
                btn.onclick = function(){
                  if(typeof playItemAudio === 'function') playItemAudio('gd-none', speak, 'ko-KR', btn, btn.textContent);
                };
                box.appendChild(btn); detail.appendChild(box);
              });
            });
          }
          row.onclick = function(){ thOpen[key] = !thOpen[key]; renderIndex(); };
          wrap.appendChild(row); wrap.appendChild(detail); frag.appendChild(wrap);
        });
      });
    });
    var sum = document.getElementById('indexSummary');
    if(sum) sum.textContent = 'สารบัญไวยากรณ์ ' + shown + ' / ' + total + ' รายการ';
    if(!shown){
      var empty = document.createElement('div'); empty.className = 'empty-box';
      empty.textContent = 'ไม่พบไวยากรณ์ที่ค้นหา';
      el.appendChild(empty);
    } else el.appendChild(frag);
  }
  var origDict = window.renderGrammarDict;
  window.renderGrammarDict = function(q){
    if(thView === 'toc'){ renderThToc(q); return; }
    origDict(q);
  };
  var origRenderIndexTh = renderIndex;
  window.renderIndex = function(){
    origRenderIndexTh();
    if(window.__gdMode) buildSwitch(thView); else hideSwitch();
  };
}
})();
</script>
'''
    assert '</body>' in s
    s = s.replace('</body>', js + '</body>', 1)
    assert 'fluentia-dict-merge-v6' in s
    return s


# fluentia-label-fix-v7: CEFR 표기 5단계 변환 + 사전 라벨 중복 제거 (멱등)
def inject_label_fix(s):
    """CEFR(A2/B1/B2/C1) 표시를 5단계 표기로 바꾸고 문법 사전 라벨 중복 제거. 멱등."""
    if 'fluentia-label-fix-v7' in s:
        return s
    # 1) 목차·단어 도감 그룹명/배지: BANK_LEVEL_LABEL 영어 표기 교체
    old_label = "en: { A2: 'A2 · 기초', B1: 'B1 · 초중급', B2: 'B2 · 중상급', C1: 'C1 · 고급' }"
    if old_label in s:
        s = s.replace(old_label,
                      "en: { A1: '왕초보', A2: '왕초보·입문', B1: '초급', B2: '중급', C1: '고급', C2: '고급' } /* fluentia-label-fix-v7 */",
                      1)
    # 2) 문법 사전 메타: 레벨 변환 + 토큰 중복 제거 (예: 입문 · 입문 문법 -> 입문, N5 · N5 문법 -> N5)
    old_meta = "var meta=[it.levels.join(' · '), it.srcs.slice(0,3).join(' · ')].filter(Boolean).join(' · ');"
    if old_meta in s:
        new_meta = (
            "var meta=(function(){/* fluentia-label-fix-v7 */"
            "var conv={'A1':'왕초보','A2':'입문','B1':'초급','B2':'중급','C1':'고급','C2':'고급'};"
            "var parts=[];"
            "it.levels.concat(it.srcs.slice(0,3)).forEach(function(x){"
            "String(x).split('·').forEach(function(t){"
            "t=t.trim(); t=conv[t]||t;"
            "var base=t.replace(/\\s+(문법|단어)$/,'');"
            "if(base!==t && parts.indexOf(base)>=0) return;"
            "if(t && parts.indexOf(t)<0) parts.push(t);"
            "});});"
            "return parts.join(' · ');})();"
        )
        s = s.replace(old_meta, new_meta, 1)
    # 3) 사전 검색도 변환된 레벨명으로 찾히게
    old_search = "return gdNorm([it.title,it.desc,it.levels.join(' ')].concat(it.detail||[]).join(' ')).indexOf(nq)>=0;"
    if old_search in s:
        s = s.replace(old_search,
                      "return gdNorm([it.title,it.desc,it.levels.join(' '),it.levels.map(function(l){return {'A1':'왕초보','A2':'입문','B1':'초급','B2':'중급','C1':'고급'}[l]||l;}).join(' ')].concat(it.detail||[]).join(' ')).indexOf(nq)>=0;",
                      1)
    if 'fluentia-label-fix-v7' not in s:
        # 태국어판 등 해당 코드가 없는 변형은 마커만 남겨 멱등 유지
        assert '</body>' in s
        s = s.replace('</body>', '<!-- fluentia-label-fix-v7 -->\n</body>', 1)
    return s


# fluentia-bug-sweep-v8: 전체 버그 점검 수정 (멱등)
def inject_bug_sweep(s):
    """전체 버그 점검 수정 v8 (멱등).
    - 일본어 버튼 (N1·N2) -> (N5~N1)
    - 'Day와 무관' 잔존 표기 -> 순서 표기
    - 문법 사전 메타: 단원 번호 제거, 레벨만 표시 (이중 레벨·카테고리 제거)
    - 태국어판 사전 제목의 한국어 레벨 접미사 (초급) 등 제거
    - 단어 도감 요약 '급수' -> '단계', 검색 0건 '(0개 급수)' 제거
    """
    if 'fluentia-bug-sweep-v8' in s:
        return s
    # 1) 일본어 언어 버튼 라벨
    s = s.replace('🇯🇵 일본어 (N1·N2)</button>', '🇯🇵 일본어 (N5~N1)</button>')
    # 2) Day 잔존 표기
    s = s.replace('Day와 무관하게 매일 새로 출제', '순서와 무관하게 매일 새로 출제')
    s = s.replace('Day와 무관하게 매일 오전 6시 이후 새로 출제',
                  '순서와 무관하게 매일 오전 6시 이후 새로 출제')
    s = s.replace('비교 퀴즈 5문제 (Day와 무관 · 헷갈리는 문법 비교)',
                  '비교 퀴즈 5문제 (순서 무관 · 헷갈리는 문법 비교)')
    # 3) 문법 사전 메타: 레벨만 (단원 번호·카테고리·이중 레벨 제거)
    old_meta_start = "var meta=(function(){/* fluentia-label-fix-v7 */"
    i = s.find(old_meta_start)
    if i >= 0:
        j = s.find("})();", i)
        assert j > i
        new_meta = (
            "var meta=(function(){/* fluentia-bug-sweep-v8 */"
            "var conv={'A1':'왕초보','A2':'입문','B1':'초급','B2':'중급','C1':'고급','C2':'고급'};"
            "var lv=(it.levels||[]).map(function(x){return conv[x]||x;})"
            ".filter(Boolean);"
            "if(lv.length) return lv[0];"
            "var src=(it.srcs||[]).filter(function(x){return x&&!/^\\d+$/.test(String(x).trim());});"
            "return src.length?String(src[0]).trim():'';})();"
        )
        s = s[:i] + new_meta + s[j + len("})();"):]
    # 4) 태국어판: 사전/목차 제목에서 한국어 레벨 접미사 제거 (메타에 태국어 레벨 표시됨)
    s = s.replace(
        "add(g.grammar,g.desc,g.detail,lvLabel[lv]||lv,String(dk).padStart(2,'0'));",
        "add(String(g.grammar||'').replace(/\\s*\\((?:초급|중급|고급)\\)\\s*$/,''),g.desc,g.detail,lvLabel[lv]||lv,String(dk).padStart(2,'0')); /* fluentia-bug-sweep-v8 */")
    s = s.replace(
        "main.querySelector('.gd-title').textContent = thPlain(g.grammar).trim();",
        "main.querySelector('.gd-title').textContent = thPlain(g.grammar).trim().replace(/\\s*\\((?:초급|중급|고급)\\)\\s*$/,''); /* fluentia-bug-sweep-v8 */")
    # 5) 단어 도감 요약 표기
    s = s.replace("sumEl.textContent = `${langLabel} ${total}개 · ${allGroups.length}개 급수`;",
                  "sumEl.textContent = `${langLabel} ${total}개 · ${allGroups.length}개 단계`; /* fluentia-bug-sweep-v8 */")
    s = s.replace("sumEl.textContent = `표시 ${shown}개 / 전체 ${total}개 (${groups.length}개 급수)`;",
                  "sumEl.textContent = `표시 ${shown}개 / 전체 ${total}개`; /* fluentia-bug-sweep-v8 */")
    if 'fluentia-bug-sweep-v8' not in s:
        assert '</body>' in s
        s = s.replace('</body>', '<!-- fluentia-bug-sweep-v8 -->\n</body>', 1)
    return s


# fluentia-quiz-explain-listen-v28: 퀴즈 해설 단계화 + 정답 듣기 재생 수정 (멱등)
QUIZ_EXPLAIN_JS = r'''
/* fluentia-quiz-explain-listen-v28: 해설을 왜 틀렸는지 한 줄 + 내 답/정답 차이 + 쉬운 예문으로 나눠 보여준다. */
function qeEsc(x) {
  return String(x == null ? '' : x).replace(/&/g, '&amp;').replace(/</g, '&lt;')
    .replace(/>/g, '&gt;').replace(/"/g, '&quot;');
}
/* fluentia-quiz-explain-diff-v29: 내 답/정답 비교 줄은 반복 문구가 아니라 각 표현의 뜻·쓰임 차이를 보여준다. */
function qeNorm(x) {
  return String(x == null ? '' : x).replace(/[〜~～\s]/g, '')
    .replace(/\((?:N[1-5]|A[12]|B[12]|C[12]|초급|중급|고급|핵심)\)$/, '')
    .replace(/[。.]$/, '').toLowerCase();
}
function qeCleanNote(x) {
  return String(x == null ? '' : x).replace(/<[^>]+>/g, '')
    .replace(/["“”]/g, '').replace(/\s+/g, ' ').trim();
}
function qeNotes(th) {
  if (window.__qeNotes && window.__qeNotesTh === th) return window.__qeNotes;
  var strong = {}, weak = {};
  function put(map, key, note) {
    var k = qeNorm(key), n = qeCleanNote(note);
    if (k.length >= 2 && n && n.length <= 80 && !map[k]) map[k] = n;
  }
  var roots = [];
  try { if (typeof DATA !== 'undefined') roots.push(DATA); } catch (e) {}
  try { if (typeof GRAMMAR_BANK !== 'undefined') roots.push(GRAMMAR_BANK); } catch (e) {}
  try { if (typeof BANK_VOCAB !== 'undefined') roots.push(BANK_VOCAB); } catch (e) {}
  try { if (typeof VOCAB !== 'undefined') roots.push(VOCAB); } catch (e) {}
  var seen = [], stack = roots.slice(), guard = 0;
  while (stack.length && guard++ < 200000) {
    var o = stack.pop();
    if (!o || typeof o !== 'object' || seen.indexOf(o) >= 0) continue;
    seen.push(o);
    if (Array.isArray(o)) { for (var i = 0; i < o.length; i++) stack.push(o[i]); continue; }
    // 단어: 단어 <-> 뜻 양방향
    if (typeof o.w === 'string' && typeof o.m === 'string' && qeNorm(o.w).length > 2) {
      put(weak, o.w, o.m); if (qeNorm(o.m).length > 2) put(weak, o.m, o.w);
    }
    {
      var title = (typeof o.grammar === 'string' && o.grammar) || (typeof o.t === 'string' && o.t) || '';
      if (title && typeof o.desc === 'string') {
        put(weak, title, o.desc);
        title.split(/\/| vs /).forEach(function (part) {
          put(weak, part, o.desc);
          part.split('+').forEach(function (seg) { put(weak, seg.replace(/^-/, ''), o.desc); });
        });
      }
      if (Array.isArray(o.detail)) {
        o.detail.forEach(function (line) {
          if (typeof line !== 'string') return;
          var text = qeCleanNote(line);
          // 헷갈리는 포인트: 〜표현(뜻·쓰임: 예문) / 표현(뜻) 형태에서 보기별 설명을 뽑는다
          var re = /([^\s\/()（）:：]{2,40})\(([^()（）]{2,70})\)/g, m;
          while ((m = re.exec(text)) !== null) {
            var note = m[2].split(/[:：]/)[0].trim();
            var langOk = th ? /[\u0E00-\u0E7F]/.test(note) : /[가-힣]/.test(note);
            if (langOk && !/^(예|N[1-5]|A[12]|B[12]|C[12])/.test(note)) put(strong, m[1], note);
          }
        });
      }
    }
    for (var k in o) { if (o[k] && typeof o[k] === 'object') stack.push(o[k]); }
  }
  var map = {};
  Object.keys(weak).forEach(function (k) { map[k] = weak[k]; });
  Object.keys(strong).forEach(function (k) { map[k] = strong[k]; });
  window.__qeNotes = map; window.__qeNotesTh = th;
  return map;
}
function qeNote(choice, th) {
  var map = qeNotes(th), key = qeNorm(choice);
  if (!key || key.length <= 2) return ''; // 조사·접속 한두 글자는 동음이의 항목을 집기 쉬워 설명을 붙이지 않는다
  if (map[key]) return map[key];
  var variants = [
    key.replace(/^(is|are|was|were|am)/, 'be'),
    key.replace(/ません$/, 'ない').replace(/ました$/, 'た').replace(/です$/, 'だ'),
    key.replace(/(ing|ed|es|s)$/, ''),
    key.replace(/^-/, '')
  ];
  for (var vi = 0; vi < variants.length; vi++) {
    if (variants[vi] && variants[vi] !== key && map[variants[vi]]) return map[variants[vi]];
  }
  // 부분 일치는 엉뚱한 항목을 집을 수 있어, 앞부분이 맞는 항목을 먼저 본다
  var tiers = [[], [], []];
  Object.keys(map).forEach(function (k) {
    if (k.length < 3) return;
    if (k.indexOf(key) === 0) tiers[0].push(k);
    else if (key.indexOf(k) === 0) tiers[1].push(k);
    else if (key.indexOf(k) >= 0 && k.length >= key.length * 0.6) tiers[2].push(k);
  });
  for (var t = 0; t < tiers.length; t++) {
    if (tiers[t].length) {
      tiers[t].sort(function (a, b) { return a.length - b.length; });
      return map[tiers[t][0]];
    }
  }
  return '';
}
function quizExplainHtml(q, chosen) {
  var th = (document.documentElement.lang || '').toLowerCase().indexOf('th') === 0;
  var ans = String((q.choices && q.choices[q.ans]) || '');
  var mine = (typeof chosen === 'number' && q.choices) ? String(q.choices[chosen] || '') : '';
  var ok = chosen === q.ans;
  var raw = String(q.exp || (window.wnExp ? wnExp(q) : '') || '').trim();
  var example = '';
  if (q.wnEx) example = String(q.wnEx).trim();
  if (!example && typeof quizListenText === 'function') {
    var lt = quizListenText(q);
    if (lt && lt !== ans && (lt.indexOf(' ') >= 0 || lt.length > ans.length + 3)) example = lt;
  }
  if (example && raw.indexOf(example) >= 0) raw = raw.split(example).join('').replace(/[·\s]+$/, '').trim();
  var lines = [];
  var head = ok
    ? (th ? '⭕ ถูกต้อง! คำตอบคือ «' + qeEsc(ans) + '»' : '⭕ 정답이에요! 정답은 「' + qeEsc(ans) + '」예요.')
    : (th ? '❌ น่าเสียดาย คำตอบที่ถูกคือ «' + qeEsc(ans) + '»' : '❌ 아쉬워요. 정답은 「' + qeEsc(ans) + '」예요.');
  lines.push('<span class="qe-head">' + head + '</span>');
  if (raw) {
    var whyLabel = ok ? (th ? '💡 ทำไมถึงถูก: ' : '💡 왜 맞을까요? ') : (th ? '💡 ทำไมถึงผิด: ' : '💡 왜 틀렸을까요? ');
    lines.push('<span class="qe-line">' + whyLabel + qeEsc(raw) + '</span>');
  }
  if (!ok && mine && mine !== ans) {
    // 비교 줄은 각 표현이 실제로 무슨 뜻/쓰임인지가 있을 때만 쓴다. 없으면 반복 문구를 만들지 않는다.
    var mineNote = qeNote(mine, th), ansNote = qeNote(ans, th);
    if (q.wnWord && q.wnMeaning) {
      if (qeNorm(ans) === qeNorm(q.wnMeaning) || qeNorm(ans) === qeNorm(q.wnWord)) ansNote = q.wnWord + ' = ' + q.wnMeaning;
    }
    if (mineNote && mineNote === ansNote) { mineNote = ''; ansNote = ''; }
    var parts = [];
    if (mineNote && qeNorm(mineNote) !== qeNorm(mine)) {
      parts.push((th ? 'คำตอบของฉัน ' : '내 답 ') + '「' + qeEsc(mine) + '」 = ' + qeEsc(mineNote));
    }
    if (ansNote && qeNorm(ansNote) !== qeNorm(ans) && ansNote !== mineNote) {
      parts.push((th ? 'คำตอบที่ถูก ' : '정답 ') + '「' + qeEsc(ans) + '」 = ' + qeEsc(ansNote));
    }
    if (parts.length) lines.push('<span class="qe-line">🔍 ' + parts.join(' · ') + '</span>');
  }
  if (example) {
    lines.push('<span class="qe-line">' + (th ? '📌 ตัวอย่างง่าย ๆ: ' : '📌 쉬운 예문: ') + qeEsc(example) + '</span>');
  }
  return lines.join('');
}
'''

QUIZ_EXPLAIN_CSS = """
/* fluentia-quiz-explain-listen-v28 */
.quiz-exp .qe-head{display:block;font-weight:800;margin-bottom:4px}
.quiz-exp .qe-line{display:block;margin-top:3px}
"""

def inject_quiz_explain_listen_v28(s):
    """퀴즈 해설 단계화 + 정답 듣기(스프라이트 구간 탐색 무한 반복) 수정(멱등).

    듣기 버그: playItemAudio 가 구간 시작점으로 seek 한 뒤, currentTime 이
    아직 시작점보다 앞이면 20ms 마다 다시 seek 하며 muted 를 풀지 않아
    소리가 나지 않고 '재생 중...' 에 멈췄다. seek 완료 뒤에만 재생하고,
    일정 시간 안에 구간에 닿지 못하면 기기 음성으로 읽도록 바꾼다.
    전체 듣기(listenAll)도 같은 반복이 있어 함께 고친다.
    """
    if "fluentia-quiz-explain-listen-v28" in s:
        return s
    # 1) 해설 CSS + 단계화 함수
    assert "</style>" in s
    s = s.replace("</style>", QUIZ_EXPLAIN_CSS + "</style>", 1)
    anchor = "function appendQuizListenBtn(card, q) {"
    assert anchor in s, "appendQuizListenBtn 앵커 없음"
    s = s.replace(anchor, QUIZ_EXPLAIN_JS + "\n" + anchor, 1)
    # 2) 해설 표시 3곳(오늘의 퀴즈·비교퀴즈·다시 보기) 교체
    pat = re.compile(
        r"exp\.textContent = \(chosen === q\.ans \? '⭕ [^']*' : `❌ [^`]*`\)"
        r" \+ \(q\.exp \|\| \(window\.wnExp \? wnExp\(q\) : ''\)\);")
    s, n = pat.subn("exp.innerHTML = quizExplainHtml(q, chosen);", s)
    assert n == 3, "해설 표시 교체 %d곳 (3곳이어야 함)" % n
    # 3) playItemAudio 교체
    start = s.index("function playItemAudio(id, fallbackText, lang, btn, label) {")
    end = s.index("\n}\n", start) + 3
    old = s[start:end]
    playing = "🔊 กำลังเล่น..." if "กำลังเล่น" in old else "🔊 재생 중..."
    new = """function playItemAudio(id, fallbackText, lang, btn, label) {
  /* fluentia-quiz-explain-listen-v28 */
  stopAudio();
  stopListenAll();
  btn.textContent = '%s';
  curAudioBtn = btn;
  curAudioLabel = label;
  const clip = AUDIO_CLIPS[id];
  if (!clip) {
    stopAudio();
    speakFallback(fallbackText, lang);
    return;
  }
  const start = clip[1];
  // qlx 스프라이트는 구간 끝 직전에 짧은 잡음이 섞인 클립이 있어 조금 일찍 멈춘다.
  const end = clip[2] - (String(id).indexOf('qlx_') === 0 ? 0.12 : 0);
  const audio = new Audio();
  audio.preload = 'auto';
  curAudio = audio;
  let settled = false;
  const fallback = () => {
    if (settled || curAudio !== audio) return;
    settled = true;
    stopAudio();
    speakFallback(fallbackText, lang);
  };
  const finish = () => {
    if (settled || curAudio !== audio) return;
    settled = true;
    stopAudio();
  };
  audio.onended = finish;
  audio.onerror = fallback;
  // 구간 탐색이 끝나기 전에는 재생하지 않는다. 예전 코드는 재생하면서
  // 20ms 마다 다시 seek 해 muted 상태로 멈춰 소리가 나지 않았다.
  let seekTries = 0;
  const begin = () => {
    if (settled || curAudio !== audio) return;
    try {
      const p = audio.play();
      if (p && typeof p.catch === 'function') p.catch(fallback);
    } catch (e) { fallback(); }
  };
  const seekThenPlay = () => {
    if (settled || curAudio !== audio) return;
    if (start <= 0.02) { begin(); return; }
    let done = false;
    const onSeeked = () => {
      if (done) return;
      // seek 가 구간에 닿지 않았으면 엉뚱한 구간을 틀지 않고 재시도/폴백한다.
      if (audio.currentTime < start - 0.4) {
        if (++seekTries < 2) { seekThenPlay(); return; }
        done = true; fallback(); return;
      }
      done = true; begin();
    };
    audio.addEventListener('seeked', onSeeked, { once: true });
    try { audio.currentTime = start; } catch (e) {}
    // seeked 가 안 오면 잠시 뒤 현재 위치를 보고 판단한다(최대 2회 재시도).
    setTimeout(() => {
      if (done || settled || curAudio !== audio) return;
      if (audio.currentTime >= start - 0.4) { onSeeked(); return; }
      if (++seekTries < 2) { seekThenPlay(); return; }
      done = true;
      fallback();
    }, 900);
  };
  audio.src = clip[0];
  if (audio.readyState >= 1) seekThenPlay();
  else audio.addEventListener('loadedmetadata', seekThenPlay, { once: true });
  // 메타데이터 자체가 안 오면 기기 음성으로 읽는다.
  setTimeout(() => { if (!settled && curAudio === audio && audio.paused && audio.readyState < 1) fallback(); }, 3500);
  curAudioTimer = setInterval(() => {
    if (settled || curAudio !== audio) return;
    if (!audio.paused && (audio.currentTime >= end || audio.ended)) finish();
  }, 50);
}
""" % playing
    s = s[:start] + new + s[end:]
    # 4) 전체 듣기(listenAll)의 같은 seek 반복 제거: 구간에 못 닿으면 음성 폴백으로 넘어간다
    la_old = """    if (!seeked && audio.readyState >= 1) seekToStart();
    if (seeked && start > 0.02 && audio.currentTime < start - 0.4) {
      seeked = false;
      audio.muted = true;
      seekToStart();
      return;
    }"""
    la_new = """    if (!seeked && audio.readyState >= 1) seekToStart();
    if (seeked && start > 0.02 && audio.currentTime < start - 0.4) {
      /* fluentia-quiz-explain-listen-v28: seek 반복 대신 잠시 기다렸다가 폴백 */
      if (!audio.__qeSeekWait) audio.__qeSeekWait = Date.now();
      if (Date.now() - audio.__qeSeekWait > 1800) { audio.__qeSeekWait = 0; fallback(); }
      return;
    }
    audio.__qeSeekWait = 0;"""
    if la_old in s:
        s = s.replace(la_old, la_new, 1)
    # 5) 기기 음성 폴백: cancel 직후 speak 하면 일부 기기에서 소리가 안 나 잠시 띄운다
    sf_old = """    window.speechSynthesis.cancel();
    const u = new SpeechSynthesisUtterance(text);"""
    sf_new = """    window.speechSynthesis.cancel();
    const u = new SpeechSynthesisUtterance(text); /* fluentia-quiz-explain-listen-v28 */"""
    if sf_old in s:
        s = s.replace(sf_old, sf_new, 1)
        s = s.replace("    window.speechSynthesis.speak(u);",
                      "    setTimeout(() => { try { window.speechSynthesis.speak(u); } catch (e) {} }, 60);", 1)
    assert "fluentia-quiz-explain-listen-v28" in s
    return s


QUIZ_EXPLAIN_DIFF_JS = r'''
/* fluentia-quiz-explain-diff-v29: 내 답/정답 비교 줄은 반복 문구가 아니라 각 표현의 뜻·쓰임 차이를 보여준다. */
function qeNorm(x) {
  return String(x == null ? '' : x).replace(/[〜~～\s]/g, '')
    .replace(/\((?:N[1-5]|A[12]|B[12]|C[12]|초급|중급|고급|핵심)\)$/, '')
    .replace(/[。.]$/, '').toLowerCase();
}
function qeCleanNote(x) {
  return String(x == null ? '' : x).replace(/<[^>]+>/g, '')
    .replace(/["“”]/g, '').replace(/\s+/g, ' ').trim();
}
function qeNotes(th) {
  if (window.__qeNotes && window.__qeNotesTh === th) return window.__qeNotes;
  var strong = {}, weak = {};
  function put(map, key, note) {
    var k = qeNorm(key), n = qeCleanNote(note);
    if (k.length >= 2 && n && n.length <= 80 && !map[k]) map[k] = n;
  }
  var roots = [];
  try { if (typeof DATA !== 'undefined') roots.push(DATA); } catch (e) {}
  try { if (typeof GRAMMAR_BANK !== 'undefined') roots.push(GRAMMAR_BANK); } catch (e) {}
  try { if (typeof BANK_VOCAB !== 'undefined') roots.push(BANK_VOCAB); } catch (e) {}
  try { if (typeof VOCAB !== 'undefined') roots.push(VOCAB); } catch (e) {}
  var seen = [], stack = roots.slice(), guard = 0;
  while (stack.length && guard++ < 200000) {
    var o = stack.pop();
    if (!o || typeof o !== 'object' || seen.indexOf(o) >= 0) continue;
    seen.push(o);
    if (Array.isArray(o)) { for (var i = 0; i < o.length; i++) stack.push(o[i]); continue; }
    // 단어: 단어 <-> 뜻 양방향
    if (typeof o.w === 'string' && typeof o.m === 'string' && qeNorm(o.w).length > 2) {
      put(weak, o.w, o.m); if (qeNorm(o.m).length > 2) put(weak, o.m, o.w);
    }
    {
      var title = (typeof o.grammar === 'string' && o.grammar) || (typeof o.t === 'string' && o.t) || '';
      if (title && typeof o.desc === 'string') {
        put(weak, title, o.desc);
        title.split(/\/| vs /).forEach(function (part) {
          put(weak, part, o.desc);
          part.split('+').forEach(function (seg) { put(weak, seg.replace(/^-/, ''), o.desc); });
        });
      }
      if (Array.isArray(o.detail)) {
        o.detail.forEach(function (line) {
          if (typeof line !== 'string') return;
          var text = qeCleanNote(line);
          // 헷갈리는 포인트: 〜표현(뜻·쓰임: 예문) / 표현(뜻) 형태에서 보기별 설명을 뽑는다
          var re = /([^\s\/()（）:：]{2,40})\(([^()（）]{2,70})\)/g, m;
          while ((m = re.exec(text)) !== null) {
            var note = m[2].split(/[:：]/)[0].trim();
            var langOk = th ? /[\u0E00-\u0E7F]/.test(note) : /[가-힣]/.test(note);
            if (langOk && !/^(예|N[1-5]|A[12]|B[12]|C[12])/.test(note)) put(strong, m[1], note);
          }
        });
      }
    }
    for (var k in o) { if (o[k] && typeof o[k] === 'object') stack.push(o[k]); }
  }
  var map = {};
  Object.keys(weak).forEach(function (k) { map[k] = weak[k]; });
  Object.keys(strong).forEach(function (k) { map[k] = strong[k]; });
  window.__qeNotes = map; window.__qeNotesTh = th;
  return map;
}
function qeNote(choice, th) {
  var map = qeNotes(th), key = qeNorm(choice);
  if (!key || key.length <= 2) return ''; // 조사·접속 한두 글자는 동음이의 항목을 집기 쉬워 설명을 붙이지 않는다
  if (map[key]) return map[key];
  var variants = [
    key.replace(/^(is|are|was|were|am)/, 'be'),
    key.replace(/ません$/, 'ない').replace(/ました$/, 'た').replace(/です$/, 'だ'),
    key.replace(/(ing|ed|es|s)$/, ''),
    key.replace(/^-/, '')
  ];
  for (var vi = 0; vi < variants.length; vi++) {
    if (variants[vi] && variants[vi] !== key && map[variants[vi]]) return map[variants[vi]];
  }
  // 부분 일치는 엉뚱한 항목을 집을 수 있어, 앞부분이 맞는 항목을 먼저 본다
  var tiers = [[], [], []];
  Object.keys(map).forEach(function (k) {
    if (k.length < 3) return;
    if (k.indexOf(key) === 0) tiers[0].push(k);
    else if (key.indexOf(k) === 0) tiers[1].push(k);
    else if (key.indexOf(k) >= 0 && k.length >= key.length * 0.6) tiers[2].push(k);
  });
  for (var t = 0; t < tiers.length; t++) {
    if (tiers[t].length) {
      tiers[t].sort(function (a, b) { return a.length - b.length; });
      return map[tiers[t][0]];
    }
  }
  return '';
}
function quizExplainHtml(q, chosen) {
  var th = (document.documentElement.lang || '').toLowerCase().indexOf('th') === 0;
  var ans = String((q.choices && q.choices[q.ans]) || '');
  var mine = (typeof chosen === 'number' && q.choices) ? String(q.choices[chosen] || '') : '';
  var ok = chosen === q.ans;
  var raw = String(q.exp || (window.wnExp ? wnExp(q) : '') || '').trim();
  var example = '';
  if (q.wnEx) example = String(q.wnEx).trim();
  if (!example && typeof quizListenText === 'function') {
    var lt = quizListenText(q);
    if (lt && lt !== ans && (lt.indexOf(' ') >= 0 || lt.length > ans.length + 3)) example = lt;
  }
  if (example && raw.indexOf(example) >= 0) raw = raw.split(example).join('').replace(/[·\s]+$/, '').trim();
  var lines = [];
  var head = ok
    ? (th ? '⭕ ถูกต้อง! คำตอบคือ «' + qeEsc(ans) + '»' : '⭕ 정답이에요! 정답은 「' + qeEsc(ans) + '」예요.')
    : (th ? '❌ น่าเสียดาย คำตอบที่ถูกคือ «' + qeEsc(ans) + '»' : '❌ 아쉬워요. 정답은 「' + qeEsc(ans) + '」예요.');
  lines.push('<span class="qe-head">' + head + '</span>');
  if (raw) {
    var whyLabel = ok ? (th ? '💡 ทำไมถึงถูก: ' : '💡 왜 맞을까요? ') : (th ? '💡 ทำไมถึงผิด: ' : '💡 왜 틀렸을까요? ');
    lines.push('<span class="qe-line">' + whyLabel + qeEsc(raw) + '</span>');
  }
  if (!ok && mine && mine !== ans) {
    // 비교 줄은 각 표현이 실제로 무슨 뜻/쓰임인지가 있을 때만 쓴다. 없으면 반복 문구를 만들지 않는다.
    var mineNote = qeNote(mine, th), ansNote = qeNote(ans, th);
    if (q.wnWord && q.wnMeaning) {
      if (qeNorm(ans) === qeNorm(q.wnMeaning) || qeNorm(ans) === qeNorm(q.wnWord)) ansNote = q.wnWord + ' = ' + q.wnMeaning;
    }
    if (mineNote && mineNote === ansNote) { mineNote = ''; ansNote = ''; }
    var parts = [];
    if (mineNote && qeNorm(mineNote) !== qeNorm(mine)) {
      parts.push((th ? 'คำตอบของฉัน ' : '내 답 ') + '「' + qeEsc(mine) + '」 = ' + qeEsc(mineNote));
    }
    if (ansNote && qeNorm(ansNote) !== qeNorm(ans) && ansNote !== mineNote) {
      parts.push((th ? 'คำตอบที่ถูก ' : '정답 ') + '「' + qeEsc(ans) + '」 = ' + qeEsc(ansNote));
    }
    if (parts.length) lines.push('<span class="qe-line">🔍 ' + parts.join(' · ') + '</span>');
  }
  if (example) {
    lines.push('<span class="qe-line">' + (th ? '📌 ตัวอย่างง่าย ๆ: ' : '📌 쉬운 예문: ') + qeEsc(example) + '</span>');
  }
  return lines.join('');
}
'''

def inject_quiz_explain_diff_v29(s):
    """해설 비교 줄을 표현별 뜻·쓰임 차이로 교체(멱등).

    v28 비교 줄은 데이터에서 설명을 찾지 못하면 "이 문제에서는 ○○가 맞아요"라는
    반복 문구였다. 문법 detail의 헷갈리는 포인트·desc와 단어 뜻에서 내 답/정답
    각각의 뜻·쓰임을 찾아 보여주고, 찾지 못하면 비교 줄 자체를 만들지 않는다.
    """
    if "fluentia-quiz-explain-diff-v29" in s:
        return s
    start = s.index("function quizExplainHtml(q, chosen) {")
    end = s.index("\nfunction appendQuizListenBtn", start)
    s = s[:start] + QUIZ_EXPLAIN_DIFF_JS.strip() + "\n" + s[end+1:]
    assert "fluentia-quiz-explain-diff-v29" in s
    assert "이 문제에서는" not in s.split("function quizExplainHtml")[1].split("appendQuizListenBtn")[0]
    return s



# fluentia-quiz-explain-data-v31: 퀴즈 설명 데이터 전수 보완 (멱등)
# 아래 표는 v30 전 문항(오늘의 퀴즈·비교퀴즈·오답 다시 풀기 풀) 오답 케이스를
# 전수 시뮬레이션해 비교 줄 설명이 비던 보기만 모아 뜻·쓰임을 채운 것이다.
QE_EXTRA_NOTES_KO = {'working': '일하는 것·일하기 (-ing 형태)', 'worked': '일했다 (과거형·과거분사)', 'remembering': '기억하는 것 (-ing, 했던 일)', 'remember': '기억하다 (동사원형)', 'remembered': '기억했다 (과거형)', 'be remembered': '기억되다 (수동태)', 'opening': '여는 것·열기 (-ing)', 'open': '열다 (동사원형)', 'opened': '열었다 (과거형)', 'be opened': '열리다 (수동태)', 'must not': '하면 안 된다 (금지)', "don't have to": '할 필요 없다 (불필요)', "didn't have to": '할 필요 없었다 (과거 불필요)', "don't need to": '할 필요 없다 (불필요)', 'to hurry': '서두르려고·서두르는 것', 'hurry': '서두르다 (동사원형)', 'hurrying': '서두르는 것 (-ing)', 'hurried': '서둘렀다 (과거형)', 'had better to': 'had better 뒤 to는 틀림', 'should': '~하는 게 좋다 (부드러운 조언)', 'maybe': '아마도(문장 맨 앞 부사, 한 단어)', 'may be': '~일지도 모른다(may+be, 띄어 씀)', 'to persuade': '설득하려고·설득하는 것', 'persuade': '설득하다 (동사원형)', 'persuading': '설득하는 것 (-ing)', 'persuaded': '설득했다 (과거형)', 'would는 과거의 상태에도 쓸 수 있다': '틀림: would는 상태에 못 씀', 'would는 과거의 반복 행동에만 쓴다': '맞음: would는 반복 행동만', 'such as': '예를 들어 (예시)', 'so': '너무 ~해서·그래서', "don't tell": '말하지 마 (had better 뒤엔 틀림)', 'not to tell': '말하지 않기 위해 (to부정사 부정)', 'not tell': '말하지 않다 (not+동사원형)', 'to not tell': '말하지 않으려고 (to not 형태)', 'about not to': 'be about to의 부정형이 아님', 'In spite of': '~에도 불구하고 (+명사/-ing)', 'Although': '~이지만 (뒤에 절)', 'even though 뒤에는 명사만 온다': '틀림: 뒤에 절이 옴', 'even though가 사실을 더 강하게 강조한다': '맞음: 사실 강조가 더 셈', 'smoke': '담배 피우다 (동사원형)', 'smoking': '담배 피우는 것·흡연 (-ing)', 'to smoke': '담배 피우려고 (목적)', 'smoked': '담배 피웠다 (과거형)', 'clarify': '명확히 하다 (동사원형)', 'to clarify': '명확히 하려고 (목적)', 'clarifying': '명확히 하는 것 (-ing)', 'clarified': '명확히 했다 (과거형)', 'reconciling': '맞춰 본 것 (-ing, 했던 일)', 'specify': '명시하다 (동사원형)', 'to specify': '명시할 것 (앞으로 할 일)', 'specifying': '명시했던 것 (-ing)', 'specified': '명시했다 (과거형)', 'I remember to retain the old supplier last year.': 'remember to는 앞으로 할 일이라 틀림', 'I remember retaining the old supplier last year.': 'remember+-ing: 했던 일 기억', 'I remember retain the old supplier last year.': 'remember 뒤 동사원형은 틀림', 'I remember retaining to the old supplier last year.': 'retain 뒤 to가 불필요해 틀림', 'to carry': '들기에는·들 수 있게', 'carrying': '드는 것 (-ing)', 'carries': '든다 (3인칭 단수 현재)', 'enough of': '명사 앞엔 enough만, of 불필요', 'enough': '충분한·충분히', 'spacious too': 'too는 형용사 앞이라 순서 틀림', 'spacious enough': '충분히 넓은 (형용사+enough)', 'The bag is expensive enough to buy.': '살 만큼 비싸다 (긍정 뜻)', 'The bag is too expensive to buy.': '너무 비싸서 못 산다', 'The bag is too expensive and buy.': 'too 뒤엔 to+동사, and는 틀림', 'The bag is enough expensive to buy.': 'enough는 형용사 뒤라 순서 틀림', 'told': '~에게 말했다 (뒤에 사람 필요)', 'said': '말했다 (뒤에 that절)', 'spoke': '말했다·연설했다 (that절 바로 X)', 'talk': '대화하다 (about+주제)', 'speak': '말하다 (언어·공식 발언)', 'He said me that the price was high.': 'said 뒤 사람 목적어는 틀림', 'He told me that the price was high.': 'told+사람+that절, 맞음', 'He spoke me that the price was high.': 'spoke 뒤 사람+that절은 틀림', 'He talked me that the price was high.': 'talked 뒤 사람+that절은 틀림', 'had been': '~였었다 (과거완료)', 'if': '만약 ~라면 (조건)', 'repairing': '수리하는 것 (-ing, 능동)', 'repaired': '수리된·수리했다 (과거분사)', 'to repair': '수리하려고 (목적)', 'repair': '수리하다 (동사원형, 능동)', 'get': '일어나다 등 (동사원형)', 'getting': '일어나는 것 (-ing)', 'got': '일어났다 (과거형)', 'gets': '일어난다 (3인칭 단수)', 'the best': '가장 좋은 (최상급)', 'more better': 'more+better 중복이라 틀림', 'the better': '더 좋아지는 (the+비교급)', 'better': '더 좋은 (비교급, the 없음)', 'to move': '옮기려고·옮기는 것', 'moving': '옮기는 것 (-ing)', 'moved': '옮겼다 (과거형)', 'move': '옮기다 (동사원형)', 'starts': '시작한다 (현재형)', 'had already started': '이미 시작했었다 (과거완료)', 'up to': '~까지 (fill up to는 작성 뜻 아님)', 'in to': 'fill in to는 틀린 조합', 'on the verge of': '막 ~하려는 참인 (+-ing/명사)', 'rather': '오히려·차라리 (예정 뜻 아님)', 'accustomed': '익숙한 (be accustomed to)', 'rather to': 'rather 뒤 to 조합은 틀림', 'from': '~로부터·~부터 (시작점)', 'at': '~에 (시각·장소 한 점)', 'is said': '~라고 한다 (수동 보고)', 'is saying': '말하고 있다 (진행형)', 'said that': '말했다 (능동 과거+that)', 'to streamline it by': '간소화하려고 (목적, 수동 아님)', 'streamlining': '간소화하기 (-ing, need 뒤 수동 뜻)', 'streamline': '간소화하다 (동사원형)', 'streamlined by': '간소화된 (과거분사+by)', 'we printed it unnecessarily': '불필요하게 인쇄했다 (한 일)', 'we did not print it': '인쇄하지 않았다', 'we must print it': '인쇄해야 한다 (의무)', 'we could not print it': '인쇄할 수 없었다 (불가능)', 'takes': '맡는다 (3인칭 단수 현재)', 'take': '맡다·가지다 (동사원형)', 'taking': '맡는 것 (-ing)', 'is maintain': 'is+동사원형 조합은 틀림', 'be maintained': '유지되다 (수동, be 원형)', 'maintains': '유지한다 (3인칭 단수)', 'maintaining': '유지하는 것 (-ing)', 'worked by': '일한 쪽이 아니라 틀린 형태', 'is': '~이다 (단수 현재)', 'be': '~이다 (동사원형)', 'very': '매우 (강조만, that 구문 아님)', 'such a': '그렇게 ~한 (such a+형용사+명사)', 'whereas': '~인 반면 (대조 접속사)', 'while': '~하는 동안 (뒤에 절/-ing)', 'during': '~동안 (뒤에 명사)', 'by': '~까지 (기한)·~에 의해', 'in': '~후에·~안에 (기간 뒤 시점)', 'While': '~하는 동안 (뒤에 절)', 'During': '~동안 (뒤에 명사)', 'By': '~까지 (기한)·~옆에', 'to': '~로·~에게 (방향)', 'on': '~위에·~에 (날짜·표면)', 'of': '~의 (소속·부분)', 'No sooner than': 'than은 뒤 절 앞에 와야 함', 'Scarcely than': 'Scarcely는 when과 짝, than 틀림', 'extends': '연장한다 (3인칭 단수, 능동)', 'helped': '도왔다 (과거형)', 'could help': '도울 수 있다 (현재 결과)', 'Wrote': '썼다 (과거형, 주어 필요)', 'Written': '쓰인 (과거분사, 수동)', 'Writes': '쓴다 (3인칭 단수)', 'Writing': '쓰는 중·쓰기 (-ing, 능동)', 'opens to': 'opens는 3인칭, to 뒤 원형 아님', 'effects': '효과들 (복수 명사)', 'effect': '효과 (take effect 시행되다)', 'affect': '영향을 주다 (동사)', 'effective': '효과적인 (형용사)', 'to be': '~이기 위해·~인 것', 'has sent': '보냈다 (현재완료 능동)', 'has been sent': '보내졌다 (현재완료 수동)', 'is send': 'is+동사원형 조합은 틀림', 'might miss': '놓칠지도 모른다 (현재·미래 추측)', 'might have missed': '놓쳤을지도 모른다 (과거 추측)', 'might have to miss': '놓쳐야 할지도 모른다', 'we have seen': '우리는 봤다 (도치 아님)', 'we saw': '우리는 봤다 (과거, 도치 아님)', 'did we saw': 'did 뒤 saw는 틀림, 원형 필요', 'we knew': '우리는 알았다 (도치 아님)', 'did we know': '몰랐다는 도치 (Little did we know)', 'knew we': 'knew+주어 순서가 틀림', 'we did know': '정말 알았다 (강조, 도치 아님)', 'do': '하다 (현재형)', 'To reviewing': 'To 뒤 -ing 조합은 틀림', 'is being yesterday': '어제와 진행형 조합이 틀림', 'wherein': '그 안에서 (문서·상황 내용)', 'whereby': '그 방법에 의해 (수단)', 'if only': '~하기만 하면·~했더라면 (소망)', 'only if': '~해야만 (조건)', 'Only if': '~해야만 (조건, 소망 아님)', 'If only': '~했더라면 (후회·소망)', 'as': '~만큼·~로서 (not so much A as B)', 'giving': '주는 것 (-ing)', 'to give': '주려고·주는 것 (be apt to)', 'gives': '준다 (3인칭 단수)', 'Except for': '~를 빼고는 (예외)', 'But for': '~가 없었다면 (가정)', 'but for': '~가 없었다면 (가정, 예외 아님)', 'except for': '~를 빼고는 (예외)', 'Were it not for': '~가 없다면 (뒤에 명사)', 'Were it not that': '~라는 사실이 없다면 (뒤에 절)', 'Had it not been for': '~가 없었다면 (뒤에 명사)', 'Had it not been that': '~라는 사실이 없었다면 (뒤에 절)', 'consistency': '일관성 (명사)', 'consisted': '구성됐다 (과거형)', 'consisting': '구성되는 (-ing)', 'heard I have': '단어 순서 틀림 (have I heard)', 'I heard have': '단어 순서 틀림', 'I have heard': '나는 들었다 (도치 아님)', 'completes': '완성한다 (3인칭 단수)', 'complete': '완성하다 (동사원형)', 'completed': '완성했다 (과거형)', 'completing': '완성하는 것 (-ing)', 'grounding': '근거 짓기·접지 (-ing/명사)', 'grounds': '근거·이유 (on the grounds that)', 'grounded': '근거를 둔 (과거분사)', 'grounds of': 'grounds of that 조합은 틀림', 'If it was not': '가정법엔 was 아닌 were/had been', 'collaborative': '협력적인 (형용사)', 'collaboration': '협력 (명사)', 'exceeded': '넘었다 (과거형)', 'exceeding': '넘어서며 (-ing 분사구문)', 'exceeds': '넘는다 (3인칭 단수)', 'exceed': '넘다 (동사원형)', 'bound to sign': '서명하게 돼 있는 (구속력 뜻 아님)', 'binding': '구속력이 있는 (형용사)', 'binds': '묶는다·구속한다 (3인칭 단수)', 'binded': 'bind의 과거형 아님 (bound가 맞음)', 'make': '만들다 (make blame은 틀린 조합)', 'we should': '우리는 해야 한다 (도치 아님)', 'should we': '해야 한다는 도치형 (부정 뒤)', 'we must to': 'must 뒤 to는 틀림', 'did we should': 'did+should 조합은 틀림', 'Seeing': '보면서 (-ing, 능동)', 'See': '보다 (동사원형)', 'Seen': '보이는·본 (과거분사, 수동)', 'To see': '보기 위해 (목적)', 'then': '그때 (Hardly는 when과 짝)', 'would not have been': '~였을 리 없다 (과거 결과)', 'would not be': '~이지 않을 것이다 (현재 결과)', 'because': '왜냐하면 (뒤에 절)', 'because of': '~때문에 (뒤에 명사)', 'more quieter': 'more+비교급 중복이라 틀림', 'quieter': '더 조용한 (비교급)', 'quietest than': '최상급+than 조합은 틀림', 'as quiet': 'as quiet as 필요, than과 안 맞음', 'no any': 'no와 any를 함께 쓰면 틀림', 'any': '어떤·아무 (질문·부정)', 'How often': '얼마나 자주 (빈도)', 'How long': '얼마나 오래 (기간)', 'How far': '얼마나 멀리 (거리)', 'using': '사용하는 것 (-ing)', 'already': '이미 (긍정·현재완료)', 'yet': '아직 (부정문 끝)', 'just': '방금·그냥', 'We have delivered the package yesterday.': '현재완료+yesterday는 틀림', 'We have already delivered the package.': '이미 배달했다 (현재완료, 맞음)', 'We already delivered the package yesterday.': '어제 이미 배달했다 (과거형)', 'We have deliver the package already.': 'have 뒤 원형 틀림, delivered 필요', 'were': '~였다 (복수·you 과거)', 'was': '~였다 (단수 과거)', 'been': '~였다 (과거분사, must 뒤 X)', 'report': '보고하다 (동사원형, 능동)', 'be reported': '보고되다 (수동)', 'reporting': '보고하는 것 (-ing, 능동)', 'reported': '보고된·보고했다 (과거분사)', 'The equipment checks every day.': '장비가 점검한다 (능동)', 'The equipment is checked every day.': '장비가 점검된다 (수동, 맞음)', 'The equipment is check every day.': 'is+동사원형 조합은 틀림', 'The equipment was checking every day.': '장비가 점검 중이었다 (능동)', 'other': '다른 (other+복수 명사)', 'another': '또 하나의 (단수 명사 앞)', 'others': '다른 사람들 일부 (the 없음)', 'the others': '나머지 전부', 'Every': '모든 (every of는 틀림)', 'Each': '각각의 (each of+복수)', 'include': '포함하다 (동사원형·복수)', 'includes': '포함한다 (단수 주어)', 'including': '포함해 (-ing)', 'to include': '포함하려고 (목적)', 'a few': '몇 개 (셀 수 있는 명사)', 'a little': '조금 (셀 수 없는 명사)', 'No': '없다 (no+명사, of 앞 X)', 'quiet': '조용한 (원급 형용사)', 'quietest': '가장 조용한 (최상급)', 'quietly': '조용히 (부사)', 'accepting': '받아들이는 것 (-ing)', 'to accept': '받아들이기로 (decide to)', 'accepted': '받아들였다 (과거형)', 'accept': '받아들이다 (동사원형)', 'is be': 'is와 be 중복이라 틀림', 'whom it': 'whom it 조합 틀림, 주격 who 필요', 'who': '~하는 사람 (주격 관계대명사)', 'or': '또는 (선택)', 'out of': '~밖으로·~중에서 (turn out of 틀림)', 'good': '좋은 (형용사)', 'well': '잘 (부사)', 'best': '가장 좋은·가장 잘 (최상급)', 'am': '~이다 (I 뒤)', 'never yesterday': '결코+어제 조합은 틀림', 'usually': '보통·대개 (빈도 부사)', 'late': '늦은·늦게', 'go to': '~에 가다 (home 앞엔 to 없음)', 'to go': '가기·가려고 (want to go)', 'going to home': 'home 앞 to가 틀림', 'goes': '간다 (3인칭 단수)', 'to water is': 'to water is 조합은 틀림', 'waters': '물들·물을 준다 (복수·3인칭)', 'watering to': 'watering to 조합은 틀림', 'to tea': 'like to tea는 틀린 조합', 'tea': '차 (명사)', 'teas is': 'teas is 조합은 틀림', 'drink tea to': 'drink tea to 조합은 틀림', 'Do': '~하니? (일반동사 질문)', 'Is': '~이니? (be동사 질문)', 'Does you': 'Does+you 틀림 (Do you가 맞음)', 'am not work': 'am not+동사 조합은 틀림', "doesn't": '하지 않는다 (3인칭 단수 부정)', 'Was': '~였니? (단수 과거 질문)', 'Were': '~였니? (you·복수 과거 질문)', 'checked': '확인했다 (과거형)', 'check': '확인하다 (동사원형)', 'checking': '확인하는 것 (-ing)', 'checks': '확인한다 (3인칭 단수)', 'next': '다음 (시간 뒤 ago 자리 아님)', 'I bought a round-trip ticket next week.': '과거 bought+next week는 틀림', 'I bought a round-trip ticket last week.': '지난주 샀다 (과거, 맞음)', 'I buy a round-trip ticket last week.': '현재 buy+last week는 틀림', 'I did bought a round-trip ticket yesterday.': 'did 뒤 bought 틀림, 원형 필요', 'wills': 'wills는 조동사가 아님', 'will': '~할 것이다 (미래 조동사)', 'will to': 'will 뒤 to는 틀림', 'am will': 'am과 will 중복이라 틀림', "Let's": "~하자 (Let's we는 틀림)", 'Shall': 'Shall we~? 함께 할까 제안', 'registers': '등록한다 (3인칭 단수)', 'register': '등록하다 (동사원형)', 'registering': '등록하는 것 (-ing)', 'to register': "등록하려고 (Let's 뒤 X)", 'come': '오다 (동사원형)', 'to come': '오기·오려고 (like to come)', 'coming': '오는 것 (-ing)', 'comes': '온다 (3인칭 단수)', 'Do you want join us?': 'want 뒤 to 빠짐, 덜 정중함', 'Shall you join us?': 'Shall you는 초대 표현이 아님', 'much': '많은 (셀 수 없는 명사)', 'many': '많은 (셀 수 있는 복수)', 'a much': 'a much 조합은 틀림', 'much of': '~의 많은 부분 (of 뒤 the 필요)', 'many of': '~중 많은 (of 뒤 the 필요)', 'How much': '얼마·얼마나 많이 (셀 수 없음)', 'How many': '몇 개·몇 명 (셀 수 있음)', 'after': '~후에', 'before': '~전에', 'with': '~와 함께·~을 가지고', 'without': '~없이', 'going': '가는 것 (-ing, be동사 필요)', 'go': '가다 (동사원형)', 'a': '하나의 (자음 앞, 최상급 앞 X)', 'an': '하나의 (모음 앞, 최상급 앞 X)', 'nearer': '더 가까운 (비교급)', 'near': '가까이에 (전치사)', 'nearly': '거의 (부사)', 'nearest': '가장 가까운 (최상급)', 'finishing': '끝내는 것 (-ing)', 'finished': '끝냈다 (과거형)', 'finish': '끝내다 (동사원형)', 'finishes': '끝낸다 (3인칭 단수)', 'biggest': '가장 큰 (최상급)', 'bigger': '더 큰 (비교급)', 'more bigger': 'more+비교급 중복이라 틀림', 'big': '큰 (원급)', 'eat': '먹다 (동사원형)', 'eats': '먹는다 (3인칭 단수)', 'eating': '먹는 것 (-ing)', 'ate': '먹었다 (과거형)', '불필요 vs 의무': '순서 반대라 틀림 (しなければならない=의무)', '의무 vs 불필요': '맞음: 해야 한다=의무, 안 해도 됨=불필요', 'ことはない': '~할 필요 없다·~할 일은 없다', 'だ': '~이다(반말 단정)', 'な': 'な형용사를 명사 앞에 잇는 말', 'の': '~의·~인(명사 연결·소유)', 'である': '~이다(격식 있는 단정)', 'かね': '~하기 어렵다(완곡한 거절의 어간)', 'かねます': '~하기 어렵습니다(정중한 거절)', 'する': '하다(동사 사전형)', 'せ': 'する의 ざるを得ない 앞 형태', 'し': 'する의 ます형 어간(하고)', 'さ': 'する의 사역·수동 앞 어간', 'わけがありません': '~일 리가 없습니다', 'わけにはいきません': '도리상 ~할 수 없습니다', 'わけではありません': '꼭 ~인 것은 아닙니다', 'に違いありません': '틀림없이 ~입니다(강한 확신)', 'に越したことはありません': '~하는 게 제일 좋습니다', 'すべて可': '모두 가능합니다', 'どれも同じ': '어느 것도 같습니다', '則って는 실제 상황에 맞춤, 即して는 규칙을 그대로 따름': '틀린 설명·실제로는 반대', '則って는 규칙을 그대로 따름, 即して는 실제 상황에 맞춤': '맞는 설명·則=규칙, 即=실제 상황', '則って는 방향, 即して는 판단': '틀린 설명·방향/판단 구분 아님', 'めく': '~기색이 나다·~다워지다', 'だらけ는 좋은 일 일색, まみれ는 나쁜 것투성이': '틀린 설명·실제로는 반대', 'だらけ는 결점·나쁜 것이 잔뜩, まみれ는 액체·가루가 표면에 덮임': '맞는 설명·だらけ=잔뜩, まみれ=덮임', 'だらけ는 기색이 보임, まみれ는 기분이 나쁨': '틀린 설명·기색/기분 구분 아님', 'ばかりか': '~뿐만 아니라(더 나아가)', 'ばかりに': '~한 탓에·~한 바람에', 'どころか': '~은커녕 오히려', 'べく': '~하려고·~하기 위해(격식)', '堪える': '견디다·참다(たえる)', 'たえない': '차마 ~할 수 없다·견딜 수 없다', '余儀ない': '어쩔 수 없다·부득이하다', 'わけだ': '당연히 ~인 셈이다(납득)', '反面': '반면에·다른 한편', '伴って': '~에 따라·~와 함께(동반)', '相まって': '서로 어우러져·합쳐져', 'つれて': '~함에 따라 점차', 'したがって': '따라서·~에 따라(규칙 준수)', 'ないでは': '~하지 않고서는(ない형 연결)', 'ずには': '~하지 않고서는(ず형 연결)', 'を': '목적어 표시', 'が': '주어·새 정보 표시', 'で': '행동 장소·수단 표시', 'に': '장소·시간·대상 표시', 'は': '화제·대조 표시', '学校で＝존재 장소, 学校に＝이동 수단': '틀린 설명·실제로는 반대', '学校で＝행동 장소, 学校に＝존재·도착 장소': '맞는 설명·で=행동, に=존재·도착', '学校に＝행동 장소, 学校で＝시간': '틀린 설명·で는 시간 아님', 'あります': '있다(사물·식물 존재)', 'います': '있다(사람·동물 존재)', 'ください': '주세요·~해 주세요', 'い': 'い형용사 어미(현재형)', 'いです': 'い형용사+です 형태', 'です': '~입니다(정중한 단정)', 'なです': '틀린 형태·な는 명사 앞에만', 'くです': '틀린 형태·な형용사에 く 안 붙음', 'まで': '~까지(끝점)', 'から': '~부터·~에서·~니까', 'ごろ': '~쯤·~경(대략 시각)', 'より': '~보다(비교 기준)', 'ています=결과 상태, てあります=동작 진행': '틀린 설명·실제로는 반대', 'ています=동작 진행·상태, てあります=누가 해 둔 결과 상태': '맞는 설명·진행 vs 해 둔 결과', '窓を開けてあります。': '틀린 문장·대상은 が로 받음', '窓が開けてあります。': '창문이 열려 있다(해 둔 결과)', '窓が開いてあります。': '틀린 문장·開いて는 자동사형', 'くない': '~하지 않다(い형용사 부정)', 'かった': '~했다(い형용사 과거)', 'だった': '~였다(명사·な형용사 과거)', 'じゃないです': '~가 아닙니다(구어 부정)', 'くありません': 'い형용사 정중한 부정', 'かったです': 'い형용사 정중한 과거', 'じゃない': '~가 아니다(명사·な형용사 부정)', 'もいいです': '~해도 좋습니다(허가)', 'はいけません': '~하면 안 됩니다(금지)', 'もいい': '~해도 좋다(허가)', 'い형용사': 'い로 끝나는 형용사', 'な형용사': '명사 앞 な 붙는 형용사', 'いかった': '틀린 형태·いい 과거는 よかった', 'よかった': '좋았다(いい의 과거형)', 'いくない': '틀린 형태·부정은 よくない', 'いいだった': '틀린 형태·과거는 よかった', 'へ': '~로·~에게(방향)', 'ほうが': '~쪽이·~하는 편이', 'まで·から': '끝점·시작점 순서(뒤바뀜)', 'から·まで': '~부터 ~까지', 'ごろ·から': '~쯤부터(끝점 아님)', 'に·で': '장소 표시 조사 쌍', 'ほしい=동사, たい=명사': '틀린 설명·실제로는 반대', 'ほしい=명사(물건), たい=동사(행동)': '맞는 설명·ほしい=물건, たい=행동', 'ほしい=금지': '틀린 설명·ほしい는 원함', '十つ': '틀린 말·つ는 9까지만', '十個': '열 개(개수 세는 말)', '十枚': '열 장(얇은 것 세는 말)', '十本': '열 개·병(길쭉한 것)', 'ませんか': '~하지 않겠습니까(정중한 권유)', 'ましょう': '~합시다(권유)', 'ました': '~했습니다(정중한 과거)', 'さいぶ': '틀린 읽기·財布는 さいふ', 'さいふ': '지갑(財布의 읽기)', 'ざいふ': '틀린 읽기·財布는 さいふ', 'さいぷ': '틀린 읽기·財布는 さいふ', '犬': '개', '部屋': '방', '子供': '아이·어린이', '猫': '고양이', 'あとで': '~한 뒤에·나중에', 'ので': '~이므로·~때문에(이유)', 'へ는 장소, に는 방향만 나타낸다': '틀린 설명·실제로는 반대', 'へ는 방향, に는 도착점·장소를 강조한다': '맞는 설명·へ=방향, に=도착점', 'へ는 동사 뒤에 온다': '틀린 설명·へ는 명사 뒤', '둘 다 あります 앞에만 쓴다': '틀린 설명·へ는 あります 앞에 못 씀', 'かこく': '틀린 읽기·家族는 かぞく', 'かぞく': '가족(家族의 읽기)', 'けぞく': '틀린 읽기·家族는 かぞく', 'かぞう': '틀린 읽기·家族는 かぞく', 'ちち': '아버지(자기 아버지)', 'はは': '어머니(자기 어머니)', 'ぼ': '어머니의 음독 한 글자(母)', 'まま': '그대로·~인 채로', 'と': '~와·~과(전부 나열)·~라고', 'や': '~나 ~등(일부 예시 나열)', 'か': '~인가·~나(선택·의문)', 'も': '~도(추가)', 'と는 일부 예시, や는 전부': '틀린 설명·실제로는 반대', 'と는 전부, や는 일부 예시': '맞는 설명·と=전부, や=일부', 'や는 장소를 나타낸다': '틀린 설명·や는 나열', '明るいに': '틀린 형태·明るく가 맞음', '明るく': '밝게(い형용사 부사·연결형)', '明るな': '틀린 형태·明るく가 맞음', '明るいく': '틀린 형태·い 떼고 く', 'く': 'い형용사 연결·부사 어미', '早い': '빠르다·이르다', '早く': '빨리·일찍', '早に': '틀린 형태·早く가 맞음', '早な': '틀린 형태·早く가 맞음', '静かく': '틀린 형태·静かに가 맞음', '静かに': '조용히', '静かない': '틀린 형태·부정은 静かじゃない', '静かな': '조용한(명사 앞 형태)', '寒になります / 元気くなります': '틀린 조합·寒く/元気に가 맞음', '寒くなります / 元気になります': '맞는 조합·寒く/元気に', '寒くなります / 元気くなります': '틀린 조합·元気く는 없음', '寒いになります / 元気になります': '틀린 조합·寒いに 아님', 'だけ': '~만·~만큼(긍정 한정)', 'しか': '~밖에(부정문과 함께)', 'ほど': '~만큼·~정도', 'ぐらい': '~쯤·~정도', 'だけ는 부정문과, しか는 긍정문과 함께 쓴다': '틀린 설명·실제로는 반대', 'だけ는 긍정문과, しか는 부정문과 함께 쓴다': '맞는 설명·だけ 긍정, しか 부정', 'この': '이~(명사 앞)', 'これ': '이것', 'ここ': '여기', 'どれ': '어느 것', 'どの': '어느~(명사 앞)', 'どこ': '어디', 'そこ': '거기(상대 쪽)', 'どう': '어때·어떻게', 'その': '그~(명사 앞)', 'おきました': '~해 두었습니다(미리 준비)', 'みました': '~해 보았습니다(시도)', 'しまいました': '~해 버렸습니다(완료·후회)', 'ありました': '있었습니다(사물 존재 과거)', 'ほしいです': '원합니다·갖고 싶습니다', 'たい': '~하고 싶다(1인칭 소망)', 'たく': '~하고 싶어(たい 연결형)', 'たくて': '~하고 싶어서(연결형)', 'たがって': '~하고 싶어 하며(3인칭 소망)', 'たいで': '틀린 형태·たい의 연결 아님', 'てみる＝미리 해 둠, ておく＝시험삼아 해 봄': '틀린 설명·실제로는 반대', 'てみる＝시험삼아 해 봄, ておく＝나중을 위해 미리 해 둠': '맞는 설명·てみる 시도, ておく 준비', 'てみる＝3인칭 소망, ておく＝1인칭 소망': '틀린 설명·인칭 구분 아님', 'たいです': '~하고 싶습니다(자기 소망)', 'たがっています': '~하고 싶어 합니다(남의 소망)', 'たくてです': '틀린 형태·たがっています가 맞음', 'ように': '~하도록·~처럼', 'ために': '~하기 위해·~때문에', 'ほうがいい': '~하는 편이 좋다', 'たら': '~하면·~했더니(조건)', 'なら': '~라면(가정·화제 받기)', 'ため': '~때문·~위함(명사)', 'よう': '~처럼·~모양(명사적)', 'ために=상태, ように=의지': '틀린 설명·실제로는 반대', 'ために=의지적 목적, ように=상태·능력의 목표': '맞는 설명·ために 의지, ように 상태', 'ように=금지': '틀린 설명·ように는 목표·비유', 'ことがある': '~한 적 있다·가끔 ~하다', 'ことにした': '~하기로 했다(자기 결정)', 'のに': '~인데도·~인데(예상 밖)', 'ところが': '그런데·그런데도(역접 접속)', 'ものが': '틀린 연결·もの는 명사', 'ことが': '~하는 것이(명사화+주격)', 'いいです': '좋습니다·괜찮습니다', 'なりません': '~하지 않으면 안 됩니다의 끝', 'いけません': '안 됩니다·~하면 안 됩니다', 'でしょう': '~일 것입니다·~겠지요(추측)', 'かもしれません': '~일지도 모릅니다', 'なくて': '~하지 않아서·~없어서', 'ないで': '~하지 않고', 'ない': '~하지 않다(부정형)', 'なく': '~하지 않게·~없이(연결형)', 'う': '~하자·~하겠다(의지형 어미)', 'そう': '~할 것 같다·~라고 한다', 'みたいな': '~같은·~인 듯한(명사 앞)', 'ようの': '틀린 형태·ような가 맞음', 'ようだ는 구어, みたいだ는 문어': '틀린 설명·실제로는 반대', 'ようだ는 문어·관찰, みたいだ는 구어·회화': '맞는 설명·ようだ 문어, みたいだ 구어', 'みたいだ는 소문만 나타낸다': '틀린 설명·みたいだ는 추측·비유', 'させました': '~시켰습니다(사역)', 'られました': '~받았습니다·당했습니다(수동)', 'させられました': '억지로 ~하게 됐습니다', 'ります': '동사 ます형 어미의 일부', 'されました': '~되었습니다·당했습니다(수동)', 'しました': '했습니다', 'れた': '~당했다(수동 과거 어미)', 'させられた': '억지로 ~하게 됐다(사역수동)', 'せた': '~시켰다(사역 과거 어미)', 'された': '~당했다·~되었다(수동 과거)', 'れる・られる는 사역, させられる는 수동': '틀린 설명·실제로는 반대', 'れる・られる는 수동(당함), させられる는 사역수동(억지로 하게 됨)': '맞는 설명·수동 vs 사역수동', 'あげた': '~해 주었다(내가 남에게)', 'くれた': '~해 주었다(남이 나에게)', 'もらった': '~해 받았다(내가 부탁해 받음)', 'やった': '~해 주었다(아랫사람·동물에게)', 'いただいた': '~해 받았다(겸양·윗사람에게)', 'あげました': '~해 드렸습니다(내가 남에게)', 'もらいました': '~해 받았습니다', 'くれました': '~해 주었습니다(남이 나에게)', 'した': '했다', '運んであげた': '날라 주었다(내가 남에게)', '運んでもらった': '날라 받았다(부탁해 받음)', '運んでくれた': '날라 주었다(남이 나에게)', '運ばせた': '나르게 시켰다(사역)', 'て': '~하고·~해서(동사 연결 어미)', 'ば': '~하면(조건 어미)', 'ても': '~해도·~하더라도', 'ます': '~합니다(정중한 현재)', 'そうに': '~할 것 같이·~인 듯이', 'にとって': '~에게 있어서·~입장에서는', 'によって': '~에 따라·~에 의해', 'はずだ＝당연한 결론, わけだ＝근거 있는 추측': '틀린 설명·실제로는 반대', 'はずだ＝근거 있는 추측, わけだ＝앞 사실에서 나오는 당연한 결론': '맞는 설명·はず 추측, わけ 결론', 'はずだ＝결정, わけだ＝노력': '틀린 설명·결정/노력 아님', 'ためで': '틀린 연결·ために/ためだ', 'そうで': '~인 것 같아서·~라고 해서', 'いる': '있다·~하고 있다(진행)', 'ある': '있다(사물)·~해 있다', 'おく': '두다·~해 두다(미리 준비)', 'のせいで': '~탓에(나쁜 결과 원인)', 'のおかげで': '~덕분에(좋은 결과 원인)', 'のためで': '틀린 연결·のため/ために', 'のようで': '~인 것 같아서·~처럼', 'だけ=편중, ばかり=범위 한정': '틀린 설명·실제로는 반대', 'だけ=범위 한정, ばかり=편중·불만': '맞는 설명·だけ 한정, ばかり 편중', 'だけ=금지': '틀린 설명·だけ는 한정', 'あいだに': '~하는 동안에(기간 안)', 'うちに': '~하는 사이에·~하기 전에', 'とたん': '~하자마자 바로', 'に決まっている': '틀림없이 ~이다(단정)', 'たびに=간격, ごとに=계기': '틀린 설명·실제로는 반대', 'たびに=반복되는 계기마다 늘, ごとに=하나하나·간격': '맞는 설명·たびに 계기, ごとに 간격', 'について': '~에 대해(화제)', 'に対して': '~에 대해·~를 향해(상대)', '以来': '~이래로·~한 뒤 계속', 'の反面': '~인 반면에', 'に対して=화제, について=상대': '틀린 설명·실제로는 반대', 'に対して=향하는 상대·태도, について=화제·조사 대상': '맞는 설명·に対して 상대, について 화제', 'について=대신': '틀린 설명·について는 화제', '気味': '~기미·약간 ~한 느낌', 'がち': '~하기 쉽다·자주 ~하는 경향', 'がち=약간의 징후, 気味=반복 경향': '틀린 설명·실제로는 반대', 'がち=반복되는 나쁜 경향, 気味=약간의 징후·기미': '맞는 설명·がち 경향, 気味 기미', '気味=전형다움': '틀린 설명·気味는 기미', 'さえ': '~조차·~만(최소 조건)', 'ほど는 비례(할수록), さえ는 최소 조건(만 하면)': '맞는 설명·ほど 비례, さえ 조건', 'さえ는 비례, ほど는 조건': '틀린 설명·실제로는 반대', 'がま': '틀린 읽기·我慢은 がまん', 'がまん': '참음·인내(我慢의 읽기)', 'がぼん': '틀린 읽기·我慢은 がまん', 'がまあ': '틀린 읽기·我慢은 がまん', 'ものだ': '~인 법이다·~하는 것이다', 'ものではない': '~해서는 안 된다', 'たいものだ': '정말 ~하고 싶다(바람)', 'ものだ는 금지, ことだ는 감탄': '틀린 설명·금지/감탄 아님', 'ものだ는 일반적·당연한 법칙, ことだ는 개인에 대한 조언·권고': '맞는 설명·ものだ 일반, ことだ 조언', '次第': '~하는 대로·~여하에 달림', '次第に': '점차·차츰', '동사 ます형+次第는 ~하자마자, 명사+次第で는 ~여하에 따라': '맞는 설명·次第 즉시, 次第で 여하', '〜次第는 명사 뒤에만 온다': '틀린 설명·동사 뒤에도 옴', "次第だ는 '~에 따라', 次第で는 '~에 달려 있다'": '틀린 설명·실제로는 반대', '次第だ는 ~에 달려 있다(문장 끝), 次第で는 ~에 따라(뒤에 결과)': '맞는 설명·次第だ 달림, 次第で 따라', '次第だ는 동사 뒤에만 온다': '틀린 설명·명사 뒤에 옴', 'ことになった': '~하게 되었다(정해짐)', 'そうもない': '~할 것 같지 않다', 'どころではない': '~할 때가 아니다', 'することにした': '청소하기로 했다(자기 결정)', 'することになった': '청소하게 되었다(정해짐)', 'でも': '~라도·~조차·하지만', 'せざるしかない': '틀린 형태·せざるを得ない', 'するざるを得ない': '틀린 형태·せざるを得ない', 'せざるを得ない': '어쩔 수 없이 ~해야 한다', '負担': '부담', '方針': '방침', '苦情': '불평·민원', '遅れ': '늦음·지연', 'にもかかわらず＝비난, くせに＝격식체': '틀린 설명·실제로는 반대', 'にもかかわらず＝객관적·격식 있는 역접, くせに＝비난·경시의 역접': '맞는 설명·にもかかわらず 객관, くせに 비난', 'とって': '취해서·~에게 있어', 'よって': '따라서·~에 의해', 'わけなく': '쉽게·아무렇지 않게', 'に違いない=불확실, かもしれない=확신': '틀린 설명·실제로는 반대', 'に違いない=강한 확신, かもしれない=불확실': '맞는 설명·に違いない 확신, かもしれない 불확실', '得る': '~할 수 있다(가능성·うる)', '得ます': '얻을 수 있습니다·~할 수 있습니다', 'がちです': '~하기 쉽습니다(경향)', 'ものの=비난, くせに=담담한 역접': '틀린 설명·실제로는 반대', 'ものの=담담한 역접, くせに=비난·경시': '맞는 설명·ものの 담담, くせに 비난', 'がちだ': '~하기 쉽다(나쁜 경향)', 'を通じて': '~를 통해·~기간 내내', 'にわたって': '~에 걸쳐(넓은 범위·기간)', 'にわたって=수단, を通じて=범위': '틀린 설명·실제로는 반대', 'にわたって=넓은 범위·기간에 걸쳐, を通じて=수단·매개(또는 기간 전체)': '맞는 설명·にわたって 범위, を通じて 수단', 'を通じて=계기': '틀린 설명·を通じて는 수단·매개', 'にくい': '~하기 어렵다(물리적 곤란)', 'がたい': '~하기 어렵다(심리적 곤란)', 'ずにはいられない': '~하지 않고는 못 견디다', 'ないではすまない': '~하지 않고는 끝나지 않다', 'ないではすまない=감정, ずにはいられない=의무': '틀린 설명·실제로는 반대', 'ないではすまない=책임·의무(하지 않고는 안 끝남), ずにはいられない=억제할 수 없는 감정·충동': '맞는 설명·すまない 의무, いられない 감정', 'を問わず는 시간만, にかかわらず는 장소만': '틀린 설명·시간/장소 한정 아님', 'を問わず는 구분 없이 전부, にかかわらず는 영향 없이 결과가 같음': '맞는 설명·を問わず 전부, にかかわらず 무관', 'しょご': '틀린 읽기·齟齬는 そご', 'そご': '어긋남·불일치(齟齬의 읽기)', 'そあん': '틀린 읽기·齟齬는 そご', 'さいご': '마지막·최후(齟齬 읽기 아님)', '先んじて는 준비, 先立って는 경쟁': '틀린 설명·실제로는 반대', '先んじて는 경쟁에서 앞서, 先立って는 시작 전 준비': '맞는 설명·先んじて 경쟁, 先立って 준비', '先んじて는 과거, 先立って는 미래만 나타낸다': '틀린 설명·과거/미래 구분 아님', 'だの / だの': '~이니 ~이니(불평 나열)', 'なり / なり': '~든지 ~든지(제안)', 'やら / やら': '~이니 ~이니(뒤섞인 나열)', 'でも / でも': '~라도 ~라도·~이든 ~이든', 'とか / とか': '~라든가 ~라든가(예시)', 'ほど / ほど': '~만큼 ~만큼(정도)', 'だのだのは 제안, なりなり는 불평': '틀린 설명·실제로는 반대', 'だのだのは 불평·부정적 나열, なりなり는 고르라는 제안': '맞는 설명·だの 불평, なり 제안', '限り': '~하는 한·~인 한', 'にしても': '~라고 해도·~라 하더라도', 'たまらない': '견딜 수 없다·너무 ~하다', 'げ': '~인 듯한 기색(접미사)', 'ならない': '되지 않다·안 된다', '済んだ': '끝났다·~하지 않아도 됐다', 'ありそう': '있을 것 같다·~인 듯하다', 'ありげ': '있는 듯한 기색의', 'にたまらない': '틀린 연결·견딜 수 없음 표현', 'げに': '~인 듯이·~스럽게(부사형)', '둘 다 현재의 습관을 나타낸다': 'would·used to는 현재가 아닌 과거 습관', '둘 다 부사다': 'even though·although는 둘 다 접속사', '변화 동반': 'につれて 등, 변화에 따라 달라짐', '~와 함께(동반자)': 'とともに만의 동반자 뜻', '원인': '이유·원인을 나타내는 표현의 뜻', '양보': '~에도 불구하고, 역접·양보의 뜻', '둘 다 기준에 비추어 판단한다': '규칙 따름과 상황 맞춤은 서로 다름', '둘 다 좋은 일에만 쓴다': 'だらけ·まみれ는 주로 나쁜·더러운 것', '실제로 큰 소리로 말했다는 뜻이다': '말한 게 아니라 태도로 보이는 것', '실제로 말하지는 않았지만 그런 말을 할 듯한 태도를 나타낸다': 'と言わんばかりに, 태도로 드러냄', '~할 수 없다는 뜻이다': '가능 부정 표현의 뜻, 태도와 무관', '~하는 조건을 나타낸다': '조건 표현의 뜻, 태도와 무관', "둘 다 '학교에서'라는 뜻만 가진다": 'で는 행동, に는 존재·도착 장소', '둘 다 금지': '금지 표현끼리라는 설명', '둘 다 허가': '해도 된다는 허가 표현의 설명', '이름을 써 주세요': '書いてください, 긍정 부탁', '이름을 쓰지 말아 주세요': '書かないでください, 금지 부탁', '이름을 써도 됩니다': '書いてもいい, 허가 표현', '이름을 써야 합니다': '書かなければならない, 의무 표현', '동사': '행동·상태를 나타내는 품사', '명사': '사물·개념 이름을 나타내는 품사', '둘 다 같은 뜻': '두 표현의 뜻·쓰임이 같다는 설명', '가게': '店(みせ), 물건 파는 곳', '가격': '値段(ねだん), 물건 값', '계산': '計算·会計, 셈하거나 돈 냄', '봉지': '袋(ふくろ), 담는 주머니', '표는 가늘고 긴 물건이라서': '本로 세는 모양, 표와 다름', '표는 얇고 납작한 물건이라서': '枚로 세는 이유, 표·종이류', '표는 작은 물건이라서': '個로 세는 작은 물건 설명', '표는 액체라서': '액체 자체를 세는 설명과 다름', '이 가방을 주세요': 'をください, 주문·구매 요청', '이 가방은 얼마입니까?': 'いくらですか, 가격 묻기', '이 가방은 어디에 있습니까?': 'どこにありますか, 위치 묻기', '이 가방은 누구 것입니까?': '誰のですか, 소유자 묻기', '이 가방은 있습니까?': 'ありますか, 존재 여부 묻기', '이 가방을 봅시다': '見ましょう, 함께 보자는 제안', '영화를 보러 가면 안 됩니다': '行ってはいけません, 금지', '같이 영화를 보러 가지 않겠습니까?': '行きませんか, 정중한 초대', '영화를 보러 갔습니다': '見に行きました, 과거 완료', '영화를 보지 않았습니다': '見ませんでした, 과거 부정', '얇고 납작한 것': '枚로 세는 모양, 표·종이', '가늘고 긴 것': '本로 세는 모양, 병·펜·우산', '작은 것': '個로 세는 작은 물건 모양', '액체': '물·기름 등 흐르는 물질', '내일 가족과 집에 들어갑니다': '家に入ります, 안으로 들어감', '내일 가족과 마을에 나갑니다': '町へ出ます, 밖으로 나감', '어제 가족과 마을에 나갔습니다': '昨日〜出ました, 과거형', '내일 혼자 마을에 갑니다': '一人で町へ行きます, 혼자 감', '둘 다 선택을 나타낸다': 'と는 전부 나열, や는 일부 예시', '둘 다 부정문에만 쓴다': 'しか만 부정문, だけ는 긍정문', '둘 다 과거형에만 쓴다': 'だけ·しか는 시제 제한 없음', "둘 다 '~하고 싶다'는 뜻": '희망 표현끼리라는 설명', '전문(~라고 한다)': '보통형+そうだ, 들은 정보', '양태(~할 것 같다)': '어간+そうだ, 눈앞 모습 판단', '의무': 'しなければならない, 꼭 해야 함', '허가': 'してもいい, 해도 됨', '읽기 어려웠다': '読みにくかった, 어렵다는 과거', '읽기 쉬웠다': '読みやすかった, 쉽다는 과거', '읽고 싶었다': '読みたかった, 희망의 과거', '읽어 버렸다': '読んでしまった, 완료·후회', '둘 다 이유': '이유 표현끼리라는 설명', '~에도 불구하고': 'のに·にもかかわらず, 역접', '~하면': 'たら, 조건·계기', '~하기 위해': 'ために, 목적', '~하는 동안': '間に·ながら, 동시 진행', '반드시 그렇게 됨을 말할 때': 'はずだ·に違いない 등 확신', '상대가 모르는 사정을 설명하거나 확인할 때': 'んです, 사정 설명·확인', '경험을 말할 때': 'たことがある, 경험 표현', '금지를 말할 때': 'てはいけない, 금지 표현', '친구에게 길을 알려 주곤 한다': '教えることがある, 가끔 함', '친구에게 길을 알려 준 적이 있다': '教えたことがある, 경험', '친구에게 길을 알려 줘야 한다': '教えなければならない, 의무', '친구에게 길을 알려 주고 싶다': '教えたい, 희망', '사용하는 편이 좋다': '使ったほうがいい, 권고', '사용하지 않는 편이 좋다': '使わないほうがいい, 부정 권고', '사용해야 한다': '使わなければならない, 의무', '사용해도 된다': '使ってもいい, 허가', '편지': '手紙(てがみ), 편지', '볼일': '用事(ようじ), 처리할 일', '약속': '約束(やくそく), 약속', '소식': '知らせ·便り, 새 정보', '보내다': '送る(おくる), 보내다', '받다': '受け取る(うけとる), 받다', '돌려주다': '返す(かえす), 돌려주다', '빌려주다': '貸す(かす), 빌려주다', '둘 다 과거만 나타낸다': 'ようだ·みたいだ는 현재 추측도 가능', '학생이 선생님께 책을 읽어 드렸다(수동)': '読んであげた, 수혜 표현', '선생님이 학생에게 책을 읽게 하셨다(사역)': '読ませた, 시키는 사역', '학생이 선생님께 책을 읽게 했다': '주어가 학생인 사역 문장', '선생님과 학생이 함께 책을 읽었다': '一緒に読んだ, 공동 행동', '둘 다 사역(시키는 입장)이다': 'させられる는 당하는 쪽 입장', '둘 다 희망 표현이다': '수동·사역수동은 희망과 무관', '방금 ~했다': 'たばかりだ, 막 끝난 직후', '~하기만 한다': 'てばかりだ, 그 행동만 반복', '~할 뿐이다(수량)': 'だけ·ばかり, 수량 한정', '~하지 않으면 안 된다': 'なければならない, 의무', '긍정적 감사': 'おかげで 뒤의 좋은 결과', '부정적 결과': 'せいで 뒤에 오는 나쁜 결과', '의지·명령': 'しよう·しろ 등 의지·명령', "둘 다 '~하는 동안'": '동시 진행 표현끼리라는 설명', '반드시 변경해야 한다': '変更しなければならない, 의무', '변경하면 좋다는 것은 아니다': 'わけではない, 부분 부정', '변경하면 안 된다': '変更してはいけない, 금지', '변경할 수밖에 없다': '変更するしかない, 유일한 선택', '입사하기 전에': '入社する前に, 이전 시점', '입사한 이래로': '入社して以来, 그 후 계속', '입사한 덕분에': '入社したおかげで, 긍정 원인', '입사할 때마다': '入社するたびに, 반복 계기', '반드시 잊는다': 'きっと忘れる, 확실한 예측', '잘 잊어버리는 경향이 있다': '忘れっぽい, 경향·성질', '잊으면 안 된다': '忘れてはいけない, 금지', '잊은 적이 있다': '忘れたことがある, 경험', '둘 다 이유를 나타낸다': 'ほど·さえ는 비례·최소 조건', '둘 다 과거에만 쓴다': '시제 제한 없는 표현 설명', '다음 날': '翌日(よくじつ)·次の日', '당일': '当日(とうじつ), 그날', '매일': '毎日(まいにち), 매일', '어제': '昨日(きのう), 어제', '둘 다 과거의 추억만 나타낸다': 'ものだ·ことだ는 법칙·조언', "둘 다 '~에 달려 있다'이다": '次第で는 ~에 따라 결과 이어짐', "둘 다 '~하자마자'이다": 'ます형+次第만 ~하자마자', "둘 다 '~하기로 결정'이라는 뜻": '결정 표현끼리라는 설명', '둘 다 의무': '의무 표현끼리라는 설명', '재고': '在庫(ざいこ), 남은 물건', '납기': '納期(のうき), 납품 기한', '불량': '不良(ふりょう), 품질 나쁨', '공정': '工程(こうてい), 작업 과정', '증가': '増加(ぞうか), 늘어남', '삭감': '削減(さくげん), 줄임', '조달': '調達(ちょうたつ), 마련함', '납입': '納入(のうにゅう), 납품·납부', '확대': '拡大(かくだい), 넓힘', '공표': '公表(こうひょう), 공식 발표', '전개': '展開(てんかい), 펼침·발전', '근거': '根拠(こんきょ), 판단 바탕', '모순': '矛盾(むじゅん), 앞뒤 안 맞음', '주장': '主張(しゅちょう), 의견 내세움', '판단': '判断(はんだん), 결론 내림', '둘 다 대립을 나타낸다': 'を問わず·にかかわらず는 무관', '뿌리 뽑기': '根こそぎ, 글자 그대로의 뜻', '서류 제출': '書類提出, 서류 냄', '결론 유보': '結論保留, 결론 미룸', '둘 다 남보다 새롭게 시작한다는 뜻만 있다': '先んじて 경쟁, 先立って 준비', '둘 다 좋은 일만 나열한다': 'だの는 불평, なり는 제안', '한 가지를 반드시 골라야 하는 명령': 'どちらか選べ, 선택 명령', '여러 가지가 뒤섞여 정리가 안 되는 상황': 'やら〜やら, 어수선한 나열', '나쁜 일만 강조하는 비난': 'だの〜だの·くせに, 비난', '시간이 지남에 따른 변화': 'につれて 등, 변화 동반', 'We have a meeting in 3 at Monday on June.': '시각·요일·월 앞 전치사가 모두 틀렸어요', 'We have a meeting at 3 on Monday in June.': '시각 at, 요일 on, 월 in으로 맞은 문장', 'We have a meeting on 3 in Monday at June.': '시각·요일·월 앞 전치사가 모두 틀렸어요', 'any / any': '의문문 any는 맞지만 긍정문엔 some', 'any / some': '의문문 any, 긍정문 some으로 맞음', 'much / many': 'people엔 many, time엔 much가 맞음', 'many / much': '셀 수 있는 명사 many, 없는 명사 much', 'many / many': 'time은 셀 수 없어 much가 맞음', 'I take the bus every day. Yesterday I take the bus, too.': 'yesterday에는 과거형 took가 맞음', 'I take the bus every day. Yesterday I took the bus, too.': '현재 습관 take, 어제 일 took로 맞음', 'I took the bus every day. Yesterday I take the bus, too.': '현재·과거 시제가 서로 바뀌었음', '앞은 금지, 뒤는 의무 없음': "must not 금지, don't have to 의무 없음", '앞은 의무 없음, 뒤는 금지': '앞뒤 뜻이 서로 바뀌었음', 'could는 과거의 능력만 뜻한다': 'could는 정중한 요청에도 씀', '둘 다 요청이고 could가 더 정중하다': '둘 다 요청, could가 더 부드러움', '앞은 지금 막 정한 결정, 뒤는 미리 정한 계획': '앞뒤 계획·결정이 서로 바뀌었음', '앞은 미리 정한 계획, 뒤는 지금 막 정한 결정': 'going to 계획, will 즉석 결정', '둘 다 과거의 계획': '둘 다 미래, 과거 계획이 아님', '앞은 셋 이상 비교, 뒤는 둘 비교': '비교급·최상급 설명이 바뀌었음', '앞은 둘 비교, 뒤는 셋 이상 중 가장 저렴함': 'cheaper 둘 비교, cheapest 최상급', '둘 다 가장 저렴하다는 뜻': '앞은 둘 중 더 저렴하다는 뜻', '2020년에 살다가 이사했다': '지금까지 계속 산다는 뜻과 다름', '2020년부터 지금까지 살고 있다': 'since와 현재완료로 계속 거주', '2020년에 살 예정이다': '미래가 아니라 지금까지의 거주', '둘 다 담배를 끊음': '앞은 피우려고 멈춘 것', '앞은 피우려고 멈춤, 뒤는 담배를 끊음': 'stop to 목적, stop -ing 중단', '앞은 담배를 끊음, 뒤는 피우려고 멈춤': '앞뒤 뜻이 서로 바뀌었음', '쓰는 사람': '주어는 쓰는 사람이 아님', '쓰인 대상': '수동태 주어는 동작 받는 대상', '쓰는 도구': '보고서는 도구가 아니라 대상', '앞은 지금 익숙함, 뒤는 과거의 습관': '앞뒤 뜻이 서로 바뀌었음', '앞은 과거의 습관, 뒤는 지금 익숙함': 'used to 과거습관, be used to 익숙함', '둘 다 과거의 습관': '뒤는 지금 익숙하다는 뜻', '실제로 부자라 여행한다': '실제가 아닌 반대 가정임', '지금 부자가 아니라는 가정': '현재 사실 반대의 가정법', '과거에 여행했다': '과거 일이 아닌 현재 가정', 'Although the rain, we went out. / Despite it was raining, we went out.': 'although 뒤 절, despite 뒤 명사 필요', 'Although it was raining, we went out. / Despite the rain, we went out.': 'although+절, despite+명사로 맞음', 'Although it was raining, we went out. / Despite it was raining, we went out.': 'despite 뒤에는 명사가 와야 함', "If you hurry, you'll miss the bus.": '서두르면 놓친다는 반대 뜻', "If you don't hurry, you'll miss the bus.": 'unless는 if not과 같은 뜻', '작년에 열심히 공부해서 기쁘다': '후회와 반대되는 뜻임', '작년에 더 열심히 공부하지 않은 것을 후회한다': 'wish+had p.p.는 과거 후회', '내년에 열심히 공부할 계획이다': '미래 계획이 아닌 과거 후회', '작년에 저축해서 지금 걱정이 없다': '실제로는 저축 안 해 걱정 많음', '작년에 저축하지 않아 지금 걱정이 더 많다': '과거 가정→현재 결과 혼합가정', '지금 저축하면 작년에 걱정이 없었을 것이다': '시간 순서가 뒤바뀐 해석', 'I often see such a long line.': '자주 본다는 반대 뜻임', 'I have never seen such a long line.': '한 번도 본 적 없다는 뜻', 'I saw a long line yesterday.': '어제 봤다는 다른 뜻임', 'I suggest that he takes a day off yesterday.': 'suggest that 뒤 동사원형 take', 'I suggest that he take a day off.': '제안 뒤 주어 무관 동사원형', 'I suggest that he took a day off tomorrow.': '과거형 took·tomorrow가 틀림', '앉은 지 한참 뒤에 전화가 울렸다': '한참 뒤가 아니라 앉자마자임', '앉자마자 전화가 울렸다': 'hardly...when은 하자마자', '전화가 울려서 앉지 못했다': '앉은 뒤 울린 것으로 다름', 'しまって': '〜てしまう 완료·아쉬움, 준비 아님', 'おいて': '〜ておく 미리 준비해 둠', 'みて': '〜てみる 시도해 봄', 'あって': '〜てある 결과 상태, 부탁에 부적합', 'おきます': '상태가 아닌 열어 두는 행동', 'しまいます': '開けてしまいます는 열어 버림 완료', 'たがり': 'たがり는 명사형, 뒤 います와 안 맞음', 'たがります': '남이 해 주길 바라는 뜻이 아님', 'ばかり': 'ばかり는 그것만 계속, 밖에 없음 아님', '딱 그것뿐이라는 중립적인 한정': 'ばかり는 불만·과함, 중립은 だけ', '그것만 반복해서 불만스럽다는 느낌': 'ばかり는 그것만 계속이라는 불만', '아마 그럴 것이라는 추측': 'ばかり에 추측 뜻은 없음', '방금 끝났다는 느낌': '이 문맥은 방금 끝남이 아님', 'せいで': 'せいで 나쁜 결과 탓, 감사 아님', 'おかげで': 'おかげで 좋은 결과에 감사', '着けば': 'ば 뒤 부탁·명령은 쓰지 않음', '着いたら': 'たら 도착한 뒤 부탁 가능', '着くと': 'と 뒤 부탁·명령은 쓰지 않음', '着くなら': 'なら 가정 화제, 도착 뒤 아님', '行ったら': 'たら 간 뒤라는 시간 순서', '行くなら': 'なら 화제를 받아 조언할 때', '行くと': 'と 가면 당연히 이어지는 결과', '行けば': 'ば 조건, 조언 화제로 부적합', '降るそうだ': '보통형+そうだ 들은 이야기 전문', '降りそうだ': 'ます형 어간+そうだ 눈앞 추측', '降ったそうだ': '과거 전문, 지금 내릴 듯함 아님', '아이답게 순수하다는 칭찬': '子供らしい 긍정, っぽい와 다름', '유치하다는 부정적인 느낌': 'っぽい 어른에게 유치하다는 느낌', '아이가 많다는 뜻': 'っぽい 많다는 뜻이 아님', '아이인 것 같다는 추측': '추측이 아니라 유치한 기운', 'やりました': 'てやる는 남에게 해 줌, 방향 다름', '料理が上手です': '上手는 남 칭찬, 자기소개엔 부적합', '料理が得意です': '得意 자기 실력 말할 때 자연스러움', '料理が好きな上手です': '好きな와 上手 연결이 틀림', '料理を上手です': '上手 앞에는 を가 아닌 が', '寒い': '寒い 날씨·몸 추위, 물엔 부적합', '冷たい': '冷たい 닿아 차가운 물건', '涼しい': '涼しい 시원한 공기·바람', '冷める': '冷める 식다 동사, 형용사 자리 아님', '速い': '速い 속도가 빠름', '遅い': '遅い 느림·늦음, 반대 뜻', '急ぐ': '急ぐ 서두르다 동사, 형용사 아님', '分かっています': '分かる 이해, 주소 알고 있음 아님', '知っています': '知っている 정보 알고 있는 상태', '分かります': '分かります 이해하다, 주소엔 부적합', '知ります': '知ります 알게 되는 순간, 상태 아님', '食べておいた': 'ておく 미리 해 둠, 축약 원형 아님', '食べてしまった': 'てしまう 완료, ちゃう의 원형', '食べてみた': 'てみる 시도, 축약 원형 아님', '食べてあった': 'てある 결과 상태, 원형 아님', '禁じ得る': '禁じ得る 억누를 수 있음, 반대', 'やまない': 'てやまない는 동사 て형 뒤에 옴', '降るらしい': 'らしい 들은 근거 추측, 눈앞 아님', 'とばかりに': 'とばかりに 말하듯이, 정도 아님', 'んばかり': 'んばかり 거의 ~할 듯한 정도', 'と言わんばかりに': '말하듯이 태도, 이 자리 연결 틀림', 'んがため': 'んがため 강한 각오로 ~하기 위해', 'が最後': 'が最後 일단 ~하면 되돌릴 수 없음', '極まる': '極まる 극에 달함, 이 자리 부적합', '極まりない': '極まりない 더할 나위 없음', '禁じ得ない': 'を禁じ得ない 감정 억누를 수 없음', 'some / any': '의문문 any, 긍정문 some이 맞음', 'can만 요청에 쓸 수 있다': 'could도 요청에 쓰며 더 정중함'}
QE_EXTRA_NOTES_TH = {'가': 'ชี้ประธาน หลังสระ เน้นข้อมูลใหม่', '는': 'ชี้หัวข้อที่พูดถึง หลังสระ', '를': 'ชี้กรรม หลังสระ', '에': 'ที่/เวลา/ถึงสถานที่', '은': 'ชี้หัวข้อที่พูดถึง หลังตัวสะกด', '이': 'ชี้ประธาน หลังตัวสะกด', '의': 'ของ แสดงความเป็นเจ้าของ', '먹어요': 'กิน สุภาพทั่วไป ปัจจุบัน', '먹고 싶어요': 'อยากกิน ผู้พูดเอง', '먹었지요': 'กินแล้วใช่ไหม ขอยืนยัน', '갑니다': 'ไป ทางการ', '가요': 'ไป สุภาพทั่วไป', '갔어요': 'ไปแล้ว อดีต', '가서': 'ไปแล้วจึงทำต่อ/เพราะไป', '예요': 'เป็น... หลังสระ', '아니에요': 'ไม่ใช่...', '도': 'ก็/ด้วย', '만': 'แค่/เท่านั้น', '에서': 'ที่ทำกิจกรรม/จาก', '으로': 'ด้วย/ไปทาง/สู่', '까지': 'จนถึง/ถึง', '먹었어요': 'กินแล้ว อดีต', '먹을 거예요': 'จะกิน อนาคต/คาดการณ์', '만나요': 'เจอ/พบ ปัจจุบันสุภาพ', '만났어요': 'เจอแล้ว อดีต', '만날까요': 'เจอกันไหม/จะเจอไหม', 'ทั้งสองประโยคบอกความต้องการของฉันเหมือนกัน': 'อ้างว่าทั้งคู่คือความต้องการของฉัน', 'ประโยคแรกบอกความต้องการของฉัน ประโยคหลังบอกความต้องการของเพื่อน': 'แยกผู้ต้องการ: ฉันกับเพื่อน', 'ประโยคแรกเป็นอดีต ประโยคหลังเป็นปัจจุบัน': 'อ้างลำดับอดีตแล้วปัจจุบัน', 'ทั้งสองประโยคผิดไวยากรณ์': 'อ้างว่าทั้งคู่ผิดไวยากรณ์', '가고 싶어요': 'อยากไป ผู้พูดเอง', '가고 싶어해요': 'เขาอยากไป คนอื่น', 'ทั้งสองเหมือนกันทุกอย่าง': 'อ้างว่าเหมือนกันทุกอย่าง', 'ประโยคแรกเป็นปัจจุบัน ประโยคหลังเป็นอดีต': 'เทียบปัจจุบันกับอดีต', 'ประโยคแรกเป็นคำสั่ง': 'อ้างว่าประโยคแรกเป็นคำสั่ง', '을': 'ชี้กรรม หลังตัวสะกด', '찍으세요': 'กรุณาถ่าย คำสั่งสุภาพ', '찍지 마세요': 'กรุณาอย่าถ่าย', '찍어 주세요': 'กรุณาถ่ายให้หน่อย', '찍고 싶어요': 'อยากถ่าย', '문을 닫으세요.': 'กรุณาปิดประตู', '문을 닫아 주세요.': 'กรุณาปิดประตูให้หน่อย', '문을 닫지 마세요.': 'กรุณาอย่าปิดประตู', '문을 닫고 싶어요.': 'อยากปิดประตู', '일하세요': 'กรุณาทำงาน/ทำงานเถอะ', '일해요': 'ทำงาน ปัจจุบันสุภาพ', '일해 주세요': 'กรุณาทำงานให้หน่อย', 'กรุณาใช้บัตรที่ร้าน': 'ขอให้ใช้บัตรที่ร้าน', 'กรุณาอย่าใช้บัตรที่ร้าน': 'ห้ามใช้บัตรที่ร้าน', 'ฉันใช้บัตรที่ร้าน': 'บอกว่าฉันใช้บัตรที่ร้าน', 'ฉันอยากใช้บัตรที่ร้าน': 'บอกว่าฉันอยากใช้บัตร', 'กรรม (을/를)': 'หน้าที่กรรมของประโยค', 'ประธาน (이/가)': 'หน้าที่ประธานของประโยค', 'คำบอกสถานที่': 'ระบุสถานที่', 'คำเชื่อม': 'เชื่อมคำหรือประโยค', 'ผู้พูดจะใส่ของลงไปเอง': 'ฉันจะเป็นคนใส่เอง', 'ขอให้ผู้ฟังใส่ของลงไปให้ผู้พูด': 'ขอช่วยใส่ให้ฉัน', 'ห้ามใส่ของลงไป': 'ไม่ให้ใส่ลงไป', 'พูดถึงเหตุการณ์ในอดีต': 'เล่าเรื่องที่ผ่านมา', '오고': 'มาแล้วและ... เชื่อมลำดับ', '와서': 'มาแล้วจึง.../เพราะมา', '오만': 'รูปผิด ใช้만ต่อกริยาแบบนี้ไม่ได้', '오부터': 'รูปผิด ใช้부터ต่อกริยาไม่ได้', '타서': 'ขึ้นแล้วจึง... ลำดับใกล้ชิด', '타고': 'ขึ้นแล้วและ... เชื่อมลำดับ', '타지만': 'ขึ้นแต่... ขัดแย้ง', '타도': 'แม้ขึ้นก็.../ขึ้นก็ได้', '부터': 'ตั้งแต่/จาก...เป็นต้นไป', 'การห้าม': 'ไม่ให้ทำ', 'เหตุผล (เพราะ...)': 'บอกสาเหตุ เพราะ...', 'การขอร้อง': 'ขอให้ทำ', 'อนาคต': 'เรื่องที่จะเกิดขึ้น', 'ด้านซ้าย / ด้านขวา': 'ซ้ายแล้วขวา', 'ข้างหน้า / ข้างหลัง': 'หน้าแล้วหลัง', '랑': 'กับ ภาษาพูด หลังสระ', '와': 'กับ ทางการ/เขียน หลังสระ', '하고': 'กับ/และ ภาษาพูด; ทำแล้วและ', '과': 'กับ ทางการ/เขียน หลังตัวสะกด', '안': 'ไม่ ตั้งใจไม่ทำ', '못': 'ทำไม่ได้ ไม่มีโอกาส/ความสามารถ', '네, 찍어야 돼요.': 'ใช่ ต้องถ่าย', '네, 찍어도 돼요.': 'ใช่ ถ่ายได้ อนุญาต', '아니요, 찍어도 돼요.': 'ไม่ แต่ถ่ายได้ ขัดกันเอง', '아니요, 찍어야 돼요.': 'ไม่ ต้องถ่าย ปฏิเสธแต่บังคับ', '해도': 'แม้ทำก็.../ทำก็ได้', '해야': 'ต้องทำ ใช้ก่อน돼요/해요', '해': 'ทำ รูปเชื่อม/ภาษาพูด', '일하요': 'รูปผิด ต้องเป็น일해요', '일하고': 'ทำงานแล้วและ...', '일해도': 'แม้ทำงานก็.../ทำงานก็ได้', 'พักผ่อน (ต้องพักให้เต็มที่)': '쉬다 พักผ่อน ต้องพักเต็มที่', 'ออกกำลังกาย': '운동하다 ออกกำลังกาย', 'ดูหนัง': '영화 보다 ดูหนัง', '나': 'รูปย่อไม่ครบของ만날 ใช้เดี่ยวไม่ได้', '날': 'ส่วนของ만날 จะเจอ ก่อน거예요', '난': 'รูปผิดในบริบท만날 거예요', '낼': 'จะเอาออก/จ่าย ใช้แทน만날ไม่ได้', '갈': 'จะไป ก่อน거예요 อนาคต', '갔': 'ไปแล้ว อดีต ก่อน어요', '가겠': 'จะไป/คงไป ก่อน어요', '할 거예요': 'จะทำ อนาคต/คาดการณ์', '할게요': 'เดี๋ยวฉันทำเอง สัญญากับผู้ฟัง', '해요': 'ทำ ปัจจุบันสุภาพ', '하고 싶어요': 'อยากทำ', '을게요': 'เดี๋ยวจะทำ สัญญา หลังตัวสะกด', '려고 해요': 'ตั้งใจว่าจะทำ หลังสระ', '아야겠어요': 'คงต้องทำ ตัดสินใจเองตอนนี้', '아야 해요': 'ต้องทำ ความจำเป็นทั่วไป', '을 거예요': 'จะ... อนาคต/คาด หลังตัวสะกด', '으려고 해요': 'ตั้งใจว่าจะทำ หลังตัวสะกด', '해야겠어요': 'คงต้องทำ ตัดสินใจเอง', '해야 해요': 'ต้องทำ ความจำเป็น', '하려고 해요': 'ตั้งใจว่าจะทำ', '-아/어야 해요': 'ต้องทำ ความจำเป็นทั่วไป', '-아/어야겠어요': 'คงต้องทำ ตัดสินใจเองทันที', '-았/었어요': 'อดีต ทำแล้ว', '-고 싶어요': 'อยากทำ ผู้พูดเอง', '줬어요': 'ให้แล้ว อดีต', '줄 거예요': 'จะให้ อนาคต', '주는 중이에요': 'กำลังให้อยู่', '주지 않아요': 'ไม่ให้', '때가': 'เวลาที่... ไม่ใช้กับ본 경험', '적이': 'ประสบการณ์ที่เคย... ใน본 적이', '수가': 'วิธี/ความเป็นไปได้ ในㄹ 수', '일이': 'เรื่อง/งาน ไม่ใช้กับ본 경험', '후에': 'หลังจาก...', '동안': 'ระหว่างที่.../ในช่วง...', '전에': 'ก่อนที่จะ...', '면서': 'ขณะทำพร้อมกัน หลังสระ', '은 후에': 'หลังจากทำแล้ว หลังตัวสะกด', '으면서': 'ขณะทำพร้อมกัน หลังตัวสะกด', '볼 거예요': 'จะดู/จะลองทำ อนาคต', '봤어요': 'เคยทำมาแล้ว ใน아/어 봤어요', '보고 싶어요': 'อยากดู/คิดถึง', '보지 않았어요': 'ไม่ได้ดู/ไม่เคยลอง', '가는 동안이에요?': 'กำลังไประหว่างทางหรือ', '가 본 적이 있어요?': 'เคยไปไหม ถามประสบการณ์', '가기 전이에요?': 'ก่อนไปหรือ', '간 후예요?': 'หลังไปแล้วหรือ', '고 나서': 'หลังทำเสร็จแล้วจึง...', '군요': 'สินะ เพิ่งรู้/อุทาน', '네요': 'นะ เพิ่งเห็นตรงหน้า ประหลาดใจ', '잖아요': 'ไง ย้ำสิ่งที่รู้กันอยู่', '지요': 'ใช่ไหม/นะ ขอยืนยัน', '래요': 'จะ...ไหม ถามใจอีกฝ่ายแบบกันเอง', '까요': '...กันไหม/ดีไหม เสนอหรือถาม', '-군요': 'สินะ เพิ่งรู้จากการบอกเล่า', '-네요': 'นะ เพิ่งเห็น/รู้สึกตรงหน้า', '-잖아요': 'ไง ย้ำสิ่งที่รู้อยู่แล้ว', '-지요': 'ใช่ไหม ขอยืนยันสิ่งที่คาด', '끝나고': 'จบแล้วและ... สิ่งจบเอง', '끝내고': 'ทำเสร็จแล้วและ...', '끝내면': 'ถ้าทำเสร็จ', '끝내서': 'ทำเสร็จแล้วจึง...', '오다가': 'กำลังมาแล้วเปลี่ยน/เกิดเหตุ', '오면': 'ถ้ามา/ถ้าตก เงื่อนไข', '오면서': 'ขณะมา พร้อมกัน', '왔는데': 'มาแล้วแต่.../มาแล้วนะ เกริ่น', '면': 'ถ้า... เงื่อนไข หลังสระ', '때': 'ตอน/เมื่อ... ในㄹ 때', '다가': 'ทำอยู่แล้วเปลี่ยนไปอีกอย่าง', '을 때': 'ตอนที่ทำ... หลังตัวสะกด', '으면': 'ถ้า... เงื่อนไข หลังตัวสะกด', '빌리고': 'ยืมแล้วและ...', '빌릴': 'จะยืม ก่อน수 있어요', '빌려': 'ยืมแล้วจึง/ยืมให้ รูปเชื่อม', '빌리': 'ต้นคำยืม ยังไม่ผัน ใช้เดี่ยวไม่ได้', '닫아': 'ปิดแล้วจึง/ปิดให้ รูปเชื่อม', '닫고': 'กำลังปิดอยู่ ใน고 있어요', '닫혀': 'ถูกปิด/ปิดอยู่ สภาพผลลัพธ์', '닫게': 'ให้ปิด/จนปิด ใน게 되다', '열고': 'เปิดแล้วและ/กำลังเปิด', '열려': 'เปิดอยู่ สภาพคงอยู่', '열어': 'เปิดแล้วจึง/เปิดให้ รูปเชื่อม', '열게': 'ให้เปิด/จนเปิด ใน게 되다', '갚고': 'คืนเงินแล้วและ...', '갚게': 'จนต้องคืน/ให้คืน ใน게 되다', '갚아': 'คืนแล้วจึง/คืนให้ รูปเชื่อม', '갚지': 'ไม่คืน ใน지 않다/마세요', '껴': 'สวม/เสียบ รูปเชื่อม ไม่ใช่ปิดไฟ', '꺼': 'ปิดไฟแล้ว ใน꺼 놓았어요', '켜': 'เปิดไฟ รูปเชื่อม ตรงข้ามปิด', '끄': 'ต้นคำปิดไฟ ยังไม่ผัน', '마련이에요': 'ย่อมเป็นธรรมดา ใน기 마련', '편이에요': 'ค่อนข้างเป็นแบบนั้น เป็นประจำ', '거든요': 'เพราะว่า... อธิบายเหตุเบื้องหลัง', '보여요': 'ดูเหมือน... จากภายนอก', '것 같아요': 'ดูเหมือน/คิดว่า... คาดเดา', '그 사람은 피곤어 보여요.': 'รูปผิด ต้อง피곤해 보여요', '그 사람은 피곤해 보여요.': 'เขาดูเหนื่อย ถูกต้อง', '그 사람은 피곤하 보여요.': 'รูปผิด ขาด해', '그 사람은 피곤보여요.': 'รูปผิด ต้องเว้นและเติม해', 'ย้ำสิ่งที่คู่สนทนาก็รู้อยู่แล้ว': '잖아요 ย้ำเรื่องที่รู้กัน', 'ถามความคิดเห็น': 'ขอความเห็นอีกฝ่าย', 'บอกเหตุการณ์ในอนาคต': 'เล่าเรื่องที่จะเกิด', '쓰기 때문에': 'เพราะเขียน เหตุผลทั่วไป', '쓰느라고': 'เพราะมัวเขียน จึงเสียโอกาส', '쓸 만해서': 'เพราะน่าใช้/คุ้มใช้', '쓸 뻔해서': 'เพราะเกือบใช้ รูปไม่ธรรมชาติ', '느라고': 'เพราะมัวทำ จึงพลาดอีกอย่าง', '기 때문에': 'เพราะว่า เหตุผล', 'ㄹ 만해서': 'เพราะน่าทำ/คุ้มทำ', 'ㄹ 뻔해서': 'เพราะเกือบทำ รูปไม่ธรรมชาติ', '좋을 거예요': 'คงจะดี อนาคต/คาด', '좋았을 거예요': 'คงจะดีไปแล้ว สมมติอดีต', '좋아요': 'ดี ปัจจุบันสุภาพ', '좋겠어요': 'คงดี/อยากให้ดี ความหวัง', '좋을 뻔했어요': 'เกือบดี รูปไม่ธรรมชาติ', '좋을 만해요': 'น่าจะดี/พอจะดีได้', '만했어요': 'พอทำได้แล้ว อดีต', '뻔했어요': 'เกือบเกิดแต่ไม่เกิด อดีต', '거예요': 'จะ.../คง... อนาคตคาดการณ์', '수 없어요': 'ทำไม่ได้ ไม่มีทาง', '뻔해요': 'เกือบ... ปัจจุบัน ใช้กับอดีตดีกว่า', '만해요': 'น่าทำ/พอทำได้', '적이 있어요': 'เคยทำมาแล้ว', '숙제를 하느라고 잠을 못 잤어요.': 'เพราะมัวทำการบ้านจึงไม่ได้นอน', '예쁘느라고 화장을 했어요.': 'ผิด 느라고ใช้กับคำคุณศัพท์ไม่ได้', '일정을 확인하느라고 늦었어요.': 'เพราะมัวเช็กตารางจึงสาย', 'ตอบรับคำขอ': 'ยอมรับคำขอ', 'ส่งต่อคำขอ': 'ส่งคำขอต่อไป', 'ขอความร่วมมือ': 'ขอให้ร่วมมือ', '도록': 'เพื่อให้.../จนถึงขั้น...', '반면에': 'ในขณะที่... ตรงกันข้าม', '게': 'อย่าง.../ให้... ใน게 되다', '는 반면에': 'ในขณะที่... เทียบสองด้าน', '더라도': 'แม้จะ...ก็... สมมติยอมรับ', '게 되면': 'ถ้ากลายเป็น/ถ้าได้ทำ', 'บอกเหตุผล': 'อธิบายสาเหตุ', 'บอกจุดประสงค์': 'บอกเป้าหมาย', 'บอกการอนุญาต': 'อนุญาตให้ทำ', 'การเปลี่ยนแปลงที่เกิดขึ้น (ได้กลายเป็นว่า...)': '게 되다 กลายเป็นว่าได้ทำ', 'คำสั่ง': 'สั่งให้ทำ', '기는': 'ก็จริงแต่... ยอมรับมีข้อแม้', '기만': 'เอาแต่ทำอย่างเดียว', '지도 몰라요': 'อาจจะ...ก็ได้ ไม่แน่', '텐데': 'คงจะ...แต่... คาดแล้วเกริ่น', '지도': 'อาจจะ ในㄹ지도 몰라요', '하도록': 'เพื่อให้ทำ/สั่งให้ทำ', '하지만': 'แต่ อย่างไรก็ตาม', '놓아': 'ทำเตรียมไว้ ใน아 놓다', '오': 'มา ต้นคำ ยังไม่ผัน', '보다': 'ลองทำ/กว่า ใน아 보다', '기만 하다 = แก้ไขได้': 'จับคู่ผิด 기만คือเอาแต่ทำ', '기는 하다 = ยอมรับว่าจริงแต่มีข้อแม้': 'จับคู่ถูก ยอมรับแต่มีข้อแม้', '을 텐데 = อาจจะ': 'คลาดเคลื่อน 텐데คือคงจะ...แต่', '고 나서 = ทำไว้ล่วงหน้า': 'จับคู่ผิด คือหลังทำเสร็จ', 'รางวัล': '상 รางวัล', 'การชำรุด / เสีย': '고장 ชำรุด เสีย', 'การจอง': '예약 การจอง', 'ส่วนลด': '할인 ส่วนลด', '리가 없어': 'ไม่มีทาง ในㄹ 리가 없어', '봐': 'กลัวว่าจะ ในㄹ까 봐', '만 해요': 'น่าทำ/พอทำได้', '있어요': 'มี/อยู่', '없어요': 'ไม่มี/ไม่อยู่', '봐요': 'ดูเหมือน ใน는가 봐요', '놓아서': 'ทำเตรียมไว้แล้วจึง...', '봤자': 'ต่อให้ทำก็... ไม่เกิดผล', '어야': 'ต้องทำ ก่อน해요/돼요', '했어요': 'ทำแล้ว/ควรทำแล้ว ใน었어야 했어요', '볼까 해요': 'คิดว่าจะลองทำ', '해 봤자예요': 'ต่อให้ทำก็เปล่าประโยชน์', '보니': 'ทำไปเรื่อยจึงรู้/เกิดผล', 'ทำไปเรื่อยจนได้ผลลัพธ์': '하다 보니 ทำไปจนเกิดผล', 'กำลังทำอยู่แล้วก็เปลี่ยนไปทำอีกอย่างหรือเกิดอีกเหตุการณ์': '다가 เปลี่ยนกลางคัน', 'กลัวว่าจะเกิด': 'ㄹ까 봐 กลัวว่าจะเกิด', 'ไม่มีทางเกิด': 'ㄹ 리가 없다 ไม่มีทาง', 'ให้คำแนะนำ': '조언하다 ให้คำแนะนำ', 'ไว้ใจ': '믿다 ไว้ใจ เชื่อ', '어제 숙제를 할 리가 없어요.': 'เมื่อวานไม่มีทางทำการบ้าน', '어제 숙제를 했어야 했어요.': 'เมื่อวานควรทำการบ้านแล้ว', '어제 숙제를 해 봤자예요.': 'เมื่อวานทำไปก็เปล่าประโยชน์', '어제 숙제를 하다 보니예요.': 'รูปผิด 보니จบแบบนี้ไม่ได้', '았더니': 'ทำแล้วพบว่า... ผู้พูดสังเกต', '더니': 'เห็นทำ...แล้วต่อมาเกิด...', '길래': 'เพราะเห็นว่า... จึงถาม/ทำ', '었더니': 'ไป/ทำแล้วพบว่าไม่เป็นดังคาด', '는 대로': 'ตามที่ทำ/ทันทีที่ทำ', '는 만큼': 'มากเท่าที่ทำ ยิ่งทำยิ่ง...', '기 위해': 'เพื่อที่จะทำ จุดประสงค์', '대로': 'ตามที่.../ตามแบบ...', '만큼': 'เท่ากับ/มากเท่าที่...', '수': 'วิธี/ความเป็นไปได้ ในㄹ 수', '척': 'แกล้งทำเป็น... ใน는 척', '줄': 'รู้วิธี/คิดว่า ในㄹ 줄', '법': 'วิธี/หลักการ ใน는 법', '척하다': 'แกล้งทำเป็น ภาษาพูดทั่วไป', '체하다': 'แกล้งทำเป็น เขียน/สุภาพกว่า', '났어요': 'เกิดแล้ว/เสร็จแล้ว', '말았어요': 'เผลอทำจนได้ เสียใจ', '들었어요': 'ได้ยิน/ถือ/เข้าแล้ว', '말고': 'อย่าทำและ.../ไม่ใช่...แต่', '나서': 'หลังทำเสร็จแล้ว ใน고 나서', '나도': 'แม้ฉันก็.../ฉันก็ด้วย', '놓고': 'ทำเตรียมไว้แล้วและ...', '뿐만 아니라': 'ไม่เพียงแต่...ยัง...ด้วย', '데다가': 'นอกจาก...แล้วยังเพิ่มอีก', '척하고': 'แกล้งทำเป็นแล้วและ...', '체하고': 'แกล้งทำเป็นแล้วและ เขียนกว่า', '싶어요': 'อยาก... ผู้พูดเอง', '보니까': 'พอรู้/เห็นแล้วจึงเข้าใจว่า', '보면': 'ถ้าทำไปเรื่อย/ถ้าดู เงื่อนไข', '오히려': 'กลับยิ่ง... ตรงข้ามคาด', '차라리': 'สู้...ดีกว่า เลือกทางดีกว่า', '비록': 'แม้ว่า... ใช้คู่กับ더라도', '설령': 'ต่อให้สมมติว่า...ก็ตาม', '바에야': 'ถ้าจะทำแบบนั้น สู้...ดีกว่า', '방향': 'ทิศทาง', '차이': 'ความแตกต่าง', '목표': 'เป้าหมาย', '조건': 'เงื่อนไข', '위험': 'ความเสี่ยง/อันตราย', '특징': 'ลักษณะเด่น จุดเด่น', '기회': 'โอกาส', '상황': 'สถานการณ์', '길에': 'ระหว่างทางไป... ถือโอกาส', '김에': 'ถือโอกาสทำอีกอย่างไปด้วย', '참에': 'ในโอกาสนี้/จังหวะนี้พอดี', '때문에': 'เพราะว่า เหตุผล', '않는가': 'ไม่ทำหรือ ปัจจุบันถาม', '않았나': 'ไม่ได้ทำหรือ ใน지 않았나 봐요', '않는다고': 'บอกว่าไม่ทำ รายงานคำพูด', '않으려고': 'ตั้งใจจะไม่ทำ', '반납하냐고': 'ถามว่าคืนไหม รายงานคำถาม', '반납한다고': 'บอกว่าจะคืน รายงานคำพูด', '반납하자고': 'ชวนให้คืนกัน รายงานข้อเสนอ', '반납하고': 'คืนแล้วและ...', '연장한다고': 'บอกว่าจะต่อเวลา รายงานคำพูด', '연장하냐고': 'ถามว่าจะต่อเวลาไหม', '연장하자고': 'ชวนต่อเวลากัน', '연장하고': 'ต่อเวลาแล้วและ...', '하': 'ต้นคำทำ ยังไม่ผัน', '할': 'จะทำ ก่อน뿐이에요 แค่จะทำ', 'ไม่คืนเงินก็เปลี่ยนสินค้า': 'เลือกอย่างใดอย่างหนึ่ง', 'ต้องเปลี่ยนสินค้าเท่านั้น': 'บังคับเปลี่ยนอย่างเดียว', '나름이에요': 'ขึ้นอยู่กับวิธีทำ/แต่ละคน', '셈이에요': 'ถือว่าเท่ากับ... โดยประมาณ', '뿐이에요': 'แค่...เท่านั้น', 'เพราะว่า': '때문에 เพราะว่า', 'ไม่เพียงแต่...ยัง...ด้วย': '뿐만 아니라 เพิ่มอีกอย่าง', 'แม้จะ': '더라도 แม้จะ...ก็', 'เท่ากับ': '셈이다 ถือว่าเท่ากับ', '매출뿐더러 수익성도 좋아졌어요.': 'รูปผิด ขาด늘었을ก่อน뿐더러', '매출이 늘었을뿐더러 수익성도 좋아졌어요.': 'ยอดขายเพิ่มแล้วยังกำไรดีขึ้น', '매출이 늘뿐더러 수익성도 좋아졌어요.': 'รูปผิด ต้อง늘었을뿐더러', '매출을 늘을뿐더러 수익성도 좋아졌어요.': 'รูปผิด ประธานและรูปกริยาไม่ถูก', 'รายได้': '수입 รายได้', 'รายจ่าย': '지출 รายจ่าย', 'กำไร': '이익 กำไร', 'ยอดขาย': '매출 ยอดขาย', 'ทั้งสองเหมือนกันทุกประการ': 'อ้างว่าเหมือนกันหมด', 'แรกขึ้นอยู่กับวิธีทำ หลังเป็นธรรมชาติที่หลีกเลี่ยงไม่ได้': 'แยก나름กับ마련ถูกต้อง', 'แรกเป็นอดีต หลังเป็นอนาคต': 'อ้างต่างกันที่เวลา', 'แรกใช้กับคำนาม หลังใช้กับคำกริยา': 'อ้างต่างกันที่ชนิดคำ', '탓에': 'เพราะ... โทษสาเหตุเชิงลบ', '바람에': 'เพราะเหตุไม่คาดคิด จึงพลาด', '나머지': 'ผลจากทำมากเกิน จน...', '정도로': 'ถึงขนาดที่.../ระดับที่', '통에': 'เพราะความวุ่นวาย/เหตุรบกวน', 'กฎระเบียบ': '규정 กฎระเบียบ', 'ความคิดเห็นสาธารณะ / มติมหาชน': '여론 มติมหาชน', 'การชดเชย': '보상 การชดเชย', 'ความเสียหาย': '피해 ความเสียหาย', '바람에 ใช้กับคำนาม 탓에 ใช้กับคำกริยา': 'อ้างต่างกันที่ชนิดคำ ไม่ถูก', '바람에 เน้นเหตุไม่คาดคิด ส่วน 탓에 มักโทษสาเหตุว่าลบ': 'แยกสองรูปถูกต้อง', 'ทั้งคู่ใช้ได้เฉพาะอดีต': 'อ้างใช้ได้เฉพาะอดีต', '바람에 มีความหมายว่า ไหน ๆ ก็': 'อ้างแปลว่าไหน ๆ ก็ ไม่ถูก', '더라면': 'ถ้าเคยทำ...คง... สมมติอดีต', '던들': 'ต่อให้เคยทำก็ไม่เปลี่ยน', '나름': 'ขึ้นอยู่กับ... ใน기 나름', '뿐더러': 'ไม่เพียงแต่...ยัง...ด้วย', '망정이지': 'โชคดีที่...ไม่งั้นแย่', 'เพราะใช้เวลานาน': 'อ้างเหตุว่าใช้เวลานาน', 'แม้จะต้องเผชิญกับสิ่งเลวร้ายก็ยอม (ตั้งใจแน่วแน่)': 'ยอมลำบากก็จะทำแน่', 'ถ้าเวลาไม่พอจะหยุด': 'อ้างจะหยุดเมื่อเวลาไม่พอ', 'เท่ากับใช้เวลา': 'อ้างว่าเท่ากับใช้เวลา', 'แม้จะ...ก็': '더라도 ยอมรับเงื่อนไขตรงข้าม', 'ถึงขนาดที่': '정도로 ถึงระดับที่', 'ไหน ๆ ก็': '김에 ถือโอกาสทำเลย', 'วิเคราะห์': '분석하다 วิเคราะห์', 'ตั้งเกณฑ์': '기준을 세우다 ตั้งเกณฑ์', 'ประเมินค่า': '평가하다 ประเมินค่า', '한계 한이 있더라도 계속하겠습니다.': 'รูปผิด ขาด가 있는', '한계가 있는 한이 있더라도 계속하겠습니다.': 'แม้มีข้อจำกัดก็จะทำต่อ', '한계는 한이 있더라도 계속하겠습니다.': 'รูปผิด ต้อง한계가 있는', '한계를 한이 있더라도 계속하겠습니다.': 'รูปผิด ใช้กรรมผิด', 'เน้นว่าเป็นกรณีเดียวที่ยอมให้เป็นไป (ถ้าไม่ใช่...ไม่ได้)': '망정이지 ยอมเฉพาะกรณีนี้', 'บอกเวลา': 'ระบุเวลา', '일쑤예요': 'มักเกิดบ่อย เป็นประจำเชิงลบ', '십상이에요': 'มีโอกาสสูงมากที่จะเกิด', '기도': 'ก็ด้วย ใน기도 하다', '하면': 'ขณะที่อีกด้าน... ใน는가 하면', '하나': 'หนึ่งอัน/อย่างหนึ่ง', '하다': 'ทำ ใน기도 하다 ก็ทำด้วย', '해서': 'ทำแล้วจึง... เหตุ/ลำดับ', 'ประนีประนอม': '타협하다 ประนีประนอม', 'ทั้งคู่เหมือนกันทุกประการ': 'อ้างว่าเหมือนกันหมด', 'แรกยกสองด้านที่ต่างกัน หลังเพิ่มเติมว่า...ก็ด้วย': 'แยก는가 하면กับ기도 하다', 'แรกใช้กับคำนามเท่านั้น': 'อ้างรูปแรกใช้กับคำนามเท่านั้น', '않는': 'ไม่ทำ ขยายคำนาม', '마는': 'ไม่ทำ ใน는 둥 마는 둥', '못하는': 'ทำไม่ได้ ขยายคำนาม', '없는': 'ไม่มี ขยายคำนาม', '하는가': 'ทำหรือไม่ ใน는가 마는가', '마는가': 'หรือไม่ทำ ใน는가 마는가', '있는가': 'มีหรือไม่', '없는가': 'ไม่มีหรือไม่', '마련이다': 'ย่อมเป็นธรรมดา', '법이다': 'ย่อมเป็นหลักการ/ธรรมเนียม', '셈이다': 'ถือว่าเท่ากับ...', '나름이다': 'ขึ้นอยู่กับวิธี/แต่ละคน', 'แม้ทั้งที่...ก็ยัง': '음에도 불구하고 ขัดแย้ง', 'จนกระทั่ง': '까지 จนกระทั่ง', '불구하고': 'ทั้งที่...ก็ยัง ใน에도 불구하고', '반해': 'ในขณะที่... ตรงกันข้าม', '따라': 'ตาม.../ขึ้นอยู่กับ...', '의해': 'โดย... ใน에 의해', 'หยุดชั่วคราว': '일시 중단하다 หยุดชั่วคราว', 'ลดลง': '감소하다 ลดลง', '그는 관심 둥 마는 둥 해요.': 'รูปผิด ขาด이 있는', '그는 관심이 있는 둥 마는 둥 해요.': 'เขาสนใจแบบครึ่ง ๆ กลาง ๆ', '그는 관심을 있는 둥 마는 둥 해요.': 'รูปผิด ใช้กรรมผิด', '그는 관심이 둥 마는 둥 해요.': 'รูปผิด ขาด있는', '짝이': 'ที่สุด ใน기 짝이 없다', '이를 데': 'เกินบรรยาย ใน기 이를 데 없다', '분명해요': 'ชัดเจนว่าจะ... ในㄹ 게 분명해요', '수밖에 없어요': 'ไม่มีทางอื่น นอกจากต้องทำ', '커녕': 'อย่าว่าแต่...เลย', '고사하고': 'อย่าว่าแต่...เลย แม้แต่...', '는커녕': 'ไม่ต้องพูดถึง...กลับแย่กว่า', '기에는': 'สำหรับที่จะทำ... เกินไป', '쉬울 게 뻔해요': 'เห็นชัดว่าจะง่าย', '어렵기 이를 데 없어요': 'ยากเกินบรรยาย', '나올 게 분명해요': 'ชัดเจนว่าจะออกมา', '좋기 짝이 없어요': 'ดีที่สุด ดีไม่มีที่ติ', '짝이 없어요': 'ที่สุด ไม่มีเทียบ ใน기 짝이', '이를 데 없어요': 'เกินบรรยาย ใน기 이를 데', '고사해요': 'รูปผิด 고사하고ใช้แบบนี้ไม่ได้', '듯': 'ราวกับ/ดูเหมือน ใน는 듯하다', '체': 'แกล้งทำเป็น ใน는 체하다', '터': 'ตั้งใจ/คาดว่า ในㄹ 터이다', '적': 'ประสบการณ์ ในㄴ 적이 있다', '만하다': 'น่าทำ/พอทำได้', '것이다': 'จะ.../เป็นเช่นนั้น ทางการ', '뻔하다': 'เห็นชัดว่าจะเกิด ในㄹ 게 뻔하다', '줌이다': 'รูปผิด ไม่มีสำนวนนี้', '싶더니': 'นึกว่าจะ...แล้วกลับเปลี่ยน', '줄 알아요': 'รู้วิธี/คิดว่า... ในㄹ 줄 알다', '터예요': 'ตั้งใจ/คาดว่าจะ... ในㄹ 터예요', '징후': 'สัญญาณบ่งชี้ อาการเริ่ม', '조짐': 'แวว/สัญญาณว่าจะเกิด', '가설': 'สมมติฐาน', '목적': 'วัตถุประสงค์ เป้าหมาย', '의도': 'เจตนา ความตั้งใจ', '관측': 'การสังเกตการณ์/คาดการณ์', '경향이': 'แนวโน้ม ใน경향이 있다', '감이': 'ความรู้สึก ใน감이 있다', '법이': 'หลักการ ใน법이 없다 ไม่มีทาง', '터이': 'รูปผิด ต้อง터이다/터예요', '-을지언정': 'ต่อให้...ก็ยัง... ยอมรับ', '-을망정': 'ต่อให้...ก็อย่า... เตือนห้าม', '들': 'ต่อให้...ก็... ในㄴ들', '지언정': 'ต่อให้...ก็ยัง ใน을지언정', '망정': 'ต่อให้...ก็ ใน을망정', 'ㄴ들': 'ต่อให้...ก็ไม่เปลี่ยน', '로서니': 'ถึงจะ...ก็ตาม จะ...ไม่ได้', '마세요': 'กรุณาอย่าทำ', '실태': 'สภาพจริงปัจจุบัน', '방안': 'แนวทางแก้ไข มาตรการแผน', '국면': 'สถานการณ์ช่วงหนึ่ง เฟส', '양상': 'ลักษณะปรากฏการณ์ รูปแบบ', '개편': 'การปรับโครงสร้างใหม่', '조치': 'มาตรการ การดำเนินการ', '대안': 'ทางเลือกอื่น', '성향': 'แนวโน้มนิสัย ความโน้มเอียง', '바에는': 'ถ้าจะทำแบบนั้น สู้...ดีกว่า', '이상': 'ในเมื่อ...แล้ว ก็ต้อง...', '한': 'ตราบเท่าที่... ใน는 한', '-는 이상': 'ในเมื่อ...แล้ว', '-는 한': 'ตราบเท่าที่...', '집행하는': 'ที่กำลังดำเนินการ ขยายคำนาม', '집행할': 'ที่จะดำเนินการ ก่อน법해요', '집행하고': 'ดำเนินการแล้วและ...', '집행해': 'ดำเนินการแล้วจึง... รูปเชื่อม', '판에': 'ในสถานการณ์แย่แบบนี้', '마당에': 'ในเมื่อสถานการณ์เป็นแบบนี้', '고서야': 'หลังทำแล้วจึง... เน้นช้า', '여지가': 'ช่อง/ความเป็นไปได้ ใน여지가 없다', '하고서야': 'ทำเสร็จแล้วจึงรู้/เกิด', '하니까': 'เพราะทำ/พอทำแล้วพบว่า', '하지': 'ไม่ทำ ใน지 않다', '않으면': 'ถ้าไม่ทำ เงื่อนไข', '않고서는': 'ถ้าไม่ทำก็...ไม่ได้ จำเป็น', '않아도': 'แม้ไม่ทำก็...', '않고': 'ไม่ทำและ.../โดยไม่ทำ', '틈이': 'ช่องว่าง/โอกาส ใน틈이 없다', '좋아해요': 'ชอบ ใช้กับกรรม เช่น 김치를 좋아해요', '좋아요해요': 'รูปผิด 좋아요+해요 ใช้ไม่ได้ ต้อง 좋아해요', '좋아예요': 'รูปผิด ต้อง 좋아해요 (ชอบ) ไม่ใช่ 좋아예요', '틀려요': 'ผิด/ไม่ถูกต้อง ไม่ใช่ต่างกัน', '달라요': 'ต่างกัน/ไม่เหมือนกัน', '맞아요': 'ถูกต้อง/ใช่', '같아요': 'เหมือนกัน/เท่ากัน', '뜨거워요': 'ร้อนเมื่อสัมผัส เช่น ซุป/น้ำร้อน', '더워요': 'อากาศร้อน/รู้สึกร้อน', '차가워요': 'เย็นเมื่อสัมผัส เช่น น้ำเย็น', '추워요': 'อากาศหนาว/รู้สึกหนาว', '느려요': 'ช้า เน้นความเร็ว', '늦어요': 'สาย/มาช้ากว่าเวลา', '빨라요': 'เร็ว เน้นความเร็ว', '일찍 와요': 'มาเร็ว/มาก่อนเวลา', '빌려줬어요': 'ให้คนอื่นยืมแล้ว อดีต', '빌렸어요': 'ยืมจากคนอื่นแล้ว อดีต', '샀어요': 'ซื้อแล้ว อดีต', '팔았어요': 'ขายแล้ว อดีต', '가져올게요': 'จะเอาของมาที่ผู้พูดอยู่ (สิ่งของ)', '가져갈게요': 'จะเอาของจากที่นี่ไปที่นั่น (สิ่งของ)', '데려올게요': 'จะพาคน/สัตว์มาที่ผู้พูดอยู่', '데려갈게요': 'จะพาคน/สัตว์จากที่นี่ไปที่นั่น', '입어요': 'สวมเสื้อผ้า', '써요': 'สวมหมวก/แว่นตา', '신어요': 'สวมรองเท้า/ถุงเท้า', '타요': 'ขึ้นรถ/ขี่ เช่น 버스를 타요', '토요일이에요': 'เป็นวันเสาร์', '일요일이에요': 'เป็นวันอาทิตย์', '월요일이에요': 'เป็นวันจันทร์', '목요일이에요': 'เป็นวันพฤหัสบดี', '와요': 'มา ปัจจุบัน/ทั่วไป', '왔어요': 'มาแล้ว อดีต', '올 거예요': 'จะมา อนาคต/คาดว่าจะมา', '오고 싶어요': 'อยากมา', '또': 'อีกครั้ง/อีก ซ้ำอีกที', '더': 'อีก/เพิ่มปริมาณ เช่น 한 잔 더', '다시': 'อีกครั้ง ทำซ้ำ/เริ่มใหม่', '자주': 'บ่อยๆ', '조금': 'นิดหน่อย ปริมาณน้อย', '좀': 'หน่อย ใช้ขออย่างนุ่มนวล', '많이': 'มาก/เยอะ', '빨리': 'เร็วๆ/อย่างรวดเร็ว', '열어서': 'เปิดแล้วจึง... เชื่อมเหตุ/ลำดับ ไม่ใช่สภาพ', '열면': 'ถ้าเปิด เงื่อนไข ไม่ใช่สภาพ', '줄래요': 'ช่วยทำให้หน่อยได้ไหม ถามผู้ฟัง', '줄까요': 'ให้ฉันทำให้ไหม เสนอตัวทำให้', '주고 싶어요': 'อยากให้/อยากทำให้', 'บอกว่าแม้หิวก็จะไม่กิน': 'แม้หิวก็ไม่กิน ไม่ใช่หน้าที่ของ -는데', 'บอกเหตุผลและเกริ่นก่อนถาม': 'หน้าที่ -는데 เกริ่นเหตุ/พื้นหลังก่อนถาม', 'บอกอดีต': 'บอกอดีต ไม่ใช่หน้าที่ของ -는데', 'สั่งให้กิน': 'สั่งให้กิน ไม่ใช่หน้าที่ของ -는데', '마다': 'ทุก... เช่น 날마다 ทุกวัน', '씩': 'คนละ/อย่างละ เช่น 한 자루씩', '시': 'โมง บอกเวลา เช่น 세 시 สามโมง', '시간': 'ชั่วโมง บอกระยะเวลา', '분': 'นาที เช่น 십 분 สิบนาที', '일': 'วัน/วันที่ เช่น 삼 일 สามวัน', '한테': 'แก่/กับคนทั่วไป ไม่ยกย่องเท่า 께', '께': 'แก่/กับผู้ใหญ่ ยกย่อง เช่น 선생님께', '우리': 'ของเรา/พวกเรา ทั่วไป ไม่ถ่อมตัว', '저희': 'ของพวกเรา ถ่อมตัวเมื่อพูดกับผู้อื่น', '너희': 'พวกเธอ/ของพวกเธอ', '그들': 'พวกเขา', '어떻게요': 'รูปผิด ต้อง 어떡해요 ทำยังไงดี', '어떡해요': 'ทำยังไงดี ถามวิธีแก้ปัญหา', '어디예요': 'อยู่ที่ไหน/ที่ไหนคะ', '언제예요': 'เมื่อไหร่คะ'}

def inject_quiz_explain_data_v31(s):
    """설명 데이터 보완 + 듣기 문장 빈칸 치환 수정(멱등).

    - 조사·짧은 형태처럼 기존 추출이 설명을 붙이지 못하던 보기에 표를 먼저 본다.
    - 동적 단어 퀴즈 보기는 단어 데이터에서 뜻을 직접 찾는다.
    - 빈칸 여러 개(정답 조합 "many / much")와 （　） 빈칸 비교퀴즈의
      정답 문장 듣기·쉬운 예문 치환을 고친다.
    """
    if "fluentia-quiz-explain-data-v31" in s:
        return s
    assert "function qeNote(choice, th) {" in s
    assert "function quizListenText(q) {" in s
    s = s.replace("function qeNote(choice, th) {", "function qeNoteBase(choice, th) {", 1)
    s = s.replace("function quizListenText(q) {", "function quizListenTextBase(q) {", 1)
    # 내 답/정답 설명이 같으면 둘 다 지우지 말고 정답 쪽만 남긴다
    s = s.replace(
        "if (mineNote && mineNote === ansNote) { mineNote = ''; ansNote = ''; }",
        "if (mineNote && mineNote === ansNote) { mineNote = ''; }", 1)
    is_th = '<html lang="th"' in s
    js = (r"""
/* fluentia-quiz-explain-data-v31: 설명이 없어 비교 줄이 생략되던 보기를 전수 보완한 데이터.
   조사·짧은 형태는 동음이의 항목을 집지 않도록 이 표를 먼저 본다. */
var QE_EXTRA_NOTES = %s;
var QE_EXTRA_NOTES_TH = %s;
function qeExtraMap(th) {
  var cacheKey = th ? '__qeExtraTh' : '__qeExtraKo';
  if (window[cacheKey]) return window[cacheKey];
  var src = th ? QE_EXTRA_NOTES_TH : QE_EXTRA_NOTES, map = {};
  Object.keys(src).forEach(function (k) { map[qeNorm(k)] = src[k]; });
  window[cacheKey] = map;
  return map;
}
function qeWordMap() {
  if (window.__qeWords) return window.__qeWords;
  var map = {}, seen = [], stack = [];
  try { if (typeof DATA !== 'undefined') stack.push(DATA); } catch (e) {}
  try { if (typeof BANK_VOCAB !== 'undefined') stack.push(BANK_VOCAB); } catch (e) {}
  var guard = 0;
  while (stack.length && guard++ < 200000) {
    var o = stack.pop();
    if (!o || typeof o !== 'object' || seen.indexOf(o) >= 0) continue;
    seen.push(o);
    if (Array.isArray(o)) { for (var i = 0; i < o.length; i++) stack.push(o[i]); continue; }
    if (typeof o.w === 'string' && typeof o.m === 'string') {
      var kw = qeNorm(o.w), km = qeNorm(o.m);
      if (kw && !map[kw]) map[kw] = o.m;
      if (km && !map[km]) map[km] = o.w;
    }
    for (var k in o) { if (o[k] && typeof o[k] === 'object') stack.push(o[k]); }
  }
  window.__qeWords = map;
  return map;
}
function qeNote(choice, th) {
  if (String(choice == null ? '' : choice).trim() === '') {
    return th ? 'ไม่ต้องใส่คำใด ๆ' : '아무것도 안 넣음';
  }
  var src = th ? QE_EXTRA_NOTES_TH : QE_EXTRA_NOTES;
  var exact = String(choice).trim().toLowerCase();
  for (var k in src) { if (k.trim().toLowerCase() === exact) return src[k]; }
  var key = qeNorm(choice);
  if (!key) return '';
  var extra = qeExtraMap(th);
  if (extra[key]) return extra[key];
  var base = qeNoteBase(choice, th);
  if (base) return base;
  var words = qeWordMap();
  return words[key] || '';
}
function quizListenText(q) {
  /* fluentia-quiz-explain-data-v31: 빈칸이 여러 개면 정답 조합을 나눠 넣고,
     （　） 빈칸(비교퀴즈)도 문장으로 읽는다. */
  if (!q || q.wnEx) return quizListenTextBase(q);
  var answer = String((q.choices && q.choices[q.ans]) || '').trim();
  var question = String(q.q || '').trim();
  if (!/___|（[\s　]*）/.test(question)) return quizListenTextBase(q);
  var lines = question.split(/\n+/).map(function (x) { return x.trim(); }).filter(Boolean);
  var sentence = lines.filter(function (x) { return /___|（[\s　]*）/.test(x); }).pop() || question;
  sentence = sentence.replace(/\s*\([^)]*\)\s*$/, '').replace(/^「|」$/g, '').trim();
  var blanks = (sentence.match(/___|（[\s　]*）/g) || []).length;
  var parts = answer.split(/\s*\/\s*/);
  var i = 0;
  var filled = sentence.replace(/___|（[\s　]*）/g, function () {
    if (parts.length === blanks) return parts[i++];
    return answer;
  });
  return filled.replace(/\s+/g, ' ').trim();
}
""" % (
        "{}" if is_th else json.dumps(QE_EXTRA_NOTES_KO, ensure_ascii=False, separators=(",", ":")),
        json.dumps(QE_EXTRA_NOTES_TH, ensure_ascii=False, separators=(",", ":")) if is_th else "{}",
    ))
    anchor = "function appendQuizListenBtn(card, q) {"
    assert anchor in s
    s = s.replace(anchor, js + "\n" + anchor, 1)
    assert "fluentia-quiz-explain-data-v31" in s
    return s

# fluentia-quiz-explain-dedup-v33: 퀴즈 해설·쉬운 예문 중복 전수 수정 (멱등)
QUIZ_EXPLAIN_V33_JS = r'''
/* fluentia-quiz-explain-dedup-v33: 해설(왜 맞을까요/왜 틀렸을까요) 속에 같은 예문이 또 나오던 문제를 전수 수정한다.
   - 예문 문장(문장부호·괄호 모양·공백 차이는 무시)을 해설에서 걷어 내고 쉬운 예문에 한 번만 보여 준다.
   - 예문의 번역(괄호 속 뜻)이 해설에 고아 괄호로 남지 않게 쉬운 예문 쪽에 붙인다.
   - 쉬운 예문에 문제 지시문(에 맞는 조합은? 등)이 섞이지 않게 채운 문장만 뽑는다. */
function qe33Loose(x) {
  return String(x == null ? '' : x)
    .replace(/[\s\u3000。．\.、，,·・:：;；!！?？「」『』"'“”（）()\[\]【】〜~～\-—–\/]+/g, '')
    .toLowerCase();
}
function qe33RefreshNotesCache(th) {
  /* 도감 데이터(BANK_VOCAB·GRAMMAR_BANK)는 페이지 로드 뒤 비동기로 채워진다.
     그 전에 qeNotes()·qeWordMap() 캐시가 만들어지면 오답 비교 줄의 뜻이 비어 버려,
     데이터 크기가 바뀐 뒤 첫 호출에서 캐시를 한 번 비워 다시 만들게 한다. */
  var n = 0;
  try { if (typeof DATA !== 'undefined' && DATA) n += Object.keys(DATA).length * 1000; } catch (e) {}
  try { if (typeof BANK_VOCAB !== 'undefined' && BANK_VOCAB) n += (BANK_VOCAB.en ? BANK_VOCAB.en.length : 0) + (BANK_VOCAB.jp ? BANK_VOCAB.jp.length : 0); } catch (e) {}
  try { if (typeof GRAMMAR_BANK !== 'undefined' && GRAMMAR_BANK) n += (GRAMMAR_BANK.en ? GRAMMAR_BANK.en.length : 0) + (GRAMMAR_BANK.jp ? GRAMMAR_BANK.jp.length : 0); } catch (e) {}
  var sig = (th ? 'th|' : 'ko|') + n;
  if (window.__qe33Sig !== sig) {
    if (window.__qe33Sig !== undefined) { window.__qeNotes = null; window.__qeWords = null; }
    window.__qe33Sig = sig;
  }
}
function qe33Parts(example) {
  var s = String(example == null ? '' : example).trim();
  var m = s.match(/^(.*?)[\s\u3000]*[（(]([^（()）]*)[)）]\s*$/);
  if (m && m[1].trim()) return { core: m[1].trim(), trans: m[2].trim(), paren: true };
  return { core: s, trans: '', paren: false };
}
function qe33HasBlank(s) { return /___|（[\s　]*）/.test(String(s || '')); }
function qe33QuotedWithBlank(question) {
  var qs = String(question || '');
  var pairs = [['「', '」'], ['『', '』'], ['«', '»'], ['"', '"'], ['“', '”']];
  var best = '';
  for (var i = 0; i < pairs.length; i++) {
    var o = pairs[i][0], c = pairs[i][1], pos = 0;
    while (true) {
      var a = qs.indexOf(o, pos);
      if (a < 0) break;
      var b = qs.indexOf(c, a + 1);
      if (b < 0) break;
      var inner = qs.slice(a + 1, b);
      if (qe33HasBlank(inner)) best = inner;
      pos = b + 1;
    }
  }
  return best;
}
function qe33FillBlanks(sentence, answer) {
  var blanks = (sentence.match(/___|（[\s　]*）/g) || []).length;
  var parts = String(answer == null ? '' : answer).split(/\s*\/\s*/);
  var i = 0;
  return sentence.replace(/___|（[\s　]*）/g, function () {
    if (parts.length === blanks) return parts[i++];
    return String(answer == null ? '' : answer);
  });
}
function qe33CleanExample(q, ans, example) {
  var s = String(example == null ? '' : example).trim();
  if (!s || (q && q.wnEx)) return s;
  var question = String((q && q.q) || '').trim();
  var inner = qe33QuotedWithBlank(question);
  if (inner) {
    s = qe33FillBlanks(inner, ans).replace(/\s+/g, ' ').trim();
  } else {
    s = s.replace(/[가-힣\s]{2,}(?:것은|조합은|접속은|형태는|조사는|말은|표현은|뜻은)\s*[?？]\s*$/, '').trim();
  }
  return s;
}
function qe33Dedup(raw, example, exm) {
  var out = String(raw == null ? '' : raw).trim();
  var ex = String(example == null ? '' : example).trim();
  if (!ex) return { raw: out, example: ex };
  var info = qe33Parts(ex);
  var core = info.core;
  var trans = info.trans || String(exm == null ? '' : exm).trim();
  var nCore = qe33Loose(core);
  var nTrans = qe33Loose(trans);
  var display = ex;
  var removed = false;
  if (nCore) {
    var segs = out.split(/\s*·\s*/);
    if (segs.length > 1) {
      var keep = [];
      for (var i = 0; i < segs.length; i++) {
        var seg = String(segs[i]).trim();
        var ns = qe33Loose(seg);
        var pureEx = false;
        if (ns.indexOf(nCore) >= 0) {
          var s2 = seg.replace(/[\s\u3000]*[（(][^（()）]*[)）]\s*$/, '').trim();
          pureEx = (qe33Loose(s2) === nCore);
        }
        var trSeg = !!(nTrans && ns === nTrans && ns !== nCore);
        if (seg && (pureEx || trSeg)) { removed = true; continue; }
        keep.push(seg);
      }
      if (removed) out = keep.join(' · ').replace(/^[·\s]+|[·\s]+$/g, '').trim();
    }
    if (!removed) {
      var reQuote = /[「『]([^」』]{1,160})[」』]\s*(?:[=＝:：]\s*[^.。!?！？\n]*[.。]?)?[.。]?/g;
      out = out.replace(reQuote, function (all, inner) {
        var ni = qe33Loose(inner);
        if (ni === nCore || ni.indexOf(nCore) >= 0) { removed = true; return ''; }
        return all;
      });
      if (removed) out = out.replace(/[ \t]+/g, ' ').replace(/\s+([.。])/g, '$1').trim();
    }
  }
  if (nCore && qe33Loose(out).indexOf(nCore) >= 0) return { raw: out, example: '' };
  if (!info.paren && trans) display = core + ' (' + trans + ')';
  return { raw: out, example: display };
}
function quizExplainHtml(q, chosen) {
  var th = (document.documentElement.lang || '').toLowerCase().indexOf('th') === 0;
  qe33RefreshNotesCache(th);
  var ans = String((q.choices && q.choices[q.ans]) || '');
  var mine = (typeof chosen === 'number' && q.choices) ? String(q.choices[chosen] || '') : '';
  var ok = chosen === q.ans;
  var raw = String(q.exp || (window.wnExp ? wnExp(q) : '') || '').trim();
  var example = '';
  if (q.wnEx) example = String(q.wnEx).trim();
  if (!example && typeof quizListenText === 'function' && qe33HasBlank(q.q)) {
    var lt = quizListenText(q);
    if (lt && lt !== ans && (lt.indexOf(' ') >= 0 || lt.length > ans.length + 3)) example = lt;
  }
  example = qe33CleanExample(q, ans, example);
  var dd = qe33Dedup(raw, example, q.wnExm || '');
  raw = dd.raw; example = dd.example;
  var lines = [];
  var head = ok
    ? (th ? '⭕ ถูกต้อง! คำตอบคือ «' + qeEsc(ans) + '»' : '⭕ 정답이에요! 정답은 「' + qeEsc(ans) + '」예요.')
    : (th ? '❌ น่าเสียดาย คำตอบที่ถูกคือ «' + qeEsc(ans) + '»' : '❌ 아쉬워요. 정답은 「' + qeEsc(ans) + '」예요.');
  lines.push('<span class="qe-head">' + head + '</span>');
  if (raw) {
    var whyLabel = ok ? (th ? '💡 ทำไมถึงถูก: ' : '💡 왜 맞을까요? ') : (th ? '💡 ทำไมถึงผิด: ' : '💡 왜 틀렸을까요? ');
    lines.push('<span class="qe-line">' + whyLabel + qeEsc(raw) + '</span>');
  }
  if (!ok && mine && mine !== ans) {
    // 비교 줄은 각 표현이 실제로 무슨 뜻/쓰임인지가 있을 때만 쓴다. 없으면 반복 문구를 만들지 않는다.
    var mineNote = qeNote(mine, th), ansNote = qeNote(ans, th);
    if (q.wnWord && q.wnMeaning) {
      if (qeNorm(ans) === qeNorm(q.wnMeaning) || qeNorm(ans) === qeNorm(q.wnWord)) ansNote = q.wnWord + ' = ' + q.wnMeaning;
    }
    if (mineNote && mineNote === ansNote) { mineNote = ''; }
    var rawKey = qe33Loose(raw);
    var parts = [];
    if (mineNote && qeNorm(mineNote) !== qeNorm(mine)) {
      parts.push((th ? 'คำตอบของฉัน ' : '내 답 ') + '「' + qeEsc(mine) + '」 = ' + qeEsc(mineNote));
    }
    if (ansNote && qeNorm(ansNote) !== qeNorm(ans) && ansNote !== mineNote && !(rawKey && qe33Loose(ansNote) && rawKey.indexOf(qe33Loose(ansNote)) >= 0)) {
      parts.push((th ? 'คำตอบที่ถูก ' : '정답 ') + '「' + qeEsc(ans) + '」 = ' + qeEsc(ansNote));
    }
    if (parts.length) lines.push('<span class="qe-line">🔍 ' + parts.join(' · ') + '</span>');
  }
  if (example) {
    lines.push('<span class="qe-line">' + (th ? '📌 ตัวอย่างง่าย ๆ: ' : '📌 쉬운 예문: ') + qeEsc(example) + '</span>');
  }
  return lines.join('');
}
/* 도감 데이터(영어·일본어 두 파일)가 비동기로 도착할 때마다, 이미 그려 둔 해설 카드의
   오답 비교 줄 뜻이 비어 있으면 다시 그려서 채운다. */
(function () {
  var tries = 0, renders = 0;
  function qe33AfterBankLoad() {
    tries++;
    try {
      var th = (document.documentElement.lang || '').toLowerCase().indexOf('th') === 0;
      var before = window.__qe33Sig;
      qe33RefreshNotesCache(th);
      if (before !== undefined && before !== window.__qe33Sig && renders < 4) {
        var hasAnswered = document.querySelector && document.querySelector('#quizList .quiz-exp, #bankQuizCards .quiz-exp, #reviewQuizList .quiz-exp');
        if (hasAnswered && typeof renderQuiz === 'function') { renders++; renderQuiz(); }
      }
    } catch (e) {}
    if (tries < 30) setTimeout(qe33AfterBankLoad, 400);
  }
  setTimeout(qe33AfterBankLoad, 400);
})();
'''

def inject_quiz_explain_v33(s):
    """해설(왜 맞을까요/왜 틀렸을까요)에 이미 들어 있는 예문을 걷어 내고 쉬운 예문에 한 번만 보이게 한다(멱등).

    v29 의 예문 제거는 원문 부분 문자열이 정확히 같을 때만 동작해, 괄호 모양·공백·문장부호가 다르면
    같은 예문이 해설과 쉬운 예문에 두 번 나왔고(예: JP 동적 단어 퀴즈), EN 동적·다시 보기의
    해설에는 번역 괄호만 고아로 남았다. 문장부호·공백을 무시하고 비교해 해설에서 예문을 걷어 내고,
    예문의 번역은 쉬운 예문 쪽으로 옮긴다. 문제 지시문이 쉬운 예문에 섞이지 않게 채운 문장만 뽑고,
    빈칸 없는 문항(정답이 곧 선택지 문구인 경우)은 쉬운 예문 줄을 만들지 않는다.
    """
    if "fluentia-quiz-explain-dedup-v33" in s:
        return s
    start = s.index("function quizExplainHtml(q, chosen) {")
    endmark = "\n  return lines.join('');\n}\n"
    end = s.index(endmark, start) + len(endmark)
    s = s[:start] + QUIZ_EXPLAIN_V33_JS.strip() + "\n" + s[end:]
    assert "fluentia-quiz-explain-dedup-v33" in s
    return s


def _load_d10_clips():
    """d10_audio/d10_clips.json 의 Day 10 EN 200 + JP N1 20 클립(순서 유지)."""
    global _D10_CLIPS_CACHE
    if _D10_CLIPS_CACHE is None:
        if not os.path.isfile(D10_CLIPS_JSON):
            raise RuntimeError("Day 10 오디오 클립 목록이 없습니다: %s" % D10_CLIPS_JSON)
        with open(D10_CLIPS_JSON, "r", encoding="utf-8") as f:
            _D10_CLIPS_CACHE = json.load(f)["clips"]
    return _D10_CLIPS_CACHE


_D10_CLIPS_CACHE = None


def inject_day10_audio_clips(s):
    """v34: Day 10 신규 오디오(EN US/GB 200 + JP N1 20클립)를 AUDIO_CLIPS 블록 끝에 잇는다(멱등).

    피클 미니앱 원본은 건드리지 않고 배포본(EN·JP·통합·아이폰·APK)에만 주입한다.
    JP N5~N2 80클립은 fluentia_jp_levels.json audioClips 로 docs/jp·jp-ios 에 병합되고,
    TH 60클립은 hanmal_levels.json audioClips 로 docs/th·th-ios·apk-src/th 에 들어간다.
    """
    clips = _load_d10_clips()
    if "const HANMAL_LEVELS = " in s:
        # Fluentia TH(태국인용 한국어)는 자체 오디오 클립(hanmal_levels.json audioClips)만 쓴다.
        return s
    m = re.search(r"const AUDIO_CLIPS = \{\n(.*?)\n\};", s, re.S)
    if not m:
        raise RuntimeError("Day 10 오디오 주입 실패: AUDIO_CLIPS 블록을 찾지 못했습니다")
    block = m.group(1)
    prefix = "../audio/" if "['../audio/" in s else "audio/"
    have = set(mm.group(1) for mm in re.finditer(r"^\s*([A-Za-z_$][A-Za-z0-9_$]*)\s*:", block, re.M))
    lines = []
    for key, v in clips.items():
        if key in have:
            continue
        path, a, b = v[0], float(v[1]), float(v[2])
        if path.startswith("audio/") and prefix != "audio/":
            path = prefix + path[len("audio/"):]
        lines.append("  %s: ['%s', %.3f, %.3f]," % (key, path, a, b))
    if not lines:
        return s
    body = block.rstrip()
    if not body.endswith(","):
        body += ","
    return s[:m.start(1)] + body + "\n" + "\n".join(lines) + s[m.end(1):]


_D11_CLIPS_CACHE = None


def _load_d11_clips():
    """d11_audio/d11_clips.json 의 Day 11 EN 200 + JP N1 20 클립(순서 유지)."""
    global _D11_CLIPS_CACHE
    if _D11_CLIPS_CACHE is None:
        if not os.path.isfile(D11_CLIPS_JSON):
            raise RuntimeError("Day 11 오디오 클립 목록이 없습니다: %s" % D11_CLIPS_JSON)
        with open(D11_CLIPS_JSON, "r", encoding="utf-8") as f:
            _D11_CLIPS_CACHE = json.load(f)["clips"]
    return _D11_CLIPS_CACHE


def _append_audio_clips(s, clips, label):
    """AUDIO_CLIPS 블록 끝에 없는 키만 잇는다(멱등). TH 앱은 자체 클립만 쓴다."""
    if "const HANMAL_LEVELS = " in s:
        return s
    m = re.search(r"const AUDIO_CLIPS = \{\n(.*?)\n\};", s, re.S)
    if not m:
        raise RuntimeError("%s 오디오 주입 실패: AUDIO_CLIPS 블록을 찾지 못했습니다" % label)
    block = m.group(1)
    prefix = "../audio/" if "['../audio/" in s else "audio/"
    have = set(mm.group(1) for mm in re.finditer(r"^\s*([A-Za-z_$][A-Za-z0-9_$]*)\s*:", block, re.M))
    lines = []
    for key, v in clips.items():
        if key in have:
            continue
        path, a, b = v[0], float(v[1]), float(v[2])
        if path.startswith("audio/") and prefix != "audio/":
            path = prefix + path[len("audio/"):]
        lines.append("  %s: ['%s', %.3f, %.3f]," % (key, path, a, b))
    if not lines:
        return s
    body = block.rstrip()
    if not body.endswith(","):
        body += ","
    return s[:m.start(1)] + body + "\n" + "\n".join(lines) + s[m.end(1):]


def inject_day11_audio_clips(s):
    """v39: Day 11 신규 오디오(EN US/GB 200 + JP N1 20클립)를 AUDIO_CLIPS 끝에 잇는다(멱등)."""
    return _append_audio_clips(s, _load_d11_clips(), "Day 11")


_QUIZFIX_CLIPS_CACHE = None


def _load_quizfix_clips():
    global _QUIZFIX_CLIPS_CACHE
    if _QUIZFIX_CLIPS_CACHE is None:
        if not os.path.isfile(QUIZFIX_CLIPS_JSON):
            return {}
        with open(QUIZFIX_CLIPS_JSON, "r", encoding="utf-8") as f:
            _QUIZFIX_CLIPS_CACHE = json.load(f)["clips"]
    return _QUIZFIX_CLIPS_CACHE


def inject_quizfix_audio_clips(s):
    """v39: 퀴즈 '정답 문장 듣기'용 qlx 키(별칭 + 누락 클립)를 AUDIO_CLIPS 에 주입한다(멱등)."""
    return _append_audio_clips(s, _load_quizfix_clips(), "퀴즈 듣기 보완")


_DAY11_CACHE = None


def _load_day11():
    global _DAY11_CACHE
    if _DAY11_CACHE is None:
        if not os.path.isfile(DAY11_JSON):
            raise RuntimeError("Day 11 콘텐츠가 없습니다: %s" % DAY11_JSON)
        with open(DAY11_JSON, "r", encoding="utf-8") as f:
            _DAY11_CACHE = json.load(f)
    return _DAY11_CACHE


def _find_matching(s, start, open_ch, close_ch):
    """s[start] == open_ch 인 배열/객체 리터럴의 닫는 위치(문자열 인식)."""
    depth = 0
    inq = None
    esc = False
    i = start
    while i < len(s):
        c = s[i]
        if esc:
            esc = False
        elif inq:
            if c == "\\":
                esc = True
            elif c == inq:
                inq = None
        else:
            if c in "'\"":
                inq = c
            elif c == open_ch:
                depth += 1
            elif c == close_ch:
                depth -= 1
                if depth == 0:
                    return i
        i += 1
    raise RuntimeError("matching bracket not found at %d" % start)


def _js_append_array_items(s, marker, items, check_token, label):
    """'marker' 뒤의 배열 리터럴 끝에 items(객체 리스트)를 JSON 으로 이어 붙인다."""
    if check_token in s:
        return s
    if marker not in s:
        raise RuntimeError("Day 11 주입 실패: %s 배열을 찾지 못했습니다" % label)
    i = s.index(marker) + len(marker)
    while s[i] not in "[{":
        i += 1
    if s[i] != "[":
        raise RuntimeError("Day 11 주입 실패: %s 가 배열이 아닙니다" % label)
    j = _find_matching(s, i, "[", "]")
    body = s[i + 1:j].rstrip()
    add = ",\n".join("  " + json.dumps(it, ensure_ascii=False) for it in items)
    if body.strip():
        ins = body + ",\n" + add + "\n"
    else:
        ins = "\n" + add + "\n"
    return s[:i + 1] + ins + s[j:]


def _js_insert_day(s, seg_start, seg_end, day_num, day_obj, label):
    """JS 객체 리터럴(DATA.en / DATA.jp)의 days 블록 끝(마지막 day 뒤)에 day_num 을 끼운다."""
    if '"id": "%s"' % (day_obj["words"][0]["id"]) in s[seg_start:seg_end] or "'id': '%s'" % day_obj["words"][0]["id"] in s[seg_start:seg_end]:
        return s
    seg = s[seg_start:seg_end]
    k = seg.rfind("\n      %d: {" % (day_num - 1))
    if k < 0:
        raise RuntimeError("Day 11 주입 실패: %s %d일 블록을 찾지 못했습니다" % (label, day_num - 1))
    ob = seg_start + k + len("\n      %d: " % (day_num - 1))
    if s[ob] != "{":
        raise RuntimeError("Day 11 주입 실패: %s 블록 시작이 객체가 아닙니다" % label)
    oe = _find_matching(s, ob, "{", "}")
    ins = ",\n      %d: %s" % (day_num, json.dumps(day_obj, ensure_ascii=False))
    return s[:oe + 1] + ins + s[oe + 1:]


def _patch_en_json_level(s, tok_start, tok_end, day_obj, label):
    i = s.index(tok_start) + len(tok_start)
    j = s.index(tok_end, i)
    obj = json.loads(s[i:j])
    if "11" in obj["days"]:
        return s
    if list(obj["days"].keys()) != [str(x) for x in range(1, 11)]:
        raise RuntimeError("Day 11 주입 실패: %s 일차 구성이 예상과 다릅니다: %s" % (label, list(obj["days"].keys())))
    obj["days"]["11"] = day_obj
    return s[:i] + json.dumps(obj, ensure_ascii=False) + s[j:]


def inject_day11_content(s):
    """v39: Day 11 콘텐츠(EN 5단계 + JP N1)를 배포본에 주입한다(멱등). TH는 건드리지 않는다.

    - EN: FLUENTIA_EN_LEVELS(intermediate·advanced) · FLUENTIA_EN_INTRO · FLUENTIA_EN_STARTER JSON 의
      days['11'] 추가, DATA.en 의 days 11 추가, 5개 레벨 quizPool 끝에 Day 11 퀴즈 추가.
    - JP: DATA.jp 의 days 11 + quizPool 끝에 Day 11 퀴즈 추가.
      (JP N5~N2 는 fluentia_jp_levels.json 에 반영되어 apply_fluentia_jp_levels 로 들어온다)
    """
    if "const HANMAL_LEVELS = " in s:
        return s
    doc = _load_day11()
    en = doc["en"]
    jp = doc["jp"]["N1"]
    if "const FLUENTIA_EN_STARTER" in s:
        i = s.index("const FLUENTIA_EN_LEVELS = ") + len("const FLUENTIA_EN_LEVELS = ")
        j = s.index(";\nconst FLUENTIA_EN_LEVEL_TO_LANG", i)
        lvobj = json.loads(s[i:j])
        if "11" not in lvobj["intermediate"]["days"]:
            if list(lvobj.keys()) != ["intermediate", "advanced"]:
                raise RuntimeError("Day 11 주입 실패: EN LEVELS 구성이 예상과 다릅니다: %s" % list(lvobj.keys()))
            lvobj["intermediate"]["days"]["11"] = en["levels"]["enm"]
            lvobj["advanced"]["days"]["11"] = en["levels"]["ena"]
            s = s[:i] + json.dumps(lvobj, ensure_ascii=False) + s[j:]
        s = _patch_en_json_level(s, "const FLUENTIA_EN_INTRO = ", ";\nDATA.eni = FLUENTIA_EN_INTRO",
                                 en["levels"]["eni"], "EN INTRO")
        s = _patch_en_json_level(s, "const FLUENTIA_EN_STARTER = ", ";\nDATA.enz = FLUENTIA_EN_STARTER",
                                 en["levels"]["enz"], "EN STARTER")
        es = s.index("\n  en: {")
        ee = s.index("\n  jp: {", es)
        s = _js_insert_day(s, es, ee, 11, en["levels"]["en"], "DATA.en")
        for lv in ("enz", "eni", "en", "enm", "ena"):
            s = _js_append_array_items(s, "DATA.%s.quizPool = " % lv, en["quizzes"][lv],
                                       "\"%s\"" % en["quizzes"][lv][0]["id"], "EN %s quizPool" % lv)
    if "\n  jp: {\n    ttsLang: 'ja-JP'," in s and "if (DATA.jp) delete DATA.jp;" not in s:
        es = s.index("\n  jp: {")
        ee = s.index("\n  }\n};\n", es)
        s = _js_insert_day(s, es, ee, 11, jp["day"], "DATA.jp")
        s = _js_append_array_items(s, "DATA.jp.quizPool = ", jp["quiz"],
                                   "\"%s\"" % jp["quiz"][0]["id"], "JP N1 quizPool")
    # DAY_TOPICS(배포본의 var DAY_TOPICS)에 Day 11 주제를 추가한다(EN·JP 키만; TH 키는 그대로).
    m = re.search(r"var DAY_TOPICS = (\{.*?\});", s)
    if m:
        dt = json.loads(m.group(1))
        changed = False
        for k, v in doc["topics"].items():
            if k in dt and v not in dt[k]:
                dt[k].append(v)
                changed = True
        if changed:
            s = s[:m.start(1)] + json.dumps(dt, ensure_ascii=False) + s[m.end(1):]
    return s


_D12_CLIPS_CACHE = None


def _load_d12_clips():
    """d12_audio/d12_clips.json 의 Day 12 클립(EN 200 + JP N1 20 + 정답 문장 듣기 보완)."""
    global _D12_CLIPS_CACHE
    if _D12_CLIPS_CACHE is None:
        if not os.path.isfile(D12_CLIPS_JSON):
            raise RuntimeError("Day 12 오디오 클립 목록이 없습니다: %s" % D12_CLIPS_JSON)
        with open(D12_CLIPS_JSON, "r", encoding="utf-8") as f:
            _D12_CLIPS_CACHE = json.load(f)["clips"]
    return _D12_CLIPS_CACHE


def inject_day12_audio_clips(s):
    """v44: Day 12 신규 오디오(Day 12 단어·문장 + 정답 문장 듣기 보완)를 AUDIO_CLIPS 끝에 잇는다(멱등)."""
    return _append_audio_clips(s, _load_d12_clips(), "Day 12")


_V45_CLIPS_CACHE = None


def _load_v45_clips():
    """v45_audio/v45_clips.json: v46 단어 난이도 교체분 오디오(add·replace)."""
    global _V45_CLIPS_CACHE
    if _V45_CLIPS_CACHE is None:
        if not os.path.isfile(V45_CLIPS_JSON):
            _V45_CLIPS_CACHE = {"add": {}, "replace": {}}
        else:
            with open(V45_CLIPS_JSON, "r", encoding="utf-8") as f:
                _V45_CLIPS_CACHE = json.load(f)
    return _V45_CLIPS_CACHE


def _v45_clip_key(k):
    if re.match(r"^[A-Za-z_$][A-Za-z0-9_$]*$", k):
        return k
    return "'" + k.replace("\\", "\\\\").replace("'", "\\'") + "'"


def inject_v45_audio_clips(s):
    """v46: 단어 난이도 교체분 오디오를 반영한다(멱등).
    replace 키는 기존 줄의 경로·구간만 바꾸고(키 손실 0), add 키는 AUDIO_CLIPS 끝에 새 줄로 잇는다."""
    if "const HANMAL_LEVELS = " in s:
        return s
    data = _load_v45_clips()
    if not data.get("add") and not data.get("replace"):
        return s
    m = re.search(r"const AUDIO_CLIPS = \{\n(.*?)\n\};", s, re.S)
    if not m:
        raise RuntimeError("v46 오디오 주입 실패: AUDIO_CLIPS 블록을 찾지 못했습니다")
    block = m.group(1)
    prefix = "../audio/" if "['../audio/" in s else "audio/"

    def clip_expr(v):
        path, a, b = v[0], float(v[1]), float(v[2])
        if path.startswith("audio/") and prefix != "audio/":
            path = prefix + path[len("audio/"):]
        return "['%s', %.3f, %.3f]" % (path, a, b)

    extra_add = {}
    for key, v in data.get("replace", {}).items():
        pat = re.compile(r"(^[ \t]*" + re.escape(key) + r":\s*)\[[^\]]*\]", re.M)
        if pat.search(block):
            block = pat.sub(lambda mm, v=v: mm.group(1) + clip_expr(v), block, count=1)
        else:
            extra_add[key] = v
    have = set(x.group(1) for x in re.finditer(r"^\s*'([^']+)'\s*:", block, re.M))
    have |= set(x.group(1) for x in re.finditer(r"^\s*([A-Za-z_$][A-Za-z0-9_$]*)\s*:", block, re.M))
    lines = []
    for key, v in list(data.get("add", {}).items()) + list(extra_add.items()):
        if key in have:
            continue
        lines.append("  %s: %s," % (_v45_clip_key(key), clip_expr(v)))
    if lines:
        body = block.rstrip()
        if not body.endswith(","):
            body += ","
        block = body + "\n" + "\n".join(lines)
    return s[:m.start(1)] + block + s[m.end(1):]


_DAY12_CACHE = None


def _load_day12():
    global _DAY12_CACHE
    if _DAY12_CACHE is None:
        if not os.path.isfile(DAY12_JSON):
            raise RuntimeError("Day 12 콘텐츠가 없습니다: %s" % DAY12_JSON)
        with open(DAY12_JSON, "r", encoding="utf-8") as f:
            _DAY12_CACHE = json.load(f)
    return _DAY12_CACHE


def _patch_en_json_level_v12(s, tok_start, tok_end, day_obj, label):
    i = s.index(tok_start) + len(tok_start)
    j = s.index(tok_end, i)
    obj = json.loads(s[i:j])
    if "12" in obj["days"]:
        return s
    if list(obj["days"].keys()) != [str(x) for x in range(1, 12)]:
        raise RuntimeError("Day 12 주입 실패: %s 일차 구성이 예상과 다릅니다: %s" % (label, list(obj["days"].keys())))
    obj["days"]["12"] = day_obj
    return s[:i] + json.dumps(obj, ensure_ascii=False) + s[j:]


def inject_day12_content(s):
    """v44: Day 12 콘텐츠(EN 5단계 + JP N1)를 배포본에 주입한다(멱등). TH는 건드리지 않는다.

    - EN: FLUENTIA_EN_LEVELS(intermediate·advanced) · FLUENTIA_EN_INTRO · FLUENTIA_EN_STARTER JSON 의
      days['12'] 추가, DATA.en 의 days 12 추가, 5개 레벨 quizPool 끝에 Day 12 퀴즈 추가.
    - JP: DATA.jp 의 days 12 + quizPool 끝에 Day 12 퀴즈 추가.
      (JP N5~N2 는 fluentia_jp_levels.json 에 반영되어 apply_fluentia_jp_levels 로 들어온다)
    """
    if "const HANMAL_LEVELS = " in s:
        return s
    doc = _load_day12()
    en = doc["en"]
    jp = doc["jp"]["N1"]
    if "const FLUENTIA_EN_STARTER" in s:
        i = s.index("const FLUENTIA_EN_LEVELS = ") + len("const FLUENTIA_EN_LEVELS = ")
        j = s.index(";\nconst FLUENTIA_EN_LEVEL_TO_LANG", i)
        lvobj = json.loads(s[i:j])
        if "12" not in lvobj["intermediate"]["days"]:
            if list(lvobj.keys()) != ["intermediate", "advanced"]:
                raise RuntimeError("Day 12 주입 실패: EN LEVELS 구성이 예상과 다릅니다: %s" % list(lvobj.keys()))
            if list(lvobj["intermediate"]["days"].keys()) != [str(x) for x in range(1, 12)]:
                raise RuntimeError("Day 12 주입 실패: EN LEVELS 일차 구성이 예상과 다릅니다: %s" % list(lvobj["intermediate"]["days"].keys()))
            lvobj["intermediate"]["days"]["12"] = en["levels"]["enm"]
            lvobj["advanced"]["days"]["12"] = en["levels"]["ena"]
            s = s[:i] + json.dumps(lvobj, ensure_ascii=False) + s[j:]
        s = _patch_en_json_level_v12(s, "const FLUENTIA_EN_INTRO = ", ";\nDATA.eni = FLUENTIA_EN_INTRO",
                                     en["levels"]["eni"], "EN INTRO")
        s = _patch_en_json_level_v12(s, "const FLUENTIA_EN_STARTER = ", ";\nDATA.enz = FLUENTIA_EN_STARTER",
                                     en["levels"]["enz"], "EN STARTER")
        es = s.index("\n  en: {")
        ee = s.index("\n  jp: {", es)
        s = _js_insert_day(s, es, ee, 12, en["levels"]["en"], "DATA.en")
        for lv in ("enz", "eni", "en", "enm", "ena"):
            s = _js_append_array_items(s, "DATA.%s.quizPool = " % lv, en["quizzes"][lv],
                                       "\"%s\"" % en["quizzes"][lv][0]["id"], "EN %s quizPool" % lv)
    if "\n  jp: {\n    ttsLang: 'ja-JP'," in s and "if (DATA.jp) delete DATA.jp;" not in s:
        es = s.index("\n  jp: {")
        ee = s.index("\n  }\n};\n", es)
        s = _js_insert_day(s, es, ee, 12, jp["day"], "DATA.jp")
        s = _js_append_array_items(s, "DATA.jp.quizPool = ", jp["quiz"],
                                   "\"%s\"" % jp["quiz"][0]["id"], "JP N1 quizPool")
    m = re.search(r"var DAY_TOPICS = (\{.*?\});", s)
    if m:
        dt = json.loads(m.group(1))
        changed = False
        for k, v in doc["topics"].items():
            if k in dt and v not in dt[k]:
                dt[k].append(v)
                changed = True
        if changed:
            s = s[:m.start(1)] + json.dumps(dt, ensure_ascii=False) + s[m.end(1):]
    return s


_D13_CLIPS_CACHE = None


def _load_d13_clips():
    """d13_audio/d13_clips.json 의 Day 13 클립(EN 200 + JP N1 20 + 정답 문장 듣기 보완)."""
    global _D13_CLIPS_CACHE
    if _D13_CLIPS_CACHE is None:
        if not os.path.isfile(D13_CLIPS_JSON):
            raise RuntimeError("Day 13 오디오 클립 목록이 없습니다: %s" % D13_CLIPS_JSON)
        with open(D13_CLIPS_JSON, "r", encoding="utf-8") as f:
            _D13_CLIPS_CACHE = json.load(f)["clips"]
    return _D13_CLIPS_CACHE


def inject_day13_audio_clips(s):
    """v53: Day 13 신규 오디오(Day 13 단어·문장 + 정답 문장 듣기 보완)를 AUDIO_CLIPS 끝에 잇는다(멱등)."""
    return _append_audio_clips(s, _load_d13_clips(), "Day 13")


_DAY13_CACHE = None


def _load_day13():
    global _DAY13_CACHE
    if _DAY13_CACHE is None:
        if not os.path.isfile(DAY13_JSON):
            raise RuntimeError("Day 13 콘텐츠가 없습니다: %s" % DAY13_JSON)
        with open(DAY13_JSON, "r", encoding="utf-8") as f:
            _DAY13_CACHE = json.load(f)
    return _DAY13_CACHE


def _patch_en_json_level_v13(s, tok_start, tok_end, day_obj, label):
    i = s.index(tok_start) + len(tok_start)
    j = s.index(tok_end, i)
    obj = json.loads(s[i:j])
    if "13" in obj["days"]:
        return s
    if list(obj["days"].keys()) != [str(x) for x in range(1, 13)]:
        raise RuntimeError("Day 13 주입 실패: %s 일차 구성이 예상과 다릅니다: %s" % (label, list(obj["days"].keys())))
    obj["days"]["13"] = day_obj
    return s[:i] + json.dumps(obj, ensure_ascii=False) + s[j:]


def inject_day13_content(s):
    """v53: Day 13 콘텐츠(EN 5단계 + JP N1)를 배포본에 주입한다(멱등). TH는 건드리지 않는다.

    - EN: FLUENTIA_EN_LEVELS(intermediate·advanced) · FLUENTIA_EN_INTRO · FLUENTIA_EN_STARTER JSON 의
      days['13'] 추가, DATA.en 의 days 13 추가, 5개 레벨 quizPool 끝에 Day 13 퀴즈 추가.
    - JP: DATA.jp 의 days 13 + quizPool 끝에 Day 13 퀴즈 추가.
      (JP N5~N2 는 fluentia_jp_levels.json 에 반영되어 apply_fluentia_jp_levels 로 들어온다)
    """
    if "const HANMAL_LEVELS = " in s:
        return s
    doc = _load_day13()
    en = doc["en"]
    jp = doc["jp"]["N1"]
    if "const FLUENTIA_EN_STARTER" in s:
        i = s.index("const FLUENTIA_EN_LEVELS = ") + len("const FLUENTIA_EN_LEVELS = ")
        j = s.index(";\nconst FLUENTIA_EN_LEVEL_TO_LANG", i)
        lvobj = json.loads(s[i:j])
        if "13" not in lvobj["intermediate"]["days"]:
            if list(lvobj.keys()) != ["intermediate", "advanced"]:
                raise RuntimeError("Day 13 주입 실패: EN LEVELS 구성이 예상과 다릅니다: %s" % list(lvobj.keys()))
            if list(lvobj["intermediate"]["days"].keys()) != [str(x) for x in range(1, 13)]:
                raise RuntimeError("Day 13 주입 실패: EN LEVELS 일차 구성이 예상과 다릅니다: %s" % list(lvobj["intermediate"]["days"].keys()))
            lvobj["intermediate"]["days"]["13"] = en["levels"]["enm"]
            lvobj["advanced"]["days"]["13"] = en["levels"]["ena"]
            s = s[:i] + json.dumps(lvobj, ensure_ascii=False) + s[j:]
        s = _patch_en_json_level_v13(s, "const FLUENTIA_EN_INTRO = ", ";\nDATA.eni = FLUENTIA_EN_INTRO",
                                     en["levels"]["eni"], "EN INTRO")
        s = _patch_en_json_level_v13(s, "const FLUENTIA_EN_STARTER = ", ";\nDATA.enz = FLUENTIA_EN_STARTER",
                                     en["levels"]["enz"], "EN STARTER")
        es = s.index("\n  en: {")
        ee = s.index("\n  jp: {", es)
        s = _js_insert_day(s, es, ee, 13, en["levels"]["en"], "DATA.en")
        for lv in ("enz", "eni", "en", "enm", "ena"):
            s = _js_append_array_items(s, "DATA.%s.quizPool = " % lv, en["quizzes"][lv],
                                       "\"%s\"" % en["quizzes"][lv][0]["id"], "EN %s quizPool" % lv)
    if "\n  jp: {\n    ttsLang: 'ja-JP'," in s and "if (DATA.jp) delete DATA.jp;" not in s:
        es = s.index("\n  jp: {")
        ee = s.index("\n  }\n};\n", es)
        s = _js_insert_day(s, es, ee, 13, jp["day"], "DATA.jp")
        s = _js_append_array_items(s, "DATA.jp.quizPool = ", jp["quiz"],
                                   "\"%s\"" % jp["quiz"][0]["id"], "JP N1 quizPool")
    m = re.search(r"var DAY_TOPICS = (\{.*?\});", s)
    if m:
        dt = json.loads(m.group(1))
        changed = False
        for k, v in doc["topics"].items():
            if k in dt and v not in dt[k]:
                dt[k].append(v)
                changed = True
        if changed:
            s = s[:m.start(1)] + json.dumps(dt, ensure_ascii=False) + s[m.end(1):]
    return s


_D14_CLIPS_CACHE = None


def _load_d14_clips():
    """d14_audio/d14_clips.json 의 Day 14 클립(EN 200 + JP N1 20 + 정답 문장 듣기 보완)."""
    global _D14_CLIPS_CACHE
    if _D14_CLIPS_CACHE is None:
        if not os.path.isfile(D14_CLIPS_JSON):
            raise RuntimeError("Day 14 오디오 클립 목록이 없습니다: %s" % D14_CLIPS_JSON)
        with open(D14_CLIPS_JSON, "r", encoding="utf-8") as f:
            _D14_CLIPS_CACHE = json.load(f)["clips"]
    return _D14_CLIPS_CACHE


def inject_day14_audio_clips(s):
    """Day 14 신규 오디오(Day 14 단어·문장 + 정답 문장 듣기 보완)를 AUDIO_CLIPS 끝에 잇는다(멱등)."""
    return _append_audio_clips(s, _load_d14_clips(), "Day 14")


_DAY14_CACHE = None


def _load_day14():
    global _DAY14_CACHE
    if _DAY14_CACHE is None:
        if not os.path.isfile(DAY14_JSON):
            raise RuntimeError("Day 14 콘텐츠가 없습니다: %s" % DAY14_JSON)
        with open(DAY14_JSON, "r", encoding="utf-8") as f:
            _DAY14_CACHE = json.load(f)
    return _DAY14_CACHE


def _patch_en_json_level_v14(s, tok_start, tok_end, day_obj, label):
    i = s.index(tok_start) + len(tok_start)
    j = s.index(tok_end, i)
    obj = json.loads(s[i:j])
    if "14" in obj["days"]:
        return s
    if list(obj["days"].keys()) != [str(x) for x in range(1, 14)]:
        raise RuntimeError("Day 14 주입 실패: %s 일차 구성이 예상과 다릅니다: %s" % (label, list(obj["days"].keys())))
    obj["days"]["14"] = day_obj
    return s[:i] + json.dumps(obj, ensure_ascii=False) + s[j:]


def inject_day14_content(s):
    """Day 14 콘텐츠(EN 5단계 + JP N1)를 배포본에 주입한다(멱등). TH는 건드리지 않는다."""
    if "const HANMAL_LEVELS = " in s:
        return s
    doc = _load_day14()
    en = doc["en"]
    jp = doc["jp"]["N1"]
    if "const FLUENTIA_EN_STARTER" in s:
        i = s.index("const FLUENTIA_EN_LEVELS = ") + len("const FLUENTIA_EN_LEVELS = ")
        j = s.index(";\nconst FLUENTIA_EN_LEVEL_TO_LANG", i)
        lvobj = json.loads(s[i:j])
        if "14" not in lvobj["intermediate"]["days"]:
            if list(lvobj.keys()) != ["intermediate", "advanced"]:
                raise RuntimeError("Day 14 주입 실패: EN LEVELS 구성이 예상과 다릅니다: %s" % list(lvobj.keys()))
            if list(lvobj["intermediate"]["days"].keys()) != [str(x) for x in range(1, 14)]:
                raise RuntimeError("Day 14 주입 실패: EN LEVELS 일차 구성이 예상과 다릅니다: %s" % list(lvobj["intermediate"]["days"].keys()))
            lvobj["intermediate"]["days"]["14"] = en["levels"]["enm"]
            lvobj["advanced"]["days"]["14"] = en["levels"]["ena"]
            s = s[:i] + json.dumps(lvobj, ensure_ascii=False) + s[j:]
        s = _patch_en_json_level_v14(s, "const FLUENTIA_EN_INTRO = ", ";\nDATA.eni = FLUENTIA_EN_INTRO",
                                     en["levels"]["eni"], "EN INTRO")
        s = _patch_en_json_level_v14(s, "const FLUENTIA_EN_STARTER = ", ";\nDATA.enz = FLUENTIA_EN_STARTER",
                                     en["levels"]["enz"], "EN STARTER")
        es = s.index("\n  en: {")
        ee = s.index("\n  jp: {", es)
        s = _js_insert_day(s, es, ee, 14, en["levels"]["en"], "DATA.en")
        for lv in ("enz", "eni", "en", "enm", "ena"):
            s = _js_append_array_items(s, "DATA.%s.quizPool = " % lv, en["quizzes"][lv],
                                       "\"%s\"" % en["quizzes"][lv][0]["id"], "EN %s quizPool" % lv)
    if "\n  jp: {\n    ttsLang: 'ja-JP'," in s and "if (DATA.jp) delete DATA.jp;" not in s:
        es = s.index("\n  jp: {")
        ee = s.index("\n  }\n};\n", es)
        s = _js_insert_day(s, es, ee, 14, jp["day"], "DATA.jp")
        s = _js_append_array_items(s, "DATA.jp.quizPool = ", jp["quiz"],
                                   "\"%s\"" % jp["quiz"][0]["id"], "JP N1 quizPool")
    m = re.search(r"var DAY_TOPICS = (\{.*?\});", s)
    if m:
        dt = json.loads(m.group(1))
        changed = False
        for k, v in doc["topics"].items():
            if k in dt and v not in dt[k]:
                dt[k].append(v)
                changed = True
        if changed:
            s = s[:m.start(1)] + json.dumps(dt, ensure_ascii=False) + s[m.end(1):]
    return s


# ---- v54: 퀴즈 레벨 풀·유의어 보기·복습 맨 앞 정렬 (멱등) ----
_V54_REPS = [
    (
        r"""      if (!out[k]) out[k] = { pos: w.pos || '', cat: w.cat || '' };
      else { if (!out[k].pos && w.pos) out[k].pos = w.pos; if (!out[k].cat && w.cat) out[k].cat = w.cat; }""",
        r"""      if (!out[k]) out[k] = { pos: w.pos || '', cat: w.cat || '', level: w.level || '' };
      else { if (!out[k].pos && w.pos) out[k].pos = w.pos; if (!out[k].cat && w.cat) out[k].cat = w.cat; if (!out[k].level && w.level) out[k].level = w.level; }""",
        "dynBankMeta level",
    ),
    (
        r"""      const bm = bankMeta[dynNorm(w.w)] || {};
      const pos0 = w.pos || bm.pos || '';
      const cat0 = w.cat || bm.cat || '';
      const enriched = Object.assign({}, w, {
        level: w.level || dayLevel,
        pos: pos0,
        cat: cat0,
        _day: Number(dk) || 0
      });""",
        r"""      const bm = bankMeta[dynNorm(w.w)] || {};
      /* fluentia-v54-fixes: 해당 레벨 이하 단어만 동적 퀴즈 풀에 넣는다. 뱅크 급수가 있으면 그 급수를 따르고,
         뱅크에 없는 Day 1~10 단어는 최하위 급수(A2=왕초보·입문)에서 뺀다(deadline·brochure 같은 비즈니스 어휘 혼입 방지). */
      const capRank = { A2: 1, B1: 2, B2: 3, C1: 4, N5: 1, N4: 2, N3: 3, N2: 4, N1: 5 };
      const bLv = bm.level || '';
      if (bLv) {
        if (capRank[dayLevel] && (capRank[bLv] || 99) > capRank[dayLevel]) return;
      } else if (dayLevel === 'A2' && Number(dk) <= 10) {
        return;
      }
      const pos0 = w.pos || bm.pos || '';
      const cat0 = w.cat || bm.cat || '';
      const enriched = Object.assign({}, w, {
        level: bLv || dayLevel,
        pos: pos0,
        cat: cat0,
        _day: Number(dk) || 0
      });""",
        "dynWordPool 레벨 필터",
    ),
    (
        r"""    const bankLevels = { enz: ['A2'], eni: ['A2', 'B1'], en: ['B1', 'B2'], enm: ['B2', 'C1'], ena: ['C1'],
      n5: ['N5'], n4: ['N4'], n3: ['N3'], n2: ['N2'], n1: ['N1'], jp: ['N1'] }[lang];""",
        r"""    const bankLevels = { enz: ['A2'], eni: ['A2'], en: ['B1'], enm: ['B2'], ena: ['C1'],
      n5: ['N5'], n4: ['N4'], n3: ['N3'], n2: ['N2'], n1: ['N1'], jp: ['N1'] }[lang];""",
        "뱅크 급수 상한",
    ),
    (
        r"""function dynChoiceOverlaps(a, b) {
  a = dynNorm(a); b = dynNorm(b);
  if (!a || !b) return false;
  if (a === b) return true;
  return a.length >= 2 && b.length >= 2 && (a.indexOf(b) >= 0 || b.indexOf(a) >= 0);
}""",
        r"""function dynChoiceOverlaps(a, b) {
  a = dynNorm(a); b = dynNorm(b);
  if (!a || !b) return false;
  if (a === b) return true;
  return a.length >= 2 && b.length >= 2 && (a.indexOf(b) >= 0 || b.indexOf(a) >= 0);
}
/* fluentia-v54-fixes: 유의어(뜻의 핵심 단어가 같거나 겹치는 단어)는 오답 보기에서 뺀다. (예: exemption ↔ waiver '면제') */
function dynMeaningParts(m) {
  return String(m == null ? '' : m).toLowerCase()
    .split(/[,;·、\/]|\s+-\s+/)
    .map(s => s.replace(/\([^()]*\)/g, '').replace(/\s+/g, ' ').trim())
    .filter(Boolean);
}
function dynMeaningOverlap(a, b) {
  const ap = dynMeaningParts(a), bp = dynMeaningParts(b);
  if (!ap.length || !bp.length) return false;
  for (const x of ap) for (const y of bp) {
    if (!x || !y) continue;
    if (x === y) return true;
    const sx = x.replace(/\s+/g, ''), sy = y.replace(/\s+/g, '');
    if (sx.length >= 2 && sy.length >= 2 && (sx.indexOf(sy) >= 0 || sy.indexOf(sx) >= 0)) return true;
  }
  return false;
}""",
        "유의어 뜻 겹침 헬퍼",
    ),
    (
        r"""      if (dynNorm(cand.w) === dynNorm(word.w) || dynNorm(cand.m) === dynNorm(word.m)) continue;
      const text = type === 'w2m' ? String(cand.m) : String(cand.w);""",
        r"""      if (dynNorm(cand.w) === dynNorm(word.w) || dynNorm(cand.m) === dynNorm(word.m)) continue;
      if (dynMeaningOverlap(cand.m, word.m)) continue;
      const text = type === 'w2m' ? String(cand.m) : String(cand.w);""",
        "동적 퀴즈 유의어 제외",
    ),
    (
        r"""      if (dynNorm(cand.w) === dynNorm(word.w) || dynNorm(cand.m) === dynNorm(word.m)) return;
      const text = String(cand.m || '').trim();
      if (!text || seenChoice.has(dynNorm(text)) || dynChoiceOverlaps(text, answerText)) return;""",
        r"""      if (dynNorm(cand.w) === dynNorm(word.w) || dynNorm(cand.m) === dynNorm(word.m)) return;
      if (dynMeaningOverlap(cand.m, word.m)) return;
      const text = String(cand.m || '').trim();
      if (!text || seenChoice.has(dynNorm(text)) || dynChoiceOverlaps(text, answerText)) return;""",
        "다시 보기 퀴즈 유의어 제외",
    ),
    (
        r"""      if (i >= 0) { entry.count = (arr[i].count || 1) + 1; entry.firstDate = arr[i].firstDate || arr[i].date; arr.splice(i, 1); }
      arr.unshift(entry);
      save(nl, arr);
    }
    renderNote();
  };""",
        r"""      if (i >= 0) { entry.count = (arr[i].count || 1) + 1; entry.firstDate = arr[i].firstDate || arr[i].date; arr.splice(i, 1); }
      arr.unshift(entry);
      save(nl, arr);
      /* fluentia-v54-fixes: 퀴즈에서 틀린 단어는 '다시 보기'로 표시해 복습 탭 오늘 복습 목록 맨 앞에 오게 한다. */
      if (q.wordId && !TH) {
        try { if (typeof window.setState === 'function') window.setState(q.wordId, 'review'); } catch (e) {}
      }
    }
    renderNote();
  };""",
        "오답 단어 다시 보기 표시",
    ),
    (
        r"""    var snap = {
      entry: idx >= 0 ? JSON.parse(JSON.stringify(arr[idx])) : null,
      index: idx,
      wasWrong: false
    };
    if (trackWrong && typeof loadWrongQuizIds === 'function') {
      try { snap.wasWrong = loadWrongQuizIds(lang).indexOf(q.id) >= 0; } catch (e) {}
    }
    return snap;""",
        r"""    var snap = {
      entry: idx >= 0 ? JSON.parse(JSON.stringify(arr[idx])) : null,
      index: idx,
      wasWrong: false
    };
    if (trackWrong && typeof loadWrongQuizIds === 'function') {
      try { snap.wasWrong = loadWrongQuizIds(lang).indexOf(q.id) >= 0; } catch (e) {}
    }
    if (q && q.wordId) {
      try { snap.wordState = (typeof getState === 'function') ? getState(q.wordId) : null; } catch (e) { snap.wordState = null; }
    }
    return snap;""",
        "답 변경 스냅샷 단어 상태",
    ),
    (
        r"""    if (trackWrong && typeof recordQuizResult === 'function') {
      recordQuizResult(lang, q.id, !snap.wasWrong);
    }
    if (typeof window.wnRender === 'function') window.wnRender();
  }""",
        r"""    if (trackWrong && typeof recordQuizResult === 'function') {
      recordQuizResult(lang, q.id, !snap.wasWrong);
    }
    if (q && q.wordId && snap.wordState !== undefined && snap.wordState !== null && typeof window.setState === 'function') {
      try { if (getState(q.wordId) !== snap.wordState) window.setState(q.wordId, snap.wordState); } catch (e) {}
    }
    if (typeof window.wnRender === 'function') window.wnRender();
  }""",
        "답 취소 시 단어 상태 복원",
    ),
    (
        """function getReviewWordList(lang) {
  const out = [];
  Object.keys(DATA[lang].days).map(Number).sort((a, b) => a - b).forEach(dk => {
    DATA[lang].days[dk].words.forEach(w => {
      if (getState(w.id) === 'review') out.push({ ...w, fromReview: true, originDay: dk });
    });
  });
  return sortReviewNewest(out);
}""",
        """function getReviewWordList(lang) {
  const out = [];
  Object.keys(DATA[lang].days).map(Number).sort((a, b) => a - b).forEach(dk => {
    DATA[lang].days[dk].words.forEach(w => {
      if (getState(w.id) === 'review') out.push({ ...w, fromReview: true, originDay: dk });
    });
  });
  /* fluentia-v54-fixes: 퀴즈에서 틀려 '다시 보기'로 표시된 단어 도감(뱅크) 단어도 복습 목록에 포함한다. */
  try {
    const bl = (lang === 'jp' || /^n[1-5]$/.test(lang)) ? 'jp' : 'en';
    if (typeof BANK_VOCAB !== 'undefined') {
      (BANK_VOCAB[bl] || []).forEach((w, i) => {
        const id = 'bank_' + bl + '_' + i;
        if (w && w.w && w.m && getState(id) === 'review') out.push({ ...w, id: id, fromReview: true, originDay: 0, bank: true });
      });
    }
  } catch (e) {}
  return sortReviewNewest(out);
}""",
        "getReviewWordList 뱅크 단어 포함",
    ),
    (
        """  items.sort((a, b) => reviewTsOf(b.id) - reviewTsOf(a.id));
  const wrongQuiz = loadWrongQuizIds(curLang);""",
        """  /* fluentia-v54-fixes: 퀴즈에서 틀려 '다시 보기'가 된 단어 도감(뱅크) 단어도 오늘 복습 목록에 넣는다. */
  try {
    const bl = bankLangKey();
    if (typeof BANK_VOCAB !== 'undefined') {
      (BANK_VOCAB[bl] || []).forEach((w, i) => {
        const id = 'bank_' + bl + '_' + i;
        if (w && w.w && w.m && getState(id) === 'review') items.push({ id, t: w.w, s: w.m, lang: curLang, speak: w.w, word: true, day: 0 });
      });
    }
  } catch (e) {}
  items.sort((a, b) => reviewTsOf(b.id) - reviewTsOf(a.id));
  const wrongQuiz = loadWrongQuizIds(curLang);""",
        "복습 탭 뱅크 단어 목록",
    ),
]


def inject_v54_fixes(s):
    """v54: 동적 퀴즈 레벨 필터·유의어 보기 제외·퀴즈 오답 단어 복습 맨 앞 표시를 적용한다(멱등, TH 제외)."""
    if "fluentia-v54-fixes" in s:
        return s
    if '<html lang="th"' in s:
        return s
    for old, new, what in _V54_REPS:
        if s.count(old) != 1:
            raise RuntimeError("v54 수정 실패: %s 앵커 %d개" % (what, s.count(old)))
        s = s.replace(old, new, 1)
    return s


def inject_settings_extra(s):
    """음성 속도·자동재생·하루 목표 설정과 공지 작성자 표시 제거를 생성물에 적용한다(멱등)."""
    s = inject_theme_color(s)
    s = inject_wordbank(s)
    s = inject_wrongnote(s)
    s = inject_dynamic_quiz(s)
    s = inject_quiz_retry(s)
    s = inject_bank_toggle_fix(s)
    s = inject_wn_delete(s)
    s = inject_grammar_dict(s)
    s = inject_dict_merge(s)
    s = inject_label_fix(s)
    s = inject_bug_sweep(s)
    s = inject_quiz_explain_listen_v28(s)
    s = inject_quiz_explain_diff_v29(s)
    s = inject_quiz_explain_data_v31(s)
    s = inject_quiz_explain_v33(s)
    s = inject_day10_audio_clips(s)
    s = inject_day11_audio_clips(s)
    s = inject_day12_audio_clips(s)
    s = inject_day13_audio_clips(s)
    s = inject_day14_audio_clips(s)
    s = inject_v45_audio_clips(s)
    s = inject_quizfix_audio_clips(s)
    s = inject_day11_content(s)
    s = inject_day12_content(s)
    s = inject_day13_content(s)
    s = inject_day14_content(s)
    s = inject_auto_refresh(s)
    s = inject_day_rename(s)
    s = inject_version_status(s)
    s = fix_en_quiz_minor(s)
    s = s.replace('<p id="settingsVersion">', '<p id="settingsVersion" style="text-align:right">')  # 앱 버전 오른쪽 정렬
    s = s.replace("meta.textContent = n.date || '';",
                  "meta.textContent = n.date || '';")
    s = s.replace(" }", " }")
    s = s.replace("(라스·피스·뮤즈)", "(라스·피스·뮤즈)")
    # 옛 공지 필터(영어만 통합 앱에 허용)를 언어별 공지를 모두 보여 주는 필터로 바꾼다(멱등).
    s = s.replace("return n && (!n.audience || n.audience === 'all' || n.audience === APP_KEY || (n.audience === 'en' && APP_KEY === 'all'));",
                  "return n && (!n.audience || n.audience === 'all' || APP_KEY === 'all' || n.audience === APP_KEY);")
    s = s.replace("return n && (!n.audience || n.audience === 'all' || n.audience === NOTICE_APP_KEY || (n.audience === 'en' && NOTICE_APP_KEY === 'all'));",
                  "return n && (!n.audience || n.audience === 'all' || NOTICE_APP_KEY === 'all' || n.audience === NOTICE_APP_KEY);")
    s = s.replace("fluentia_jp_level|fluentia_en_level|fluentia_today_count|fluentia_daily_goal)",
                  "fluentia_jp_level|fluentia_en_level|fluentia_today_count|fluentia_daily_goal)")
    # 공지 정렬: pinned 공지(영어 단계 분류 기준)를 맨 위 고정, 나머지는 최신순 (멱등)
    old_notice_sort = ".sort(function (a, b) { return String(b.date || '').localeCompare(String(a.date || '')); });"
    if old_notice_sort in s:
        s = s.replace(old_notice_sort,
                      ".sort(function (a, b) {\n"
                      "        var pa = (a && a.pinned) ? 1 : 0, pb = (b && b.pinned) ? 1 : 0;\n"
                      "        if (pa !== pb) return pb - pa;\n"
                      "        return String(b.date || '').localeCompare(String(a.date || ''));\n"
                      "      });")
    s = inject_notice_tabs(s)
    if "settingsExtraSec" in s:
        return inject_v54_fixes(inject_notice_close(inject_th_settings(s)))
    anchor = '      <div class="settings-sec">\n        <h3>학습 기록</h3>'
    if anchor not in s:
        raise RuntimeError("설정 추가 주입 실패: 학습 기록 섹션을 찾지 못했습니다")
    s = s.replace(anchor, SETTINGS_EXTRA_HTML + anchor, 1)
    s = _sub_once(r"</body>", lambda m: SETTINGS_EXTRA_JS + "</body>", s, "설정 추가 JS")
    return inject_v54_fixes(inject_notice_close(inject_th_settings(s)))


_NOTICE_TABS_CSS = """  .notice-tabs { display: flex; gap: 6px; margin-bottom: 8px; }
  .notice-tab { flex: 1 1 0; min-height: 38px; padding: 0 12px; border-radius: 10px; border: 1.5px solid var(--line);
    background: var(--surface); color: var(--ink-muted); font-family: inherit; font-size: 13px; font-weight: 800; cursor: pointer; }
  .notice-tab.active { border-color: var(--accent); background: var(--accent-soft); color: var(--accent); }
  /* fluentia-notice-accordion-v1: 업데이트 탭은 제목 링크를 눌러 본문을 펼친다 */
  .notice-item.collapsed .notice-body { display: none; }
  .notice-title.notice-toggle { display: block; width: 100%; margin: 2px 0 0; padding: 0; border: 0; background: none;
    text-align: left; font: inherit; font-size: 14.5px; font-weight: 800; color: var(--accent); text-decoration: underline;
    text-underline-offset: 2px; cursor: pointer; }
  .notice-item.open .notice-title.notice-toggle { margin-bottom: 4px; }
"""
_NOTICE_TABS_HTML = ('        <div class="notice-tabs" role="tablist" aria-label="공지 분류">\n'
                     '          <button type="button" class="notice-tab active" role="tab" aria-selected="true" data-notice-cat="guide">안내</button>\n'
                     '          <button type="button" class="notice-tab" role="tab" aria-selected="false" data-notice-cat="update">업데이트</button>\n'
                     '        </div>\n'
                     '        <div id="noticeList"><p>공지사항을 불러오는 중이에요…</p></div>')
_NOTICE_TABS_JS = """  var noticeCat = 'guide';
  var noticeAll = [];
  var noticeTabBtns = Array.prototype.slice.call(document.querySelectorAll('[data-notice-cat]'));
  function noticeCatOf(n) { return (n && n.category === 'update') ? 'update' : 'guide'; }
  function paintNoticeTabs() {
    noticeTabBtns.forEach(function (b) {
      var on = b.getAttribute('data-notice-cat') === noticeCat;
      b.classList.toggle('active', on);
      b.setAttribute('aria-selected', on ? 'true' : 'false');
    });
  }
  /* fluentia-notice-accordion-v1: 업데이트 탭은 날짜 + 제목 링크만 접어 보여 주고, 제목을 누르면 본문이 펼쳐진다. 안내 탭은 그대로 펼쳐 둔다. */
  function renderNoticeList() {
    var box = document.getElementById('noticeList');
    if (!box) return;
    var list = noticeAll.filter(function (n) { return noticeCatOf(n) === noticeCat; });
    box.textContent = '';
    if (!list.length) {
      var empty = document.createElement('p');
      empty.textContent = noticeCat === 'update' ? '아직 업데이트 소식이 없어요.' : '아직 안내가 없어요.';
      box.appendChild(empty);
      return;
    }
    list.forEach(function (n) {
      var item = document.createElement('article');
      item.className = 'notice-item';
      var meta = document.createElement('div');
      meta.className = 'notice-meta';
      meta.textContent = n.date || '';
      var body = document.createElement('p');
      body.className = 'notice-body';
      body.textContent = n.body || '';
      if (noticeCat === 'update') {
        item.className += ' collapsed';
        var toggle = document.createElement('button');
        toggle.type = 'button';
        toggle.className = 'notice-title notice-toggle';
        toggle.setAttribute('aria-expanded', 'false');
        toggle.textContent = n.title || '';
        toggle.addEventListener('click', function () {
          var open = !item.classList.contains('open');
          item.classList.toggle('open', open);
          item.classList.toggle('collapsed', !open);
          toggle.setAttribute('aria-expanded', open ? 'true' : 'false');
        });
        item.appendChild(meta); item.appendChild(toggle); item.appendChild(body);
      } else {
        var title = document.createElement('div');
        title.className = 'notice-title';
        title.textContent = n.title || '';
        item.appendChild(meta); item.appendChild(title); item.appendChild(body);
      }
      box.appendChild(item);
    });
  }
  noticeTabBtns.forEach(function (b) {
    b.addEventListener('click', function () {
      noticeCat = b.getAttribute('data-notice-cat') === 'update' ? 'update' : 'guide';
      paintNoticeTabs();
      renderNoticeList();
    });
  });
  function renderNotices(list) {
    noticeAll = list || [];
    var hasGuide = noticeAll.some(function (n) { return noticeCatOf(n) === 'guide'; });
    var hasUpdate = noticeAll.some(function (n) { return noticeCatOf(n) === 'update'; });
    if (noticeCat === 'guide' && !hasGuide && hasUpdate) noticeCat = 'update';
    else if (noticeCat === 'update' && !hasUpdate && hasGuide) noticeCat = 'guide';
    paintNoticeTabs();
    renderNoticeList();
  }
  function pickNotices(data) {
    var seenNotice = {};
    return (data && Array.isArray(data.notices) ? data.notices : [])
      .filter(function (n) { return n && (!n.audience || n.audience === 'all' || APP_KEY === 'all' || n.audience === APP_KEY); })
      .sort(function (a, b) {
        var pa = (a && a.pinned) ? 1 : 0, pb = (b && b.pinned) ? 1 : 0;
        if (pa !== pb) return pb - pa;
        return String(b.date || '').localeCompare(String(a.date || ''));
      })
      /* v45: 통합 앱(/all/)에서 영어·일본어 공지가 같은 제목·본문으로 두 번 보이던 중복 제거 */
      .filter(function (n) {
        var k = [n.category || 'guide', n.date || '', n.title || '', n.body || ''].join('\u0001');
        if (seenNotice[k]) return false;
        seenNotice[k] = true;
        return true;
      });
  }
  function inlineNotices() { return pickNotices({ notices: INLINE_NOTICES }); }
  function loadNotices() {
    var box = document.getElementById('noticeList');
    if (box) box.textContent = '공지사항을 불러오는 중이에요…';
    if (!NOTICES_URL || NOTICES_URL.indexOf('__') === 0) { renderNotices(inlineNotices()); return; }
    fetch(NOTICES_URL + '?t=' + Date.now(), { cache: 'no-store' })
      .then(function (r) { if (!r.ok) throw new Error(r.status); return r.json(); })
      .then(function (data) { renderNotices(pickNotices(data)); })
      .catch(function () {
        var fallback = inlineNotices();
        if (fallback.length) { renderNotices(fallback); return; }
        if (box) box.textContent = '공지사항을 불러오지 못했어요. 네트워크를 확인해 주세요.';
        noticesLoaded = false;
      });
  }
"""


def inject_notice_tabs(s):
    """공지사항 [안내]/[업데이트] 2탭 UI(멱등).

    notices.json 의 category("guide"/"update", 없으면 guide)로 나눠 보여 준다.
    JP 처럼 안내가 없으면 자동으로 업데이트 탭을 고른다.
    """
    if 'data-notice-cat="guide"' in s:
        return s
    anchor = "  .notice-body { margin: 0; font-size: 13.5px; line-height: 1.55; white-space: pre-wrap; word-break: break-word; }\n"
    if '.notice-tabs {' not in s and anchor in s:
        s = s.replace(anchor, anchor + _NOTICE_TABS_CSS, 1)
    old_div = '        <div id="noticeList"><p>공지사항을 불러오는 중이에요…</p></div>'
    if old_div in s:
        s = s.replace(old_div, _NOTICE_TABS_HTML, 1)
    a = s.find("  function renderNotices(list) {")
    b = s.find("\n  var FONT_KEY = 'fluentia_font_size';", a) if a >= 0 else -1
    if a >= 0 and b > a:
        s = s[:a] + _NOTICE_TABS_JS + s[b:]
    return s

def inject_settings(s, app_key, notices_url):
    """설정창(테마 이동+글자 크기+기록 초기화+버전)과 공지 목록을 생성물에 주입한다.

    기존 테마 <details id="themeSettings"> 블록은 ID 그대로 설정창 안으로 옮기므로
    기존 테마 JS 는 무수정으로 동작한다.
    원본 mini-apps/lang-study/index.html 에 이미 설정창이 있으면(역반영) 대상별
    공지 URL·앱 키 자리표시자만 치환하고, 없는 템플릿(hanmal_template.html)에는 통째로 주입한다.
    """
    if 'id="settingsOverlay"' in s:
        # 공지 작성 안내 문구는 표시하지 않는다(원본에 남아 있어도 제거).
        s = re.sub(r' *<p style="margin-top:8px">[^<]*운영자[^<]*</p>\n', '', s)
        s = _sub_once(re.escape("'__NOTICES_URL__'"),
                      lambda m: "'" + notices_url + "'", s, "공지 URL")
        s = _sub_once(re.escape("'__APP_KEY__'"),
                      lambda m: "'%s'" % app_key, s, "앱 키")
        return inject_settings_extra(s)
    s = _sub_once(r"</style>", lambda m: SETTINGS_CSS + "</style>", s, "설정창 CSS")
    s = _sub_once(
        r'(<div class="brand">\s*<h1>[^<]*</h1>(?:\s*<p>[^<]*</p>)?\s*</div>)',
        lambda m: m.group(1) + '\n    <button type="button" class="settings-btn" id="settingsBtn"'
                               ' aria-label="설정 열기" aria-haspopup="dialog">⚙️</button>',
        s, "설정 버튼")
    m = re.search(r'  <details class="theme-settings" id="themeSettings">.*?\n  </details>\n', s, re.S)
    if not m:
        raise RuntimeError("설정창 주입 실패: themeSettings 블록을 찾지 못했습니다")
    overlay = (
        '  <div class="settings-overlay hidden" id="settingsOverlay">\n'
        '    <div class="settings-sheet" role="dialog" aria-modal="true" aria-labelledby="settingsTitle">\n'
        '      <div class="settings-head">\n'
        '        <h2 id="settingsTitle">⚙️ 설정</h2>\n'
        '        <button type="button" class="settings-close" id="settingsCloseBtn" aria-label="설정 닫기">×</button>\n'
        '      </div>\n'
        '      <div class="settings-sec">\n'
        '        <h3>📢 공지사항</h3>\n'
        '        <div class="notice-tabs" role="tablist" aria-label="공지 분류">\n'
        '          <button type="button" class="notice-tab active" role="tab" aria-selected="true" data-notice-cat="guide">안내</button>\n'
        '          <button type="button" class="notice-tab" role="tab" aria-selected="false" data-notice-cat="update">업데이트</button>\n'
        '        </div>\n'
        '        <div id="noticeList"><p>공지사항을 불러오는 중이에요…</p></div>\n'
        '      </div>\n'
        '      <div class="settings-sec">\n'
        + m.group(0) +
        '      </div>\n'
        '      <div class="settings-sec">\n'
        '        <h3>글자 크기</h3>\n'
        '        <div class="settings-row" role="group" aria-label="글자 크기 선택">\n'
        '          <button type="button" class="settings-opt" data-font-size="normal" aria-pressed="false">보통</button>\n'
        '          <button type="button" class="settings-opt" data-font-size="large" aria-pressed="false">크게</button>\n'
        '        </div>\n'
        '      </div>\n'
        '      <div class="settings-sec">\n'
        '        <h3>학습 기록</h3>\n'
        '        <p>이 기기에 저장된 진도·퀴즈·즐겨찾기를 지웁니다. 테마와 글자 크기는 유지돼요.</p>\n'
        '        <div class="settings-row" style="margin-top:8px">\n'
        '          <button type="button" class="settings-danger" id="settingsResetBtn">학습 기록 초기화</button>\n'
        '        </div>\n'
        '      </div>\n'
        '      <div class="settings-sec">\n'
        '        <p id="settingsVersion" style="text-align:right"></p>\n'
        '      </div>\n'
        '    </div>\n'
        '  </div>\n'
    )
    s = s[:m.start()] + overlay + s[m.end():]
    js = SETTINGS_JS.replace("__NOTICES_URL__", notices_url).replace("__APP_KEY__", app_key)
    s = _sub_once(r"</body>\s*</html>\s*$", lambda _m: js + "</body>\n</html>\n", s, "설정창 JS")
    return inject_settings_extra(s)


# ---- 🔔 매일 학습 알림 설정 (fluentia-push-reminder-v1) ------------------------------------
# 영어·일본어·통합 웹앱과 APK(apk-src/fluentia)에만 넣는다. 기본값은 꺼짐(false) · 20:00.
# APK(WebView)에서는 window.FluentiaNative 브리지로 네이티브 알림을 예약하고,
# 일반 브라우저에서는 localStorage 에만 보관하며 안내 문구를 보여 준다. (색: 파란색 #2563EB 통일)
REMINDER_CSS = """<style>
  /* 🔔 매일 학습 알림 설정 — 영어·일본어 모두 파란색 #2563EB */
  .top-bar .brand { min-width: 0; }
  .top-actions { display: flex; align-items: center; gap: 6px; flex: 0 0 auto; }
  .reminder-btn {
    flex: 0 0 auto; height: 40px; padding: 0 10px; border-radius: 999px;
    border: 1.5px solid var(--line); background: var(--surface); color: var(--ink);
    font-family: inherit; font-size: 12px; font-weight: 800; letter-spacing: -0.2px;
    white-space: nowrap; cursor: pointer; display: inline-flex; align-items: center; justify-content: center; gap: 3px;
  }
  .reminder-btn:active { background: var(--surface-sub); }
  .reminder-btn:focus-visible { outline: none; border-color: #2563EB; box-shadow: 0 0 0 3px rgba(37, 99, 235, .22); }
  .reminder-overlay { position: fixed; inset: 0; z-index: 10001; background: rgba(0, 0, 0, .45);
    display: flex; align-items: flex-end; justify-content: center; }
  .reminder-overlay.hidden { display: none; }
  .reminder-overlay [hidden] { display: none !important; }
  .reminder-sheet { width: 100%; max-width: 560px; max-height: 88vh; overflow-y: auto;
    background: var(--surface); color: var(--ink); border-radius: 20px 20px 0 0;
    padding: 18px 18px calc(18px + env(safe-area-inset-bottom)); }
  @media (min-width: 620px) { .reminder-overlay { align-items: center; } .reminder-sheet { border-radius: 20px; } }
  .reminder-head { display: flex; align-items: center; justify-content: space-between; margin-bottom: 4px; }
  .reminder-head h2 { margin: 0; font-size: 19px; font-weight: 800; }
  .reminder-close { width: 40px; height: 40px; border: none; border-radius: 999px; background: var(--surface-sub);
    color: var(--ink); font-size: 20px; font-weight: 800; cursor: pointer; }
  .reminder-sec { padding: 12px 0; border-top: 1px solid var(--line); }
  .reminder-toggle-row { display: flex; align-items: center; justify-content: space-between; gap: 12px;
    font-size: 15px; font-weight: 800; cursor: pointer; min-height: 44px; }
  .reminder-switch { -webkit-appearance: none; appearance: none; flex: 0 0 auto; position: relative;
    width: 52px; height: 30px; margin: 0; border-radius: 999px; border: 1.5px solid var(--line);
    background: var(--surface-sub); cursor: pointer; transition: background .15s ease, border-color .15s ease; }
  .reminder-switch::after { content: ""; position: absolute; top: 50%; left: 3px; width: 22px; height: 22px;
    border-radius: 50%; background: #FFFFFF; box-shadow: 0 1px 3px rgba(0, 0, 0, .25);
    transform: translateY(-50%); transition: transform .15s ease; }
  .reminder-switch:checked { background: #2563EB; border-color: #2563EB; }
  .reminder-switch:checked::after { transform: translate(21px, -50%); }
  .reminder-switch:focus-visible { outline: none; box-shadow: 0 0 0 3px rgba(37, 99, 235, .25); }
  .reminder-desc { margin: 2px 0 0; font-size: 12.5px; color: var(--ink-muted); }
  .reminder-label { display: block; margin-bottom: 8px; font-size: 14px; font-weight: 800; }
  .reminder-time { width: 100%; height: 44px; padding: 0 12px; border-radius: 12px; border: 1.5px solid var(--line);
    background: var(--surface); color: var(--ink); font-family: inherit; font-size: 15px; font-weight: 700; }
  .reminder-time:focus { outline: none; border-color: #2563EB; box-shadow: 0 0 0 3px rgba(37, 99, 235, .22); }
  .reminder-test-btn, .reminder-perm-btn { width: 100%; min-height: 44px; padding: 0 14px; border-radius: 12px;
    border: 1.5px solid var(--line); background: var(--surface); color: var(--ink);
    font-family: inherit; font-size: 14px; font-weight: 800; cursor: pointer; }
  .reminder-perm { margin: 0 0 8px; font-size: 12.5px; line-height: 1.5; color: #B45309; font-weight: 700; }
  .reminder-web-note { margin: 12px 0 0; padding: 10px 12px; border-radius: 12px; background: var(--surface-sub);
    font-size: 12.5px; line-height: 1.45; color: var(--ink-muted); word-break: keep-all; }
  /* v58: 📌 상단바 고정 알림 — 켰을 때 상단 알림창에 보일 모습 미리보기 */
  .reminder-sticky-preview { margin: 8px 0 0; padding: 9px 12px; border-radius: 12px; background: var(--surface-sub);
    border-left: 3px solid #2563EB; }
  .reminder-sticky-preview .rsp-title { font-size: 12.5px; font-weight: 800; color: var(--ink); line-height: 1.35; }
  .reminder-sticky-preview .rsp-body { margin-top: 1px; font-size: 11.5px; font-weight: 600; color: var(--ink-muted); line-height: 1.35; }
  .reminder-save-btn { width: 100%; min-height: 48px; margin-top: 14px; border: none; border-radius: 13px;
    background: #2563EB; color: #FFFFFF; font-family: inherit; font-size: 15.5px; font-weight: 800; cursor: pointer; }
  .reminder-save-btn:active { filter: brightness(0.94); }
  .reminder-save-btn:focus-visible { outline: none; box-shadow: 0 0 0 3px rgba(37, 99, 235, .3); }
  .reminder-status { min-height: 18px; margin: 10px 0 0; font-size: 12.5px; font-weight: 700; color: var(--ink-muted); text-align: center; }
</style>
"""

REMINDER_HTML = """  <div class="reminder-overlay hidden" id="reminderOverlay">
    <div class="reminder-sheet" role="dialog" aria-modal="true" aria-labelledby="reminderTitle">
      <div class="reminder-head">
        <h2 id="reminderTitle">🔔 학습 알림</h2>
        <button type="button" class="reminder-close" id="reminderCloseBtn" aria-label="알림 설정 닫기">×</button>
      </div>
      <div class="reminder-sec">
        <label class="reminder-toggle-row" for="reminderEnabled">
          <span>매일 학습 알림</span>
          <input type="checkbox" class="reminder-switch" id="reminderEnabled" aria-label="매일 학습 알림 켜기">
        </label>
        <p class="reminder-desc">켜면 매일 정한 시간에 학습 알림을 보내요.</p>
      </div>
      <div class="reminder-sec">
        <label class="reminder-label" for="reminderTime">알림 시간</label>
        <input type="time" class="reminder-time" id="reminderTime" value="20:00">
      </div>
      <div class="reminder-sec">
        <label class="reminder-toggle-row" for="stickyNotifEnabled">
          <span>📌 상단바 고정 알림</span>
          <input type="checkbox" class="reminder-switch" id="stickyNotifEnabled" aria-label="상단바 고정 알림 켜기">
        </label>
        <p class="reminder-desc">켜면 폰 상단 알림창에 지금 배우는 레벨과 Day를 계속 띄워 둬요. 알림의 끄기 버튼으로 바로 끌 수 있어요.</p>
        <div class="reminder-sticky-preview" id="stickyNotifPreview" aria-hidden="true">
          <div class="rsp-title" id="stickyPreviewTitle">Fluentia · Day 01</div>
          <div class="rsp-body" id="stickyPreviewBody">탭해서 이어서 학습하기</div>
        </div>
      </div>
      <div class="reminder-sec" id="reminderNativeSec" hidden>
        <button type="button" class="reminder-test-btn" id="reminderTestBtn">테스트 알림 보내기</button>
        <div id="reminderPermBox" hidden style="margin-top:10px">
          <p class="reminder-perm" id="reminderPermMsg">알림 권한이 꺼져 있어요. 폰 설정에서 이 앱의 알림을 허용해 주세요.</p>
          <button type="button" class="reminder-perm-btn" id="reminderOpenSettingsBtn">앱 알림 설정 열기</button>
        </div>
      </div>
      <p class="reminder-web-note" id="reminderWebNote">매일 푸시 알림과 상단바 고정 알림은 안드로이드 앱(APK)에서 작동해요.</p>
      <button type="button" class="reminder-save-btn" id="reminderSaveBtn">저장</button>
      <p class="reminder-status" id="reminderStatus" role="status" aria-live="polite"></p>
    </div>
  </div>
"""

REMINDER_JS = r"""<script>
/* ---- 🔔 매일 학습 알림 설정 (fluentia-push-reminder-v1) ----
   - 기본값: 꺼짐(false), 시간 20:00
   - Android APK(WebView): window.FluentiaNative 브리지로 네이티브 알림 예약을 제어한다.
   - 일반 웹 브라우저: 설정값만 localStorage 에 보관하고 안내 문구를 보여 준다. ---- */
(function () {
  var STORAGE_ENABLED = 'fluentia_reminder_enabled';
  var STORAGE_TIME = 'fluentia_reminder_time';
  var STORAGE_STICKY = 'fluentia_sticky_notif_enabled';
  var DEFAULT_TIME = '20:00';
  var overlay = document.getElementById('reminderOverlay');
  var openBtn = document.getElementById('reminderBtn');
  var closeBtn = document.getElementById('reminderCloseBtn');
  if (!overlay || !openBtn) return;
  var toggle = document.getElementById('reminderEnabled');
  var timeInput = document.getElementById('reminderTime');
  var saveBtn = document.getElementById('reminderSaveBtn');
  var statusEl = document.getElementById('reminderStatus');
  var nativeSec = document.getElementById('reminderNativeSec');
  var webNote = document.getElementById('reminderWebNote');
  var testBtn = document.getElementById('reminderTestBtn');
  var permBox = document.getElementById('reminderPermBox');
  var openSettingsBtn = document.getElementById('reminderOpenSettingsBtn');
  var stickyToggle = document.getElementById('stickyNotifEnabled');
  var stickyPreviewTitle = document.getElementById('stickyPreviewTitle');
  var stickyPreviewBody = document.getElementById('stickyPreviewBody');
  var lastFocus = null;

  function nativeAvailable() {
    try {
      return !!(window.FluentiaNative && typeof window.FluentiaNative.isNativeApp === 'function' && window.FluentiaNative.isNativeApp());
    } catch (e) { return false; }
  }
  /* 4.2+ APK 에만 있는 상단바 고정 알림 브리지 */
  function stickyNativeAvailable() {
    try {
      return nativeAvailable()
        && typeof window.FluentiaNative.enableStickyNotification === 'function'
        && typeof window.FluentiaNative.disableStickyNotification === 'function'
        && typeof window.FluentiaNative.updateStickyNotification === 'function';
    } catch (e) { return false; }
  }
  function lsGet(k) { try { return localStorage.getItem(k); } catch (e) { return null; } }
  function lsSet(k, v) { try { localStorage.setItem(k, v); } catch (e) {} }
  function parseTime(v) {
    var m = /^(\d{1,2}):(\d{2})$/.exec(String(v || ''));
    if (!m) return null;
    var h = parseInt(m[1], 10), mi = parseInt(m[2], 10);
    if (h < 0 || h > 23 || mi < 0 || mi > 59) return null;
    return { hour: h, minute: mi };
  }
  function pad2(n) { return (n < 10 ? '0' : '') + n; }
  function getLocalState() {
    var t = parseTime(lsGet(STORAGE_TIME)) || parseTime(DEFAULT_TIME);
    return { enabled: lsGet(STORAGE_ENABLED) === '1', hour: t.hour, minute: t.minute, sticky: lsGet(STORAGE_STICKY) === '1' };
  }
  function setStatus(msg) { if (statusEl) statusEl.textContent = msg || ''; }
  function applyState(st) {
    if (!st) return;
    var h = (typeof st.hour === 'number') ? st.hour : 20;
    var mi = (typeof st.minute === 'number') ? st.minute : 0;
    toggle.checked = !!st.enabled;
    timeInput.value = pad2(h) + ':' + pad2(mi);
    if (stickyToggle) stickyToggle.checked = !!st.sticky;
  }
  function applyNativeUi(st) {
    var isNative = nativeAvailable();
    if (nativeSec) nativeSec.hidden = !isNative;
    if (webNote) webNote.hidden = isNative && stickyNativeAvailable();
    var denied = isNative && st && st.permission === false;
    if (permBox) permBox.hidden = !denied;
  }
  /* 현재 선택한 언어·레벨·Day 를 상단바 고정 알림 문구로 만든다. 예) Fluentia JP · Day 13 / N2 · 탭해서 이어서 학습하기 */
  function levelLabelOf(lang) {
    var jpMap = (typeof FLUENTIA_JP_LANG_TO_LEVEL !== 'undefined' && FLUENTIA_JP_LANG_TO_LEVEL) || { n5: 'N5', n4: 'N4', n3: 'N3', n2: 'N2', jp: 'N1' };
    var enMap = (typeof FLUENTIA_EN_LANG_TO_LEVEL !== 'undefined' && FLUENTIA_EN_LANG_TO_LEVEL) || { enz: 'starter', eni: 'intro', en: 'beginner', enm: 'intermediate', ena: 'advanced' };
    var enNames = { starter: '왕초보', intro: '입문', beginner: '초급', intermediate: '중급', advanced: '고급' };
    if (jpMap[lang]) return jpMap[lang];
    if (enMap[lang]) return enNames[enMap[lang]] || '';
    return '';
  }
  function isMultiLangApp() {
    var sw = document.querySelector('.lang-switch');
    if (!sw) return true;
    return !(sw.classList.contains('hidden') || sw.getAttribute('aria-hidden') === 'true');
  }
  function stickyInfo() {
    var lang = 'en', day = 1;
    try { if (typeof curLang !== 'undefined' && curLang) lang = curLang; } catch (e) {}
    try { if (typeof curDay !== 'undefined' && curDay) day = Number(curDay) || 1; } catch (e) {}
    var lv = levelLabelOf(lang);
    var en = (typeof isEnLang === 'function') ? isEnLang(lang) : !(lang === 'jp' || /^n[1-5]$/.test(String(lang)));
    if (isMultiLangApp() && lv) lv = (en ? '영어 ' : '일본어 ') + lv;
    return { level: lv, day: day };
  }
  function appLabel() {
    var t = String(document.title || '').replace(/\s+/g, ' ').trim();
    return t || 'Fluentia';
  }
  function updateStickyPreview() {
    var info = stickyInfo();
    if (stickyPreviewTitle) stickyPreviewTitle.textContent = appLabel() + ' · Day ' + info.day;
    if (stickyPreviewBody) stickyPreviewBody.textContent = (info.level ? info.level + ' · ' : '') + '탭해서 이어서 학습하기';
  }
  var lastStickySig = '';
  function syncSticky(force) {
    if (!stickyNativeAvailable()) return;
    var info = stickyInfo();
    var sig = info.level + '|' + info.day;
    if (!force && sig === lastStickySig) return;
    lastStickySig = sig;
    try { window.FluentiaNative.updateStickyNotification(String(info.level || ''), Number(info.day) || 1); } catch (e) {}
  }
  function readNativeState() {
    try {
      var raw = window.FluentiaNative.getReminderState();
      var st = (typeof raw === 'string') ? JSON.parse(raw) : raw;
      if (st) applyState(st);
      applyNativeUi(st);
      return st;
    } catch (e) { return null; }
  }
  function loadIntoForm() {
    if (nativeAvailable()) {
      var st = readNativeState();
      if (st) return;
    }
    applyState(getLocalState());
    applyNativeUi(null);
  }
  function open() {
    lastFocus = document.activeElement;
    setStatus('');
    loadIntoForm();
    updateStickyPreview();
    syncSticky(true);
    overlay.classList.remove('hidden');
    if (closeBtn) closeBtn.focus();
  }
  function close() {
    overlay.classList.add('hidden');
    if (lastFocus && lastFocus.focus) lastFocus.focus();
  }
  openBtn.addEventListener('click', open);
  if (closeBtn) closeBtn.addEventListener('click', close);
  overlay.addEventListener('click', function (e) { if (e.target === overlay) close(); });
  document.addEventListener('keydown', function (e) {
    if (e.key === 'Escape' && !overlay.classList.contains('hidden')) close();
  });

  /* 네이티브(앱)에서 권한 요청 결과·상태 변경을 돌려줄 때 호출된다. */
  window.onFluentiaReminderState = function (json) {
    var st = json;
    if (typeof st === 'string') { try { st = JSON.parse(st); } catch (e) { return; } }
    if (!st) return;
    applyState(st);
    if (st.hour != null) lsSet(STORAGE_TIME, pad2(st.hour) + ':' + pad2(st.minute || 0));
    lsSet(STORAGE_ENABLED, st.enabled ? '1' : '0');
    if (typeof st.sticky === 'boolean') lsSet(STORAGE_STICKY, st.sticky ? '1' : '0');
    applyNativeUi(st);
    updateStickyPreview();
    if (st.permission === false && st.enabled === false) {
      setStatus('알림 권한이 필요해요. 폰 설정에서 이 앱의 알림을 허용해 주세요.');
    } else if (st.enabled && st.sticky) {
      setStatus('매일 ' + pad2(st.hour) + ':' + pad2(st.minute || 0) + ' 알림과 상단바 고정 알림을 켜 두었어요.');
    } else if (st.enabled) {
      setStatus('매일 ' + pad2(st.hour) + ':' + pad2(st.minute || 0) + '에 알림을 보내도록 저장했어요.');
    } else if (st.sticky) {
      setStatus('상단바 고정 알림을 켜 두었어요.');
    } else {
      setStatus('알림을 꺼 두었어요.');
    }
  };

  /* 📌 상단바 고정 알림 스위치 — 켜면 바로 고정 알림 표시(권한 없으면 요청), 끄면 즉시 취소 */
  if (stickyToggle) stickyToggle.addEventListener('change', function () {
    var on = !!stickyToggle.checked;
    lsSet(STORAGE_STICKY, on ? '1' : '0');
    updateStickyPreview();
    if (!stickyNativeAvailable()) {
      setStatus(on ? (nativeAvailable()
        ? '상단바 고정 알림은 최신 앱(4.2 이상)에서 작동해요.'
        : '상단바 고정 알림은 안드로이드 앱(APK)에서 작동해요.')
        : '상단바 고정 알림을 꺼 두었어요.');
      return;
    }
    var info = stickyInfo();
    if (on) {
      var ok = false;
      try { ok = window.FluentiaNative.enableStickyNotification(String(info.level || ''), Number(info.day) || 1); } catch (e) {}
      setStatus(ok ? '상단바 고정 알림을 켰어요.' : '알림 권한을 허용하면 상단바 고정 알림이 켜져요.');
    } else {
      try { window.FluentiaNative.disableStickyNotification(); } catch (e) {}
      setStatus('상단바 고정 알림을 껐어요.');
    }
  });

  saveBtn.addEventListener('click', function () {
    var t = parseTime(timeInput.value) || parseTime(DEFAULT_TIME);
    var enabled = !!toggle.checked;
    var timeStr = pad2(t.hour) + ':' + pad2(t.minute);
    timeInput.value = timeStr;
    lsSet(STORAGE_TIME, timeStr);
    lsSet(STORAGE_ENABLED, enabled ? '1' : '0');
    if (nativeAvailable()) {
      try {
        window.FluentiaNative.setReminder(enabled, t.hour, t.minute);
        setStatus('저장 중…');
        return;
      } catch (e) {}
    }
    setStatus('저장했어요. ' + (enabled ? '매일 ' + timeStr + '에 알려 드릴게요.' : '알림은 꺼져 있어요.'));
  });

  if (testBtn) testBtn.addEventListener('click', function () {
    if (!nativeAvailable()) return;
    try { window.FluentiaNative.sendTestNotification(); setStatus('테스트 알림을 보냈어요.'); } catch (e) {}
  });
  if (openSettingsBtn) openSettingsBtn.addEventListener('click', function () {
    if (!nativeAvailable()) return;
    try { window.FluentiaNative.openAppNotificationSettings(); } catch (e) {}
  });
  /* 레벨·Day 가 바뀌면(1초마다 확인해 달라졌을 때만) 상단바 고정 알림 내용을 갱신한다. */
  updateStickyPreview();
  if (stickyNativeAvailable()) {
    setTimeout(function () { syncSticky(true); }, 800);
    setInterval(function () { syncSticky(false); }, 1000);
  }
})();
</script>
"""


def inject_reminder(s):
    """🔔 매일 학습 알림 on/off·시간 설정 버튼과 모달·JS 를 생성물에 주입한다(멱등).

    영어·일본어·통합 웹앱(docs/en, jp, all, *-ios)과 apk-src/fluentia 에만 쓴다.
    기존 상단 설정(⚙️) 버튼 왼쪽에 🔔 알림 버튼을 넣고, 별도 바텀시트를 쓴다.
    """
    if 'id="reminderOverlay"' in s:
        return s
    # 1) CSS — </head> 앞에 style 블록으로 넣는다.
    s = _sub_once(r"</head>", lambda m: REMINDER_CSS + "</head>", s, "알림 CSS")
    # 2) 상단 버튼 — 기존 설정 버튼을 버튼 묶음(.top-actions)으로 감싸고 왼쪽에 🔔 알림 버튼을 둔다.
    old_btn = ('<button type="button" class="settings-btn" id="settingsBtn" '
               'aria-label="설정 열기" aria-haspopup="dialog">⚙️</button>')
    new_btn = ('<div class="top-actions">\n'
               '      <button type="button" class="reminder-btn" id="reminderBtn" '
               'aria-label="학습 알림 설정" aria-haspopup="dialog">🔔 알림</button>\n'
               '      ' + old_btn + '\n'
               '    </div>')
    s = _sub_once(re.escape(old_btn), lambda m: new_btn, s, "알림 버튼")
    # 3) 바텀시트 + 스크립트 — </body> 앞에 넣는다.
    s = _sub_once(r"</body>", lambda m: REMINDER_HTML + REMINDER_JS + "</body>", s, "알림 모달")
    return s


def build_hub_html(version):
    """docs/index.html — /Apuri/ 허브 대신 /Apuri/jp/ 로 바로 이동하는 리다이렉트 HTML.

    b0e1313 에서 허브를 리다이렉트로 바꾼 뒤에도 다음 동기화가 예전 허브로 덮어쓰지 않도록
    반환 문자열을 docs/index.html 과 완전히 동일하게 고정한다. version 인자는 호출부 호환용.
    루트 주소(https://byultaeng.github.io/Apuri/)를 공유해도 미리보기가 뜨도록 JP OG 메타(og-jp.png)를 넣는다.
    """
    return """<!DOCTYPE html>
<html lang="ko">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Fluentia JP로 이동 중…</title>
<link rel="canonical" href="https://byultaeng.github.io/Apuri/jp/">
""" + og_meta_block("jp", OG_SITE_URL + "/") + """<meta http-equiv="refresh" content="0; url=./jp/">
<script>
  // 허브 없이 /Apuri/jp/로 바로 이동. 기존 UTM 쿼리스트링과 해시는 그대로 보존한다.
  location.replace('./jp/' + location.search + location.hash);
</script>
<style>
  body { margin: 0; min-height: 100vh; display: flex; align-items: center; justify-content: center;
    background: #F6F4EE; color: #1B1A17; font-family: -apple-system, BlinkMacSystemFont, 'Apple SD Gothic Neo', sans-serif; }
  a { color: #2563EB; font-weight: 800; font-size: 16px; text-decoration: underline; }
</style>
</head>
<body>
<p><a href="./jp/">Fluentia JP로 이동하기</a></p>
</body>
</html>
"""


def build_apk_fluentia_html(source_text, version):
    """통합 Fluentia APK 에 넣을 HTML. docs/ 에는 두지 않고 apk-src/fluentia/index.html 에만 쓴다."""
    stripped = INJECT_RE.sub("", source_text)
    stripped = BANKS_INLINE_RE.sub("", stripped)
    stripped = inject_pos_scope(stripped, "all")
    stripped = reorder_tabs_news_last(stripped)
    if "</head>" not in stripped:
        raise RuntimeError("index.html 에 </head> 태그가 없습니다")
    stripped = _sub_once(r"<title>[^<]*</title>",
                         lambda m: "<title>%s</title>" % APP_NAME, stripped, "<title>")
    stripped = inject_version(stripped, version, False)
    # apk-src 원본은 manifest·SW 등록 없이 GA 만 넣는다. docs/all 은 build_all_html 이 따로 만든다.
    stripped = inject_settings(stripped, "all", "https://byultaeng.github.io/Apuri/notices.json")
    stripped = inject_reminder(stripped)
    stripped = apply_en_news_html(stripped, "all", "audio/")
    return stripped.replace("</head>", GA_BLOCK + "</head>", 1)


ALL_CFG = {
    "lang": "all",
    "title": "Fluentia",
    "short_name": "Fluentia",
    "manifest_name": "Fluentia",
    "manifest_desc": "매일 오전 6시에 새 Day가 추가되는 영어·일본어 통합 공부 앱.",
    "theme_color": "#2563EB",
}


def build_all_html(source_text, version):
    """통합 Fluentia 웹앱(docs/all/index.html). APK(Fluentia.apk)가 실시간으로 불러온다."""
    s = INJECT_RE.sub("", source_text)
    s = BANKS_INLINE_RE.sub("", s)
    s = inject_pos_scope(s, "all")
    s = reorder_tabs_news_last(s)
    s = _sub_once(r"<title>[^<]*</title>", lambda m: "<title>%s</title>" % APP_NAME, s, "<title>")
    # 한 단계 하위 경로(/Apuri/all/) 기준: 오디오·뱅크 JSON·version.json 을 한 단계 위로
    s = re.sub(r"(['\"`])audio/", lambda m: m.group(1) + "../audio/", s)
    if re.search(r"['\"`]audio/", s):
        raise RuntimeError("통합 앱 변환 실패: ../ 로 바꾸지 못한 audio/ 경로가 있습니다")
    s = _sub_once(r"/\\/\(en\|jp\)\\/", lambda m: r"/\/(en|jp|all)\/", s, "뱅크 JSON 경로")
    s = inject_version(s, version, True)
    s = inject_settings(s, "all", "../notices.json")
    s = inject_reminder(s)
    s = apply_en_news_html(s, "all", "../audio/")
    # 통합 웹앱 첫 화면(스플래시) — EN·JP 와 같은 스타일, 인디고 톤
    s = inject_splash(s, ALL_CFG)
    if "</head>" not in s:
        raise RuntimeError("index.html 에 </head> 태그가 없습니다")
    return s.replace("</head>", variant_pwa_block(ALL_CFG) + og_meta_block("all") + "</head>", 1)


def build_all_manifest(slug="all"):
    manifest = {
        "name": ALL_CFG["manifest_name"],
        "short_name": ALL_CFG["short_name"],
        "description": ALL_CFG["manifest_desc"],
        "lang": "ko",
        "dir": "ltr",
        "start_url": "%s/%s/" % (SITE_BASE, slug),
        "scope": "%s/%s/" % (SITE_BASE, slug),
        "display": "standalone",
        "orientation": "portrait",
        "background_color": "#F6F4EE",
        "theme_color": ALL_CFG["theme_color"],
        "icons": [
            {"src": "../icons/" + name, "sizes": sizes, "type": "image/png", "purpose": purpose}
            for name, sizes, purpose in ICON_SPECS
        ],
    }
    return json.dumps(manifest, ensure_ascii=False, indent=2) + "\n"


def sw_cache_name():
    """docs/sw.js 의 CACHE_NAME (예: lang-study-v13) 을 읽어 버전 문자열 앞부분으로 쓴다."""
    try:
        with open(SW_FILE, "r", encoding="utf-8") as f:
            m = re.search(r"const\s+CACHE_NAME\s*=\s*'([^']+)'", f.read())
        if m:
            return m.group(1)
    except OSError:
        pass
    return "lang-study"


def site_version(cur_hash):
    """배포 버전 = SW 캐시 이름 + 원본 지문. 원본·데이터가 바뀌거나 sw.js 캐시 버전을 올리면 새 값이 된다."""
    return "%s-%s" % (sw_cache_name(), cur_hash[:12])


def inject_version(s, version, subdir):
    """빌드 산출물에 APP_VERSION 상수를 심고, 하위 경로(en/jp/kr)는 version.json 경로를 한 단계 위로 맞춘다."""
    s = _sub_once(re.escape(APP_VERSION_MARKER),
                  lambda m: "const APP_VERSION = '%s';" % version, s, "APP_VERSION")
    if subdir:
        s = _sub_once(r"const UPDATE_VERSION_URL = '\./version\.json';",
                      lambda m: "const UPDATE_VERSION_URL = '../version.json';", s, "version.json 경로")
    return s


def _sub_once(pattern, repl, text, what):
    """치환 대상이 정확히 한 곳일 때만 바꾼다. 없으면 조용히 넘기지 않고 실패한다."""
    out, n = re.subn(pattern, repl, text, count=1)
    if n != 1:
        raise RuntimeError("전용 앱 변환 실패: %s 패턴을 찾지 못했습니다 (%s)" % (what, pattern))
    return out


POS_SCOPE_TOKEN = "'__FLUENTIA_APP_SCOPE__'"


def inject_pos_scope(s, scope):
    """마지막 학습 위치 저장 키(fluentia_last_position_v2_<앱>)의 앱 범위를 심는다.

    /all/·/en/·/jp/·/th/ 는 같은 origin 의 localStorage 를 공유하므로, 키를 앱별로 나눠
    다른 앱에 다녀와도 보던 탭까지 복원되게 한다(fluentia-resume-v2).
    """
    out = _sub_once(re.escape(POS_SCOPE_TOKEN), lambda m: "'%s'" % scope, s, "위치 복원 앱 범위")
    if "__FLUENTIA_APP_SCOPE__" in out:
        raise RuntimeError("위치 복원 앱 범위 자리표시자가 남아 있습니다")
    return out


def variant_pwa_block(cfg):
    """docs/en/index.html, docs/jp/index.html 용 PWA 태그 (한 단계 아래 경로 기준)."""
    return """<!-- PWA-INJECT-START -->
<link rel="manifest" href="./manifest.json">
<link rel="icon" type="image/png" sizes="192x192" href="../icons/icon-192.png">
<link rel="icon" type="image/png" sizes="512x512" href="../icons/icon-512.png">
<link rel="apple-touch-icon" sizes="180x180" href="../icons/apple-touch-icon.png">
<meta name="application-name" content="%(short)s">
<meta name="apple-mobile-web-app-title" content="%(short)s">
<meta name="mobile-web-app-capable" content="yes">
%(sw_js)s
%(ga)s<!-- PWA-INJECT-END -->
""" % {"short": cfg["short_name"], "sw_js": SW_WATCH_JS % {"sw": "../sw.js"}, "ga": GA_BLOCK}


FLUENTIA_JP_CSS = """  /* Fluentia JP 급수 선택 바 (N5·N4·N3·N2·N1 한 줄, 44px 터치 영역) */
  .level-switch {
    display: grid; grid-template-columns: repeat(5, minmax(0, 1fr)); gap: 6px; margin-bottom: 10px;
  }
  .level-btn {
    min-width: 0; min-height: 44px; padding: 0 2px; border-radius: 13px;
    border: 1.5px solid var(--line); background: var(--surface); color: var(--ink-muted);
    font-family: inherit; font-size: clamp(13px, 3.6vw, 15px); font-weight: 800; letter-spacing: 0.2px;
    cursor: pointer; display: flex; align-items: center; justify-content: center;
    -webkit-tap-highlight-color: transparent;
  }
  .level-btn:active { background: var(--surface-sub); }
  .level-btn.active { border-color: var(--jp); background: var(--jp-soft); color: var(--jp); box-shadow: var(--shadow); }
  .level-btn:focus-visible { outline: none; border-color: var(--jp); box-shadow: 0 0 0 3px var(--jp-soft); }
"""

FLUENTIA_JP_LEVEL_BAR_HTML = """  <div class="level-switch" id="levelSwitch" role="tablist" aria-label="급수 선택">
    <button type="button" class="level-btn" data-level="N5" role="tab" aria-selected="false">N5</button>
    <button type="button" class="level-btn" data-level="N4" role="tab" aria-selected="false">N4</button>
    <button type="button" class="level-btn" data-level="N3" role="tab" aria-selected="false">N3</button>
    <button type="button" class="level-btn" data-level="N2" role="tab" aria-selected="false">N2</button>
    <button type="button" class="level-btn" data-level="N1" role="tab" aria-selected="false">N1</button>
  </div>
"""

FLUENTIA_JP_END_JS = """/* ---- Fluentia JP 급수 선택 (N5~N1) ---- */
function fluentiaJpLevelOfLang(lang) { return FLUENTIA_JP_LANG_TO_LEVEL[lang] || 'N1'; }
function fluentiaJpSavedLevel() {
  let lv = '';
  try {
    lv = localStorage.getItem('fluentia_jp_level') || '';
    if (!lv) {
      const legacy = localStorage.getItem('kotoba_level');
      if (legacy && FLUENTIA_JP_LEVEL_TO_LANG[legacy]) {
        lv = legacy;
        localStorage.setItem('fluentia_jp_level', legacy);
        localStorage.removeItem('kotoba_level');
      }
    }
  } catch (e) {}
  return FLUENTIA_JP_LEVEL_TO_LANG[lv] ? lv : 'N1';
}
function updateLevelBar() {
  const cur = fluentiaJpLevelOfLang(curLang);
  document.querySelectorAll('#levelSwitch .level-btn').forEach(b => {
    const on = b.dataset.level === cur;
    b.classList.toggle('active', on);
    b.setAttribute('aria-selected', on ? 'true' : 'false');
  });
}
function selectFluentiaJpLevel(level) {
  if (!FLUENTIA_JP_LEVEL_TO_LANG[level]) return;
  const keepTab = activeTabName();
  stopAudio(); stopListenAll();
  curLang = FLUENTIA_JP_LEVEL_TO_LANG[level];
  curDay = getLastDay(curLang);
  wordIdx = 0; sentIdx = 0;
  try { localStorage.setItem('fluentia_jp_level', level); } catch (e) {}
  updateLevelBar();
  renderDays(); renderWord(); renderSent(); updateDayProgress();
  switchTab(keepTab);
}
document.querySelectorAll('#levelSwitch .level-btn').forEach(b => {
  b.onclick = () => selectFluentiaJpLevel(b.dataset.level);
});
(function initFluentiaJpLevel() {
  const lv = fluentiaJpSavedLevel();
  curLang = FLUENTIA_JP_LEVEL_TO_LANG[lv];
  curDay = getLastDay(curLang);
  wordIdx = 0; sentIdx = 0;
  updateLevelBar();
})();

var __resumeTab = (typeof restoreLastPosition === 'function') ? restoreLastPosition() : 'study';
renderDays();
renderWord();
renderSent();
updateDayProgress();
"""

# 첫 화면(스플래시) — Fluentia EN · JP · 통합(all) 웹앱과 대응 *-ios 에만 넣는다.
# (TH 와 미니앱 원본·apk-src 에는 넣지 않는다)
# 앱을 열 때 1회 약 0.95초 보였다가 0.3초 페이드아웃으로 사라지고, 화면 아무 곳이나 탭하면 바로 닫힌다.
# 같은 탭에서의 단순 새로고침은 sessionStorage 플래그로 건너뛰고, 앱을 새로 열 때는 다시 보인다.
SPLASH_CSS = """
  /* 첫 화면(스플래시): 앱을 열 때 잠깐 뜨는 브랜드 화면 — 약 0.95초 뒤 0.3초 페이드아웃, 화면을 탭하면 즉시 닫힘 */
  #splash{position:fixed;inset:0;z-index:9999;display:flex;align-items:center;justify-content:center;padding:24px;background:linear-gradient(165deg,var(--sp-bg1) 0%,var(--sp-bg2) 100%);font-family:inherit;color:#1B1A17;text-align:center;cursor:pointer;-webkit-tap-highlight-color:transparent;user-select:none;-webkit-user-select:none;opacity:1;transition:opacity .3s ease}
  #splash::before{content:"";position:absolute;inset:0;background:radial-gradient(circle at 50% 38%,var(--sp-glow) 0%,rgba(255,255,255,0) 62%);pointer-events:none}
  #splash.splash-out{opacity:0;pointer-events:none}
  #splash .splash-inner{position:relative;display:flex;flex-direction:column;align-items:center;animation:splashIn .5s ease both}
  #splash .splash-icon{display:block;width:108px;height:108px;border-radius:26px;box-shadow:0 16px 34px var(--sp-shadow),0 4px 10px rgba(27,26,23,.10)}
  #splash .splash-name{margin-top:22px;font-size:30px;font-weight:800;letter-spacing:-.02em;line-height:1.15;color:var(--sp-accent)}
  #splash .splash-point{color:#E11D48}
  #splash .splash-sub{margin-top:10px;font-size:14px;font-weight:600;line-height:1.45;letter-spacing:.01em;color:#5F5A51;word-break:keep-all}
  #splash .splash-bar{position:absolute;left:50%;bottom:calc(64px + env(safe-area-inset-bottom));width:112px;height:4px;margin-left:-56px;border-radius:999px;background:var(--sp-track);overflow:hidden}
  #splash .splash-bar i{display:block;width:42%;height:100%;border-radius:999px;background:var(--sp-accent);animation:splashSlide 1.05s cubic-bezier(.45,0,.55,1) infinite}
  @keyframes splashIn{from{opacity:0;transform:translateY(6px)}to{opacity:1;transform:none}}
  @keyframes splashSlide{0%{transform:translateX(-110%)}100%{transform:translateX(240%)}}
  @media (prefers-reduced-motion: reduce){
    #splash{transition:none}
    #splash .splash-inner{animation:none}
    #splash .splash-bar i{animation:none;width:100%;transform:none;opacity:.7}
  }
"""

SPLASH_VARIANTS = {
    "jp": {
        "name_html": "Fluentia JP",
        "sub": "매일 NHK 뉴스 청해 · JLPT N5~N1",
        "bg1": "#FFFBFB", "bg2": "#F6EEEA", "accent": "#E11D48",
        "glow": "rgba(225,29,72,.10)", "shadow": "rgba(225,29,72,.22)", "track": "rgba(225,29,72,.16)",
    },
    "en": {
        "name_html": "Fluentia EN",
        "sub": "매일 BBC 뉴스 리스닝 · 5단계 레벨",
        "bg1": "#FAFCFF", "bg2": "#EDF0F4", "accent": "#2563EB",
        "glow": "rgba(37,99,235,.10)", "shadow": "rgba(37,99,235,.22)", "track": "rgba(37,99,235,.16)",
    },
    "all": {
        "name_html": 'Fluentia<span class="splash-point">.</span>',
        "sub": "영어 · 일본어 매일 뉴스 듣기 &amp; 복습",
        "bg1": "#FCFBFF", "bg2": "#F0EEF5", "accent": "#4338CA",
        "glow": "rgba(67,56,202,.10)", "shadow": "rgba(67,56,202,.22)", "track": "rgba(67,56,202,.16)",
    },
}

SPLASH_HTML = """<div id="splash" role="status" aria-label="__LABEL__" style="__VARS__">
  <div class="splash-inner">
    <img class="splash-icon" src="../icons/icon-512.png" alt="" width="108" height="108">
    <div class="splash-name">__NAME__</div>
    <div class="splash-sub">__SUB__</div>
  </div>
  <div class="splash-bar" aria-hidden="true"><i></i></div>
</div>
<script>
(function(){
  var el=document.getElementById('splash');
  if(!el)return;
  var KEY='fluentia_splash_seen___KEY___v1';
  var seen=false,reload=false;
  try{seen=sessionStorage.getItem(KEY)==='1';}catch(e){}
  try{var n=performance.getEntriesByType('navigation')[0];reload=!!n&&n.type==='reload';}catch(e){}
  if(seen||reload){try{sessionStorage.setItem(KEY,'1');}catch(e){} if(el.parentNode)el.parentNode.removeChild(el); return;}
  try{sessionStorage.setItem(KEY,'1');}catch(e){}
  var reduce=false;
  try{reduce=!!(window.matchMedia&&window.matchMedia('(prefers-reduced-motion: reduce)').matches);}catch(e){}
  var done=false,timer=0;
  function dismiss(){
    if(done)return;done=true;clearTimeout(timer);
    el.removeEventListener('pointerdown',dismiss);
    el.removeEventListener('click',dismiss);
    el.removeEventListener('keydown',onKey);
    if(reduce){if(el.parentNode)el.parentNode.removeChild(el);return;}
    el.classList.add('splash-out');
    setTimeout(function(){if(el.parentNode)el.parentNode.removeChild(el);},340);
  }
  function onKey(e){if(e.key==='Enter'||e.key===' '||e.key==='Escape'){e.preventDefault();dismiss();}}
  el.addEventListener('pointerdown',dismiss);
  el.addEventListener('click',dismiss);
  el.addEventListener('keydown',onKey);
  timer=setTimeout(dismiss, reduce?700:950);
})();
</script>
"""


def inject_splash(s, cfg):
    """Fluentia EN·JP·통합(all) 웹앱 첫 화면(스플래시): 스타일과 본문 주입. *-ios 는 같은 생성물에서 파생된다."""
    lang = cfg["lang"]
    if lang not in SPLASH_VARIANTS:
        raise RuntimeError("스플래시 설정이 없는 앱입니다: %s" % lang)
    meta = SPLASH_VARIANTS[lang]
    # 테마 CSS 앞에 넣어 순서를 뮤즈 배포본(스플래시 → 테마)과 같게 둔다.
    s = _sub_once(r"\n  /\* ===== 테마", lambda m: SPLASH_CSS + m.group(0), s, "스플래시 CSS")
    vars_css = ("--sp-bg1:%(bg1)s;--sp-bg2:%(bg2)s;--sp-accent:%(accent)s;--sp-glow:%(glow)s;"
                "--sp-shadow:%(shadow)s;--sp-track:%(track)s" % meta)
    block = (SPLASH_HTML
             .replace("__LABEL__", "%s 시작 중" % cfg["title"])
             .replace("__VARS__", vars_css)
             .replace("__NAME__", meta["name_html"])
             .replace("__SUB__", meta["sub"])
             .replace("___KEY___", "_" + lang + "_"))
    return _sub_once(r"(<body[^>]*>\n)", lambda m: m.group(1) + block, s, "스플래시 HTML")


def strip_fluentia_en_levels(s):
    """Fluentia JP 전용 앱에서 공용 원본의 영어 5단계 UI·데이터·선택 JS를 걷어낸다.

    문법 5개 확장 IIFE 와 isEnLang 은 JP 에서도 쓰므로 남긴다.
    """
    # 1) 영어 난이도 선택 바 CSS
    a = s.index("  /* Fluentia EN 난이도 선택 바")
    b = s.index("  /* UI 정리", a)
    s = s[:a] + s[b:]
    # 2) 영어 난이도 선택 바 HTML
    a = s.index('  <div class="level-switch" id="levelSwitch" role="tablist" aria-label="영어 난이도 선택">')
    b = s.index("  </div>\n", a) + len("  </div>\n")
    while s[b:b + 1] == "\n":
        b += 1
    s = s[:a] + s[b:]
    # 3) 영어 레벨 데이터 (FLUENTIA_EN_LEVELS ~ DATA.ena.quizPool)
    a = s.index("/* ---- Fluentia EN 난이도별 데이터")
    b = s.index("/* ---- 하루 문법 5개 확장", a)
    s = s[:a] + s[b:]
    # 4) 영어 난이도 선택 JS (init IIFE 포함)
    a = s.index("\n/* ---- Fluentia EN 난이도 선택 (왕초보·입문·초급·중급·고급) ---- */")
    endmark = "\nrenderDays();\nrenderWord();\nrenderSent();\nupdateDayProgress();"
    b = s.index(endmark, a)
    s = s[:a] + s[b:]
    # 5) 언어 전환 핸들러를 JP 단독 형태로 되돌린다
    s = s.replace("curLang = FLUENTIA_EN_LEVEL_TO_LANG[fluentiaEnSavedLevel()]; curDay = getLastDay(curLang);",
                  "curLang = 'en'; curDay = getLastDay('en');")
    s = s.replace("  updateEnLevelBar();\n", "")
    # v87 이어하기(restoreLastPosition) 등에서 영어 레벨을 typeof 가드로 참조하는 줄은 JP에서도 그대로 둔다.
    # 실제 영어 레벨 선언·본체가 남아 있을 때만 실패한다.
    for leftover in ("const FLUENTIA_EN_LEVELS", "const FLUENTIA_EN_INTRO", "const FLUENTIA_EN_STARTER",
                     "function updateEnLevelBar", "DATA.enm = FLUENTIA_EN_LEVELS", "DATA.ena = FLUENTIA_EN_LEVELS"):
        if leftover in s:
            raise RuntimeError("Fluentia JP 변환 실패: 영어 레벨 코드가 남아 있습니다 (%s)" % leftover)
    return s


FLUENTIA_JP_LEVEL_ORDER = ["N5", "N4", "N3", "N2"]


def apply_fluentia_jp_levels(s, fluentia_jp):
    """Fluentia JP(docs/jp/index.html)에 N5~N2 급수 탭·데이터·상태 키 분리를 주입한다."""
    levels = fluentia_jp.get("levels") or {}
    clips = fluentia_jp.get("audioClips") or {}
    if list(levels.keys()) != FLUENTIA_JP_LEVEL_ORDER:
        raise RuntimeError("fluentia_jp_levels.json 급수 구성이 올바르지 않습니다: %s" % list(levels.keys()))
    if not clips:
        raise RuntimeError("fluentia_jp_levels.json audioClips 가 비어 있습니다")

    # 1) CSS — 뒤의 'UI 정리' 규칙(.level-switch { margin-bottom: 10px; })이 이기도록 그 앞에 둔다 (2bd43c3 역반영)
    s = _sub_once(r"\n  /\* UI 정리", lambda m: FLUENTIA_JP_CSS + m.group(0), s, "Fluentia JP CSS")

    # 2) 급수 선택 바 HTML
    s = _sub_once(r'\n  <div class="day-nav" id="dayRow">\n',
                  lambda m: "\n" + FLUENTIA_JP_LEVEL_BAR_HTML + m.group(0), s, "Fluentia JP 급수 바")

    # 3) AUDIO_CLIPS 에 fluentia_jp 클립 병합 (audio/ 경로는 뒤에서 ../audio/ 로 바뀐다)
    lines = []
    for key, v in clips.items():
        if not (isinstance(v, list) and len(v) == 3 and isinstance(v[0], str) and v[0].startswith("audio/")):
            raise RuntimeError("fluentia_jp audioClip 형식 오류: %s" % key)
        path, a, b = v[0], float(v[1]), float(v[2])
        if not (0 <= a < b):
            raise RuntimeError("fluentia_jp audioClip 구간 오류: %s" % key)
        lines.append("  %s: ['%s', %.3f, %.3f]" % (key, path, a, b))
    m = re.search(r"const AUDIO_CLIPS = \{\n(.*?)\n\};", s, re.S)
    if not m:
        raise RuntimeError("Fluentia JP 변환 실패: AUDIO_CLIPS 블록을 찾지 못했습니다")
    for key in clips:
        if re.search(r"^\s{2}%s\s*:" % re.escape(key), m.group(1), re.M):
            raise RuntimeError("Fluentia JP audioClip 키 충돌: %s" % key)
    base_block_raw = m.group(1).rstrip()
    merge_anchor = "\n  bank_en_ability:"
    if merge_anchor in base_block_raw:
        # v87(0d0aacd)에서 추가된 AUDIO_CLIPS 꼬리(bank_en_ability~) 앞에 N5~N2 클립을 끼워
        # 뮤즈의 docs/jp 클립 순서(mini 기존 → N5~N2 → v87 꼬리)와 말미 쉼표까지 그대로 유지한다.
        head, tail = base_block_raw.split(merge_anchor, 1)
        new_block = ("const AUDIO_CLIPS = {\n" + head + "\n" + ",\n".join(lines) + ","
                     + merge_anchor + tail + "\n};")
    else:
        base_block = base_block_raw.rstrip(",")
        new_block = "const AUDIO_CLIPS = {\n" + base_block + ",\n" + ",\n".join(lines) + "\n};"
    s = s[:m.start()] + new_block + s[m.end():]

    # 4) 급수별 데이터 블록 (N5~N2) + N1(DATA.jp) 매핑
    data_js = json.dumps(levels, ensure_ascii=False, separators=(",", ":"))
    data_block = (
        "\n/* ---- Fluentia JP 급수별 데이터 (N5~N2). N1은 미니앱 DATA.jp 를 그대로 쓴다 ---- */\n"
        "const FLUENTIA_JP_LEVELS = " + data_js + ";\n"
        "const FLUENTIA_JP_LEVEL_TO_LANG = { N5: 'n5', N4: 'n4', N3: 'n3', N2: 'n2', N1: 'jp' };\n"
        "const FLUENTIA_JP_LANG_TO_LEVEL = { n5: 'N5', n4: 'N4', n3: 'N3', n2: 'N2', jp: 'N1' };\n"
        "['n5', 'n4', 'n3', 'n2'].forEach(function (k) { DATA[k] = FLUENTIA_JP_LEVELS[FLUENTIA_JP_LANG_TO_LEVEL[k]]; });\n"
    )
    s = _sub_once(r"\nfunction latestDay\(lang\) \{", lambda m: data_block + m.group(0), s, "Fluentia JP 데이터 블록")

    # 5) 급수별 localStorage 키 분리 (N1=jp 는 기존 'lang_' 키 유지)
    s = _sub_once(
        r"function getState\(id\) \{ return localStorage\.getItem\('lang_' \+ id\) \|\| ''; \}\n"
        r"function setState\(id, val\) \{\n"
        r"  if \(val\) localStorage\.setItem\('lang_' \+ id, val\);\n"
        r"  else localStorage\.removeItem\('lang_' \+ id\);\n",
        lambda m: (
            "function fluentiaJpStateKey(id) { return curLang === FLUENTIA_JP_LANG_TO_LEVEL.N1 ? 'lang_' + id : 'lang_' + curLang + '_' + id; }\n"
            "function getState(id) { return localStorage.getItem(fluentiaJpStateKey(id)) || ''; }\n"
            "function setState(id, val) {\n"
            "  const fluentiaJpKey = fluentiaJpStateKey(id);\n"
            "  if (val) localStorage.setItem(fluentiaJpKey, val);\n"
            "  else localStorage.removeItem(fluentiaJpKey);\n"
        ), s, "Fluentia JP 상태 키")

    # 6) 복습함은 현재 급수만
    s = _sub_once(r"\['jp'\]\.forEach\(lang => \{", lambda m: "[curLang].forEach(lang => {", s, "Fluentia JP 복습함")
    s = _sub_once(r"lang === 'jp' \? \(w\.sub \|\| w\.w\) : w\.w",
                  lambda m: "lang !== 'en' ? (w.sub || w.w) : w.w", s, "Fluentia JP 복습함 발음")

    # 7) 급수도 일본어 모드로 판정
    if "curLang === 'jp'" not in s:
        raise RuntimeError("Fluentia JP 변환 실패: curLang === 'jp' 패턴을 찾지 못했습니다")
    s = s.replace("curLang === 'jp'", "curLang !== 'en'")
    # 라스 문법 사전(gdLang)·보기 라벨(viewLabels)은 공백 없는 curLang==='jp' 표기를 쓴다.
    # JP 전용 앱에서는 N5~N2 급수에서도 일본어 사전이 떠야 하므로 함께 변환한다.
    s = s.replace("curLang==='jp'", "curLang!=='en'")

    # 7b) 퀴즈 정답 문장 듣기(quizListenLang)의 JP 표기는 뮤즈 배포본(v86·v19)과 같게 되돌린다.
    s = s.replace(
        "if (curLang !== 'en' || /^n[1-5]$/.test(String(curLang || ''))) return 'ja-JP';",
        "if (curLang === 'jp' || /^n[1-5]$/.test(String(curLang || ''))) return 'ja-JP';",
        1)

    # 8) 초기 급수 복원 + 탭 연결 + 첫 렌더
    s = _sub_once(
        r"\nrenderDays\(\);\nrenderWord\(\);\nrenderSent\(\);\nupdateDayProgress\(\);\n",
        lambda m: "\n" + FLUENTIA_JP_END_JS, s, "Fluentia JP 초기화")
    return s


def build_variant_html(source_text, cfg, fluentia_jp, version):
    """원본 복사본을 한 언어 전용 앱으로 바꾼다. (원본 파일은 건드리지 않는다)"""
    lang = cfg["lang"]
    other = "jp" if lang == "en" else "en"
    s = INJECT_RE.sub("", source_text)
    s = BANKS_INLINE_RE.sub("", s)
    s = inject_pos_scope(s, lang)
    s = reorder_tabs_news_last(s)  # v37: 단어·문법·퀴즈·복습·목록(+뉴스) 순으로 통일

    # 1) 제목·헤더 (h1에 이미 그 앱 이름이 크게 들어가므로 부제는 앱별 문구로 바꾼다)
    s = _sub_once(r"<title>[^<]*</title>", lambda m: "<title>%s</title>" % cfg["title"], s, "<title>")
    s = _sub_once(r"<h1>[^<]*</h1>", lambda m: "<h1>%s</h1>" % cfg["h1"], s, "<h1>")

    # 2) 언어 전환 UI 숨기고 버튼 비활성화 (요소는 남겨 둬야 기존 스크립트가 오류 없이 돈다)
    s = _sub_once(r'<div class="lang-switch">',
                  lambda m: '<div class="lang-switch hidden" aria-hidden="true">', s, ".lang-switch")
    en_cls = "lang-btn active-en" if lang == "en" else "lang-btn"
    jp_cls = "lang-btn active-jp" if lang == "jp" else "lang-btn"
    s = _sub_once(r'<button class="lang-btn[^"]*" id="langEnBtn">',
                  lambda m: '<button class="%s" id="langEnBtn" disabled tabindex="-1">' % en_cls, s, "langEnBtn")
    s = _sub_once(r'<button class="lang-btn[^"]*" id="langJpBtn">',
                  lambda m: '<button class="%s" id="langJpBtn" disabled tabindex="-1">' % jp_cls, s, "langJpBtn")

    # 3) 초기 언어 고정: localStorage 값과 무관하게 이 언어로만 열린다
    s = _sub_once(
        r"let curLang = '[a-z]+';\nlet curDay = getLastDay\('[a-z]+'\);",
        lambda m: "let curLang = '%s';\nlet curDay = getLastDay('%s');" % (lang, lang),
        s, "curLang 초기값",
    )

    # 4) 복습함은 이 언어 항목만 (영어는 왕초보~고급 5단계 전체)
    review_rep = "['enz', 'eni', 'en', 'enm', 'ena']" if lang == "en" else "['jp']"
    s = _sub_once(r"\['enz', 'eni', 'en', 'enm', 'ena', 'jp'\]\.forEach\(lang => \{",
                  lambda m: review_rep + ".forEach(lang => {", s, "복습함 언어 목록")
    s = _sub_once(r"복습 \(영어 \+ 일본어\)", lambda m: cfg["review_tag"], s, "복습함 제목")

    # 5) 다른 언어 데이터는 DATA 에서 제거 (퀴즈 문제은행 DATA.xx.quizPool 포함)
    s = _sub_once(
        r"\nfunction latestDay\(lang\) \{",
        lambda m: ("\n/* %s 전용 앱: 다른 언어(%s) 데이터는 쓰지 않는다 */\n"
                   "if (DATA.%s) delete DATA.%s;\n\nfunction latestDay(lang) {"
                   % (cfg["label"], other, other, other)),
        s, "DATA 정의 끝",
    )

    # 6) 일본어 전용은 처음부터 jp-mode (색·번호표·문장 카드가 일본어 우선으로 나온다)
    if lang == "jp":
        s = _sub_once(r"<body>", lambda m: '<body class="jp-mode">', s, "<body>")
        s = _sub_once(r'<div class="wrap" id="appRoot">',
                      lambda m: '<div class="wrap jp-mode" id="appRoot">', s, "appRoot")
        if not fluentia_jp:
            raise RuntimeError("Fluentia JP 급수 데이터(fluentia_jp_levels.json)가 필요합니다")
        s = strip_fluentia_en_levels(s)
        s = apply_fluentia_jp_levels(s, fluentia_jp)
        # v35 📰 뉴스 탭 (레벨별 3건, 뒤에서 audio/ → ../audio/ 경로 변환됨)
        s = apply_jp_news_html(s, "jp", "audio/")
    else:
        # v37 📰 영어 뉴스 탭 (왕초보~고급 2건, 뒤에서 audio/ → ../audio/ 경로 변환됨)
        s = apply_en_news_html(s, "en", "audio/")

    # 7) 오디오 경로: 한 단계 위 ../audio/ 로
    s = re.sub(r"(['\"`])audio/", lambda m: m.group(1) + "../audio/", s)
    if re.search(r"['\"`]audio/", s):
        raise RuntimeError("전용 앱 변환 실패: ../ 로 바꾸지 못한 audio/ 경로가 있습니다")

    # 8) 전용 PWA 태그 주입 (APP_VERSION·version.json 경로는 하위 디렉터리 기준으로)
    s = inject_version(s, version, True)
    s = inject_settings(s, lang, "../notices.json")
    s = inject_reminder(s)
    # 8.5) EN·JP 전용 웹앱 진입 스플래시 (아이콘 + 로딩 약 1초)
    s = inject_splash(s, cfg)
    if "</head>" not in s:
        raise RuntimeError("index.html 에 </head> 태그가 없습니다")
    return s.replace("</head>", variant_pwa_block(cfg) + og_meta_block(lang) + "</head>", 1)


def build_variant_manifest(cfg, slug=None):
    slug = slug or cfg["lang"]
    manifest = {
        "name": cfg["manifest_name"],
        "short_name": cfg["short_name"],
        "description": cfg["manifest_desc"],
        "lang": "ko",
        "dir": "ltr",
        "start_url": "%s/%s/" % (SITE_BASE, slug),
        "scope": "%s/%s/" % (SITE_BASE, slug),
        "display": "standalone",
        "orientation": "portrait",
        "background_color": "#F6F4EE",
        "theme_color": cfg["theme_color"],
        "icons": [
            {"src": "../icons/" + name, "sizes": sizes, "type": "image/png", "purpose": purpose}
            for name, sizes, purpose in ICON_SPECS
        ],
    }
    return json.dumps(manifest, ensure_ascii=False, indent=2) + "\n"


def build_kr_html(template_text, hanmal, version):
    """Hanmal 템플릿에 레벨 데이터·오디오 클립을 주입하고 PWA/GA 태그를 붙인다."""
    levels = hanmal.get("levels") or {}
    clips = hanmal.get("audioClips") or {}
    if list(levels.keys()) != HANMAL_LEVEL_ORDER:
        raise RuntimeError("hanmal_levels.json 급수 구성이 올바르지 않습니다: %s" % list(levels.keys()))
    # 오디오를 아직 만들지 않은 신규 Day(9) 항목은 클립이 없어도 허용한다(앱은 TTS 폴백).
    # 그 밖의 항목 누락이나 없는 항목의 클립은 오류로 잡는다.
    expected_ids = [
        w["id"]
        for lv in HANMAL_LEVEL_ORDER for day in (levels[lv].get("days") or {}).values()
        for w in day.get("words", [])
    ] + [
        s["id"]
        for lv in HANMAL_LEVEL_ORDER for day in (levels[lv].get("days") or {}).values()
        for s in day.get("sents", [])
    ]
    pending_day9 = set()
    for lv in HANMAL_LEVEL_ORDER:
        for dk in ("9", "10"):
            d9 = (levels[lv].get("days") or {}).get(dk) or {}
            pending_day9.update(w["id"] for w in d9.get("words", []))
            pending_day9.update(s["id"] for s in d9.get("sents", []))
    expected_set = set(expected_ids)
    orphan_clips = [k for k in clips if k not in expected_set]
    if orphan_clips:
        raise RuntimeError("hanmal_levels.json audioClips 에 없는 항목이 있습니다: %s" % orphan_clips[:5])
    missing = [i for i in expected_ids if i not in clips]
    if [i for i in missing if i not in pending_day9]:
        raise RuntimeError("hanmal_levels.json audioClips 누락 항목: %s" % [i for i in missing if i not in pending_day9][:5])
    lines = []
    for key, v in clips.items():
        if not (isinstance(v, list) and len(v) == 3 and isinstance(v[0], str) and v[0].startswith("audio/")):
            raise RuntimeError("hanmal audioClip 형식 오류: %s" % key)
        path, a, b = v[0], float(v[1]), float(v[2])
        if not (0 <= a < b):
            raise RuntimeError("hanmal audioClip 구간 오류: %s" % key)
        lines.append("  %s: ['../%s', %.3f, %.3f]" % (key, path, a, b))
    clips_js = "const AUDIO_CLIPS = {\n" + ",\n".join(lines) + "\n};"
    data_js = ("const HANMAL_LEVELS = "
               + json.dumps(levels, ensure_ascii=False, separators=(",", ":"))
               + ";\nconst DATA = { beg: HANMAL_LEVELS.beg, mid: HANMAL_LEVELS.mid, adv: HANMAL_LEVELS.adv };")
    if "/*__HANMAL_CLIPS__*/" not in template_text or "/*__HANMAL_DATA__*/" not in template_text:
        raise RuntimeError("hanmal_template.html 에 자리표시자(CLIPS/DATA)가 없습니다")
    s = template_text.replace("/*__HANMAL_CLIPS__*/", clips_js, 1).replace("/*__HANMAL_DATA__*/", data_js, 1)
    if "/*__HANMAL_" in s:
        raise RuntimeError("hanmal_template.html 에 치환되지 않은 자리표시자가 있습니다")
    if "</head>" not in s:
        raise RuntimeError("hanmal_template.html 에 </head> 태그가 없습니다")
    s = inject_version(s, version, True)
    s = inject_settings(s, "th", "https://byultaeng.github.io/Apuri/notices.json")
    return s.replace("</head>", variant_pwa_block(KR_CFG) + "</head>", 1)


def build_kr_manifest(cfg, slug=None):
    slug = slug or cfg["lang"]
    manifest = {
        "name": cfg["manifest_name"],
        "short_name": cfg["short_name"],
        "description": cfg["manifest_desc"],
        "lang": "th",
        "dir": "ltr",
        "start_url": "%s/%s/" % (SITE_BASE, slug),
        "scope": "%s/%s/" % (SITE_BASE, slug),
        "display": "standalone",
        "orientation": "portrait",
        "background_color": "#F6F4EE",
        "theme_color": cfg["theme_color"],
        "icons": [
            {"src": "../icons/" + name, "sizes": sizes, "type": "image/png", "purpose": purpose}
            for name, sizes, purpose in ICON_SPECS
        ],
    }
    return json.dumps(manifest, ensure_ascii=False, indent=2) + "\n"


def kr_ios_pwa_block():
    return (KR_IOS_PWA_BLOCK
            .replace("__APP_TITLE__", KR_CFG["short_name"])
            .replace("__STYLE__", KR_IOS_PWA_STYLE)
            .replace("__SW_JS__", SW_WATCH_JS % {"sw": "../sw.js"})
            .replace("__GA__", GA_BLOCK))


def build_kr_ios_html(hanmal_template, hanmal, version):
    """iPhone Safari 홈 화면 PWA 전용 Fluentia TH (docs/th-ios/index.html).
    docs/th 와 같은 hanmal 템플릿에서 만들고 iOS 전용 메타·Safe Area·안내 배너·오디오 가드만 덧입힌다."""
    s = build_kr_html(hanmal_template, hanmal, version)
    # 템플릿 원본의 apple-mobile-web-app-capable 한 줄은 아래 iOS PWA 블록에서 다시 넣는다(중복 제거).
    s = _sub_once(r'<meta name="apple-mobile-web-app-capable" content="yes">\n', "", s, "apple-mobile-web-app-capable")
    if 'content="width=device-width, initial-scale=1.0, viewport-fit=cover"' not in s:
        raise RuntimeError("th-ios 변환 실패: viewport-fit=cover 메타가 없습니다")
    s, n = re.subn(INJECT_RE, lambda _m: kr_ios_pwa_block(), s, count=1)
    if n != 1:
        raise RuntimeError("th-ios 변환 실패: PWA-INJECT 블록을 찾지 못했습니다")
    # iOS Safari 오디오 보완: 정지 직후 재생 거부(AbortError)로 대체 TTS 가 뒤늦게 울리지 않게 토큰을 무효화.
    s = _sub_once(re.escape("function stopListenAll() {\n  listenAll.active = false;\n  listenAll.idx = 0;\n  clearListenAudio();"),
                  lambda _m: "function stopListenAll() {\n  listenAll.active = false;\n  listenAll.idx = 0;\n  laPlayToken++;\n  clearListenAudio();",
                  s, "stopListenAll")
    s = _sub_once(re.escape("  const fallback = () => {\n    if (laPlayToken !== token || done) return;\n    done = true;"),
                  lambda _m: "  const fallback = () => {\n    if (laPlayToken !== token || done) return;\n    if (!listenAll.active) { done = true; return; }\n    done = true;",
                  s, "playListenClip fallback")
    s = _sub_once(r"</body>\s*</html>\s*$",
                  lambda _m: KR_IOS_BANNER_HTML + "</body>\n</html>\n",
                  s, "body end")
    return s


def ios_pwa_block(cfg):
    return (IOS_PWA_BLOCK
            .replace("__APP_TITLE__", cfg["short_name"])
            .replace("__STYLE__", IOS_PWA_STYLE)
            .replace("__SW_JS__", SW_WATCH_JS % {"sw": "../sw.js"})
            .replace("__GA__", GA_BLOCK))


def build_ios_html(base_html, cfg, slug):
    """iPhone Safari 홈 화면 PWA 전용 Fluentia (docs/all-ios · en-ios · jp-ios/index.html).
    docs/all · en · jp 생성물과 같은 내용에 iOS 전용 메타·Safe Area·안내 배너·오디오 가드만 덧입힌다.
    한 단계 하위 경로라 오디오(../audio/)·version.json(../)·서비스워커(../sw.js) 경로는 그대로 맞고,
    뱅크 JSON 경로 판정 정규식에만 *-ios 슬러그를 더한다."""
    s = base_html
    # OG 메타의 og:url 은 이 페이지(*-ios) 주소로 바꾼다. (og:image 는 docs/assets 공용 절대 URL)
    s, og_n = re.subn(OG_META_RE, lambda _m: og_meta_block(slug), s, count=1)
    if og_n != 1:
        raise RuntimeError("%s 변환 실패: OG-META 블록을 찾지 못했습니다" % slug)
    # 원본의 apple-mobile-web-app-capable 한 줄은 아래 iOS PWA 블록에서 다시 넣는다(중복 제거).
    s = _sub_once(r'<meta name="apple-mobile-web-app-capable" content="yes">\n', "", s, "apple-mobile-web-app-capable")
    if 'content="width=device-width, initial-scale=1.0, viewport-fit=cover"' not in s:
        raise RuntimeError("%s 변환 실패: viewport-fit=cover 메타가 없습니다" % slug)
    s, n = re.subn(INJECT_RE, lambda _m: ios_pwa_block(cfg), s, count=1)
    if n != 1:
        raise RuntimeError("%s 변환 실패: PWA-INJECT 블록을 찾지 못했습니다" % slug)
    # 뱅크 JSON 은 docs/ 루트에 있으므로 *-ios 경로에서도 한 단계 위(../)를 보게 한다.
    s = _sub_once(r"/\\/\(en\|jp(?:\|all)?\)\\/",
                  lambda m: r"/\/(en|jp|all|en-ios|jp-ios|all-ios)\/", s, "뱅크 JSON 경로")
    # iOS Safari 오디오 보완: 정지 직후 재생 거부(AbortError)로 대체 TTS 가 뒤늦게 울리지 않게 토큰을 무효화.
    s = _sub_once(re.escape("function stopListenAll() {\n  listenAll.active = false;\n  listenAll.idx = 0;\n  clearListenAudio();"),
                  lambda _m: "function stopListenAll() {\n  listenAll.active = false;\n  listenAll.idx = 0;\n  laPlayToken++;\n  clearListenAudio();",
                  s, "stopListenAll")
    s = _sub_once(re.escape("  const fallback = () => {\n    if (laPlayToken !== token || done) return;\n    done = true;"),
                  lambda _m: "  const fallback = () => {\n    if (laPlayToken !== token || done) return;\n    if (!listenAll.active) { done = true; return; }\n    done = true;",
                  s, "playListenClip fallback")
    banner = (IOS_BANNER_HTML
              .replace("__SLUG__", slug)
              .replace("__SLUG_KEY__", slug.replace("-", "_")))
    s = _sub_once(r"</body>\s*</html>\s*$",
                  lambda _m: banner + "</body>\n</html>\n",
                  s, "body end")
    return s


def write_if_changed(path, text):
    old = None
    if os.path.isfile(path):
        with open(path, "r", encoding="utf-8") as f:
            old = f.read()
    if old == text:
        return False
    d = os.path.dirname(path)
    if d:
        os.makedirs(d, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)
    return True


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true", help="변경 여부만 확인")
    ap.add_argument("--push", action="store_true", help="갱신 후 git commit & push")
    ap.add_argument("--message", default=None, help="커밋 메시지")
    args = ap.parse_args()

    if not os.path.isfile(SRC_HTML) or not os.path.isdir(SRC_AUDIO):
        sys.stderr.write("원본 mini-app 파일을 찾을 수 없습니다: %s\n" % SRC_DIR)
        return 2
    if not os.path.isfile(FLUENTIA_JP_JSON) or not os.path.isdir(FLUENTIA_JP_AUDIO_SRC):
        sys.stderr.write("Fluentia JP 급수 데이터(fluentia_jp_levels.json / fluentia_jp_audio/)를 찾을 수 없습니다\n")
        return 2
    if not os.path.isfile(HANMAL_TEMPLATE) or not os.path.isfile(HANMAL_JSON) or not os.path.isdir(HANMAL_AUDIO_SRC):
        sys.stderr.write("Hanmal 데이터(hanmal_template.html / hanmal_levels.json / hanmal_audio/)를 찾을 수 없습니다\n")
        return 2

    cur_hash, audio_names, fluentia_jp_audio_names, hanmal_audio_names, d10_audio_names, jp_news_audio_names, en_news_audio_names, d11_audio_names, quizfix_audio_names, d12_audio_names, v45_audio_names, d13_audio_names, d14_audio_names = source_hash()
    prev_hash = ""
    if os.path.isfile(HASH_FILE):
        with open(HASH_FILE, "r", encoding="utf-8") as f:
            prev_hash = f.read().strip()

    if args.check:
        if cur_hash != prev_hash:
            print("changed %s -> %s" % (prev_hash[:12] or "(none)", cur_hash[:12]))
            return 0
        print("unchanged %s" % cur_hash[:12])
        return 1

    changed = cur_hash != prev_hash
    copied = []

    with open(SRC_HTML, "r", encoding="utf-8") as f:
        source_text = f.read()
    with open(FLUENTIA_JP_JSON, "r", encoding="utf-8") as f:
        fluentia_jp = json.load(f)
    with open(HANMAL_TEMPLATE, "r", encoding="utf-8") as f:
        hanmal_template = f.read()
    with open(HANMAL_JSON, "r", encoding="utf-8") as f:
        hanmal = json.load(f)

    # 공개 웹앱: 언어 선택 허브(docs/index.html) + 영어 전용 + 일본어 전용.
    # 통합(all)·태국인용 한국어(th)는 허브에 노출하지 않고 APK 가 실시간으로 불러온다.
    version = site_version(cur_hash)
    outputs = [(DOCS_HTML, build_hub_html(version), "index.html")]
    for lang, cfg in VARIANTS.items():
        variant_html = build_variant_html(source_text, cfg, fluentia_jp, version)
        outputs.append((os.path.join(DOCS, lang, "index.html"),
                        variant_html, lang + "/index.html"))
        outputs.append((os.path.join(DOCS, lang, "manifest.json"),
                        build_variant_manifest(cfg), lang + "/manifest.json"))
        ios_slug = IOS_SLUGS[lang]
        outputs.append((os.path.join(DOCS, ios_slug, "index.html"),
                        build_ios_html(variant_html, cfg, ios_slug), ios_slug + "/index.html"))
        outputs.append((os.path.join(DOCS, ios_slug, "manifest.json"),
                        build_variant_manifest(cfg, ios_slug), ios_slug + "/manifest.json"))
    all_html = build_all_html(source_text, version)
    outputs.append((os.path.join(DOCS, "all", "index.html"),
                    all_html, "all/index.html"))
    outputs.append((os.path.join(DOCS, "all", "manifest.json"),
                    build_all_manifest(), "all/manifest.json"))
    outputs.append((os.path.join(DOCS, IOS_SLUGS["all"], "index.html"),
                    build_ios_html(all_html, ALL_CFG, IOS_SLUGS["all"]),
                    IOS_SLUGS["all"] + "/index.html"))
    outputs.append((os.path.join(DOCS, IOS_SLUGS["all"], "manifest.json"),
                    build_all_manifest(IOS_SLUGS["all"]),
                    IOS_SLUGS["all"] + "/manifest.json"))
    outputs.append((os.path.join(DOCS, "th", "index.html"),
                    build_kr_html(hanmal_template, hanmal, version), "th/index.html"))
    outputs.append((os.path.join(DOCS, "th", "manifest.json"),
                    build_kr_manifest(KR_CFG), "th/manifest.json"))
    outputs.append((os.path.join(DOCS, KR_IOS_SLUG, "index.html"),
                    build_kr_ios_html(hanmal_template, hanmal, version), KR_IOS_SLUG + "/index.html"))
    outputs.append((os.path.join(DOCS, KR_IOS_SLUG, "manifest.json"),
                    build_kr_manifest(KR_CFG, KR_IOS_SLUG), KR_IOS_SLUG + "/manifest.json"))
    outputs.append((APK_FLUENTIA_HTML,
                    build_apk_fluentia_html(source_text, version), "apk-src/fluentia/index.html"))
    outputs.append((APK_TH_HTML,
                    build_kr_html(hanmal_template, hanmal, version), "apk-src/th/index.html"))
    outputs.append((VERSION_FILE,
                    json.dumps({"version": version, "build": int(re.search(r"-v(\d+)", version).group(1)) if re.search(r"-v(\d+)", version) else 0, "display": "v" + str(max(1, (int(re.search(r"-v(\d+)", version).group(1)) - 67) if re.search(r"-v(\d+)", version) and int(re.search(r"-v(\d+)", version).group(1)) >= 68 else (int(re.search(r"-v(\d+)", version).group(1)) if re.search(r"-v(\d+)", version) else 1)))}, ensure_ascii=False) + "\n", "version.json"))

    # 예전 태국인용 웹앱(/Apuri/kr/)은 더 이상 공개하지 않는다. 남아 있으면 지운다.
    kr_dir = os.path.join(DOCS, "kr")
    if os.path.isdir(kr_dir):
        shutil.rmtree(kr_dir)
        copied.append("kr/ (removed)")
        changed = True
    for path, content, label in outputs:
        try:
            wrote = write_if_changed(path, content)
        except RuntimeError as e:
            sys.stderr.write("%s\n" % e)
            return 2
        if wrote:
            copied.append(label)
            changed = True

    os.makedirs(DOCS_AUDIO, exist_ok=True)
    # EN·JP·통합·TH 웹앱이 쓰는 오디오를 모두 docs/audio/ 에 둔다(APK 실시간 로딩용).
    want = (set(audio_names) | set(fluentia_jp_audio_names) | set(hanmal_audio_names) | set(d10_audio_names)
            | set(jp_news_audio_names) | set(en_news_audio_names) | set(d11_audio_names) | set(quizfix_audio_names)
            | set(d12_audio_names) | set(v45_audio_names) | set(d13_audio_names) | set(d14_audio_names))
    audio_jobs = ([(SRC_AUDIO, name) for name in audio_names]
                  + [(FLUENTIA_JP_AUDIO_SRC, name) for name in fluentia_jp_audio_names]
                  + [(HANMAL_AUDIO_SRC, name) for name in hanmal_audio_names]
                  + [(D10_AUDIO_SRC, name) for name in d10_audio_names]
                  + [(NEWS_AUDIO_SRC, name) for name in jp_news_audio_names]
                  + [(EN_NEWS_AUDIO_SRC, name) for name in en_news_audio_names]
                  + [(D11_AUDIO_SRC, name) for name in d11_audio_names]
                  + [(QUIZFIX_AUDIO_SRC, name) for name in quizfix_audio_names]
                  + [(D12_AUDIO_SRC, name) for name in d12_audio_names]
                  + [(V45_AUDIO_SRC, name) for name in v45_audio_names]
                  + [(D13_AUDIO_SRC, name) for name in d13_audio_names]
                  + [(D14_AUDIO_SRC, name) for name in d14_audio_names])
    for src_dir, name in audio_jobs:
        src = os.path.join(src_dir, name)
        dst = os.path.join(DOCS_AUDIO, name)
        ssize = os.path.getsize(src)
        if not os.path.isfile(dst) or os.path.getsize(dst) != ssize or _sha256(src) != _sha256(dst):
            shutil.copy2(src, dst)
            copied.append("audio/" + name)
            changed = True
    for name in os.listdir(DOCS_AUDIO):
        if name.endswith(".mp3") and name not in want:
            os.remove(os.path.join(DOCS_AUDIO, name))
            copied.append("audio/" + name + " (removed)")
            changed = True

    if prev_hash != cur_hash:
        with open(HASH_FILE, "w", encoding="utf-8") as f:
            f.write(cur_hash + "\n")
        changed = True

    print("%s (%d files updated)" % ("changed" if changed else "unchanged", len(copied)))
    for c in copied:
        print("  " + c)

    if not args.push:
        return 0

    def git(*a):
        return subprocess.run(["git", "-C", ROOT] + list(a), check=True, capture_output=True, text=True)

    # 원격에 새 커밋(예: GitHub 웹에서 직접 올린 커밋)이 있으면 먼저 받아 둔다.
    pull = subprocess.run(
        ["git", "-C", ROOT, "pull", "--rebase", "--autostash", "origin", "main"],
        capture_output=True, text=True,
    )
    if pull.returncode != 0:
        sys.stderr.write("git pull failed: %s\n" % (pull.stderr or pull.stdout))
        return 1

    status = git("status", "--porcelain").stdout.strip()
    if not status:
        print("nothing to commit")
        return 0
    git("add", "-A")
    msg = args.message or "site: update from mini-app %s" % cur_hash[:12]
    git("commit", "-m", msg)
    git("push")
    print("pushed: %s" % msg)
    return 0


def _sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


if __name__ == "__main__":
    sys.exit(main())
