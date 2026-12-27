# -*- coding: utf-8 -*-
"""Fluentia JP 📰 뉴스 탭 주입 (v36).

- `docs/jp/`·`docs/jp-ios/` (mode 'jp'): 6탭(단어·문법·퀴즈·목록·복습·뉴스), 레벨(N5~N1)별 뉴스 3건.
- `docs/all/`·`docs/all-ios/`·`apk-src/fluentia/` (mode 'all'): 일본어 선택(curLang === 'jp', N1)일 때만
  `📰 뉴스` 탭이 나타나고, 영어 선택 시에는 기존 5탭 그대로.
- 데이터: `jp_news.json`(날짜별 에디션·레벨별 3건), 오디오 클립: `jp_news_audio/jp_news_clips.json`.
- 피클 미니앱 원본(mini-apps/lang-study)은 건드리지 않는다.
"""
import json
import os
import re

NEWS_JSON_NAME = "jp_news.json"
NEWS_AUDIO_DIR = "jp_news_audio"
NEWS_CLIPS_JSON_NAME = "jp_news_clips.json"

NEWS_CSS = """  /* 📰 뉴스 탭 (Fluentia JP v36) — 6탭 한 줄 + 뉴스 카드·후리가나·해석·배속·스크립트 숨김 */
  .tabs.tabs-6 { grid-template-columns: repeat(6, minmax(0, 1fr)); gap: 4px; }
  .tabs.tabs-6 .tab-btn { font-size: clamp(10.5px, 2.95vw, 12.5px); letter-spacing: -0.45px; padding: 8px 0; }
  @media (max-width: 350px) {
    .tabs.tabs-6 .tab-btn { font-size: 9.4px; letter-spacing: -0.5px; }
  }
  .news-top { padding: 14px 16px; }
  .news-top-head { display: flex; align-items: baseline; justify-content: space-between; gap: 8px; flex-wrap: wrap; }
  .news-heading { font-size: 16px; font-weight: 800; letter-spacing: -0.2px; }
  .news-date-badge { display: inline-block; margin-left: 4px; padding: 2px 8px; border-radius: 999px; background: var(--jp-soft); color: var(--jp); font-size: 12px; font-weight: 800; vertical-align: middle; }
  .news-sub { margin-top: 4px; font-size: 12.5px; color: var(--ink-muted); font-weight: 600; }
  .news-tools { display: flex; flex-wrap: wrap; gap: 6px; margin-top: 10px; align-items: center; }
  .news-tools .filter-btn { flex: 0 0 auto; min-height: 38px; padding: 6px 11px; font-size: 12.5px; }
  .news-rate { display: inline-flex; align-items: center; gap: 4px; margin-left: auto; }
  .news-card-rate { margin: 0 0 10px; margin-left: 0; }
  .news-rate-label { font-size: 11.5px; color: var(--ink-muted); font-weight: 700; margin-right: 2px; }
  .news-rate-btn { border: 1.5px solid var(--line); background: var(--surface); color: var(--ink-muted); border-radius: 999px; padding: 6px 11px; min-height: 36px; font-size: 12.5px; font-weight: 800; font-family: inherit; cursor: pointer; line-height: 1; }
  .news-rate-btn.active { border-color: var(--jp); background: var(--jp-soft); color: var(--jp); }
  /* v82: 뉴스 날짜 선택 — 문법 탭 '학습 선택'과 같은 카드형 바텀시트 */
  .news-date-btn { position: relative; display: flex; align-items: center; gap: 8px; margin: 0 0 10px; }
  .news-date-btn-icon { flex: 0 0 auto; font-size: 15px; line-height: 1; }
  .news-date-btn .day-select-text { font-weight: 800; }
  #newsDateSheet .day-sheet { max-height: 80vh; }
  .news-date-opt { gap: 6px; }
  .news-opt-chips { display: flex; flex-wrap: wrap; gap: 4px; min-width: 0; }
  .news-opt-chip { display: inline-flex; align-items: center; max-width: 100%; padding: 1px 8px; border-radius: 999px; background: #F1F5F9; color: #475569; font-size: 11.5px; font-weight: 700; line-height: 1.55; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .day-opt.current .news-opt-chip { background: #DBEAFE; color: #1D4ED8; }
  @media (prefers-color-scheme: dark) {
    .news-opt-chip { background: #334155; color: #CBD5E1; }
    .day-opt.current .news-opt-chip { background: #1E3A8A; color: #BFDBFE; }
  }
  /* v82: 앱 ↔ 블로그 — 일본 여행 회화 가이드 링크 */
  .news-travel { margin-top: 14px; padding: 12px 12px 11px; border: 1.5px solid var(--line); border-radius: 16px; background: var(--surface); }
  .news-travel.hidden { display: none; }
  .news-travel-head { display: flex; align-items: baseline; justify-content: space-between; gap: 8px; flex-wrap: wrap; margin: 0 2px 8px; }
  .news-travel-title { font-size: 13.5px; font-weight: 800; color: var(--ink); letter-spacing: -0.1px; }
  .news-travel-sub { font-size: 11.5px; font-weight: 700; color: var(--ink-muted); }
  .news-travel-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 7px; }
  .news-travel-link { display: flex; align-items: center; gap: 7px; min-width: 0; padding: 9px 9px; border: 1px solid var(--line); border-radius: 12px; background: var(--surface-sub); color: var(--ink); text-decoration: none; }
  .news-travel-link:active { opacity: .82; }
  .news-travel-link:focus-visible { outline: none; border-color: var(--jp); box-shadow: 0 0 0 3px var(--jp-soft); }
  .ntl-emoji { flex: 0 0 auto; font-size: 17px; line-height: 1; }
  .ntl-text { display: flex; flex-direction: column; gap: 1px; min-width: 0; }
  .ntl-title { font-size: 12.5px; font-weight: 800; line-height: 1.3; color: var(--ink); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .ntl-sub { font-size: 11px; font-weight: 600; line-height: 1.3; color: var(--ink-muted); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .ntl-arrow { flex: 0 0 auto; margin-left: auto; font-size: 11px; font-weight: 800; color: var(--jp); }
  .news-card { padding: 16px; }
  .news-meta { display: flex; align-items: center; gap: 6px; flex-wrap: wrap; margin-bottom: 8px; font-size: 12px; color: var(--ink-muted); font-weight: 700; }
  .news-tag { background: var(--jp-soft); color: var(--jp); }
  .news-lvl { border: 1.5px solid var(--line); border-radius: 999px; padding: 1px 7px; font-size: 11.5px; }
  .news-date { margin-left: auto; }
  .news-title { font-size: 18px; line-height: 1.55; font-weight: 800; letter-spacing: -0.2px; margin: 2px 0 8px; }
  .news-body { font-size: 15.5px; line-height: 2.05; letter-spacing: 0.01em; margin: 0 0 10px; }
  .news-body ruby, .news-title ruby { ruby-position: over; }
  #tab-news.hide-furi rt { display: none; }
  .news-card.script-closed .news-body { display: none; }
  .news-script-hint { display: none; margin: 0 0 10px; padding: 9px 12px; border-radius: 12px; background: var(--surface-sub); border: 1px dashed var(--line); font-size: 13px; font-weight: 700; line-height: 1.5; color: var(--ink-muted); }
  .news-card.script-closed .news-script-hint { display: block; }
  .news-actions { display: flex; gap: 8px; flex-wrap: wrap; margin-bottom: 10px; }
  .news-actions .btn { flex: 1 1 140px; min-height: 44px; padding: 9px 12px; font-size: 14px; font-weight: 800; border-radius: 12px; }
  .news-actions .btn.news-restart-btn { flex: 0 0 auto; min-width: 92px; padding: 8px 10px; font-size: 13px; font-weight: 800; border: 1.5px solid var(--line); background: var(--surface); color: var(--ink); }
  .news-ko { margin: 4px 0 10px; padding: 12px 14px; border-radius: 14px; background: var(--surface-sub); border: 1px solid var(--line); }
  .news-ko-title { font-weight: 800; font-size: 15px; margin-bottom: 6px; }
  .news-ko-body { margin: 0; font-size: 14px; line-height: 1.65; color: var(--ink); }
  .news-words { margin: 8px 0 10px; }
  .news-words-head { font-size: 12.5px; font-weight: 800; color: var(--ink-muted); margin-bottom: 4px; }
  .news-words ul { list-style: none; margin: 0; padding: 0; display: grid; gap: 5px; }
  .news-words li { font-size: 13.5px; line-height: 1.5; }
  .nw-w { font-weight: 800; }
  .nw-r { color: var(--ink-muted); font-size: 12.5px; margin-left: 6px; }
  .nw-m { margin-left: 6px; }
  .news-src { display: inline-flex; align-items: center; min-height: 36px; font-size: 13px; font-weight: 800; color: var(--jp); text-decoration: none; }
  .news-src:hover, .news-src:active { text-decoration: underline; }
  .news-foot { font-size: 12px; color: var(--ink-muted); line-height: 1.55; margin: 4px 2px 0; }
"""

NEWS_SECTION_HTML = """  <!-- TAB 6: 📰 NEWS (NHK 실제 뉴스 레벨별 재작성 · 날짜별 에디션) -->
  <section id="tab-news" class="hidden">
    <button type="button" class="day-select news-date-btn hidden" id="newsDateBtn" aria-haspopup="dialog" aria-expanded="false" aria-controls="newsDateSheet" aria-label="뉴스 날짜 선택"><span class="news-date-btn-icon" aria-hidden="true">📅</span><span class="day-select-text" id="newsDateBtnText"></span><span class="day-select-caret" aria-hidden="true">▼</span></button>
    <div class="card news-top">
      <div class="news-top-head">
        <div class="news-heading">📰 오늘의 NHK 뉴스 <span class="news-date-badge" id="newsDateBadge">2026-12-25</span></div>
        <div class="news-sub" id="newsLevelLabel"></div>
      </div>
      <div class="news-tools">
        <button type="button" class="filter-btn news-tool-btn active" id="newsFuriBtn" aria-pressed="true">🈶 후리가나 숨기기</button>
      </div>
    </div>
    <div id="newsList"></div>
    <p class="news-foot">※ 실제 NHK 뉴스(NHK NEWS WEB)를 학습용으로 레벨에 맞게 다시 쓴 글입니다. 원문 기사는 각 카드의 링크에서 확인할 수 있어요.</p>
    <section class="news-travel" id="newsTravelGuide" aria-labelledby="newsTravelTitle">
      <div class="news-travel-head">
        <span class="news-travel-title" id="newsTravelTitle">✈️ 일본 여행 회화 가이드</span>
        <span class="news-travel-sub">상황별 해설 글 · 블로그</span>
      </div>
      <div class="news-travel-grid">
        <a class="news-travel-link" href="https://japanese-survival.tistory.com/10" target="_blank" rel="noopener noreferrer"><span class="ntl-emoji" aria-hidden="true">🛫</span><span class="ntl-text"><span class="ntl-title">공항</span><span class="ntl-sub">입국심사·환승</span></span><span class="ntl-arrow" aria-hidden="true">↗</span></a>
        <a class="news-travel-link" href="https://japanese-survival.tistory.com/12" target="_blank" rel="noopener noreferrer"><span class="ntl-emoji" aria-hidden="true">🚌</span><span class="ntl-text"><span class="ntl-title">공항→시내</span><span class="ntl-sub">버스·전철</span></span><span class="ntl-arrow" aria-hidden="true">↗</span></a>
        <a class="news-travel-link" href="https://japanese-survival.tistory.com/23" target="_blank" rel="noopener noreferrer"><span class="ntl-emoji" aria-hidden="true">🏨</span><span class="ntl-text"><span class="ntl-title">호텔</span><span class="ntl-sub">체크인·짐 맡기기</span></span><span class="ntl-arrow" aria-hidden="true">↗</span></a>
        <a class="news-travel-link" href="https://japanese-survival.tistory.com/24" target="_blank" rel="noopener noreferrer"><span class="ntl-emoji" aria-hidden="true">🍜</span><span class="ntl-text"><span class="ntl-title">식당·편의점</span><span class="ntl-sub">주문·계산</span></span><span class="ntl-arrow" aria-hidden="true">↗</span></a>
      </div>
    </section>
  </section>
  <!-- 📰 뉴스 날짜 선택 바텀시트 (v82 · 문법 탭 '학습 선택'과 같은 카드형) -->
  <div class="day-sheet-overlay hidden" id="newsDateSheet" role="dialog" aria-modal="true" aria-labelledby="newsDateSheetTitle">
    <div class="day-sheet">
      <div class="day-sheet-head">
        <h2 class="day-sheet-title" id="newsDateSheetTitle">📰 날짜 선택</h2>
        <button type="button" class="day-sheet-close" id="newsDateSheetClose" aria-label="닫기">×</button>
      </div>
      <div class="day-sheet-scroll" id="newsDateSheetList" role="listbox" aria-label="뉴스 날짜 목록"></div>
    </div>
  </div>

"""

NEWS_JS = r"""
/* ---- 📰 Fluentia JP 뉴스 탭: NHK 실제 뉴스 레벨별 재작성 (v36) ---- */
(function () {
  var JP_NEWS = __JP_NEWS_DATA__;
  var NEWS_ALL_MODE = __NEWS_ALL_MODE__;
  var FURI_KEY = 'fluentia_jp_news_furigana';
  var RATE_KEY_NEWS = 'fluentia_audio_rate';
  var newsDate = (JP_NEWS.dates && JP_NEWS.dates[0]) || '';
  var newsKoOpen = {};
  var newsScriptOpen = {};
  var newsFuriOn = true;
  try { newsFuriOn = localStorage.getItem(FURI_KEY) !== '0'; } catch (e) {}

  function newsTabEl() { return document.getElementById('tab-news'); }
  function newsAvailable() {
    if (!NEWS_ALL_MODE) return true;
    return curLang === 'jp';
  }
  function newsLevel() {
    if (NEWS_ALL_MODE) return 'N1';
    var lv = (typeof FLUENTIA_JP_LANG_TO_LEVEL !== 'undefined') ? FLUENTIA_JP_LANG_TO_LEVEL[curLang] : '';
    return lv || 'N1';
  }
  function newsItems() {
    var ed = JP_NEWS.byDate[newsDate] || {};
    return ed[newsLevel()] || [];
  }
  function escHtml(s) {
    return String(s == null ? '' : s)
      .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;').replace(/'/g, '&#39;');
  }
  function newsRate() {
    var r = 1;
    try { r = parseFloat(localStorage.getItem(RATE_KEY_NEWS)); } catch (e) {}
    return (r === 0.8 || r === 1.2) ? r : 1;
  }
  function markNewsRate() {
    /* 카드별 배속 버튼 + 설정창 배속 버튼 모두 같은 fluentia_audio_rate 값으로 동기화 */
    var r = newsRate();
    var btns = document.querySelectorAll('[data-audio-rate]');
    for (var i = 0; i < btns.length; i++) {
      var on = parseFloat(btns[i].getAttribute('data-audio-rate')) === r;
      btns[i].classList.toggle('active', on);
      btns[i].setAttribute('aria-pressed', on ? 'true' : 'false');
    }
  }
  function applyFurigana() {
    var el = newsTabEl();
    if (!el) return;
    el.classList.toggle('hide-furi', !newsFuriOn);
    var btn = document.getElementById('newsFuriBtn');
    if (btn) {
      btn.textContent = newsFuriOn ? '🈶 후리가나 숨기기' : '🈶 후리가나 보기';
      btn.setAttribute('aria-pressed', newsFuriOn ? 'true' : 'false');
      btn.classList.toggle('active', newsFuriOn);
    }
  }
  function updateNewsTabVisibility() {
    var btn = document.getElementById('tabNewsBtn');
    var bar = document.querySelector('.tabs');
    var avail = newsAvailable();
    if (btn) btn.classList.toggle('hidden', !avail);
    if (bar) bar.classList.toggle('tabs-6', NEWS_ALL_MODE ? avail : true);
  }
  /* v82: 뉴스 날짜 선택 — 문법 탭 '학습 선택'과 같은 카드형 바텀시트 (최신순 10개씩 묶어 접기/펼치기 · v92) */
  var newsDateGroupOpen = {};
  var NEWS_WEEKDAYS_KO = ['일', '월', '화', '수', '목', '금', '토'];
  function newsParseDate(s) {
    var p = String(s || '').split('-');
    if (p.length < 3) return null;
    var y = parseInt(p[0], 10), m = parseInt(p[1], 10), d = parseInt(p[2], 10);
    if (!y || !m || !d) return null;
    return new Date(y, m - 1, d);
  }
  function newsDateLabel(s) {
    var dt = newsParseDate(s);
    if (!dt) return String(s || '');
    return (dt.getMonth() + 1) + '월 ' + dt.getDate() + '일 (' + NEWS_WEEKDAYS_KO[dt.getDay()] + ')';
  }
  function newsTodayStr() {
    var n = new Date();
    return n.getFullYear() + '-' + String(n.getMonth() + 1).padStart(2, '0') + '-' + String(n.getDate()).padStart(2, '0');
  }
  function newsShortMd(dt) { return (dt.getMonth() + 1) + '.' + dt.getDate(); }
  /* v92: 달력 주(월~일) 대신 최신순 10개씩 묶는다 (i = 0, 10, 20, ...) */
  var NEWS_DATE_CHUNK_SIZE = 10;
  function newsChunkKey(dates, s) {
    var arr = dates || [];
    var idx = arr.indexOf(String(s || ''));
    if (idx < 0) idx = 0;
    var start = Math.floor(idx / NEWS_DATE_CHUNK_SIZE) * NEWS_DATE_CHUNK_SIZE;
    return 'c' + start + ':' + (arr[start] || '');
  }
  function newsGroupLabel(dates) {
    var lo = newsParseDate(dates[dates.length - 1]);
    var hi = newsParseDate(dates[0]);
    if (!lo || !hi) return dates[dates.length - 1] + ' – ' + dates[0] + ' · ' + dates.length + '개';
    var range = lo.getFullYear() !== hi.getFullYear()
      ? (lo.getFullYear() + '.' + newsShortMd(lo) + '–' + hi.getFullYear() + '.' + newsShortMd(hi))
      : (newsShortMd(lo) + '–' + newsShortMd(hi));
    return range + ' · ' + dates.length + '개';
  }
  function newsDateCount(d) {
    var ed = (JP_NEWS.byDate && JP_NEWS.byDate[d]) || {};
    return (ed[newsLevel()] || []).length;
  }
  function newsDateChips(d) {
    var ed = (JP_NEWS.byDate && JP_NEWS.byDate[d]) || {};
    var arr = ed[newsLevel()] || [];
    var out = [];
    for (var i = 0; i < arr.length; i++) {
      var it = arr[i] || {};
      var t = String(it.tag || '').trim();
      if (t) out.push({ emoji: String(it.emoji || '').trim(), tag: t });
    }
    return out;
  }
  function updateNewsDateBtn() {
    var btn = document.getElementById('newsDateBtn');
    if (!btn) return;
    var dates = JP_NEWS.dates || [];
    if (dates.length > 1) btn.classList.remove('hidden');
    else btn.classList.add('hidden');
    var label = newsDateLabel(newsDate);
    var extra = '';
    if (dates[0] && newsDate === dates[0]) extra = newsDate === newsTodayStr() ? ' · 오늘' : ' · 최신';
    var cnt = newsDateCount(newsDate);
    var txt = document.getElementById('newsDateBtnText');
    if (txt) txt.textContent = label + extra + (cnt ? ' · ' + cnt + '편' : '');
    btn.setAttribute('aria-label', '뉴스 날짜 선택: ' + label + (cnt ? ', ' + cnt + '편' : ''));
  }
  function newsDateSheetIsOpen() {
    var ov = document.getElementById('newsDateSheet');
    return !!(ov && !ov.classList.contains('hidden'));
  }
  function closeNewsDateSheet(restoreFocus) {
    var ov = document.getElementById('newsDateSheet');
    if (!ov || ov.classList.contains('hidden')) return;
    ov.classList.add('hidden');
    var btn = document.getElementById('newsDateBtn');
    if (btn) {
      btn.setAttribute('aria-expanded', 'false');
      if (restoreFocus !== false) btn.focus();
    }
  }
  function renderNewsDateSheet() {
    var list = document.getElementById('newsDateSheetList');
    if (!list) return;
    var dates = JP_NEWS.dates || [];
    var latest = dates[0] || '';
    var today = newsTodayStr();
    function makeOpt(d) {
      var btn = document.createElement('button');
      btn.type = 'button';
      btn.className = 'day-opt news-date-opt' + (d === newsDate ? ' current' : '');
      btn.setAttribute('role', 'option');
      btn.setAttribute('aria-selected', d === newsDate ? 'true' : 'false');
      btn.dataset.newsDate = d;
      var top = document.createElement('span');
      top.className = 'day-opt-top';
      var num = document.createElement('span');
      num.className = 'day-opt-num';
      num.textContent = newsDateLabel(d);
      top.appendChild(num);
      if (d === newsDate) {
        var chk = document.createElement('span');
        chk.className = 'day-opt-check';
        chk.setAttribute('aria-hidden', 'true');
        chk.textContent = '✓';
        top.appendChild(chk);
      }
      if (d === latest) {
        var badge = document.createElement('span');
        badge.className = 'day-opt-latest';
        badge.textContent = d === today ? '오늘' : '최신';
        top.appendChild(badge);
      }
      var cnt = newsDateCount(d);
      if (cnt > 0) {
        var pb = document.createElement('span');
        pb.className = 'day-opt-progress';
        pb.textContent = cnt + '편';
        top.appendChild(pb);
      }
      btn.appendChild(top);
      var chips = newsDateChips(d);
      if (chips.length) {
        var bot = document.createElement('span');
        bot.className = 'news-opt-chips';
        for (var i = 0; i < chips.length && i < 3; i++) {
          var chip = document.createElement('span');
          chip.className = 'news-opt-chip';
          chip.textContent = (chips[i].emoji ? chips[i].emoji + ' ' : '') + chips[i].tag;
          bot.appendChild(chip);
        }
        if (chips.length > 3) {
          var more = document.createElement('span');
          more.className = 'news-opt-chip news-opt-more';
          more.textContent = '+' + (chips.length - 3);
          bot.appendChild(more);
        }
        btn.appendChild(bot);
      }
      btn.addEventListener('click', function () { selectNewsDate(d); });
      return btn;
    }
    list.innerHTML = '';
    var groups = [];
    for (var gi = 0; gi < dates.length; gi += NEWS_DATE_CHUNK_SIZE) {
      var chunk = dates.slice(gi, gi + NEWS_DATE_CHUNK_SIZE);
      groups.push({ key: 'c' + gi + ':' + (chunk[0] || ''), dates: chunk });
    }
    groups.forEach(function (g) {
      var isOpen = !!newsDateGroupOpen[g.key];
      var gEl = document.createElement('div');
      gEl.className = 'day-group' + (isOpen ? '' : ' collapsed');
      var head = document.createElement('button');
      head.type = 'button';
      head.className = 'day-group-toggle';
      head.setAttribute('aria-expanded', isOpen ? 'true' : 'false');
      var label = document.createElement('span');
      label.textContent = newsGroupLabel(g.dates);
      var caret = document.createElement('span');
      caret.className = 'dg-caret';
      caret.setAttribute('aria-hidden', 'true');
      caret.textContent = isOpen ? '▼' : '▶';
      head.appendChild(label);
      head.appendChild(caret);
      head.addEventListener('click', function () {
        newsDateGroupOpen[g.key] = !newsDateGroupOpen[g.key];
        var opening = !!newsDateGroupOpen[g.key];
        var topBefore = head.getBoundingClientRect().top;
        gEl.classList.toggle('collapsed', !opening);
        head.setAttribute('aria-expanded', opening ? 'true' : 'false');
        caret.textContent = opening ? '▼' : '▶';
        /* v91: 펼친 날짜들이 스크롤 아래에 숨어 '안 열리는' 것처럼 보이지 않도록
           그룹 헤더를 시트 상단으로 부드럽게 올려 새 날짜들이 바로 보이게 한다. */
        if (opening) {
          var target = Math.max(0, list.scrollTop + head.getBoundingClientRect().top - list.getBoundingClientRect().top - 6);
          try {
            if ('scrollBehavior' in document.documentElement.style) list.scrollTo({ top: target, behavior: 'smooth' });
            else list.scrollTop = target;
          } catch (e) { list.scrollTop = target; }
        } else {
          list.scrollTop += (head.getBoundingClientRect().top - topBefore);
        }
      });
      var gl = document.createElement('div');
      gl.className = 'day-group-list';
      g.dates.forEach(function (d) { gl.appendChild(makeOpt(d)); });
      gEl.appendChild(head);
      gEl.appendChild(gl);
      list.appendChild(gEl);
    });
  }
  function openNewsDateSheet() {
    var ov = document.getElementById('newsDateSheet');
    if (!ov) return;
    newsDateGroupOpen = {};
    newsDateGroupOpen[newsChunkKey((JP_NEWS.dates || []), newsDate)] = true;
    renderNewsDateSheet();
    ov.classList.remove('hidden');
    var btn = document.getElementById('newsDateBtn');
    if (btn) btn.setAttribute('aria-expanded', 'true');
    var cur = ov.querySelector('.news-date-opt.current');
    if (cur && cur.scrollIntoView) { try { cur.scrollIntoView({ block: 'center' }); } catch (e) {} }
    var close = document.getElementById('newsDateSheetClose');
    if (close) close.focus();
  }
  function selectNewsDate(d) {
    if (d !== newsDate) {
      try { stopAudio(); } catch (e) {}
      newsDate = d;
    }
    closeNewsDateSheet();
    renderNews();
  }
  function renderNews() {
    var list = document.getElementById('newsList');
    var sec = newsTabEl();
    if (!list || !sec) return;
    updateNewsTabVisibility();
    var badge = document.getElementById('newsDateBadge');
    if (badge) badge.textContent = newsDate;
    var lvlEl = document.getElementById('newsLevelLabel');
    if (lvlEl) lvlEl.textContent = newsLevel() + ' 맞춤 · NHK 뉴스 3건';
    updateNewsDateBtn();
    if (newsDateSheetIsOpen()) renderNewsDateSheet();
    var items = newsItems();
    var html = '';
    for (var i = 0; i < items.length; i++) {
      var it = items[i];
      var open = !!newsKoOpen[it.audioKey];
      var scriptOpen = !!newsScriptOpen[it.audioKey];
      html += '<article class="card news-card' + (scriptOpen ? '' : ' script-closed') + '" data-news-idx="' + i + '">';
      html += '<div class="news-meta">'
        + '<span class="tag news-tag"><span aria-hidden="true">' + escHtml(it.emoji) + '</span> ' + escHtml(it.tag) + '</span>'
        + '<span class="news-lvl">' + escHtml(it.level) + '</span>'
        + '<span class="news-date">📅 ' + escHtml(it.date) + '</span>'
        + '</div>';
      html += '<h3 class="news-title">' + it.titleHtml + '</h3>';
      html += '<p class="news-body">' + it.bodyHtml + '</p>';
      html += '<p class="news-script-hint">🎧 스크립트가 숨겨져 있어요 · 아래 "📜 스크립트 보기" 버튼으로 확인</p>';
      html += '<div class="news-actions">'
        + '<button type="button" class="btn primary news-audio-btn" data-news-audio="' + escHtml(it.audioKey) + '">🔊 뉴스 듣기</button>'
        + '<button type="button" class="btn news-restart-btn" data-news-restart="' + escHtml(it.audioKey) + '" aria-label="처음부터 재생">⏮ 처음부터</button>'
        + '<button type="button" class="btn news-script-btn" data-news-script="' + escHtml(it.audioKey) + '" aria-expanded="' + (scriptOpen ? 'true' : 'false') + '">' + (scriptOpen ? '📜 스크립트 숨기기' : '📜 스크립트 보기') + '</button>'
        + '<button type="button" class="btn news-ko-btn" data-news-ko="' + i + '" aria-expanded="' + (open ? 'true' : 'false') + '">' + (open ? '🇰🇷 해석 숨기기' : '🇰🇷 해석 보기') + '</button>'
        + '</div>';
      html += '<div class="news-rate news-card-rate" role="group" aria-label="이 뉴스 듣기 속도">'
        + '<span class="news-rate-label">속도</span>'
        + '<button type="button" class="news-rate-btn" data-audio-rate="0.8" aria-pressed="false">0.8x</button>'
        + '<button type="button" class="news-rate-btn" data-audio-rate="1" aria-pressed="false">1.0x</button>'
        + '<button type="button" class="news-rate-btn" data-audio-rate="1.2" aria-pressed="false">1.2x</button>'
        + '</div>';
      html += '<div class="news-ko' + (open ? '' : ' hidden') + '" id="newsKo' + i + '">'
        + '<div class="news-ko-title">' + escHtml(it.koTitle) + '</div>'
        + '<p class="news-ko-body">' + escHtml(it.koBody) + '</p>'
        + '</div>';
      html += '<div class="news-words"><div class="news-words-head">📝 핵심 단어</div><ul>';
      for (var w = 0; w < it.words.length; w++) {
        var wd = it.words[w];
        html += '<li><span class="nw-w">' + escHtml(wd.w) + '</span><span class="nw-r">' + escHtml(wd.r) + '</span><span class="nw-m">' + escHtml(wd.m) + '</span></li>';
      }
      html += '</ul></div>';
      html += '<a class="news-src" href="' + escHtml(it.url) + '" target="_blank" rel="noopener noreferrer">원문 기사 보기 · ' + escHtml(it.source) + ' ↗</a>';
      html += '</article>';
    }
    list.innerHTML = html;
    applyFurigana();
    markNewsRate();
  }
  function findNewsItem(key) {
    var items = newsItems();
    for (var i = 0; i < items.length; i++) { if (items[i].audioKey === key) return items[i]; }
    return null;
  }
  function toggleNewsKo(idx, btn) {
    var panel = document.getElementById('newsKo' + idx);
    if (!panel) return;
    var show = panel.classList.contains('hidden');
    panel.classList.toggle('hidden', !show);
    if (btn) {
      btn.textContent = show ? '🇰🇷 해석 숨기기' : '🇰🇷 해석 보기';
      btn.setAttribute('aria-expanded', show ? 'true' : 'false');
    }
    var items = newsItems();
    if (items[idx]) newsKoOpen[items[idx].audioKey] = show;
  }

  try { if (typeof FLUENTIA_RESUME_TABS !== 'undefined' && FLUENTIA_RESUME_TABS.indexOf('news') < 0) FLUENTIA_RESUME_TABS.push('news'); } catch (e) {}

  var _origSwitchTab = switchTab;
  switchTab = function (t) {
    if (t === 'news' && !newsAvailable()) t = 'study';
    var sec = newsTabEl();
    var wasNews = !!(sec && !sec.classList.contains('hidden'));
    if (sec) sec.classList.toggle('hidden', t !== 'news');
    updateNewsTabVisibility();
    _origSwitchTab(t);
    /* 뉴스에서 다른 탭(특히 문법=study: 원래 switchTab 은 study 전환 때 오디오를 멈추지 않음)으로 나가면 뉴스 오디오 정지 */
    if (wasNews && t !== 'news') { try { stopAudio(); } catch (e) {} closeNewsDateSheet(false); }
    var row = document.getElementById('dayRow');
    if (row) row.classList.toggle('hidden', t === 'news');
    if (t === 'news') renderNews();
  };
  var _origActiveTabName = activeTabName;
  activeTabName = function () {
    var sec = newsTabEl();
    if (sec && !sec.classList.contains('hidden')) return 'news';
    return _origActiveTabName();
  };

  var furiBtn = document.getElementById('newsFuriBtn');
  if (furiBtn) furiBtn.addEventListener('click', function () {
    newsFuriOn = !newsFuriOn;
    try { localStorage.setItem(FURI_KEY, newsFuriOn ? '1' : '0'); } catch (e) {}
    applyFurigana();
  });
  var newsDateBtnEl = document.getElementById('newsDateBtn');
  if (newsDateBtnEl) newsDateBtnEl.addEventListener('click', function () {
    if (newsDateSheetIsOpen()) closeNewsDateSheet(); else openNewsDateSheet();
  });
  var newsDateCloseEl = document.getElementById('newsDateSheetClose');
  if (newsDateCloseEl) newsDateCloseEl.addEventListener('click', function () { closeNewsDateSheet(); });
  var newsDateSheetEl = document.getElementById('newsDateSheet');
  if (newsDateSheetEl) newsDateSheetEl.addEventListener('click', function (ev) {
    if (ev.target && ev.target.id === 'newsDateSheet') closeNewsDateSheet();
  });
  document.addEventListener('keydown', function (ev) {
    if (ev.key === 'Escape' && newsDateSheetIsOpen()) closeNewsDateSheet();
  });
  var newsListEl = document.getElementById('newsList');
  if (newsListEl) newsListEl.addEventListener('click', function (ev) {
    var target = ev.target;
    /* 카드별 배속 버튼: fluentia_audio_rate 에 저장 + 재생 중이면 즉시 반영 + 모든 카드·설정 버튼 active 동기화 */
    var rateBtn = target && target.closest ? target.closest('.news-rate-btn[data-audio-rate]') : null;
    if (rateBtn) {
      try { localStorage.setItem(RATE_KEY_NEWS, rateBtn.getAttribute('data-audio-rate')); } catch (e) {}
      var rr = newsRate();
      try { if (typeof curAudio !== 'undefined' && curAudio) curAudio.playbackRate = rr; } catch (e) {}
      try { if (typeof laAudio !== 'undefined' && laAudio) laAudio.playbackRate = rr; } catch (e) {}
      markNewsRate();
      return;
    }
    /* 카드별 스크립트 보기/숨기기 (기본 숨김) */
    var scriptBtn = target && target.closest ? target.closest('[data-news-script]') : null;
    if (scriptBtn) {
      var skey = scriptBtn.getAttribute('data-news-script');
      var card = scriptBtn.closest('.news-card');
      if (card) {
        var closed = card.classList.toggle('script-closed');
        newsScriptOpen[skey] = !closed;
        scriptBtn.textContent = closed ? '📜 스크립트 보기' : '📜 스크립트 숨기기';
        scriptBtn.setAttribute('aria-expanded', closed ? 'false' : 'true');
      }
      return;
    }
    var restartBtn = target && target.closest ? target.closest('[data-news-restart]') : null;
    if (restartBtn) {
      /* v37: ⏮ 처음부터 — 같은 카드가 재생·일시정지 중이면 클립 시작 지점으로 되돌려 즉시 재생, 아니면 그 카드 처음부터 */
      var rkey = restartBtn.getAttribute('data-news-restart');
      var rAudioBtn = document.querySelector('[data-news-audio="' + rkey + '"]');
      if (typeof curAudio !== 'undefined' && curAudio && typeof curAudioBtn !== 'undefined' && curAudioBtn && curAudioBtn === rAudioBtn) {
        var rclip = (typeof AUDIO_CLIPS !== 'undefined') ? AUDIO_CLIPS[rkey] : null;
        var rStart = rclip ? rclip[1] : 0;
        try { curAudio.currentTime = rStart; } catch (e) {}
        try { curAudio.playbackRate = newsRate(); } catch (e) {}
        try {
          var rp = curAudio.play();
          if (rp && typeof rp.catch === 'function') rp.catch(function () {});
        } catch (e) {}
        if (rAudioBtn) rAudioBtn.textContent = '🔊 재생 중...';
        return;
      }
      var rit = findNewsItem(rkey);
      if (rit && typeof playItemAudio === 'function') {
        playItemAudio(rkey, rit.title + '。' + rit.body, 'ja-JP', rAudioBtn || restartBtn, '🔊 뉴스 듣기');
        try { if (typeof curAudio !== 'undefined' && curAudio) curAudio.playbackRate = newsRate(); } catch (e) {}
      }
      return;
    }
    var audioBtn = target && target.closest ? target.closest('[data-news-audio]') : null;
    if (audioBtn) {
      var key = audioBtn.getAttribute('data-news-audio');
      /* v36: 재생 중 같은 카드 버튼을 다시 누르면 그 위치에서 일시정지, 다시 누르면 이어 재생 */
      if (typeof curAudio !== 'undefined' && curAudio && typeof curAudioBtn !== 'undefined' && curAudioBtn === audioBtn) {
        if (!curAudio.paused) {
          try { curAudio.pause(); } catch (e) {}
          audioBtn.textContent = '▶️ 이어 듣기';
          return;
        }
        audioBtn.textContent = '🔊 재생 중...';
        try { curAudio.playbackRate = newsRate(); } catch (e) {}
        try {
          var resumeP = curAudio.play();
          if (resumeP && typeof resumeP.catch === 'function') resumeP.catch(function () {});
        } catch (e) {}
        return;
      }
      var it = findNewsItem(key);
      if (it && typeof playItemAudio === 'function') {
        playItemAudio(key, it.title + '。' + it.body, 'ja-JP', audioBtn, '🔊 뉴스 듣기');
        try { if (typeof curAudio !== 'undefined' && curAudio) curAudio.playbackRate = newsRate(); } catch (e) {}
      }
      return;
    }
    var koBtn = target && target.closest ? target.closest('[data-news-ko]') : null;
    if (koBtn) toggleNewsKo(parseInt(koBtn.getAttribute('data-news-ko'), 10), koBtn);
  });

  updateNewsTabVisibility();
  applyFurigana();
  markNewsRate();
})();
"""


def load_news(repo_root):
    path = os.path.join(repo_root, NEWS_JSON_NAME)
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def load_news_clips(repo_root):
    path = os.path.join(repo_root, NEWS_AUDIO_DIR, NEWS_CLIPS_JSON_NAME)
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)["clips"]


def apply_jp_news(s, news, clips, mode, audio_prefix="audio/"):
    """뉴스 탭 CSS·HTML·JS·AUDIO_CLIPS 를 생성물 HTML 에 주입한다(멱등).

    mode: 'jp'  → 항상 6탭(뉴스 표시), 레벨(N5~N1)별 표시
          'all' → 일본어(curLang === 'jp') 선택 시에만 뉴스 탭 표시(N1 에디션)
    audio_prefix: 생성물 기준 오디오 경로 접두사 ('audio/' 또는 '../audio/')
    """
    if "id=\"tab-news\"" in s:
        return s

    # 1) CSS — 뒤의 UI 정리 규칙보다 우선하도록 전용 셀렉터(.tabs.tabs-6 등) 사용
    anchor = "\n  /* UI 정리"
    if anchor not in s:
        raise RuntimeError("뉴스 주입 실패: CSS 앵커(/* UI 정리)를 찾지 못했습니다")
    s = s.replace(anchor, "\n" + NEWS_CSS + anchor, 1)

    # 2) 탭 버튼 (복습 뒤 맨 오른쪽)
    rec_btn = '    <button class="tab-btn" data-tab="record">🔁 복습</button>\n'
    if rec_btn not in s:
        raise RuntimeError("뉴스 주입 실패: 복습 탭 버튼을 찾지 못했습니다")
    btn_cls = "tab-btn tab-news" + (" hidden" if mode == "all" else "")
    s = s.replace(rec_btn, rec_btn + '    <button class="%s" data-tab="news" id="tabNewsBtn">📰 뉴스</button>\n' % btn_cls, 1)

    # 3) 탭 바: jp 는 항상 6칸, all 은 JS 가 일본어 선택 시 tabs-6 클래스 추가
    if mode == "jp":
        if '<div class="tabs">' not in s:
            raise RuntimeError("뉴스 주입 실패: .tabs 를 찾지 못했습니다")
        s = s.replace('<div class="tabs">', '<div class="tabs tabs-6">', 1)

    # 4) 뉴스 섹션
    idx_anchor = "\n  <!-- TAB 5: ALL INDEX"
    if idx_anchor not in s:
        raise RuntimeError("뉴스 주입 실패: TAB 5 앵커를 찾지 못했습니다")
    s = s.replace(idx_anchor, "\n" + NEWS_SECTION_HTML.rstrip("\n") + idx_anchor, 1)

    # 5) AUDIO_CLIPS 병합
    m = re.search(r"const AUDIO_CLIPS = \{\n(.*?)\n\};", s, re.S)
    if not m:
        raise RuntimeError("뉴스 주입 실패: AUDIO_CLIPS 블록을 찾지 못했습니다")
    block = m.group(1)
    existing = set(mm.group(1) for mm in re.finditer(r"^\s*([A-Za-z_$][A-Za-z0-9_$]*)\s*:", block, re.M))
    lines = []
    for key, v in clips.items():
        if key in existing:
            raise RuntimeError("뉴스 오디오 키 충돌: %s" % key)
        path, a, b = v[0], float(v[1]), float(v[2])
        if path.startswith("audio/"):
            path = audio_prefix + path[len("audio/"):]
        lines.append("  %s: ['%s', %.3f, %.3f]," % (key, path, a, b))
    body = block.rstrip()
    if not body.endswith(","):
        body += ","
    s = s[:m.start(1)] + body + "\n" + "\n".join(lines) + s[m.end(1):]

    # 6) JS — 초기화(var __resumeTab) 직전에 넣어 저장된 'news' 탭 복원·레벨 전환까지 바로 동작
    js = NEWS_JS.replace("__JP_NEWS_DATA__", json.dumps(news, ensure_ascii=False, separators=(",", ":")))
    js = js.replace("__NEWS_ALL_MODE__", "true" if mode == "all" else "false")
    init_anchor = "\nvar __resumeTab = "
    if init_anchor not in s:
        raise RuntimeError("뉴스 주입 실패: var __resumeTab 앵커를 찾지 못했습니다")
    s = s.replace(init_anchor, "\n" + js + init_anchor, 1)
    return s
