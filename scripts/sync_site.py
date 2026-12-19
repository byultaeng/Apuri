#!/usr/bin/env python3
"""피클 미니앱(mini-apps/lang-study) → GitHub Pages(docs/) 동기화 스크립트.

- mini-apps/lang-study/index.html 원본은 건드리지 않고 복사본에만 PWA 태그를 주입한다.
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

PWA_BLOCK = """<!-- PWA-INJECT-START -->
<link rel="manifest" href="./manifest.json">
<link rel="icon" type="image/png" sizes="192x192" href="./icons/icon-192.png">
<link rel="icon" type="image/png" sizes="512x512" href="./icons/icon-512.png">
<link rel="apple-touch-icon" sizes="180x180" href="./icons/apple-touch-icon.png">
<meta name="application-name" content="영어·일본어 공부">
<meta name="apple-mobile-web-app-title" content="영어·일본어 공부">
<meta name="mobile-web-app-capable" content="yes">
<script>
  if ('serviceWorker' in navigator) {
    window.addEventListener('load', function () {
      navigator.serviceWorker.register('./sw.js').catch(function () {});
    });
  }
</script>
<!-- PWA-INJECT-END -->
"""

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
    return stripped.replace("</head>", PWA_BLOCK + "</head>", 1)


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
    docs_html = build_docs_html(source_text)
    old_html = None
    if os.path.isfile(DOCS_HTML):
        with open(DOCS_HTML, "r", encoding="utf-8") as f:
            old_html = f.read()
    if old_html != docs_html:
        os.makedirs(DOCS, exist_ok=True)
        with open(DOCS_HTML, "w", encoding="utf-8") as f:
            f.write(docs_html)
        copied.append("index.html")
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
