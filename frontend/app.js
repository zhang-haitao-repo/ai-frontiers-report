const $ = (s) => document.querySelector(s);
const DIMENSIONS = {
  importance: '重要性',
  practicality: '实用性',
  readability: '可读性',
  reproducibility: '可复现',
  impact: '影响力',
  timeliness: '时效性',
};
const DIM_KEYS = Object.keys(DIMENSIONS);
let TYPE_LABEL = { paper: '论文', blog: '博客', forum: '论坛', repo: '开源' };

const state = {
  view: 'today',
  reports: [],
  current: null,
  report: null,
  stats: null,
  topics: {},
  type: 'all',
  topic: 'all',
  dimension: 'all',
  query: '',
  sort: 'latest',
  limit: 20,
  catalog: null,
  catalogAt: 0,
  bookmarks: new Set(JSON.parse(localStorage.getItem('af-bookmarks') || '[]')),
  bookmarkTitles: JSON.parse(localStorage.getItem('af-bookmark-titles') || '{}'),
  expanded: new Set(),
};

function saveBookmarks() {
  localStorage.setItem('af-bookmarks', JSON.stringify([...state.bookmarks]));
  localStorage.setItem('af-bookmark-titles', JSON.stringify(state.bookmarkTitles));
}

/* 记录重绘前的滚动位置与展开态，筛选/搜索重绘后恢复（P2-3） */
function captureViewState() {
  state.scrollY = window.scrollY;
  state.expanded = new Set([...document.querySelectorAll('.card.open')]
    .map((c) => c.dataset.id).filter(Boolean));
}
function restoreViewState() {
  document.querySelectorAll('.card').forEach((card) => {
    if (state.expanded.has(card.dataset.id)) {
      card.classList.add('open');
      const toggle = card.querySelector('.card-toggle');
      if (toggle) toggle.setAttribute('aria-expanded', 'true');
    }
  });
  if (state.scrollY) window.scrollTo(0, state.scrollY);
}

function applyTheme(theme) {
  const pref = theme || localStorage.getItem('af-theme') ||
    (window.matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light');
  if (pref === 'dark') document.documentElement.dataset.theme = 'dark';
  else delete document.documentElement.dataset.theme;
  const btn = $('#theme-toggle');
  if (btn) btn.setAttribute('aria-pressed', String(pref === 'dark'));
}

async function api(path) {
  const res = await fetch('./api/' + path);
  if (!res.ok) throw new Error('API failed: ' + path);
  return res.json();
}

function esc(s) {
  return String(s == null ? '' : s).replace(/[&<>"']/g, (c) => ({
    '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;',
  }[c]));
}

function clientFilter(items) {
  if (!state.query) return items;
  return items.filter((i) =>
    [i.title, i.oneline, i.source, ...(i.tags || [])].join(' ').toLowerCase().includes(state.query)
  );
}

function provenanceHTML(item) {
  const p = item.provenance || {};
  const status = p.verification || 'auto';
  const label = status === 'verified' ? '人工已核验' : status === 'disputed' ? '存在争议' : 'AI 生成 · 未人工核验';
  const cls = status === 'verified' ? 'ok' : status === 'disputed' ? 'warn' : 'auto';
  const meta = [];
  if (item.authors && item.authors.length) meta.push('作者：' + esc(item.authors.join('、')));
  if (item.published) meta.push('发表：' + esc(item.published));
  if (item.canonical_id) meta.push('arXiv：' + esc(item.canonical_id) + (item.arxiv_version ? ' ' + esc(item.arxiv_version) : ''));
  if (item.first_seen) meta.push('首次收录：' + esc(item.first_seen));
  if (item.dates && item.dates.length > 1) meta.push('重复出现：' + item.dates.length + ' 次（已按规范编号去重）');
  return `<div class="provenance-box">
    <div class="provenance-head"><span class="badge ${cls}">${label}</span><span class="muted">${esc(p.metadata_source || 'arXiv API')}</span></div>
    <p class="muted">${esc(p.disclaimer || '解析与评分由 AI 自动生成，引用具体数字请回原文核对。')}</p>
    ${meta.length ? `<div class="meta-grid">${meta.map((m) => `<span>${m}</span>`).join('')}</div>` : ''}
  </div>`;
}

function emptyState(message, view) {
  const retry = view ? `<button class="retry-btn" type="button" data-retry="${esc(view)}">重新加载</button>` : '';
  return `<div class="empty"><p>${esc(message)}</p>${retry}</div>`;
}

function scoreStrip(item) {
  const scores = item.scores || {};
  const reasons = item.score_reasons || {};
  return `<div class="score-strip">${DIM_KEYS.map((k) => {
    const v = Number(scores[k]) || 0;
    const tip = reasons[k] ? ` title="${esc(reasons[k])}"` : '';
    return `<div class="score-cell"${tip}><span class="lbl">${DIMENSIONS[k]}</span>
      <span class="val">${v}</span>
      <div class="score-track"><div class="score-fill" style="width:${v * 20}%"></div></div></div>`;
  }).join('')}</div>`;
}

function section(title, content, list, folded = false, anchor = '') {
  if (!content) return '';
  const body = list && Array.isArray(content)
    ? `<ul>${content.map((x) => `<li>${esc(x)}</li>`).join('')}</ul>`
    : `<p>${esc(content)}</p>`;
  const id = anchor ? ` id="${esc(anchor)}"` : '';
  if (folded) {
    return `<details class="section fold"${id}><summary>${title}</summary>${body}</details>`;
  }
  return `<div class="section"${id}><h4>${title}</h4>${body}</div>`;
}

function tocHTML(item) {
  const sections = [
    ['核心思路', 'core'], ['背景与来龙去脉', 'background'], ['方法详解', 'method'],
    ['实验设置', 'experiment'], ['关键结论', 'findings'], ['局限与争议', 'limitations'],
    ['与已有工作的关系', 'relation'], ['一句话解读', 'takeaway'],
    ['给普通用户的建议', 'user'], ['给开发者的建议', 'dev'],
    ['评分依据', 'reasons'], ['收录与版本历史', 'versions'],
  ];
  return `<details class="section fold toc"><summary>本文目录（点击跳转）</summary><ul>
    ${sections.map(([label, key]) => `<li><button class="toc-link" type="button" data-target="${esc(item.id)}-${key}">${label}</button></li>`).join('')}
  </ul></details>`;
}

function reasonsHTML(item) {
  const reasons = item.score_reasons || {};
  const rows = DIM_KEYS.map((k) => `<li><b>${DIMENSIONS[k]} ${Number((item.scores || {})[k]) || 0}/5</b>：${esc(reasons[k] || '该条目未附逐维评分依据，请参考下方 6 维评分标准。')}</li>`).join('');
  return `<details class="section fold" id="${esc(item.id)}-reasons"><summary>评分依据（逐维）</summary><ul class="reason-list">${rows}</ul></details>`;
}

function versionHistoryHTML(item) {
  const alts = item.alternate_analyses || [];
  const dates = item.dates || (item.date ? [item.date] : []);
  const canonicalDate = item.last_seen || item.date;
  const rows = dates.map((d) => {
    const canonical = d === canonicalDate;
    const alt = alts.find((a) => a.date === d);
    return `<li><a href="#/date/${esc(d)}">${esc(d)}</a>
      <span class="badge ${canonical ? 'ok' : 'auto'}">${canonical ? '规范解析' : '另一次解析'}</span>
      ${alt && alt.scores ? `<span class="muted">总分 ${esc(alt.scores)}</span>` : ''}
      ${alt && alt.oneline ? `<span class="muted">${esc(alt.oneline)}</span>` : ''}</li>`;
  }).join('');
  return `<details class="section fold"><summary>收录与版本历史（${dates.length || 1} 次）</summary>
    <ul class="version-list">${rows}</ul>
    <p class="muted">同一 arXiv 编号的不同版本仅保留最新一份解析作为统计口径，其余记录留档供对照。</p>
  </details>`;
}

function detailHTML(item) {
  const hasContent = item.background || item.method || item.takeaway || (item.findings || []).length;
  if (!hasContent) {
    return '<div class="detail"><p class="muted">这篇解析的内容尚未生成完成，暂只显示元数据和评分。</p></div>';
  }
  const original = item.url
    ? `<a class="original" href="${esc(item.url)}" target="_blank" rel="noopener">阅读原文 ↗</a>`
    : '';
  return `<div class="detail" id="detail-${esc(item.id)}">
    ${provenanceHTML(item)}
    ${tocHTML(item)}
    ${section('核心思路', item.core_idea, false, false, item.id + '-core')}
    ${section('背景与来龙去脉', item.background, false, true, item.id + '-background')}
    ${section('方法详解', item.method, false, false, item.id + '-method')}
    ${section('实验设置', item.experiment, false, true, item.id + '-experiment')}
    ${section('关键结论', item.findings, true, false, item.id + '-findings')}
    ${section('局限与争议', item.limitations, false, true, item.id + '-limitations')}
    ${section('与已有工作的关系', item.relation, false, true, item.id + '-relation')}
    ${section('一句话解读', item.takeaway, false, false, item.id + '-takeaway')}
    ${section('给普通用户的建议', item.practice_user || item.practice, false, true, item.id + '-user')}
    ${section('给开发者的建议', item.practice_dev, false, true, item.id + '-dev')}
    ${scoreStrip(item)}
    ${reasonsHTML(item)}
    <div class="detail-actions">
      <button class="copy-btn" type="button" data-copy="link" data-id="${esc(item.id)}">复制深链</button>
      <button class="copy-btn" type="button" data-copy="bibtex" data-id="${esc(item.id)}">复制 BibTeX</button>
      <a class="rubric-link" href="#/stats">查看 6 维评分标准</a>
      ${original}
    </div>
    <div id="${esc(item.id)}-versions">${versionHistoryHTML(item)}</div>
  </div>`;
}

function cardHTML(item) {
  const saved = state.bookmarks.has(item.id);
  const total = (item.scores || {}).total || 0;
  const tags = (item.tags || []).map((t) => `<span class="tag">${esc(t)}</span>`).join('');
  const dup = item.duplicate_of
    ? `<a class="badge dup" href="#/date/${esc(item.duplicate_of)}" title="该论文已在 ${esc(item.duplicate_of)} 收录，本篇为重复解析">重复收录 · 见 ${esc(item.duplicate_of)}</a>`
    : '';
  return `<article class="card" data-id="${esc(item.id)}">
    <div class="card-head">
      <div class="card-top">
        <span class="badge ${esc(item.type)}">${TYPE_LABEL[item.type] || esc(item.type)}</span>
        ${dup}
        <span class="total-score">总分 ${total}/30</span>
        <span class="source">${esc(item.source || '')}</span>
        <span class="date">${esc(item.published || '')}</span>
        <span class="reading">${item.reading_time || 5} 分钟</span>
      </div>
      <div class="card-toggle" role="button" tabindex="0" aria-expanded="false" aria-controls="detail-${esc(item.id)}">
        <h2>${esc(item.title)}</h2>
        <p class="oneline">${esc(item.oneline || '')}</p>
        <div class="tags">${tags}</div>
      </div>
      <div class="card-actions">
        <button class="save-btn ${saved ? 'saved' : ''}" type="button" aria-pressed="${saved}" data-id="${esc(item.id)}">${saved ? '★ 已收藏' : '☆ 收藏'}</button>
        <span class="expand-hint">点击展开深度解析 ▾</span>
      </div>
    </div>
    ${detailHTML(item)}
  </article>`;
}

function findItem(id) {
  if (!id) return null;
  if (state.catalog) {
    const hit = state.catalog.find((i) => i.id === id);
    if (hit) return hit;
  }
  if (state.report && state.report.items) {
    return state.report.items.find((i) => i.id === id) || null;
  }
  return null;
}

function makeBibTeX(item) {
  if (!item) return '';
  const key = (item.canonical_id || item.id || 'item').replace(/[^A-Za-z0-9]/g, '');
  const authors = (item.authors || ['Unknown']).join(' and ');
  const year = (item.published || item.first_seen || '').slice(0, 4);
  return [
    '@article{' + key + ',',
    '  title = {' + item.title + '},',
    '  author = {' + authors + '},',
    '  year = {' + year + '},',
    '  eprint = {' + (item.canonical_id || '') + '},',
    '  archivePrefix = {arXiv},',
    '  url = {' + (item.url || '') + '},',
    '}',
  ].join('\n');
}

async function copyText(text, btn) {
  try {
    if (navigator.clipboard && navigator.clipboard.writeText) {
      await navigator.clipboard.writeText(text);
    } else {
      const ta = document.createElement('textarea');
      ta.value = text;
      ta.style.position = 'fixed';
      ta.style.opacity = '0';
      document.body.appendChild(ta);
      ta.select();
      document.execCommand('copy');
      ta.remove();
    }
    const old = btn.textContent;
    btn.textContent = '已复制 ✓';
    setTimeout(() => { btn.textContent = old; }, 1500);
  } catch (e) {
    btn.textContent = '复制失败，请手动复制';
  }
}

function bindActivate(nodes, handler) {
  nodes.forEach((el) => {
    el.addEventListener('click', handler);
    el.addEventListener('keydown', (e) => {
      if (e.key === 'Enter' || e.key === ' ') {
        e.preventDefault();
        handler.call(el, e);
      }
    });
  });
}

function bindCards(container, start = 0) {
  // start 用于“显示更多”后只绑定新增卡片，避免旧卡片被重复绑定
  const heads = [...container.querySelectorAll('.card-toggle')].slice(start);
  const saves = [...container.querySelectorAll('.save-btn')].slice(start);
  bindActivate(heads, function () {
    const parent = this.closest('.card');
    if (!parent) return;
    const open = parent.classList.toggle('open');
    this.setAttribute('aria-expanded', String(open));
    if (parent.dataset.id) {
      if (open) state.expanded.add(parent.dataset.id);
      else state.expanded.delete(parent.dataset.id);
    }
    // 展开即同步 URL，地址栏可直接作为单篇深链分享；replaceState 不触发重绘
    if (open && parent.dataset.id && location.hash !== '#/paper/' + parent.dataset.id) {
      history.replaceState(null, '', location.pathname + location.search + '#/paper/' + parent.dataset.id);
    }
  });
  saves.forEach((el) => {
    el.addEventListener('keydown', (e) => e.stopPropagation());
    el.addEventListener('click', (e) => {
      e.stopPropagation();
      const id = el.dataset.id;
      const wasSaved = state.bookmarks.has(id);
      if (wasSaved) state.bookmarks.delete(id);
      else {
        state.bookmarks.add(id);
        const item = findItem(id);
        if (item) state.bookmarkTitles[id] = item.title;
      }
      saveBookmarks();
      const nowSaved = !wasSaved;
      document.querySelectorAll('.save-btn[data-id="' + CSS.escape(id) + '"]').forEach((b) => {
        b.classList.toggle('saved', nowSaved);
        b.setAttribute('aria-pressed', String(nowSaved));
        b.textContent = nowSaved ? '★ 已收藏' : '☆ 收藏';
      });
      const list = $('#bookmarks');
      if (list) {
        list.innerHTML = renderBookmarkList();
        bindBookmarkClicks();
      }
    });
  });
  // 卡片头内的深链（如「重复收录 · 见 YYYY-MM-DD」）不应同时触发卡片展开
  container.querySelectorAll('.card-top a[href^="#/"]').forEach((a) => {
    a.addEventListener('click', (e) => e.stopPropagation());
  });
  container.querySelectorAll('.toc-link').forEach((btn) => {
    btn.addEventListener('click', (e) => {
      e.stopPropagation();
      const card = btn.closest('.card');
      const target = card && card.querySelector('[id="' + CSS.escape(btn.dataset.target) + '"]');
      if (!target) return;
      if (target.tagName === 'DETAILS') target.open = true;
      const reduce = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
      target.scrollIntoView({ behavior: reduce ? 'auto' : 'smooth', block: 'start' });
      const summary = target.querySelector('summary');
      if (summary) summary.focus({ preventScroll: true });
    });
  });
  container.querySelectorAll('[data-copy]').forEach((btn) => {
    btn.addEventListener('click', async (e) => {
      e.stopPropagation();
      const item = findItem(btn.dataset.id);
      if (!item) return;
      if (btn.dataset.copy === 'link') {
        const url = location.origin + location.pathname + '#/paper/' + encodeURIComponent(item.id);
        await copyText(url, btn);
      } else {
        let bib = makeBibTeX(item);
        try {
          const res = await fetch('./api/bibtex/' + encodeURIComponent(item.id));
          if (res.ok) bib = await res.text();
        } catch (err) { /* 离线时用本地生成 */ }
        await copyText(bib, btn);
      }
    });
  });
}

function addChip(parent, value, label, active, onClick) {
  const btn = document.createElement('button');
  btn.type = 'button';
  btn.className = 'chip' + (active ? ' active' : '');
  btn.setAttribute('aria-pressed', String(!!active));
  btn.textContent = label;
  btn.addEventListener('click', () => onClick(value));
  parent.appendChild(btn);
}

function radarSVG(scores) {
  const cx = 120, cy = 112, r = 74;
  const n = DIM_KEYS.length;
  const point = (i, value) => {
    const angle = -Math.PI / 2 + i * 2 * Math.PI / n;
    const dist = r * value / 5;
    return [cx + Math.cos(angle) * dist, cy + Math.sin(angle) * dist];
  };
  let grid = '';
  for (let ring = 1; ring <= 5; ring++) {
    const pts = Array.from({ length: n }, (_, i) => point(i, ring).map((v) => v.toFixed(1)).join(',')).join(' ');
    grid += `<polygon points="${pts}" fill="none" stroke="var(--line)" stroke-width="1"/>`;
  }
  for (let i = 0; i < n; i++) {
    const [x, y] = point(i, 5);
    grid += `<line x1="${cx}" y1="${cy}" x2="${x.toFixed(1)}" y2="${y.toFixed(1)}" stroke="var(--line)"/>`;
  }
  const dataPts = DIM_KEYS.map((k, i) => point(i, Number((scores || {})[k]) || 0).map((v) => v.toFixed(1)).join(',')).join(' ');
  let labels = '';
  for (let i = 0; i < n; i++) {
    const [x, y] = point(i, 6.5);
    labels += `<text class="radar-label" x="${x.toFixed(1)}" y="${y.toFixed(1)}" text-anchor="middle" dominant-baseline="middle">${DIMENSIONS[DIM_KEYS[i]]}</text>`;
  }
  return `<div class="radar-wrap"><svg viewBox="0 0 240 230" width="240" role="img" aria-label="6 维评分雷达图">${grid}
    <polygon points="${dataPts}" fill="var(--accent-wash)" stroke="var(--accent)" stroke-width="2"/>
    ${labels}</svg></div>`;
}

function renderToday() {
  captureViewState();
  const main = $('#main');
  const report = state.report || {};
  const items = report.items || [];
  const stats = state.stats || {};
  const types = [...new Set(items.map((i) => i.type))];
  const vocab = (state.topics.tag_vocabulary || []).map((e) => typeof e === 'string' ? e : e.name);
  const topics = [...new Set([...items.flatMap((i) => i.tags || []), ...vocab])].slice(0, 14);

  let filtered = clientFilter(items);
  if (state.type !== 'all') filtered = filtered.filter((i) => i.type === state.type);
  if (state.topic !== 'all') filtered = filtered.filter((i) => (i.tags || []).includes(state.topic));

  main.innerHTML = `
    <section class="hero">
      <div class="hero-head">
        <h2 class="hero-title">今日研究导读</h2>
        <div class="hero-meta">
          <span class="pill">${esc(report.date || '')}</span>
          <span class="pill">${report.unique_count != null ? report.unique_count : items.length} 篇唯一解析${report.count > report.unique_count ? '（当日 ' + report.count + ' 条，含重复）' : ''}</span>
          <span class="pill">6 维评分 · AI 生成</span>
        </div>
      </div>
      <p class="hero-summary">${esc(report.summary || '暂无导读')}</p>
      <div class="hero-stats">
        <div class="hero-stat"><b>${items.length}</b><span>当日条目</span></div>
        <div class="hero-stat"><b>${stats.total_papers || 0}</b><span>累计唯一论文</span></div>
        <div class="hero-stat"><b>${stats.total_reports || 0}</b><span>报告天数</span></div>
        <div class="hero-stat"><b>${stats.avg_scores ? stats.avg_scores.total : 0}</b><span>平均总分（/30）</span></div>
      </div>
    </section>
    <div class="filters">
      <span class="filter-label">类型</span><div class="filter-group" id="type-filters"></div>
      <span class="filter-label">主题</span><div class="filter-group" id="topic-filters"></div>
    </div>
    <div class="layout">
      <section class="feed" id="feed">${filtered.length ? filtered.map(cardHTML).join('') : '<div class="empty">没有匹配的内容，换个关键词试试。</div>'}</section>
      <aside class="sidebar">
        <div class="side-card"><h3>每日归档</h3><div id="archive" class="archive-list"></div></div>
        <div class="side-card"><h3>我的收藏 <span class="count">${state.bookmarks.size ? '(' + state.bookmarks.size + ')' : ''}</span></h3><div id="bookmarks" class="bookmark-list">${renderBookmarkList()}</div></div>
        <div class="side-card"><h3>关于本站</h3>
          <p>每天自动抓取 Agent 领域论文，用通俗中文做结构化深度拆解，并从 6 个维度打分，帮助读者系统学习 AI 知识。</p>
          <p class="muted">元数据来自 arXiv API；解析与评分由 AI 自动生成，尚未经人工逐条核验，引用具体数字请回原文核对。</p>
          <p class="muted"><a href="./api/feed.xml">RSS 订阅</a> · <a href="./api/docs">API 文档</a> · <a href="#/stats">评分标准</a></p>
        </div>
      </aside>
    </div>`;

  const typeBox = $('#type-filters');
  const topicBox = $('#topic-filters');
  addChip(typeBox, 'all', '全部', state.type === 'all', (v) => { state.type = v; renderToday(); });
  types.forEach((t) => addChip(typeBox, t, TYPE_LABEL[t] || t, state.type === t, (v) => { state.type = v; renderToday(); }));
  addChip(topicBox, 'all', '全部', state.topic === 'all', (v) => { state.topic = v; renderToday(); });
  topics.forEach((t) => addChip(topicBox, t, t, state.topic === t, (v) => { state.topic = v; renderToday(); }));

  $('#archive').innerHTML = state.reports.map((r) => {
    const active = r.date === state.current;
    return `<div class="archive-item" role="button" tabindex="0" ${active ? 'aria-current="true"' : ''} data-date="${esc(r.date)}">${esc(r.date)} · ${r.count} 篇</div>`;
  }).join('');
  bindActivate($('#archive').querySelectorAll('.archive-item'), function () {
    setHash('#/date/' + this.dataset.date);
  });
  bindBookmarkClicks();
  bindCards($('#feed'));
  restoreViewState();
}

function renderBookmarkList() {
  // 跨日收藏：优先用全库 catalog，其次用本地缓存的标题，最后退回当日报告
  const byId = new Map();
  (state.catalog || []).forEach((i) => byId.set(i.id, i.title));
  (state.report && state.report.items || []).forEach((i) => byId.set(i.id, i.title));
  Object.entries(state.bookmarkTitles).forEach(([id, title]) => {
    if (!byId.has(id)) byId.set(id, title);
  });
  const saved = [...state.bookmarks].map((id) => ({ id, title: byId.get(id) }))
    .filter((i) => i.title)
    .sort((a, b) => a.title.localeCompare(b.title, 'zh'));
  return saved.length ? saved.map((i) => `<div class="bookmark-item" role="button" tabindex="0" data-id="${esc(i.id)}">${esc(i.title)}</div>`).join('')
    : '<p class="muted">暂无收藏</p>';
}

function bindBookmarkClicks() {
  bindActivate(document.querySelectorAll('.bookmark-item'), function () {
    const id = this.dataset.id;
    const card = document.querySelector(`.card[data-id="${CSS.escape(id)}"]`);
    if (!card) { setHash('#/paper/' + encodeURIComponent(id)); return; }
    card.classList.add('open');
    state.expanded.add(id);
    const toggle = card.querySelector('.card-toggle');
    if (toggle) toggle.setAttribute('aria-expanded', 'true');
    const reduce = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    card.scrollIntoView({ behavior: reduce ? 'auto' : 'smooth', block: 'center' });
    if (toggle) toggle.focus({ preventScroll: true });
  });
}

async function ensureCatalog() {
  if (!state.catalog || Date.now() - state.catalogAt > 60000) {
    state.catalog = await api('catalog');
    state.catalogAt = Date.now();
  }
  return state.catalog;
}

function dimensionTags(dimension) {
  const dims = (state.stats && state.stats.tag_dimensions) || state.topics.tag_dimensions || {};
  return new Set(dims[dimension] || []);
}

async function renderAll() {
  const main = $('#main');
  const catalog = await ensureCatalog().catch(() => null);
  if (!catalog) {
    main.innerHTML = emptyState('内容加载失败，请检查网络连接。', 'all');
    return;
  }

  let list = [...catalog];
  if (state.type !== 'all') list = list.filter((i) => i.type === state.type);
  if (state.dimension !== 'all') {
    const allowed = dimensionTags(state.dimension);
    list = list.filter((i) => (i.tags || []).some((t) => allowed.has(t)));
  } else if (state.topic !== 'all') {
    list = list.filter((i) => (i.tags || []).includes(state.topic));
  }
  list = clientFilter(list);
  const total = (i) => (i.scores || {}).total || 0;
  if (state.sort === 'latest') {
    list.sort((a, b) => (b.date || '').localeCompare(a.date || '') || total(b) - total(a));
  } else {
    list.sort((a, b) => total(b) - total(a) || (b.date || '').localeCompare(a.date || ''));
  }

  const counts = new Map();
  catalog.forEach((i) => (i.tags || []).forEach((t) => counts.set(t, (counts.get(t) || 0) + 1)));
  const allTopics = [...counts.entries()].sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0]));
  const shownTopics = allTopics.filter(([, c]) => c >= 2);
  const dimensions = Object.keys(state.topics.tag_dimensions || {});

  const types = [...new Set(catalog.map((i) => i.type))];
  const typeChips = [['all', '全部'], ...types.map((t) => [t, TYPE_LABEL[t] || t])].map(([v, l]) =>
    `<button class="chip" type="button" data-type="${esc(v)}" aria-pressed="${state.type === v}">${l}</button>`
  ).join('');
  const topicChips = shownTopics.map(([t, c]) =>
    `<button class="chip" type="button" data-topic="${esc(t)}" aria-pressed="${state.topic === t && state.dimension === 'all'}">${esc(t)} <span class="count">${c}</span></button>`
  ).join('');
  const dimensionChips = dimensions.map((d) =>
    `<button class="chip" type="button" data-dimension="${esc(d)}" aria-pressed="${state.dimension === d}">${esc(d)}</button>`
  ).join('');

  captureViewState();
  main.innerHTML = `
    <section class="hero"><div class="hero-head">
      <h2 class="hero-title">全部解析</h2>
      <div class="hero-meta">
        <span class="pill">${catalog.length} 篇唯一论文</span>
        <span class="pill">${shownTopics.length} 个常用规范主题</span>
        <span class="pill">AI 生成 · 未人工核验</span>
      </div>
    </div>
      <p class="hero-summary">所有日期的解析按规范 arXiv 编号去重，同一论文只保留最新一份权威解析；折叠面板可查看实验设置、局限、相关工作定位与开发者建议。</p>
    </section>
    <div class="filters">
      <span class="filter-label">排序</span><div class="filter-group" id="sort-group">
        <button class="chip" type="button" data-sort="latest" aria-pressed="${state.sort === 'latest'}">最新</button>
        <button class="chip" type="button" data-sort="total" aria-pressed="${state.sort === 'total'}">评分</button>
      </div>
      <span class="filter-label">类型</span><div class="filter-group" id="type-group">${typeChips}</div>
    </div>
    ${dimensionChips ? `<div class="filters">
      <span class="filter-label">知识维度</span><div class="filter-group" id="dimension-group">
        <button class="chip" type="button" data-dimension="all" aria-pressed="${state.dimension === 'all'}">不限</button>
        ${dimensionChips}
      </div>
    </div>` : ''}
    <div class="filters">
      <span class="filter-label">主题</span><div class="filter-group" id="topic-group">
        <button class="chip" type="button" data-topic="all" aria-pressed="${state.topic === 'all' && state.dimension === 'all'}">全部</button>
        ${topicChips || '<span class="muted">暂无成规模主题</span>'}
      </div>
      ${allTopics.length > shownTopics.length ? `<span class="filter-hint">其余 ${allTopics.length - shownTopics.length} 个专题标签可用顶部搜索查找</span>` : ''}
    </div>
    <div class="result-count">${list.length} 篇${list.length !== catalog.length ? ' / 共 ' + catalog.length + ' 篇' : ''}</div>
    <div class="feed" id="all-feed">${list.length ? list.slice(0, state.limit).map(cardHTML).join('') : '<div class="empty">没有匹配的解析，试试清除筛选或换个关键词。</div>'}</div>
    ${list.length > state.limit ? `<button class="more-btn" type="button" id="more-items">显示更多（还有 ${list.length - state.limit} 篇）</button>` : ''}`;

  main.querySelectorAll('[data-sort]').forEach((el) => el.addEventListener('click', () => {
    state.sort = el.dataset.sort; state.limit = 20; renderAll();
  }));
  main.querySelectorAll('[data-type]').forEach((el) => el.addEventListener('click', () => {
    state.type = el.dataset.type; state.limit = 20; renderAll();
  }));
  main.querySelectorAll('[data-dimension]').forEach((el) => el.addEventListener('click', () => {
    state.dimension = el.dataset.dimension; state.topic = 'all'; state.limit = 20; renderAll();
  }));
  main.querySelectorAll('[data-topic]').forEach((el) => el.addEventListener('click', () => {
    state.topic = el.dataset.topic; state.dimension = 'all'; state.limit = 20; renderAll();
  }));
  const moreItems = $('#more-items');
  if (moreItems) moreItems.addEventListener('click', () => {
    const from = state.limit;
    state.limit += 20;
    const feed = $('#all-feed');
    const existing = feed.children.length;
    feed.insertAdjacentHTML('beforeend', list.slice(from, state.limit).map(cardHTML).join(''));
    bindCards(feed, existing);
    if (state.limit >= list.length) moreItems.remove();
    else moreItems.textContent = `显示更多（还有 ${list.length - state.limit} 篇）`;
  });
  bindCards(main);
  restoreViewState();
}

function rubricHTML() {
  const rubric = state.topics.scoring_rubric;
  if (!rubric) return '';
  const rows = (rubric.dimensions || []).map((d) => `<tr>
    <td><b>${esc(d.label)}</b><div class="muted">${esc(d.desc)}</div></td>
    <td>${esc(d.anchors['1'] || '')}</td>
    <td>${esc(d.anchors['3'] || '')}</td>
    <td>${esc(d.anchors['5'] || '')}</td>
  </tr>`).join('');
  return `<div class="panel rubric-panel"><h3>6 维评分标准（v${esc(rubric.version || '1.0')}）</h3>
    <p class="muted">${esc(rubric.methodology || '')}</p>
    <div class="table-wrap"><table class="rubric-table">
      <thead><tr><th>维度</th><th>1 分</th><th>3 分</th><th>5 分</th></tr></thead>
      <tbody>${rows}</tbody>
    </table></div>
  </div>`;
}

async function renderStats() {
  const main = $('#main');
  main.innerHTML = '<div class="loading">加载统计数据…</div>';
  let s;
  try {
    s = await api('stats');
  } catch (e) {
    main.innerHTML = emptyState('统计数据加载失败。', 'stats');
    return;
  }
  state.stats = s;
  const avg = s.avg_scores || {};
  const maxTag = Math.max(1, ...s.top_tags.map((t) => t.count));
  const maxTrend = Math.max(1, ...s.trend.map((t) => t.count), ...s.trend.map((t) => t.raw_count || 0));
  const barRows = [...DIM_KEYS, 'total'].map((k) => {
    const v = avg[k] || 0;
    const max = k === 'total' ? 30 : 5;
    return `<div class="bar-row"><span class="name">${k === 'total' ? '总分' : DIMENSIONS[k]}</span>
      <div class="track"><div class="fill" style="width:${(v / max * 100).toFixed(0)}%"></div></div><span class="val">${v}</span></div>`;
  }).join('');
  const dims = s.tag_dimensions || {};
  const tagGroups = Object.entries(dims).map(([dim, names]) => {
    const tags = s.top_tags.filter((t) => names.includes(t.name));
    if (!tags.length) return '';
    return `<div class="tag-group"><h4>${esc(dim)}</h4><div class="tag-cloud">${tags.map((t) =>
      `<span style="font-size:${(11 + t.count / maxTag * 6).toFixed(0)}px">${esc(t.name)} · ${t.count}</span>`).join('')}</div></div>`;
  }).join('');
  main.innerHTML = `
    <section class="hero"><div class="hero-head"><h2 class="hero-title">全局统计</h2>
      <div class="hero-meta"><span class="pill">${esc((s.date_range || []).join(' ~ '))}</span><span class="pill">按 arXiv 规范编号去重</span></div></div>
      <p class="hero-summary">汇总所有每日报告，按唯一论文计算研究热度、评分分布与主题趋势；重复解析已从统计口径剔除。</p></section>
    <div class="stat-grid" style="margin-top:18px">
      <div class="stat-card"><div class="num">${s.total_papers}</div><div class="lbl">累计唯一论文</div></div>
      <div class="stat-card"><div class="num">${s.total_reports}</div><div class="lbl">报告天数</div></div>
      <div class="stat-card"><div class="num">${s.dedup_removed || 0}</div><div class="lbl">剔除重复解析</div></div>
      <div class="stat-card"><div class="num">${avg.total || 0}</div><div class="lbl">平均总分（满分 30）</div></div>
    </div>
    <div class="panel-grid">
      <div class="panel"><h3>6 维评分雷达</h3>${radarSVG(avg)}</div>
      <div class="panel"><h3>各维度平均分</h3>${barRows}</div>
      <div class="panel"><h3>热门主题（按知识维度）</h3>${tagGroups || `<div class="tag-cloud">${s.top_tags.map((t) =>
        `<span style="font-size:${(11 + t.count / maxTag * 6).toFixed(0)}px">${esc(t.name)} · ${t.count}</span>`).join('')}</div>`}</div>
      <div class="panel"><h3>每日新增论文数</h3>${s.trend.map((t) =>
        `<div class="trend-row"><span>${esc(t.date)}</span><div class="track"><div class="fill" style="width:${(t.count / maxTrend * 100).toFixed(0)}%"></div></div><span>${t.count} 新 / ${t.raw_count || t.count} 条${t.avg_score ? ' · ' + t.avg_score + '分' : ''}</span></div>`).join('')}
        <p class="muted">「新」指当日首次收录的唯一论文；「条」指当日报告条目数，二者差值即重复解析。</p></div>
    </div>
    <div class="panel-grid" style="grid-template-columns:1fr">${rubricHTML()}</div>
    <div class="panel"><h3>数据来源与核验声明</h3><p class="muted">${esc(s.disclaimer || '')}</p>
      <p class="muted"><a href="./api/feed.xml">RSS 订阅</a> · <a href="./api/docs">API 文档</a></p></div>`;
}

async function renderSpecials() {
  const main = $('#main');
  main.innerHTML = '<div class="loading">加载专题报告…</div>';
  let reports;
  try {
    reports = await api('special-reports');
  } catch (e) {
    main.innerHTML = emptyState('专题数据加载失败。', 'specials');
    return;
  }
  if (!paperIndex) {
    paperIndex = {};
    try {
      (await api('catalog')).forEach((item) => { paperIndex[item.id] = item; });
    } catch (e) { /* 目录不可用时退回显示编号 */ }
  }
  main.innerHTML = `
    <section class="hero">
      <div class="hero-head">
        <h2 class="hero-title">专题报告</h2>
        <div class="hero-meta"><span class="pill">每月一个主题 · 系统性深挖</span><span class="pill">${reports.length} 个专题</span></div>
      </div>
      <p class="hero-summary">日报帮你跟进最新论文，专题帮你看透一个方向。每月聚焦一个主题，把来龙去脉、方法图谱、关键论文和落地实践一次讲清。</p>
    </section>
    <div class="feed" style="margin-top:18px">${reports.length ? reports.map(specialCard).join('') : '<div class="empty">暂无专题报告，敬请期待。</div>'}</div>
    <div id="paper-modal" class="modal" style="display:none"></div>`;
  bindCards(main);
  main.querySelectorAll('.paper-link').forEach((el) => {
    el.addEventListener('click', (e) => { e.stopPropagation(); openPaperModal(el.dataset.pid); });
  });
}

function paperLabel(pid) {
  return (paperIndex && paperIndex[pid] && paperIndex[pid].title) || pid;
}

function specialCard(r) {
  const routes = (r.method_map || []).length;
  const papers = (r.related_papers || []).length;
  const links = (r.method_map || []).reduce((n, m) => n + (m.links || []).length, 0);
  return `<article class="card special-card">
    <div class="special-cover">
      <div class="card-top">
        <span class="badge paper">专题报告</span>
        <span class="pill">${esc(r.month)}</span>
        <span class="pill">${esc(r.status || '进行中')}</span>
      </div>
      <h2>${esc(r.title)}</h2>
      <p class="oneline">${esc(r.summary)}</p>
      <div class="hero-stats">
        <div class="hero-stat"><b>${papers || links}</b><span>${papers ? '核心论文' : '推荐资源'}</span></div>
        <div class="hero-stat"><b>${routes}</b><span>方法路线</span></div>
        <div class="hero-stat"><b>${(r.tags || []).length}</b><span>主题标签</span></div>
      </div>
      <div class="tags">${(r.tags || []).map((t) => `<span class="tag">${esc(t)}</span>`).join('')}</div>
    </div>
    <div class="card-head">
      <div class="section"><h4>为什么重要</h4><p>${esc(r.why || '')}</p></div>
      <div class="section"><h4>报告大纲</h4><ul>${(r.outline || []).map((x) => `<li>${esc(x)}</li>`).join('')}</ul></div>
      <div class="section"><h4>方法图谱 · ${routes} 条路线</h4>
        <div class="route-grid">${(r.method_map || []).map((m, i) => `
          <div class="route-card">
            <div class="route-head"><span class="route-num">0${i + 1}</span><b>${esc(m.name)}</b></div>
            <div class="route-works">${esc(m.works || '')}</div>
            ${(m.links || []).length ? `<div class="route-links">${m.links.map((l) => `<a href="${esc(l.url)}" target="_blank" rel="noopener">${esc(l.name)} ↗</a>`).join('')}</div>` : ''}
            <p>${esc(m.detailed_desc || m.desc || '')}</p>
            <p class="route-insight">${esc(m.key_insight || '')}</p>
            <div class="route-pros"><span>优势</span>${esc(m.pros || '')}</div>
            <div class="route-cons"><span>局限</span>${esc(m.cons || '')}</div>
            ${(m.use_cases || []).length ? `<div class="route-cases"><span>适用场景</span>${m.use_cases.map((c) => esc(c)).join(' · ')}</div>` : ''}
            ${(m.papers || []).length ? `<div class="route-papers">${m.papers.map((p) => `<button class="paper-link" data-pid="${esc(p)}" title="${esc(paperLabel(p))}">${esc(paperLabel(p))} ↗</button>`).join('')}</div>` : ''}
          </div>`).join('')}</div>
      </div>
      ${(r.selection_guide || []).length ? `<div class="section"><h4>选型建议</h4><ul>${r.selection_guide.map((x) => `<li>${esc(x)}</li>`).join('')}</ul></div>` : ''}
      ${papers ? `<div class="section"><h4>核心论文（${papers} 篇）· 点击查看完整拆解</h4><div class="paper-list">${r.related_papers.map((p) => `<button class="paper-link paper-item" data-pid="${esc(p)}" title="${esc(p)}">${esc(paperLabel(p))} ↗</button>`).join('')}</div></div>` : ''}
    </div>
  </article>`;
}

let paperIndex = null;
let lastFocused = null;

async function openPaperModal(pid) {
  if (!paperIndex) {
    paperIndex = {};
    try {
      const catalog = await api('catalog');
      catalog.forEach((item) => { paperIndex[item.id] = item; });
    } catch (e) { /* ignore */ }
  }
  const item = paperIndex[pid];
  const modal = $('#paper-modal');
  if (!modal) return;
  lastFocused = document.activeElement;
  if (!item) {
    modal.innerHTML = `<div class="modal-inner" role="dialog" aria-modal="true" aria-labelledby="paper-modal-title">
      <button class="modal-close" type="button" aria-label="关闭详情" onclick="closePaperModal()">✕</button>
      <h2 id="paper-modal-title">未找到该解析</h2>
      <p class="muted">编号 ${esc(pid)} 不在当前目录中。</p>
      <button class="chip" type="button" onclick="closePaperModal()">关闭</button>
    </div>`;
  } else {
    modal.innerHTML = `<div class="modal-inner" role="dialog" aria-modal="true" aria-labelledby="paper-modal-title">
      <button class="modal-close" type="button" aria-label="关闭详情" onclick="closePaperModal()">✕</button>
      <div class="card-top"><span class="badge ${esc(item.type)}">${TYPE_LABEL[item.type] || esc(item.type)}</span>
        <span class="total-score">总分 ${(item.scores || {}).total || 0}/30</span><span class="source">${esc(item.source || '')}</span></div>
      <h2 id="paper-modal-title">${esc(item.title)}</h2>
      ${detailHTML(item)}
    </div>`;
    bindCards(modal);
  }
  modal.style.display = 'flex';
  document.body.style.overflow = 'hidden';
  const close = modal.querySelector('.modal-close');
  if (close) close.focus();
}

function closePaperModal() {
  const modal = $('#paper-modal');
  if (!modal) return;
  modal.style.display = 'none';
  document.body.style.overflow = '';
  if (lastFocused && lastFocused.focus) lastFocused.focus();
  lastFocused = null;
}

// 一次性委托：避免每次进入专题视图都给 #main 重复绑定 click 监听
document.addEventListener('click', (e) => {
  if (e.target.id === 'paper-modal') closePaperModal();
});

document.addEventListener('keydown', (e) => {
  const modal = $('#paper-modal');
  if (!modal || modal.style.display !== 'flex') return;
  if (e.key === 'Escape') { closePaperModal(); return; }
  if (e.key !== 'Tab') return;
  const focusables = [...modal.querySelectorAll('a[href], button:not([disabled])')];
  if (!focusables.length) return;
  const first = focusables[0], last = focusables[focusables.length - 1];
  if (e.shiftKey && document.activeElement === first) { e.preventDefault(); last.focus(); }
  else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first.focus(); }
});

function setHash(hash) {
  if (location.hash === hash) applyHash();
  else location.hash = hash;
}

function parseHash() {
  const raw = (location.hash || '').replace(/^#\/?/, '');
  const parts = raw.split('/').filter(Boolean);
  if (!parts.length) return { view: 'today' };
  if (parts[0] === 'paper' && parts[1]) return { view: 'paper', id: decodeURIComponent(parts[1]) };
  if (parts[0] === 'date' && parts[1]) return { view: 'date', date: decodeURIComponent(parts[1]) };
  if (['today', 'all', 'stats', 'specials'].includes(parts[0])) return { view: parts[0] };
  return { view: 'today' };
}

function syncTab(view) {
  document.querySelectorAll('.tab').forEach((t) => {
    const selected = t.dataset.view === view;
    t.classList.toggle('active', selected);
    t.setAttribute('aria-selected', String(selected));
  });
}

async function applyHash() {
  const route = parseHash();
  if (route.view === 'paper') {
    const catalog = await ensureCatalog().catch(() => null);
    let item = catalog ? catalog.find((i) => i.id === route.id) : null;
    if (!item) item = findItem(route.id);
    // 旧解析编号可能是重复条目，按规范 arXiv 编号回退到对应权威解析
    if (!item && catalog) {
      item = catalog.find((i) => i.canonical_id === route.id ||
        (i.canonical_id && route.id.startsWith('paper-' + i.canonical_id)));
    }
    if (!item) {
      state.view = 'all';
      syncTab('all');
      await renderAll();
      $('#main').insertAdjacentHTML('afterbegin', '<div class="empty">未找到该解析，可能编号已变更。</div>');
      return;
    }
    state.type = 'all';
    state.topic = 'all';
    state.dimension = 'all';
    const inToday = state.report && (state.report.items || []).some((i) => i.id === item.id);
    if (inToday) {
      state.view = 'today';
      syncTab('today');
      renderToday();
    } else {
      state.view = 'all';
      syncTab('all');
      const idx = catalog ? catalog.findIndex((i) => i.id === item.id) : -1;
      if (idx >= state.limit) state.limit = idx + 1;
      await renderAll();
    }
    const card = document.querySelector(`.card[data-id="${CSS.escape(item.id)}"]`);
    if (card) {
      card.classList.add('open');
      state.expanded.add(item.id);
      const toggle = card.querySelector('.card-toggle');
      if (toggle) toggle.setAttribute('aria-expanded', 'true');
      const reduce = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
      card.scrollIntoView({ behavior: reduce ? 'auto' : 'smooth', block: 'start' });
      // 深链同时把键盘/读屏焦点移入展开的卡片（P2-2）
      if (toggle) toggle.focus({ preventScroll: true });
    }
    return;
  }
  if (route.view === 'date') {
    state.view = 'today';
    syncTab('today');
    await selectDate(route.date);
    return;
  }
  switchView(route.view, true);
}

async function selectDate(date) {
  state.current = date;
  state.type = 'all';
  state.topic = 'all';
  try {
    state.report = await api('report?date=' + encodeURIComponent(date));
  } catch (e) {
    $('#main').innerHTML = emptyState('无法加载该日期的报告。', 'date');
    return;
  }
  renderToday();
}

function switchView(view, fromHash = false) {
  state.view = view;
  syncTab(view);
  if (!fromHash) setHash('#/' + view);
  window.scrollTo(0, 0);
  if (view === 'today') {
    renderToday();
  } else if (view === 'all') renderAll();
  else if (view === 'stats') renderStats();
  else if (view === 'specials') renderSpecials();
}

function bindGlobal() {
  $('#theme-toggle').addEventListener('click', () => {
    const dark = document.documentElement.dataset.theme !== 'dark';
    localStorage.setItem('af-theme', dark ? 'dark' : 'light');
    applyTheme(dark ? 'dark' : 'light');
  });
  $('#search').addEventListener('input', (e) => {
    state.query = e.target.value.trim().toLowerCase();
    // 统计/专题视图没有搜索过滤，输入关键词时自动切到全库搜索（P2-1）
    if (state.query && (state.view === 'stats' || state.view === 'specials')) {
      state.view = 'all';
      syncTab('all');
      setHash('#/all');
      renderAll();
    } else refreshCurrentView();
  });
  $('#tabbar').querySelectorAll('.tab').forEach((tab) =>
    tab.addEventListener('click', () => switchView(tab.dataset.view))
  );
  window.addEventListener('hashchange', applyHash);
  document.addEventListener('click', (e) => {
    const btn = e.target.closest('[data-retry]');
    if (!btn) return;
    const view = btn.dataset.retry;
    if (view === 'date' && state.current) selectDate(state.current);
    else if (view === 'all' || view === 'stats' || view === 'specials' || view === 'today') switchView(view, true);
    else refreshCurrentView();
  });
}

function refreshCurrentView() {
  if (state.view === 'today' || state.view === 'date' || state.view === 'paper') renderToday();
  else if (state.view === 'all') renderAll();
  else if (state.view === 'stats') renderStats();
  else if (state.view === 'specials') renderSpecials();
}

async function init() {
  applyTheme();
  bindGlobal();
  window.matchMedia('(prefers-color-scheme: dark)').addEventListener('change', () => {
    if (!localStorage.getItem('af-theme')) applyTheme();
  });
  try {
    const [topics, reports, stats] = await Promise.all([
      api('topics').catch(() => ({})),
      api('reports'),
      api('stats'),
    ]);
    state.topics = topics;
    if (topics.type_labels) TYPE_LABEL = topics.type_labels;
    state.reports = reports;
    state.stats = stats;
  } catch (e) {
    $('#main').innerHTML = emptyState('无法加载数据，请确认后端服务已启动。', 'today');
    return;
  }
  if (state.reports.length) {
    state.current = state.reports[0].date;
    state.report = await api('report?date=' + encodeURIComponent(state.current));
  }
  document.addEventListener('visibilitychange', () => {
    if (!document.hidden) state.catalogAt = 0;
  });
  await applyHash();
}

init();
