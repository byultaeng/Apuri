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
        "manifest_desc": "매일 오전 6시에 새 Day가 추가되는 영어 전용 공부 앱. Day별 단어 10개, 문법 3~4개, 문장 6~7개, 퀴즈 5문제와 복습함을 제공합니다.",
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
        "manifest_desc": "매일 오전 6시에 새 Day가 추가되는 일본어 전용 공부 앱. Day별 단어 10개, 문법 3~4개, 문장 6~7개, 퀴즈 5문제와 복습함을 제공합니다.",
        "theme_color": "#E11D48",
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
    # 뱅크 JSON(검수 완료 데이터)도 지문에 넣어, 데이터가 바뀌면 배포 버전이 올라가게 한다.
    h.update(b"\0banks\0")
    for name in ("fluentia_jp_banks.json", "fluentia_en_banks.json"):
        p = os.path.join(DOCS, name)
        if os.path.isfile(p):
            with open(p, "rb") as f:
                h.update(name.encode("utf-8"))
                h.update(b":")
                h.update(hashlib.sha256(f.read()).digest())
    return h.hexdigest(), names, knames, hnames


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
<meta name="description" content="매일 오전 6시에 새 Day가 추가되는 언어 학습 앱 Fluentia. 영어 Fluentia EN과 일본어 Fluentia JP로 바로 시작하세요.">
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
    --jp: #E11D48;
    --jp-soft: #FFE4E6;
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
      --jp: #FB7185;
      --jp-soft: #4C0519;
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
    padding: 18px 18px 16px; color: inherit; text-decoration: none; box-shadow: var(--shadow);
    transition: transform 0.12s ease, border-color 0.12s ease;
  }
  .card:active { transform: scale(0.99); }
  .card:focus-visible { outline: none; box-shadow: 0 0 0 3px var(--en-soft); }
  .card-en:hover { border-color: var(--en); }
  .card-jp:hover { border-color: var(--jp); }
  .card-en:focus-visible { box-shadow: 0 0 0 3px var(--en-soft); }
  .card-jp:focus-visible { box-shadow: 0 0 0 3px var(--jp-soft); }
  .badge {
    align-self: flex-start; font-size: 11px; font-weight: 800; letter-spacing: 0.6px;
    padding: 4px 9px; border-radius: 999px;
  }
  .card-en .badge { background: var(--en-soft); color: var(--en-ink); }
  .card-jp .badge { background: var(--jp-soft); color: var(--jp); }
  .card h2 { margin: 2px 0 0; font-size: 21px; font-weight: 800; }
  .card .desc { margin: 0; font-size: 13.5px; color: var(--ink-muted); }
  .feats { display: flex; flex-wrap: wrap; gap: 6px; margin: 4px 0 0; padding: 0; list-style: none; }
  .feats li {
    font-size: 11.5px; font-weight: 700; padding: 4px 8px; border-radius: 9px;
    background: var(--surface-sub); color: var(--ink-muted);
  }
  .cta {
    margin-top: 8px; font-size: 14.5px; font-weight: 800;
  }
  .card-en .cta { color: var(--en); }
  .card-jp .cta { color: var(--jp); }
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
      <p>매일 오전 6시, 새로운 Day가 추가되는 언어 학습 앱</p>
    </div>
  </header>

  <section class="cards" aria-label="언어 선택">
    <a class="card card-en" href="./en/">
      <span class="badge">ENGLISH</span>
      <h2>Fluentia EN</h2>
      <p class="desc">영어 전용 학습 앱. 매일 새 Day가 추가되고 단어·문법·문장·퀴즈로 복습까지 이어집니다.</p>
      <ul class="feats"><li>단어 10</li><li>문법 3~4</li><li>문장 6~7</li><li>퀴즈 5</li><li>복습함</li></ul>
      <span class="cta">Fluentia EN 바로가기 →</span>
    </a>
    <a class="card card-jp" href="./jp/">
      <span class="badge">日本語 · JLPT N5~N1</span>
      <h2>Fluentia JP</h2>
      <p class="desc">일본어 전용 학습 앱. N5·N4·N3·N2·N1 급수별 Day로 단어·문법·문장·퀴즈를 공부합니다.</p>
      <ul class="feats"><li>N5~N1 급수</li><li>단어 10</li><li>문법 3~4</li><li>문장 6~7</li><li>퀴즈 5</li></ul>
      <span class="cta">Fluentia JP 바로가기 →</span>
    </a>
  </section>

  <section class="apk" aria-label="안드로이드 앱 다운로드">
    <h3>📱 안드로이드 앱 (APK)</h3>
    <p>앱을 열면 최신 웹앱을 실시간으로 불러옵니다. 인터넷 연결이 필요합니다.</p>
    <div class="dl-grid">
      <a href="https://github.com/byultaeng/Apuri/releases/latest/download/Fluentia.apk"><b>Fluentia</b><span>영어·일본어 통합</span></a>
      <a href="https://github.com/byultaeng/Apuri/releases/latest/download/Fluentia-EN.apk"><b>Fluentia EN</b><span>영어 전용</span></a>
      <a href="https://github.com/byultaeng/Apuri/releases/latest/download/Fluentia-JP.apk"><b>Fluentia JP</b><span>일본어 전용 (N5~N1)</span></a>
      <a href="https://github.com/byultaeng/Apuri/releases/latest/download/Fluentia-TH.apk"><b>Fluentia TH</b><span>태국인용 한국어 학습</span></a>
    </div>
  </section>

  <footer>학습 기록은 이 기기에만 저장됩니다.</footer>
</main>
</body>
</html>
"""



# ---- 설정창 + 공지사항 (원본 mini-apps/lang-study 에 역반영된 설정창을 생성물에 맞춰 준다) ----
# 공지 데이터는 docs/notices.json 한 파일. 작성 권한은 저장소 쓰기 권한자(뮤즈2·피스·뮤즈)로 통제되며,
# 앱 안에는 입력칸을 두지 않는다(정적 페이지에서는 작성자 인증이 불가능하기 때문).
# 운영자는 notices.json 의 notices 배열 맨 앞에 {id, date, title, body, author, audience?} 를 추가해 커밋한다.
# audience 를 생략하면 전 앱, "en"/"jp"/"th"/"all" 이면 해당 앱에만 표시된다.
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
"""

SETTINGS_JS = """<script>
/* ---- 설정창 + 공지사항. 공지는 notices.json 을 읽어 표시만 한다.
   작성은 저장소 쓰기 권한자(뮤즈2·피스·뮤즈)만 파일 커밋으로 한다.
   피클 미니앱·오프라인에서는 아래 INLINE_NOTICES 기본 공지를 보여 준다. ---- */
(function () {
  var NOTICES_URL = '__NOTICES_URL__';
  var APP_KEY = '__APP_KEY__';
  var INLINE_NOTICES = [
    { id: '2026-12-21-settings-notice', date: '2026-12-21', title: '설정·공지사항이 생겼어요', body: '헤더의 ⚙️ 버튼에서 테마·글자 크기를 바꾸고 공지사항을 확인할 수 있어요.', author: '뮤즈2' }
  ];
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

  function renderNotices(list) {
    var box = document.getElementById('noticeList');
    if (!box) return;
    box.textContent = '';
    if (!list.length) {
      var empty = document.createElement('p');
      empty.textContent = '아직 공지사항이 없어요.';
      box.appendChild(empty);
      return;
    }
    list.forEach(function (n) {
      var item = document.createElement('article');
      item.className = 'notice-item';
      var meta = document.createElement('div');
      meta.className = 'notice-meta';
      meta.textContent = [n.date, n.author].filter(Boolean).join(' · ');
      var title = document.createElement('div');
      title.className = 'notice-title';
      title.textContent = n.title || '';
      var body = document.createElement('p');
      body.className = 'notice-body';
      body.textContent = n.body || '';
      item.appendChild(meta); item.appendChild(title); item.appendChild(body);
      box.appendChild(item);
    });
  }
  function pickNotices(data) {
    return (data && Array.isArray(data.notices) ? data.notices : [])
      .filter(function (n) { return n && (!n.audience || n.audience === 'all' || n.audience === APP_KEY); })
      .sort(function (a, b) { return String(b.date || '').localeCompare(String(a.date || '')); });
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
        if (/^(lang_|quiz_|fluentia_favs_|fluentia_jp_level|fluentia_en_level)/.test(k)) localStorage.removeItem(k);
      });
    } catch (e) {}
    location.reload();
  });
})();
</script>
"""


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
        return s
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
        '        <p id="settingsVersion"></p>\n'
        '      </div>\n'
        '    </div>\n'
        '  </div>\n'
    )
    s = s[:m.start()] + overlay + s[m.end():]
    js = SETTINGS_JS.replace("__NOTICES_URL__", notices_url).replace("__APP_KEY__", app_key)
    s = _sub_once(r"</body>\s*</html>\s*$", lambda _m: js + "</body>\n</html>\n", s, "설정창 JS")
    return s


EN_QUIZ50_JS = '/* ---- 영어 토익 Part 5 유형·난이도 참고 자체 제작 추가 문항 (단계별 10문항) ---- */\n(function () {\n  var Q = {\n  "en": [\n    {\n      "id": "enq101",\n      "q": "The documents ___ already been sent to the client.",\n      "choices": [\n        "have",\n        "has",\n        "had been",\n        "were be"\n      ],\n      "ans": 0,\n      "exp": "복수 주어와 현재완료 수동태는 have been sent예요."\n    },\n    {\n      "id": "enq102",\n      "q": "___ the bad weather, the event went ahead as planned.",\n      "choices": [\n        "Unless",\n        "Despite",\n        "Although",\n        "Because"\n      ],\n      "ans": 1,\n      "exp": "명사구 앞에는 Despite(~에도 불구하고)를 써요."\n    },\n    {\n      "id": "enq103",\n      "q": "You won\'t pass the test ___ you study harder.",\n      "choices": [\n        "when",\n        "because",\n        "unless",\n        "if"\n      ],\n      "ans": 2,\n      "exp": "unless는 \'~하지 않으면\'이라는 뜻이에요."\n    },\n    {\n      "id": "enq104",\n      "q": "I had my car ___ at the shop yesterday.",\n      "choices": [\n        "repairing",\n        "to repair",\n        "repair",\n        "repaired"\n      ],\n      "ans": 3,\n      "exp": "have + 목적어 + 과거분사는 \'~을 수리받다\'예요."\n    },\n    {\n      "id": "enq105",\n      "q": "The report, ___ was written last week, is on your desk.",\n      "choices": [\n        "which",\n        "who",\n        "what",\n        "whose it"\n      ],\n      "ans": 0,\n      "exp": "사물을 꾸미는 관계대명사는 which예요."\n    },\n    {\n      "id": "enq106",\n      "q": "I\'m used to ___ up early for work.",\n      "choices": [\n        "get",\n        "getting",\n        "got",\n        "gets"\n      ],\n      "ans": 1,\n      "exp": "be used to 뒤에는 동명사가 와요."\n    },\n    {\n      "id": "enq107",\n      "q": "The more you practice, ___ you get.",\n      "choices": [\n        "the best",\n        "more better",\n        "the better",\n        "better"\n      ],\n      "ans": 2,\n      "exp": "\'~할수록 더 ~하다\'는 the 비교급, the 비교급이에요."\n    },\n    {\n      "id": "enq108",\n      "q": "She suggested ___ the meeting to Friday.",\n      "choices": [\n        "to move",\n        "moved",\n        "move",\n        "moving"\n      ],\n      "ans": 3,\n      "exp": "suggest 뒤에는 동명사 moving이 자연스러워요."\n    },\n    {\n      "id": "enq109",\n      "q": "By the time we arrived, the movie ___.",\n      "choices": [\n        "had already started",\n        "starts",\n        "has start",\n        "already started"\n      ],\n      "ans": 0,\n      "exp": "과거의 한 시점보다 먼저 일어난 일은 had + 과거분사예요."\n    },\n    {\n      "id": "enq110",\n      "q": "Please fill ___ this form and sign at the bottom.",\n      "choices": [\n        "over",\n        "out",\n        "up to",\n        "in to"\n      ],\n      "ans": 1,\n      "exp": "양식을 작성하는 표현은 fill out이에요."\n    }\n  ],\n  "ena": [\n    {\n      "id": "enaq101",\n      "q": "___ the initial setbacks, the project was completed ahead of schedule.",\n      "choices": [\n        "Notwithstanding",\n        "Nevertheless",\n        "However",\n        "Whereas"\n      ],\n      "ans": 0,\n      "exp": "명사구 앞에는 Notwithstanding(~에도 불구하고)이 와요."\n    },\n    {\n      "id": "enaq102",\n      "q": "The findings are ___ with earlier studies on the same topic.",\n      "choices": [\n        "consistency",\n        "consistent",\n        "consisted",\n        "consisting"\n      ],\n      "ans": 1,\n      "exp": "be consistent with는 \'~와 일치하다\'예요."\n    },\n    {\n      "id": "enaq103",\n      "q": "Rarely ___ such a clear explanation from a manager.",\n      "choices": [\n        "heard I have",\n        "I heard have",\n        "have I heard",\n        "I have heard"\n      ],\n      "ans": 2,\n      "exp": "Rarely로 시작하면 have I heard처럼 도치돼요."\n    },\n    {\n      "id": "enaq104",\n      "q": "It is essential that every applicant ___ the form in full.",\n      "choices": [\n        "completes",\n        "completed",\n        "completing",\n        "complete"\n      ],\n      "ans": 3,\n      "exp": "essential that 뒤에는 동사원형 complete를 써요."\n    },\n    {\n      "id": "enaq105",\n      "q": "The proposal was rejected on the ___ that it cost too much.",\n      "choices": [\n        "grounds",\n        "grounding",\n        "grounded",\n        "grounds of"\n      ],\n      "ans": 0,\n      "exp": "on the grounds that은 \'~라는 이유로\'예요."\n    },\n    {\n      "id": "enaq106",\n      "q": "___ for her quick thinking, the problem could have been much worse.",\n      "choices": [\n        "Unless it had",\n        "Had it not been",\n        "If it was not",\n        "Were it not be"\n      ],\n      "ans": 1,\n      "exp": "Had it not been for는 \'~가 없었다면\'이라는 가정법이에요."\n    },\n    {\n      "id": "enaq107",\n      "q": "The two departments work in close ___ with each other.",\n      "choices": [\n        "collaborative",\n        "collaborated",\n        "collaboration",\n        "collaborate"\n      ],\n      "ans": 2,\n      "exp": "in close collaboration with는 \'긴밀히 협력해\'예요."\n    },\n    {\n      "id": "enaq108",\n      "q": "Sales rose sharply, ___ expectations for the quarter.",\n      "choices": [\n        "exceeded",\n        "exceeds",\n        "exceed",\n        "exceeding"\n      ],\n      "ans": 3,\n      "exp": "앞 문장의 결과를 잇는 분사구문 exceeding이에요."\n    },\n    {\n      "id": "enaq109",\n      "q": "The contract is ___ upon both parties once signed.",\n      "choices": [\n        "binding",\n        "bound to sign",\n        "binds",\n        "binded"\n      ],\n      "ans": 0,\n      "exp": "be binding upon은 \'~에게 구속력이 있다\'예요."\n    },\n    {\n      "id": "enaq110",\n      "q": "She was reluctant to ___ blame for a mistake she did not make.",\n      "choices": [\n        "give",\n        "take",\n        "make",\n        "do"\n      ],\n      "ans": 1,\n      "exp": "take blame for는 \'~에 대한 책임을 지다\'예요."\n    }\n  ],\n  "eni": [\n    {\n      "id": "eniq101",\n      "q": "I have worked here ___ 2021.",\n      "choices": [\n        "since",\n        "from",\n        "at",\n        "for"\n      ],\n      "ans": 0,\n      "exp": "특정 시점 2021 앞에는 since를 써요."\n    },\n    {\n      "id": "eniq102",\n      "q": "The new office is ___ than the old one.",\n      "choices": [\n        "quiet",\n        "quieter",\n        "quietest",\n        "quietly"\n      ],\n      "ans": 1,\n      "exp": "than이 있으니 비교급 quieter예요."\n    },\n    {\n      "id": "eniq103",\n      "q": "You look tired. You ___ take a short break.",\n      "choices": [\n        "used",\n        "supposed",\n        "should",\n        "would rather to"\n      ],\n      "ans": 2,\n      "exp": "조언할 때는 should + 동사원형이에요."\n    },\n    {\n      "id": "eniq104",\n      "q": "She decided ___ the job offer.",\n      "choices": [\n        "accepting",\n        "accepted",\n        "accept",\n        "to accept"\n      ],\n      "ans": 3,\n      "exp": "decide 뒤에는 to부정사가 와요."\n    },\n    {\n      "id": "eniq105",\n      "q": "The package ___ delivered this morning.",\n      "choices": [\n        "was",\n        "were",\n        "is be",\n        "has"\n      ],\n      "ans": 0,\n      "exp": "과거 수동태는 was + 과거분사예요."\n    },\n    {\n      "id": "eniq106",\n      "q": "The woman ___ answered the phone was very kind.",\n      "choices": [\n        "whom it",\n        "who",\n        "which",\n        "what"\n      ],\n      "ans": 1,\n      "exp": "사람을 꾸미는 관계대명사는 who예요."\n    },\n    {\n      "id": "eniq107",\n      "q": "We stayed home ___ it was raining hard.",\n      "choices": [\n        "but",\n        "or",\n        "because",\n        "so"\n      ],\n      "ans": 2,\n      "exp": "이유를 말할 때는 because예요."\n    },\n    {\n      "id": "eniq108",\n      "q": "If it rains tomorrow, we ___ the picnic.",\n      "choices": [\n        "canceled",\n        "would canceled",\n        "cancel",\n        "will cancel"\n      ],\n      "ans": 3,\n      "exp": "미래 조건문은 If + 현재, will + 동사원형이에요."\n    },\n    {\n      "id": "eniq109",\n      "q": "Please turn ___ the lights when you leave.",\n      "choices": [\n        "off",\n        "of",\n        "out of",\n        "down to"\n      ],\n      "ans": 0,\n      "exp": "불을 끄는 표현은 turn off예요."\n    },\n    {\n      "id": "eniq110",\n      "q": "He speaks English very ___.",\n      "choices": [\n        "good",\n        "well",\n        "better than",\n        "best"\n      ],\n      "ans": 1,\n      "exp": "동사 speaks를 꾸미는 부사 well이에요."\n    }\n  ],\n  "enm": [\n    {\n      "id": "enmq101",\n      "q": "All employees must comply ___ the new safety rules.",\n      "choices": [\n        "with",\n        "to",\n        "for",\n        "on"\n      ],\n      "ans": 0,\n      "exp": "comply with는 \'~을 준수하다\'라는 고정 표현이에요."\n    },\n    {\n      "id": "enmq102",\n      "q": "Only staff members are eligible ___ the training program.",\n      "choices": [\n        "of",\n        "for",\n        "to",\n        "with"\n      ],\n      "ans": 1,\n      "exp": "be eligible for는 \'~의 자격이 있다\'예요."\n    },\n    {\n      "id": "enmq103",\n      "q": "The price is subject ___ change without notice.",\n      "choices": [\n        "with",\n        "at",\n        "to",\n        "for"\n      ],\n      "ans": 2,\n      "exp": "be subject to는 \'~의 대상이다, 바뀔 수 있다\'예요."\n    },\n    {\n      "id": "enmq104",\n      "q": "___ had the meeting started when the fire alarm went off.",\n      "choices": [\n        "No sooner than",\n        "Scarcely than",\n        "Not until",\n        "Hardly"\n      ],\n      "ans": 3,\n      "exp": "Hardly had ~ when은 \'~하자마자\' 도치 구문이에요."\n    },\n    {\n      "id": "enmq105",\n      "q": "The manager suggested that the deadline ___ extended.",\n      "choices": [\n        "be",\n        "is",\n        "was being",\n        "extends"\n      ],\n      "ans": 0,\n      "exp": "suggest that 뒤에는 동사원형 be를 쓰는 가정법이에요."\n    },\n    {\n      "id": "enmq106",\n      "q": "If you had told me earlier, I ___ you now.",\n      "choices": [\n        "helped",\n        "could help",\n        "could have helped yesterday",\n        "will help"\n      ],\n      "ans": 1,\n      "exp": "과거 조건에 현재 결과가 이어지는 혼합 조건문이에요."\n    },\n    {\n      "id": "enmq107",\n      "q": "___ in simple language, the guide is easy for beginners.",\n      "choices": [\n        "Wrote",\n        "Writes",\n        "Written",\n        "Writing"\n      ],\n      "ans": 2,\n      "exp": "수동 의미의 분사구문이라 Written이 맞아요."\n    },\n    {\n      "id": "enmq108",\n      "q": "The company plans to ___ a new branch next spring.",\n      "choices": [\n        "opening",\n        "opened",\n        "opens to",\n        "open"\n      ],\n      "ans": 3,\n      "exp": "plan to 뒤에는 동사원형 open이에요."\n    },\n    {\n      "id": "enmq109",\n      "q": "Applications must be submitted in accordance ___ the guidelines.",\n      "choices": [\n        "with",\n        "to",\n        "for",\n        "by"\n      ],\n      "ans": 0,\n      "exp": "in accordance with는 \'~에 따라\'라는 표현이에요."\n    },\n    {\n      "id": "enmq110",\n      "q": "The new policy will take ___ from next month.",\n      "choices": [\n        "effects",\n        "effect",\n        "affect",\n        "effective"\n      ],\n      "ans": 1,\n      "exp": "take effect는 \'시행되다\'라는 표현이에요."\n    }\n  ],\n  "enz": [\n    {\n      "id": "enzq101",\n      "q": "The meeting ___ at ten o\'clock tomorrow.",\n      "choices": [\n        "is",\n        "are",\n        "be",\n        "were"\n      ],\n      "ans": 0,\n      "exp": "단수 주어 the meeting 뒤에는 is예요."\n    },\n    {\n      "id": "enzq102",\n      "q": "Please send the file ___ email.",\n      "choices": [\n        "to",\n        "by",\n        "at",\n        "on"\n      ],\n      "ans": 1,\n      "exp": "수단·방법은 by email처럼 by를 써요."\n    },\n    {\n      "id": "enzq103",\n      "q": "There ___ two boxes on the desk.",\n      "choices": [\n        "be",\n        "is",\n        "are",\n        "was"\n      ],\n      "ans": 2,\n      "exp": "복수 boxes가 있으니 there are예요."\n    },\n    {\n      "id": "enzq104",\n      "q": "She ___ to work by bus every day.",\n      "choices": [\n        "going",\n        "gone",\n        "go",\n        "goes"\n      ],\n      "ans": 3,\n      "exp": "주어 she의 현재 습관은 동사에 -s를 붙여 goes예요."\n    },\n    {\n      "id": "enzq105",\n      "q": "I can\'t open the door. Do you have ___ key?",\n      "choices": [\n        "the",\n        "any",\n        "a",\n        "an"\n      ],\n      "ans": 0,\n      "exp": "특정한 그 열쇠를 말하므로 the예요."\n    },\n    {\n      "id": "enzq106",\n      "q": "The store is ___ the station, just across the street.",\n      "choices": [\n        "nearer",\n        "near",\n        "nearly",\n        "nearest"\n      ],\n      "ans": 1,\n      "exp": "장소 앞에는 전치사 near(가까이에)를 써요."\n    },\n    {\n      "id": "enzq107",\n      "q": "We ___ the report yesterday.",\n      "choices": [\n        "finishing",\n        "finish",\n        "finished",\n        "finishes"\n      ],\n      "ans": 2,\n      "exp": "yesterday가 있으니 과거형 finished예요."\n    },\n    {\n      "id": "enzq108",\n      "q": "This bag is ___ than that one.",\n      "choices": [\n        "biggest",\n        "more big",\n        "big",\n        "bigger"\n      ],\n      "ans": 3,\n      "exp": "than이 있으면 비교급 bigger예요."\n    },\n    {\n      "id": "enzq109",\n      "q": "___ you help me carry this box?",\n      "choices": [\n        "Can",\n        "Are",\n        "Do",\n        "Is"\n      ],\n      "ans": 0,\n      "exp": "요청할 때는 Can you ~?가 자연스러워요."\n    },\n    {\n      "id": "enzq110",\n      "q": "He usually ___ lunch at noon.",\n      "choices": [\n        "eat",\n        "eats",\n        "eating",\n        "ate"\n      ],\n      "ans": 1,\n      "exp": "usually와 주어 he가 만나면 eats예요."\n    }\n  ]\n};\n  Object.keys(Q).forEach(function (lang) {\n    if (!DATA[lang] || !Array.isArray(DATA[lang].quizPool)) return;\n    Q[lang].forEach(function (q) {\n      if (!DATA[lang].quizPool.some(function (x) { return x.id === q.id; })) DATA[lang].quizPool.push(q);\n    });\n  });\n})();\n'


def inject_en_quiz50(s):
    """영어 단계별 추가 문항 50개를 생성물에 주입한다(원본에 이미 있으면 중복 방지)."""
    if "enzq101" in s:
        return s
    return _sub_once(r"\nfunction latestDay\(lang\) \{",
                     lambda m: "\n" + EN_QUIZ50_JS + "\nfunction latestDay(lang) {",
                     s, "영어 추가 퀴즈")

def build_hub_html(version):
    """docs/index.html — 언어 선택 허브. 통합앱 대신 EN·JP 바로가기와 APK 안내만 둔다."""
    html = HUB_TEMPLATE
    html = html.replace("__GA__", GA_BLOCK.rstrip("\n"))
    html = html.replace("__SW_WATCH__", SW_WATCH_JS % {"sw": "./sw.js"})
    html = html.replace("__APP_VERSION__", version)
    return html


def build_apk_fluentia_html(source_text, version):
    """통합 Fluentia APK 에 넣을 HTML. docs/ 에는 두지 않고 apk-src/fluentia/index.html 에만 쓴다."""
    stripped = INJECT_RE.sub("", source_text)
    stripped = BANKS_INLINE_RE.sub("", stripped)
    if "</head>" not in stripped:
        raise RuntimeError("index.html 에 </head> 태그가 없습니다")
    stripped = _sub_once(r"<title>[^<]*</title>",
                         lambda m: "<title>%s</title>" % APP_NAME, stripped, "<title>")
    stripped = inject_version(stripped, version, False)
    # apk-src 원본은 manifest·SW 등록 없이 GA 만 넣는다. docs/all 은 build_all_html 이 따로 만든다.
    stripped = inject_en_quiz50(stripped)
    stripped = inject_settings(stripped, "all", "https://byultaeng.github.io/Apuri/notices.json")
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
    s = _sub_once(r"<title>[^<]*</title>", lambda m: "<title>%s</title>" % APP_NAME, s, "<title>")
    # 한 단계 하위 경로(/Apuri/all/) 기준: 오디오·뱅크 JSON·version.json 을 한 단계 위로
    s = re.sub(r"(['\"`])audio/", lambda m: m.group(1) + "../audio/", s)
    if re.search(r"['\"`]audio/", s):
        raise RuntimeError("통합 앱 변환 실패: ../ 로 바꾸지 못한 audio/ 경로가 있습니다")
    s = _sub_once(r"/\\/\(en\|jp\)\\/", lambda m: r"/\/(en|jp|all)\/", s, "뱅크 JSON 경로")
    s = inject_version(s, version, True)
    s = inject_en_quiz50(s)
    s = inject_settings(s, "all", "../notices.json")
    if "</head>" not in s:
        raise RuntimeError("index.html 에 </head> 태그가 없습니다")
    return s.replace("</head>", variant_pwa_block(ALL_CFG) + "</head>", 1)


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

renderDays();
renderWord();
renderSent();
updateDayProgress();
"""

# 진입 스플래시 (EN·JP 전용 웹앱에만 넣는다. APK 가 불러오는 all·TH 와 미니앱 원본에는 넣지 않음) — fe50003 역반영
SPLASH_CSS = """
  /* 진입 스플래시: 아이콘 + 로딩 표시, 약 1초 뒤 사라진다 */
  #splash{position:fixed;inset:0;z-index:9999;background:var(--bg);display:flex;flex-direction:column;align-items:center;justify-content:center;gap:18px;transition:opacity .35s ease}
  #splash.hide{opacity:0;pointer-events:none}
  #splash img{width:112px;height:112px;border-radius:26px}
  #splash .splash-name{font-size:26px;font-weight:800;color:var(--ink)}
  #splash .splash-spin{width:44px;height:44px;border-radius:50%;border:5px solid var(--line);border-top-color:var(--accent);animation:splashSpin .8s linear infinite}
  #splash .splash-dots{font-size:20px;font-weight:700;color:var(--ink-muted);letter-spacing:4px}
  #splash .splash-dots span{animation:splashDot 1.2s infinite}
  #splash .splash-dots span:nth-child(2){animation-delay:.2s}
  #splash .splash-dots span:nth-child(3){animation-delay:.4s}
  @keyframes splashSpin{to{transform:rotate(360deg)}}
  @keyframes splashDot{0%,60%,100%{opacity:.25}30%{opacity:1}}
"""

SPLASH_HTML = """<div id="splash" role="status" aria-label="불러오는 중">
  <img src="../icons/icon-192.png" alt="%(title)s 아이콘">
  <div class="splash-name">%(title)s</div>
  <div class="splash-spin"></div>
  <div class="splash-dots"><span>●</span><span>●</span><span>●</span></div>
</div>
<script>
(function(){var t=Date.now();function hide(){var el=document.getElementById('splash');if(!el)return;var w=Math.max(0,2000-(Date.now()-t));setTimeout(function(){el.classList.add('hide');setTimeout(function(){el.remove();},400);},w);}if(document.readyState==='complete')hide();else window.addEventListener('load',hide);setTimeout(hide,3000);})();
</script>
"""


def inject_splash(s, cfg):
    """EN·JP 전용 웹앱 진입 스플래시: 스타일과 본문 주입."""
    # 테마 CSS 앞에 넣어 순서를 뮤즈 배포본(스플래시 → 테마)과 같게 둔다.
    s = _sub_once(r"\n  /\* ===== 테마", lambda m: SPLASH_CSS + m.group(0), s, "스플래시 CSS")
    return _sub_once(r"(<body[^>]*>\n)", lambda m: m.group(1) + SPLASH_HTML % {"title": cfg["title"]}, s, "스플래시 HTML")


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
    if "FLUENTIA_EN_" in s or "updateEnLevelBar" in s:
        raise RuntimeError("Fluentia JP 변환 실패: 영어 레벨 코드가 남아 있습니다")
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
    new_block = "const AUDIO_CLIPS = {\n" + m.group(1) + ",\n" + ",\n".join(lines) + "\n};"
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

    # 7) 오디오 경로: 한 단계 위 ../audio/ 로
    s = re.sub(r"(['\"`])audio/", lambda m: m.group(1) + "../audio/", s)
    if re.search(r"['\"`]audio/", s):
        raise RuntimeError("전용 앱 변환 실패: ../ 로 바꾸지 못한 audio/ 경로가 있습니다")

    # 8) 전용 PWA 태그 주입 (APP_VERSION·version.json 경로는 하위 디렉터리 기준으로)
    s = inject_version(s, version, True)
    if lang == "en":
        s = inject_en_quiz50(s)
    s = inject_settings(s, lang, "../notices.json")
    # 8.5) EN·JP 전용 웹앱 진입 스플래시 (아이콘 + 로딩 약 1초)
    s = inject_splash(s, cfg)
    if "</head>" not in s:
        raise RuntimeError("index.html 에 </head> 태그가 없습니다")
    return s.replace("</head>", variant_pwa_block(cfg) + "</head>", 1)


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
    if len(clips) != 3 * 5 * (10 + 6):
        raise RuntimeError("hanmal_levels.json audioClips 개수가 올바르지 않습니다: %d" % len(clips))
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

    cur_hash, audio_names, fluentia_jp_audio_names, hanmal_audio_names = source_hash()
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
                    json.dumps({"version": version}, ensure_ascii=False) + "\n", "version.json"))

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
    want = set(audio_names) | set(fluentia_jp_audio_names) | set(hanmal_audio_names)
    audio_jobs = ([(SRC_AUDIO, name) for name in audio_names]
                  + [(FLUENTIA_JP_AUDIO_SRC, name) for name in fluentia_jp_audio_names]
                  + [(HANMAL_AUDIO_SRC, name) for name in hanmal_audio_names])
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
