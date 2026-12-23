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
# 운영자는 notices.json 의 notices 배열 맨 앞에 {id, date, title, body, audience?} (작성자는 표시하지 않음) 를 추가해 커밋한다.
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
      meta.textContent = n.date || '';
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
      .filter(function (n) { return n && (!n.audience || n.audience === 'all' || n.audience === APP_KEY || (n.audience === 'en' && APP_KEY === 'all')); })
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
                      "en: { A1: '왕초보', A2: '입문', B1: '초급', B2: '중급', C1: '고급', C2: '고급' } /* fluentia-label-fix-v7 */",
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
    s = inject_auto_refresh(s)
    s = inject_day_rename(s)
    s = inject_version_status(s)
    s = fix_en_quiz_minor(s)
    s = s.replace('<p id="settingsVersion">', '<p id="settingsVersion" style="text-align:right">')  # 앱 버전 오른쪽 정렬
    s = s.replace("meta.textContent = n.date || '';",
                  "meta.textContent = n.date || '';")
    s = s.replace(" }", " }")
    s = s.replace("(라스·피스·뮤즈)", "(라스·피스·뮤즈)")
    s = s.replace("return n && (!n.audience || n.audience === 'all' || n.audience === APP_KEY || (n.audience === 'en' && APP_KEY === 'all'));",
                  "return n && (!n.audience || n.audience === 'all' || n.audience === APP_KEY || (n.audience === 'en' && APP_KEY === 'all'));")
    s = s.replace("fluentia_jp_level|fluentia_en_level|fluentia_today_count|fluentia_daily_goal)",
                  "fluentia_jp_level|fluentia_en_level|fluentia_today_count|fluentia_daily_goal)")
    if "settingsExtraSec" in s:
        return inject_notice_close(inject_th_settings(s))
    anchor = '      <div class="settings-sec">\n        <h3>학습 기록</h3>'
    if anchor not in s:
        raise RuntimeError("설정 추가 주입 실패: 학습 기록 섹션을 찾지 못했습니다")
    s = s.replace(anchor, SETTINGS_EXTRA_HTML + anchor, 1)
    s = _sub_once(r"</body>", lambda m: SETTINGS_EXTRA_JS + "</body>", s, "설정 추가 JS")
    return inject_notice_close(inject_th_settings(s))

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


def build_hub_html(version):
    """docs/index.html — /Apuri/ 허브 대신 /Apuri/jp/ 로 바로 이동하는 리다이렉트 HTML.

    b0e1313 에서 허브를 리다이렉트로 바꾼 뒤에도 다음 동기화가 예전 허브로 덮어쓰지 않도록
    반환 문자열을 docs/index.html 과 완전히 동일하게 고정한다. version 인자는 호출부 호환용.
    """
    return """<!DOCTYPE html>
<html lang="ko">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Fluentia JP로 이동 중…</title>
<link rel="canonical" href="https://byultaeng.github.io/Apuri/jp/">
<meta http-equiv="refresh" content="0; url=./jp/">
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
    if "</head>" not in stripped:
        raise RuntimeError("index.html 에 </head> 태그가 없습니다")
    stripped = _sub_once(r"<title>[^<]*</title>",
                         lambda m: "<title>%s</title>" % APP_NAME, stripped, "<title>")
    stripped = inject_version(stripped, version, False)
    # apk-src 원본은 manifest·SW 등록 없이 GA 만 넣는다. docs/all 은 build_all_html 이 따로 만든다.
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
    s = inject_pos_scope(s, "all")
    s = _sub_once(r"<title>[^<]*</title>", lambda m: "<title>%s</title>" % APP_NAME, s, "<title>")
    # 한 단계 하위 경로(/Apuri/all/) 기준: 오디오·뱅크 JSON·version.json 을 한 단계 위로
    s = re.sub(r"(['\"`])audio/", lambda m: m.group(1) + "../audio/", s)
    if re.search(r"['\"`]audio/", s):
        raise RuntimeError("통합 앱 변환 실패: ../ 로 바꾸지 못한 audio/ 경로가 있습니다")
    s = _sub_once(r"/\\/\(en\|jp\)\\/", lambda m: r"/\/(en|jp|all)\/", s, "뱅크 JSON 경로")
    s = inject_version(s, version, True)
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
