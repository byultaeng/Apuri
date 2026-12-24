# -*- coding: utf-8 -*-
"""Fluentia EN 📰 뉴스 탭 주입 (v37).

- `docs/en/`·`docs/en-ios/` (mode 'en'): 6탭(단어·문법·퀴즈·복습·뉴스·목록), 영어 5단계별 뉴스 2건.
- `docs/all/`·`docs/all-ios/`·`apk-src/fluentia/` (mode 'all'): 일본어 선택 시 JP 뉴스(NHK N1),
  영어 선택 시 EN 뉴스(왕초보~고급)를 같은 📰 뉴스 탭에서 보여 준다.
- 데이터: `en_news.json`(날짜별 에디션·레벨별 2건), 오디오 클립: `en_news_audio/en_news_clips.json`.
- 피클 미니앱 원본(mini-apps/lang-study)은 건드리지 않는다.
"""
import json
import os
import re

NEWS_JSON_NAME = "en_news.json"
NEWS_AUDIO_DIR = "en_news_audio"
NEWS_CLIPS_JSON_NAME = "en_news_clips.json"

# 탭 바 순서(v37): 단어 · 문법 · 퀴즈 · 복습 · [뉴스] · 목록
TAB_ANCHOR_RECORD = '    <button class="tab-btn" data-tab="record">🔁 복습</button>\n'
NEWS_BTN_HTML = '    <button class="tab-btn tab-news" data-tab="news" id="tabNewsBtn">📰 뉴스</button>\n'

NEWS_CSS = """  /* 📰 뉴스 탭 (Fluentia EN·ALL v37) — 6탭 한 줄 + 영어 뉴스 카드·해석·배속·스크립트 숨김 */
  #tab-news { --nv: var(--accent); --nv-soft: var(--accent-soft); --nv-ink: var(--accent-ink); }
  #tab-news.news-jp { --nv: var(--jp); --nv-soft: var(--jp-soft); --nv-ink: var(--jp); }
  .tabs.tabs-6 { grid-template-columns: repeat(6, minmax(0, 1fr)); gap: 4px; }
  .tabs.tabs-6 .tab-btn { font-size: clamp(10.5px, 2.95vw, 12.5px); letter-spacing: -0.45px; padding: 8px 0; }
  @media (max-width: 350px) {
    .tabs.tabs-6 .tab-btn { font-size: 9.4px; letter-spacing: -0.5px; }
  }
  .news-top { padding: 14px 16px; }
  .news-top-head { display: flex; align-items: baseline; justify-content: space-between; gap: 8px; flex-wrap: wrap; }
  .news-heading { font-size: 16px; font-weight: 800; letter-spacing: -0.2px; }
  .news-date-badge { display: inline-block; margin-left: 4px; padding: 2px 8px; border-radius: 999px; background: var(--nv-soft); color: var(--nv); font-size: 12px; font-weight: 800; vertical-align: middle; }
  .news-sub { margin-top: 4px; font-size: 12.5px; color: var(--ink-muted); font-weight: 600; }
  .news-tools { display: flex; flex-wrap: wrap; gap: 6px; margin-top: 10px; align-items: center; }
  .news-tools .filter-btn { flex: 0 0 auto; min-height: 38px; padding: 6px 11px; font-size: 12.5px; }
  .news-rate { display: inline-flex; align-items: center; gap: 4px; margin-left: auto; }
  .news-rate-label { font-size: 11.5px; color: var(--ink-muted); font-weight: 700; margin-right: 2px; }
  .news-rate-btn { border: 1.5px solid var(--line); background: var(--surface); color: var(--ink-muted); border-radius: 999px; padding: 6px 9px; min-height: 36px; font-size: 12px; font-weight: 800; font-family: inherit; cursor: pointer; line-height: 1; }
  .news-rate-btn.active { border-color: var(--nv); background: var(--nv-soft); color: var(--nv); }
  .news-date-select { margin-top: 8px; width: 100%; min-height: 40px; border: 1.5px solid var(--line); border-radius: 12px; padding: 7px 10px; font-family: inherit; font-size: 13.5px; font-weight: 700; background: var(--surface); color: var(--ink); }
  .news-card { padding: 16px; }
  .news-meta { display: flex; align-items: center; gap: 6px; flex-wrap: wrap; margin-bottom: 8px; font-size: 12px; color: var(--ink-muted); font-weight: 700; }
  .news-tag { background: var(--nv-soft); color: var(--nv); }
  .news-lvl { border: 1.5px solid var(--line); border-radius: 999px; padding: 1px 7px; font-size: 11.5px; }
  .news-date { margin-left: auto; }
  .news-title { font-size: 18px; line-height: 1.45; font-weight: 800; letter-spacing: -0.2px; margin: 2px 0 8px; }
  .news-body { font-size: 15.5px; line-height: 2.05; letter-spacing: 0.01em; margin: 0 0 10px; }
  #tab-news.news-en .news-body { line-height: 1.8; letter-spacing: 0; }
  .news-body ruby, .news-title ruby { ruby-position: over; }
  #tab-news.hide-furi rt { display: none; }
  #tab-news.hide-script .news-body { display: none; }
  .news-script-hint { display: none; margin: 0 0 10px; padding: 9px 12px; border-radius: 12px; background: var(--surface-sub); border: 1px dashed var(--line); font-size: 13px; font-weight: 700; line-height: 1.5; color: var(--ink-muted); }
  #tab-news.hide-script .news-script-hint { display: block; }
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
  .news-src { display: inline-flex; align-items: center; min-height: 36px; font-size: 13px; font-weight: 800; color: var(--nv); text-decoration: none; }
  .news-src:hover, .news-src:active { text-decoration: underline; }
  .news-foot { font-size: 12px; color: var(--ink-muted); line-height: 1.55; margin: 4px 2px 0; }
"""

EN_SECTION_HTML = """  <!-- TAB 6: 📰 NEWS (영어 실제 뉴스 레벨별 재작성 · 날짜별 에디션) -->
  <section id="tab-news" class="hidden news-en">
    <div class="card news-top">
      <div class="news-top-head">
        <div class="news-heading"><span id="newsHeadingText">📰 오늘의 영어 뉴스</span> <span class="news-date-badge" id="newsDateBadge">2026-12-25</span></div>
        <div class="news-sub" id="newsLevelLabel"></div>
      </div>
      <div class="news-tools">
        <button type="button" class="filter-btn news-tool-btn" id="newsScriptBtn" aria-pressed="false">📜 스크립트 숨기기</button>
        <button type="button" class="filter-btn news-tool-btn" id="newsKoAllBtn" aria-pressed="false">🇰🇷 해석 모두 보기</button>
        <div class="news-rate" role="group" aria-label="뉴스 듣기 속도">
          <span class="news-rate-label">속도</span>
          <button type="button" class="news-rate-btn" data-audio-rate="0.8" aria-pressed="false">0.8x</button>
          <button type="button" class="news-rate-btn" data-audio-rate="1" aria-pressed="false">1.0x</button>
          <button type="button" class="news-rate-btn" data-audio-rate="1.2" aria-pressed="false">1.2x</button>
        </div>
      </div>
      <select id="newsDateSelect" class="news-date-select hidden" aria-label="뉴스 날짜 선택"></select>
    </div>
    <div id="newsList"></div>
    <p class="news-foot" id="newsFoot">※ 실제 BBC News 기사를 학습용으로 레벨에 맞게 다시 쓴 글입니다. 원문 기사는 각 카드의 링크에서 확인할 수 있어요.</p>
  </section>

"""

ALL_SECTION_HTML = """  <!-- TAB 6: 📰 NEWS (JP NHK N1 · EN 왕초보~고급 실제 뉴스 재작성 · 날짜별 에디션) -->
  <section id="tab-news" class="hidden news-jp">
    <div class="card news-top">
      <div class="news-top-head">
        <div class="news-heading"><span id="newsHeadingText">📰 오늘의 NHK 뉴스</span> <span class="news-date-badge" id="newsDateBadge">2026-12-25</span></div>
        <div class="news-sub" id="newsLevelLabel"></div>
      </div>
      <div class="news-tools">
        <button type="button" class="filter-btn news-tool-btn active" id="newsFuriBtn" aria-pressed="true">🈶 후리가나 숨기기</button>
        <button type="button" class="filter-btn news-tool-btn" id="newsScriptBtn" aria-pressed="false">📜 스크립트 숨기기</button>
        <button type="button" class="filter-btn news-tool-btn" id="newsKoAllBtn" aria-pressed="false">🇰🇷 해석 모두 보기</button>
        <div class="news-rate" role="group" aria-label="뉴스 듣기 속도">
          <span class="news-rate-label">속도</span>
          <button type="button" class="news-rate-btn" data-audio-rate="0.8" aria-pressed="false">0.8x</button>
          <button type="button" class="news-rate-btn" data-audio-rate="1" aria-pressed="false">1.0x</button>
          <button type="button" class="news-rate-btn" data-audio-rate="1.2" aria-pressed="false">1.2x</button>
        </div>
      </div>
      <select id="newsDateSelect" class="news-date-select hidden" aria-label="뉴스 날짜 선택"></select>
    </div>
    <div id="newsList"></div>
    <p class="news-foot" id="newsFoot">※ 실제 NHK 뉴스(NHK NEWS WEB)를 학습용으로 레벨에 맞게 다시 쓴 글입니다. 원문 기사는 각 카드의 링크에서 확인할 수 있어요.</p>
  </section>

"""

# EN 전용(en)과 통합(all: JP·EN 공용)이 같은 스크립트를 쓴다. __NEWS_JP_DATA__ 가 null 이면 JP 데이터 없음.
NEWS_JS = r"""
/* ---- 📰 Fluentia 뉴스 탭: 실제 뉴스 레벨별 재작성 (v37, EN 전용·통합 공용) ---- */
(function () {
  var JP_NEWS = __NEWS_JP_DATA__;
  var EN_NEWS = __NEWS_EN_DATA__;
  var NEWS_ALL_MODE = __NEWS_ALL_MODE__;
  var FURI_KEY = 'fluentia_jp_news_furigana';
  var SCRIPT_KEY_JP = 'fluentia_jp_news_script_hidden';
  var SCRIPT_KEY_EN = 'fluentia_en_news_script_hidden';
  var RATE_KEY_NEWS = 'fluentia_audio_rate';
  var EN_LEVEL_LABEL = { starter: '왕초보', intro: '입문', beginner: '초급', intermediate: '중급', advanced: '고급' };
  var JP_LEVEL_LABEL = { N5: 'N5', N4: 'N4', N3: 'N3', N2: 'N2', N1: 'N1' };
  var newsDateByLang = {
    jp: (JP_NEWS && JP_NEWS.dates && JP_NEWS.dates[0]) || '',
    en: (EN_NEWS && EN_NEWS.dates && EN_NEWS.dates[0]) || ''
  };
  var newsKoOpen = {};
  var newsFuriOn = true;
  var newsScriptHidden = { jp: false, en: false };
  var newsLangRendered = '';
  try { newsFuriOn = localStorage.getItem(FURI_KEY) !== '0'; } catch (e) {}
  try { newsScriptHidden.jp = localStorage.getItem(SCRIPT_KEY_JP) === '1'; } catch (e) {}
  try { newsScriptHidden.en = localStorage.getItem(SCRIPT_KEY_EN) === '1'; } catch (e) {}

  function newsTabEl() { return document.getElementById('tab-news'); }
  function newsHas(lang) { return lang === 'en' ? !!EN_NEWS : !!JP_NEWS; }
  function newsLang() {
    var lang = 'en';
    if (NEWS_ALL_MODE) {
      lang = (typeof isEnLang === 'function' && isEnLang(curLang)) ? 'en' : 'jp';
    } else if (!EN_NEWS) {
      lang = 'jp';
    }
    if (newsHas(lang)) return lang;
    return newsHas('en') ? 'en' : 'jp';
  }
  function newsAvailable() { return newsHas('en') || newsHas('jp'); }
  function newsDataset() { return newsLang() === 'en' ? EN_NEWS : JP_NEWS; }
  function newsDate() { return newsDateByLang[newsLang()] || ''; }
  function newsLevelKey() {
    if (newsLang() === 'en') {
      var lv = (typeof FLUENTIA_EN_LANG_TO_LEVEL !== 'undefined') ? FLUENTIA_EN_LANG_TO_LEVEL[curLang] : '';
      var ds = EN_NEWS && EN_NEWS.byDate[newsDate()];
      if (lv && ds && ds[lv]) return lv;
      return 'beginner';
    }
    var jlv = (typeof FLUENTIA_JP_LANG_TO_LEVEL !== 'undefined') ? FLUENTIA_JP_LANG_TO_LEVEL[curLang] : '';
    return jlv || 'N1';
  }
  function newsItems() {
    var ds = newsDataset();
    var ed = (ds && ds.byDate[newsDate()]) || {};
    return ed[newsLevelKey()] || [];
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
    var r = newsRate();
    var btns = document.querySelectorAll('.news-rate-btn[data-audio-rate]');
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
  function applyScriptHidden() {
    var el = newsTabEl();
    if (!el) return;
    var hidden = !!newsScriptHidden[newsLang()];
    el.classList.toggle('hide-script', hidden);
    var btn = document.getElementById('newsScriptBtn');
    if (btn) {
      btn.textContent = hidden ? '📜 스크립트 보기' : '📜 스크립트 숨기기';
      btn.setAttribute('aria-pressed', hidden ? 'true' : 'false');
      btn.classList.toggle('active', hidden);
    }
  }
  function updateNewsTabVisibility() {
    var btn = document.getElementById('tabNewsBtn');
    var bar = document.querySelector('.tabs');
    var avail = newsAvailable();
    if (btn) btn.classList.toggle('hidden', !avail);
    if (bar) bar.classList.toggle('tabs-6', avail);
  }
  function updateKoAllBtn() {
    var btn = document.getElementById('newsKoAllBtn');
    if (!btn) return;
    var items = newsItems();
    var allOpen = items.length > 0;
    for (var i = 0; i < items.length; i++) { if (!newsKoOpen[items[i].audioKey]) { allOpen = false; break; } }
    btn.textContent = allOpen ? '🇰🇷 해석 모두 숨기기' : '🇰🇷 해석 모두 보기';
    btn.setAttribute('aria-pressed', allOpen ? 'true' : 'false');
    btn.classList.toggle('active', allOpen);
  }
  function renderNews() {
    var list = document.getElementById('newsList');
    var sec = newsTabEl();
    if (!list || !sec) return;
    var lang = newsLang();
    if (newsLangRendered && newsLangRendered !== lang) { try { stopAudio(); } catch (e) {} }
    newsLangRendered = lang;
    sec.classList.toggle('news-en', lang === 'en');
    sec.classList.toggle('news-jp', lang === 'jp');
    updateNewsTabVisibility();
    var items = newsItems();
    var date = newsDate();
    var badge = document.getElementById('newsDateBadge');
    if (badge) badge.textContent = date;
    var headEl = document.getElementById('newsHeadingText');
    if (headEl) headEl.textContent = lang === 'en' ? '📰 오늘의 영어 뉴스' : '📰 오늘의 NHK 뉴스';
    var lvlEl = document.getElementById('newsLevelLabel');
    if (lvlEl) {
      var lvName = lang === 'en' ? (EN_LEVEL_LABEL[newsLevelKey()] || newsLevelKey()) : (JP_LEVEL_LABEL[newsLevelKey()] || newsLevelKey());
      lvlEl.textContent = lvName + ' 맞춤 · ' + (lang === 'en' ? '영어 뉴스 ' : 'NHK 뉴스 ') + items.length + '건';
    }
    var foot = document.getElementById('newsFoot');
    if (foot) foot.textContent = lang === 'en'
      ? '※ 실제 BBC News 기사를 학습용으로 레벨에 맞게 다시 쓴 글입니다. 원문 기사는 각 카드의 링크에서 확인할 수 있어요.'
      : '※ 실제 NHK 뉴스(NHK NEWS WEB)를 학습용으로 레벨에 맞게 다시 쓴 글입니다. 원문 기사는 각 카드의 링크에서 확인할 수 있어요.';
    var furiBtn = document.getElementById('newsFuriBtn');
    if (furiBtn) furiBtn.classList.toggle('hidden', lang !== 'jp');
    applyFurigana();
    var sel = document.getElementById('newsDateSelect');
    if (sel) {
      var ds = newsDataset();
      var dates = (ds && ds.dates) || [];
      if (dates.length > 1) {
        var opts = '';
        for (var d = 0; d < dates.length; d++) {
          opts += '<option value="' + escHtml(dates[d]) + '"' + (dates[d] === date ? ' selected' : '') + '>' + escHtml(dates[d]) + (d === 0 ? ' (최신)' : '') + '</option>';
        }
        sel.innerHTML = opts;
        sel.classList.remove('hidden');
      } else {
        sel.classList.add('hidden');
      }
    }
    var html = '';
    for (var i = 0; i < items.length; i++) {
      var it = items[i];
      var open = !!newsKoOpen[it.audioKey];
      var titleHtml = lang === 'en' ? escHtml(it.title) : (it.titleHtml || escHtml(it.title));
      var bodyHtml = lang === 'en' ? escHtml(it.body) : (it.bodyHtml || escHtml(it.body));
      html += '<article class="card news-card" data-news-idx="' + i + '">';
      html += '<div class="news-meta">'
        + '<span class="tag news-tag"><span aria-hidden="true">' + escHtml(it.emoji) + '</span> ' + escHtml(it.tag) + '</span>'
        + '<span class="news-lvl">' + escHtml(it.level) + '</span>'
        + '<span class="news-date">📅 ' + escHtml(it.date) + '</span>'
        + '</div>';
      html += '<h3 class="news-title">' + titleHtml + '</h3>';
      html += '<p class="news-body">' + bodyHtml + '</p>';
      html += '<p class="news-script-hint">🎧 스크립트가 숨겨져 있어요 · 위 "스크립트 보기"로 확인</p>';
      html += '<div class="news-actions">'
        + '<button type="button" class="btn primary news-audio-btn" data-news-audio="' + escHtml(it.audioKey) + '">🔊 뉴스 듣기</button>'
        + '<button type="button" class="btn news-restart-btn" data-news-restart="' + escHtml(it.audioKey) + '" aria-label="처음부터 재생">⏮ 처음부터</button>'
        + '<button type="button" class="btn news-ko-btn" data-news-ko="' + i + '" aria-expanded="' + (open ? 'true' : 'false') + '">' + (open ? '🇰🇷 해석 숨기기' : '🇰🇷 해석 보기') + '</button>'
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
    applyScriptHidden();
    updateKoAllBtn();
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
    updateKoAllBtn();
  }
  function setAllKo(open) {
    var items = newsItems();
    for (var i = 0; i < items.length; i++) {
      newsKoOpen[items[i].audioKey] = open;
      var panel = document.getElementById('newsKo' + i);
      if (panel) panel.classList.toggle('hidden', !open);
      var btn = document.querySelector('[data-news-ko="' + i + '"]');
      if (btn) {
        btn.textContent = open ? '🇰🇷 해석 숨기기' : '🇰🇷 해석 보기';
        btn.setAttribute('aria-expanded', open ? 'true' : 'false');
      }
    }
    updateKoAllBtn();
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
    if (wasNews && t !== 'news') { try { stopAudio(); } catch (e) {} }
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
  var scriptBtn = document.getElementById('newsScriptBtn');
  if (scriptBtn) scriptBtn.addEventListener('click', function () {
    var lang = newsLang();
    newsScriptHidden[lang] = !newsScriptHidden[lang];
    try { localStorage.setItem(lang === 'en' ? SCRIPT_KEY_EN : SCRIPT_KEY_JP, newsScriptHidden[lang] ? '1' : '0'); } catch (e) {}
    applyScriptHidden();
  });
  var koAllBtn = document.getElementById('newsKoAllBtn');
  if (koAllBtn) koAllBtn.addEventListener('click', function () {
    var items = newsItems();
    var allOpen = items.length > 0;
    for (var i = 0; i < items.length; i++) { if (!newsKoOpen[items[i].audioKey]) { allOpen = false; break; } }
    setAllKo(!allOpen);
  });
  var dateSel = document.getElementById('newsDateSelect');
  if (dateSel) dateSel.addEventListener('change', function () {
    try { stopAudio(); } catch (e) {}
    newsDateByLang[newsLang()] = dateSel.value;
    renderNews();
  });
  var newsListEl = document.getElementById('newsList');
  if (newsListEl) newsListEl.addEventListener('click', function (ev) {
    var target = ev.target;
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
        var risEn = newsLang() === 'en';
        playItemAudio(rkey, risEn ? (rit.title + '. ' + rit.body) : (rit.title + '。' + rit.body), risEn ? 'en-US' : 'ja-JP', rAudioBtn || restartBtn, '🔊 뉴스 듣기');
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
        var isEn = newsLang() === 'en';
        playItemAudio(key, isEn ? (it.title + '. ' + it.body) : (it.title + '。' + it.body), isEn ? 'en-US' : 'ja-JP', audioBtn, '🔊 뉴스 듣기');
        try { if (typeof curAudio !== 'undefined' && curAudio) curAudio.playbackRate = newsRate(); } catch (e) {}
      }
      return;
    }
    var koBtn = target && target.closest ? target.closest('[data-news-ko]') : null;
    if (koBtn) toggleNewsKo(parseInt(koBtn.getAttribute('data-news-ko'), 10), koBtn);
  });

  updateNewsTabVisibility();
  applyFurigana();
  applyScriptHidden();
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


def _merge_clips(s, clips_list, audio_prefix):
    """AUDIO_CLIPS 블록 끝에 (jp, en) 클립을 순서대로 병합한다. 키 충돌 시 실패."""
    m = re.search(r"const AUDIO_CLIPS = \{\n(.*?)\n\};", s, re.S)
    if not m:
        raise RuntimeError("뉴스 주입 실패: AUDIO_CLIPS 블록을 찾지 못했습니다")
    block = m.group(1)
    existing = set(mm.group(1) for mm in re.finditer(r"^\s*([A-Za-z_$][A-Za-z0-9_$]*)\s*:", block, re.M))
    lines = []
    for clips in clips_list:
        if not clips:
            continue
        for key, v in clips.items():
            if key in existing:
                raise RuntimeError("뉴스 오디오 키 충돌: %s" % key)
            existing.add(key)
            path, a, b = v[0], float(v[1]), float(v[2])
            if path.startswith("audio/"):
                path = audio_prefix + path[len("audio/"):]
            lines.append("  %s: ['%s', %.3f, %.3f]," % (key, path, a, b))
    body = block.rstrip()
    if not body.endswith(","):
        body += ","
    return s[:m.start(1)] + body + "\n" + "\n".join(lines) + s[m.end(1):]


def _inject(s, jp_news, jp_clips, en_news, en_clips, mode, audio_prefix):
    if 'id="tab-news"' in s:
        return s
    if mode not in ("en", "all"):
        raise RuntimeError("영어 뉴스 주입 모드 오류: %s" % mode)

    # 1) CSS — 뒤의 UI 정리 규칙보다 우선하도록 전용 셀렉터(.tabs.tabs-6 등) 사용
    anchor = "\n  /* UI 정리"
    if anchor not in s:
        raise RuntimeError("뉴스 주입 실패: CSS 앵커(/* UI 정리)를 찾지 못했습니다")
    s = s.replace(anchor, "\n" + NEWS_CSS + anchor, 1)

    # 2) 탭 버튼 — 복습 다음(목록 앞)에 📰 뉴스
    if TAB_ANCHOR_RECORD not in s:
        raise RuntimeError("뉴스 주입 실패: 복습 탭 버튼을 찾지 못했습니다")
    s = s.replace(TAB_ANCHOR_RECORD, TAB_ANCHOR_RECORD + NEWS_BTN_HTML, 1)

    # 3) 탭 바 6칸 한 줄
    if '<div class="tabs">' not in s and '<div class="tabs tabs-6">' not in s:
        raise RuntimeError("뉴스 주입 실패: .tabs 를 찾지 못했습니다")
    s = s.replace('<div class="tabs">', '<div class="tabs tabs-6">', 1)

    # 4) 뉴스 섹션
    idx_anchor = "\n  <!-- TAB 5: ALL INDEX"
    if idx_anchor not in s:
        raise RuntimeError("뉴스 주입 실패: TAB 5 앵커를 찾지 못했습니다")
    section_html = ALL_SECTION_HTML if mode == "all" else EN_SECTION_HTML
    s = s.replace(idx_anchor, "\n" + section_html.rstrip("\n") + idx_anchor, 1)

    # 5) AUDIO_CLIPS 병합 (all 모드: JP → EN 순서)
    if mode == "all":
        s = _merge_clips(s, [jp_clips, en_clips], audio_prefix)
    else:
        s = _merge_clips(s, [en_clips], audio_prefix)

    # 6) JS — 초기화(var __resumeTab) 직전에 넣어 저장된 'news' 탭 복원·레벨 전환까지 바로 동작
    jp_data = jp_news if mode == "all" else None
    js = NEWS_JS.replace("__NEWS_JP_DATA__", json.dumps(jp_data, ensure_ascii=False, separators=(",", ":")) if jp_data else "null")
    js = js.replace("__NEWS_EN_DATA__", json.dumps(en_news, ensure_ascii=False, separators=(",", ":")))
    js = js.replace("__NEWS_ALL_MODE__", "true" if mode == "all" else "false")
    init_anchor = "\nvar __resumeTab = "
    if init_anchor not in s:
        raise RuntimeError("뉴스 주입 실패: var __resumeTab 앵커를 찾지 못했습니다")
    s = s.replace(init_anchor, "\n" + js + init_anchor, 1)
    return s


def apply_en_news(s, news, clips, mode="en", audio_prefix="audio/"):
    """영어 전용 앱(docs/en·en-ios)에 📰 뉴스 탭을 주입한다."""
    return _inject(s, None, None, news, clips, "en", audio_prefix)


def apply_news_all(s, jp_news, jp_clips, en_news, en_clips, audio_prefix="audio/"):
    """통합 앱(docs/all·all-ios·apk-src/fluentia)에 JP·EN 공용 📰 뉴스 탭을 주입한다."""
    return _inject(s, jp_news, jp_clips, en_news, en_clips, "all", audio_prefix)
