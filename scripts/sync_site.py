#!/usr/bin/env python3
"""피클 미니앱(mini-apps/lang-study) → GitHub Pages(docs/) 동기화 스크립트.

- mini-apps/lang-study/index.html 원본은 건드리지 않고 복사본에만 PWA 태그를 주입한다.
- 한 번의 동기화로 같은 원본에서 3가지 버전을 함께 만든다.
    docs/index.html      영어·일본어 통합 (기존)
    docs/en/index.html   영어 전용  (+ docs/en/manifest.json)
    docs/jp/index.html   일본어 전용 (+ docs/jp/manifest.json)
  전용 페이지는 한 단계 하위 경로(/Apuri/en/, /Apuri/jp/)에서 열리므로
  오디오(audio/ → ../audio/), 아이콘(icons/ → ../icons/),
  manifest(./manifest.json), 서비스워커(../sw.js) 경로를 전용 경로에 맞추고,
  다른 언어 데이터(DATA.xx)는 스크립트에서 제거하고 복습함도 한 언어만 보여 준다.
- audio/*.mp3 를 docs/audio/ 로 복사한다.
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

# 전용 앱이 배포되는 GitHub Pages 경로 (manifest 의 start_url/scope 기준)
SITE_BASE = "/Apuri"

ICON_SPECS = [
    ("icon-192.png", "192x192", "any"),
    ("icon-512.png", "512x512", "any"),
    ("icon-maskable-512.png", "512x512", "maskable"),
]

# 앱 이름 3종 (docs/index.html · docs/en · docs/jp)
APP_NAME = "Fluentia"

PWA_BLOCK = """<!-- PWA-INJECT-START -->
<link rel="manifest" href="./manifest.json">
<link rel="icon" type="image/png" sizes="192x192" href="./icons/icon-192.png">
<link rel="icon" type="image/png" sizes="512x512" href="./icons/icon-512.png">
<link rel="apple-touch-icon" sizes="180x180" href="./icons/apple-touch-icon.png">
<meta name="application-name" content="%(app)s">
<meta name="apple-mobile-web-app-title" content="%(app)s">
<meta name="mobile-web-app-capable" content="yes">
<script>
  if ('serviceWorker' in navigator) {
    window.addEventListener('load', function () {
      navigator.serviceWorker.register('./sw.js').catch(function () {});
    });
  }
</script>
<!-- PWA-INJECT-END -->
""" % {"app": APP_NAME}

# 전용 앱(docs/en, docs/jp) 설정. 렌더 순서 = docs/index.html → en → jp
VARIANTS = {
    "en": {
        "lang": "en",
        "label": "영어",
        "title": "Fluentia EN",
        "h1": "📚 Fluentia EN",
        "short_name": "Fluentia EN",
        "manifest_name": "Fluentia EN",
        "manifest_desc": "매일 오전 6시에 새 Day가 추가되는 영어 전용 공부 앱. Day별 단어 10개, 문법, 문장 6개와 복습함을 제공합니다.",
        "theme_color": "#2563EB",
        "review_tag": "복습함 (영어)",
    },
    "jp": {
        "lang": "jp",
        "label": "일본어",
        "title": "Kotoba",
        "h1": "📚 Kotoba",
        "short_name": "Kotoba",
        "manifest_name": "Kotoba",
        "manifest_desc": "매일 오전 6시에 새 Day가 추가되는 일본어 전용 공부 앱. Day별 단어 10개, 문법, 문장 6개와 복습함을 제공합니다.",
        "theme_color": "#E11D48",
        "review_tag": "복습함 (일본어)",
    },
}

INJECT_RE = re.compile(r"<!-- PWA-INJECT-START -->.*?<!-- PWA-INJECT-END -->\n?", re.S)


def source_hash():
    """원본 mini-app 콘텐츠(HTML + 오디오 목록/크기/해시)의 지문."""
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
    return h.hexdigest(), names


def build_docs_html(source_text):
    stripped = INJECT_RE.sub("", source_text)
    if "</head>" not in stripped:
        raise RuntimeError("index.html 에 </head> 태그가 없습니다")
    stripped = _sub_once(r"<title>[^<]*</title>",
                         lambda m: "<title>%s</title>" % APP_NAME, stripped, "<title>")
    return stripped.replace("</head>", PWA_BLOCK + "</head>", 1)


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
<script>
  if ('serviceWorker' in navigator) {
    window.addEventListener('load', function () {
      // 루트(/Apuri/sw.js)의 서비스워커가 /Apuri/ 전체를 담당한다.
      navigator.serviceWorker.register('../sw.js').catch(function () {});
    });
  }
</script>
<!-- PWA-INJECT-END -->
""" % {"short": cfg["short_name"]}


def build_variant_html(source_text, cfg):
    """원본 복사본을 한 언어 전용 앱으로 바꾼다. (원본 파일은 건드리지 않는다)"""
    lang = cfg["lang"]
    other = "jp" if lang == "en" else "en"
    s = INJECT_RE.sub("", source_text)

    # 1) 제목·헤더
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

    # 4) 복습함은 이 언어 항목만
    s = _sub_once(r"\['en', 'jp'\]\.forEach\(lang => \{",
                  lambda m: "['%s'].forEach(lang => {" % lang, s, "복습함 언어 목록")
    s = _sub_once(r"복습함 \(영어 \+ 일본어\)", lambda m: cfg["review_tag"], s, "복습함 제목")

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

    # 7) 오디오 경로: 한 단계 위 ../audio/ 로
    s = re.sub(r"(['\"`])audio/", lambda m: m.group(1) + "../audio/", s)
    if re.search(r"['\"`]audio/", s):
        raise RuntimeError("전용 앱 변환 실패: ../ 로 바꾸지 못한 audio/ 경로가 있습니다")

    # 8) 전용 PWA 태그 주입
    if "</head>" not in s:
        raise RuntimeError("index.html 에 </head> 태그가 없습니다")
    return s.replace("</head>", variant_pwa_block(cfg) + "</head>", 1)


def build_variant_manifest(cfg):
    manifest = {
        "name": cfg["manifest_name"],
        "short_name": cfg["short_name"],
        "description": cfg["manifest_desc"],
        "lang": "ko",
        "dir": "ltr",
        "start_url": "%s/%s/" % (SITE_BASE, cfg["lang"]),
        "scope": "%s/%s/" % (SITE_BASE, cfg["lang"]),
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

    cur_hash, audio_names = source_hash()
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

    # 통합본 + 영어 전용 + 일본어 전용을 같은 원본에서 한 번에 만든다.
    outputs = [(DOCS_HTML, build_docs_html(source_text), "index.html")]
    for lang, cfg in VARIANTS.items():
        outputs.append((os.path.join(DOCS, lang, "index.html"),
                        build_variant_html(source_text, cfg), lang + "/index.html"))
        outputs.append((os.path.join(DOCS, lang, "manifest.json"),
                        build_variant_manifest(cfg), lang + "/manifest.json"))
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
    want = set(audio_names)
    for name in audio_names:
        src = os.path.join(SRC_AUDIO, name)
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
