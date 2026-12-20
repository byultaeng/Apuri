#!/usr/bin/env python3
"""피클 미니앱 원본에 뱅크 JSON을 인라인으로 심는 스크립트.

피클 미니앱은 오프라인 페이지라 fetch로 docs/fluentia_*_banks.json을 읽지 못한다.
그래서 미니앱 원본 mini-apps/lang-study/index.html 안에
<!-- FLUENTIA-BANKS-INLINE-START --> … <!-- FLUENTIA-BANKS-INLINE-END -->
블록(<script id="fluentiaBanksInline" type="application/json">)으로 같은 데이터를 넣어 둔다.
GitHub Pages용 docs/*.html 은 sync_site.py 가 이 블록을 걷어내고 JSON을 fetch한다.

사용법:
  python3 github-lang-study/scripts/embed_miniapp_banks.py          # 갱신
  python3 github-lang-study/scripts/embed_miniapp_banks.py --check  # 달라졌는지만 확인 (0=다름, 1=같음)
"""
import argparse
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WORKSPACE = os.path.dirname(ROOT)
MINIAPP = os.path.join(WORKSPACE, "mini-apps", "lang-study", "index.html")
JP_JSON = os.path.join(ROOT, "docs", "fluentia_jp_banks.json")
EN_JSON = os.path.join(ROOT, "docs", "fluentia_en_banks.json")

START = "<!-- FLUENTIA-BANKS-INLINE-START -->"
END = "<!-- FLUENTIA-BANKS-INLINE-END -->"
BLOCK_RE = re.compile(re.escape(START) + r".*?" + re.escape(END) + r"\n?", re.S)


def build_block():
    data = {}
    for lang, path in (("jp", JP_JSON), ("en", EN_JSON)):
        with open(path, "r", encoding="utf-8") as f:
            data[lang] = json.load(f)
    payload = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    # </script> 로 스크립트가 일찍 끝나지 않게 이스케이프한다(JSON에서는 \/ 와 / 가 같다).
    payload = payload.replace("</", "<\\/")
    return "%s\n<script id=\"fluentiaBanksInline\" type=\"application/json\">%s</script>\n%s\n" % (START, payload, END)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    if not os.path.isfile(MINIAPP):
        sys.stderr.write("미니앱 원본을 찾을 수 없습니다: %s\n" % MINIAPP)
        return 2
    with open(MINIAPP, "r", encoding="utf-8") as f:
        html = f.read()
    block = build_block()
    if START in html:
        new_html, n = BLOCK_RE.subn(lambda m: block, html, count=1)
        if n != 1:
            sys.stderr.write("인라인 블록 시작/끝 마커가 맞지 않습니다.\n")
            return 2
    else:
        marker = "<script>\n/* 배포 버전"
        if marker not in html:
            sys.stderr.write("인라인 블록을 넣을 <script> 위치를 찾지 못했습니다.\n")
            return 2
        new_html = html.replace(marker, block + "\n" + marker, 1)
    changed = new_html != html
    if args.check:
        print("changed" if changed else "unchanged")
        return 0 if changed else 1
    if changed:
        tmp = MINIAPP + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            f.write(new_html)
        os.replace(tmp, MINIAPP)
    print("updated %s (%.1f KB)" % (MINIAPP, len(new_html.encode("utf-8")) / 1024.0) if changed else "unchanged")
    return 0


if __name__ == "__main__":
    sys.exit(main())
