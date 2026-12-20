#!/usr/bin/env python3
"""안드로이드 4종 APK(Fluentia · EN · JP · TH)용 로컬 assets 준비 스크립트.

각 앱은 웹뷰가 외부 URL(GitHub Pages)에 의존하지 않고 assets/ 번들만으로 동작한다.
- fluentia : apk-src/fluentia/index.html + 뱅크 JSON 2종 + 메인 오디오 36개
- english  : docs/en/index.html          + 뱅크 JSON 2종 + 영어 오디오 24개
- japanese : docs/jp/index.html          + 뱅크 JSON 2종 + 일본어 오디오 60개(jp_* + fluentia_jp_*)
- thai     : apk-src/th/index.html(→ assets/kr/) + 한말 오디오 30개

만들어지는 위치: android-4apps/app/src/<flavor>/assets/ (gitignore 대상)
사용법: python3 github-lang-study/scripts/prepare_apk_assets.py
"""
import os
import re
import shutil
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DOCS = os.path.join(ROOT, "docs")
APK_SRC = os.path.join(ROOT, "apk-src")
SRC_APP = os.path.join(ROOT, "android-4apps", "app", "src")

AUDIO_REF_RE = re.compile(r"['\"`]([^'\"`]*?audio/([A-Za-z0-9_.\-]+\.mp3))['\"`]")

FLAVORS = {
    "fluentia": {
        "html": os.path.join(APK_SRC, "fluentia", "index.html"),
        "html_dest": "index.html",
        "banks": True,
        "audio_filter": lambda n: not n.startswith("hanmal_"),
        "audio_sources": [os.path.join(DOCS, "audio")],
    },
    "english": {
        "html": os.path.join(DOCS, "en", "index.html"),
        "html_dest": "en/index.html",
        "banks": True,
        "audio_filter": lambda n: n.startswith("en_"),
        "audio_sources": [os.path.join(DOCS, "audio")],
    },
    "japanese": {
        "html": os.path.join(DOCS, "jp", "index.html"),
        "html_dest": "jp/index.html",
        "banks": True,
        "audio_filter": lambda n: n.startswith("jp_") or n.startswith("fluentia_jp_"),
        "audio_sources": [os.path.join(DOCS, "audio")],
    },
    "thai": {
        "html": os.path.join(APK_SRC, "th", "index.html"),
        "html_dest": "kr/index.html",
        "banks": False,
        "audio_filter": lambda n: n.startswith("hanmal_"),
        "audio_sources": [os.path.join(ROOT, "hanmal_audio")],
    },
}

BANK_FILES = ["fluentia_en_banks.json", "fluentia_jp_banks.json"]


def find_audio(name, sources):
    for src_dir in sources:
        p = os.path.join(src_dir, name)
        if os.path.isfile(p):
            return p
    return None


def main():
    if not os.path.isdir(DOCS):
        sys.stderr.write("docs/ 폴더가 없습니다: %s\n" % DOCS)
        return 2
    total_bytes = 0
    for flavor, cfg in FLAVORS.items():
        html_path = cfg["html"]
        if not os.path.isfile(html_path):
            sys.stderr.write("[%s] HTML 이 없습니다: %s (sync_site.py 를 먼저 실행하세요)\n" % (flavor, html_path))
            return 2
        assets_dir = os.path.join(SRC_APP, flavor, "assets")
        if os.path.isdir(assets_dir):
            shutil.rmtree(assets_dir)
        os.makedirs(assets_dir, exist_ok=True)

        # 1) HTML
        dest = os.path.join(assets_dir, cfg["html_dest"])
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        shutil.copy2(html_path, dest)

        # 2) 뱅크 JSON + version.json (모든 앱이 ../version.json 또는 ./version.json 을 assets 루트에서 찾는다)
        if cfg["banks"]:
            for name in BANK_FILES:
                src = os.path.join(DOCS, name)
                if not os.path.isfile(src):
                    sys.stderr.write("[%s] 뱅크 JSON 이 없습니다: %s\n" % (flavor, src))
                    return 2
                shutil.copy2(src, os.path.join(assets_dir, name))
        version_json = os.path.join(DOCS, "version.json")
        if os.path.isfile(version_json):
            shutil.copy2(version_json, os.path.join(assets_dir, "version.json"))

        # 3) HTML 이 참조하는 오디오 중 이 앱에 필요한 것만 assets/audio/ 로 복사
        with open(html_path, "r", encoding="utf-8") as f:
            html = f.read()
        refs = sorted(set(m.group(2) for m in AUDIO_REF_RE.finditer(html)))
        wanted = [n for n in refs if cfg["audio_filter"](n)]
        if not wanted:
            sys.stderr.write("[%s] 복사할 오디오를 찾지 못했습니다\n" % flavor)
            return 2
        audio_out = os.path.join(assets_dir, "audio")
        os.makedirs(audio_out, exist_ok=True)
        missing = []
        for name in wanted:
            src = find_audio(name, cfg["audio_sources"])
            if not src:
                missing.append(name)
                continue
            shutil.copy2(src, os.path.join(audio_out, name))
        if missing:
            sys.stderr.write("[%s] 오디오 원본이 없습니다: %s\n" % (flavor, missing))
            return 2

        size = 0
        for dirpath, _, files in os.walk(assets_dir):
            for fn in files:
                size += os.path.getsize(os.path.join(dirpath, fn))
        total_bytes += size
        print("[%s] %s → %s | audio %d개 | %.2f MB" % (
            flavor, os.path.relpath(html_path, ROOT), os.path.relpath(assets_dir, ROOT),
            len(wanted), size / (1024 * 1024)))
    print("total %.2f MB" % (total_bytes / (1024 * 1024)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
