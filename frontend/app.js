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
// 默认值仅作离线兜底；实际标签由 config/topics.json 经 /api/topics 下发，新增类型无需改代码
let TYPE_LABEL = { paper: '论文', blog: '博客', forum: '论坛', repo: '开源' };

const state = {
  view: 'today',
  reports: [],
  current: null,
  report: null,
  stats: null,
  type: 'all',
  topic: 'all',
  query: '',
  sort: 'latest',
  limit: 20,
  catalog: null,
  catalogAt: 0,
  bookmarks: new Set(JSON.parse(localStorage.getItem('af-bookmarks') || '[]')),
};

function saveBookmarks() {
  localStorage.setItem('af-bookmarks', JSON.stringify([...state.bookmarks]));
}

function applyTheme(theme) {
  // 没有显式选择时跟随系统偏好，而不是默认始终浅色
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

function scoreStrip(item) {
  const scores = item.scores || {};
  return `<div class="score-strip">${DIM_KEYS.map((k) => {
    const v = Number(scores[k]) || 0;
    return `<div class="score-cell"><span class="lbl">${DIMENSIONS[k]}</span>
      <span class="val">${v}</span>
      <div class="score-track"><div class="score-fill" style="width:${v * 20}%"></div></div></div>`;
  }).join('')}</div>`;
}

function section(title, content, list) {
  if (!content) return '';
  if (list && Array.isArray(content)) {
    return `<div class="section"><h4>${title}</h4><ul>${content.map((x) => `<li>${esc(x)}</li>`).join('')}</ul></div>`;
  }
  return `<div class="section"><h4>${title}</h4><p>${esc(content)}</p></div>`;
}

function detailHTML(item) {
  // 极端情况下若入库了内容为空的条目，明确告知而不是只摆一个分数
  const hasContent = item.background || item.method || item.takeaway || (item.findings || []).length;
  if (!hasContent) {
    return '<div class="detail"><p class="muted">这篇解析的内容尚未生成完成，暂只显示元数据和评分。</p></div>';
  }
  const original = item.url
    ? `<a class="original" href="${esc(item.url)}" target="_blank" rel="noopener">阅读原文 ↗</a>`
    : '';
  return `<div class="detail">
    ${section('背景', item.background)}
    ${section('核心方法', item.method)}
    ${section('关键结论', item.findings, true)}
    ${section('一句话解读', item.takeaway)}
    ${section('实践建议', item.practice)}
    ${scoreStrip(item)}
    ${original}
  </div>`;
}

function cardHTML(item) {
  const saved = state.bookmarks.has(item.id);
  const total = (item.scores || {}).total || 0;
  const tags = (item.tags || []).map((t) => `<span class="tag">${esc(t)}</span>`).join('');
  return `<article class="card" data-id="${esc(item.id)}">
    <div class="card-head" role="button" tabindex="0" aria-expanded="false">
      <div class="card-top">
        <span class="badge ${esc(item.type)}">${TYPE_LABEL[item.type] || esc(item.type)}</span>
        <span class="total-score">总分 ${total}/30</span>
        <span class="source">${esc(item.source || '')}</span>
        <span class="date">${esc(item.published || '')}</span>
        <span class="reading">${item.reading_time || 5} 分钟</span>
      </div>
      <h2>${esc(item.title)}</h2>
      <p class="oneline">${esc(item.oneline || '')}</p>
      <div class="tags">${tags}</div>
      <div class="card-actions">
        <button class="save-btn ${saved ? 'saved' : ''}" type="button" aria-pressed="${saved}" data-id="${esc(item.id)}">${saved ? '★ 已收藏' : '☆ 收藏'}</button>
        <span class="expand-hint">点击展开深度解析 ▾</span>
      </div>
    </div>
    ${detailHTML(item)}
  </article>`;
}

// 让用户能以键盘激活所有“看起来可点”的元素，而不只是鼠标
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
  const heads = [...container.querySelectorAll('.card-head')].slice(start);
  const saves = [...container.querySelectorAll('.save-btn')].slice(start);
  bindActivate(heads, function () {
    const parent = this.closest('.card');
    if (!parent) return;
    const open = parent.classList.toggle('open');
    this.setAttribute('aria-expanded', String(open));
  });
  saves.forEach((el) => {
    el.addEventListener('click', (e) => {
      e.stopPropagation();
      const id = el.dataset.id;
      const wasSaved = state.bookmarks.has(id);
      if (wasSaved) state.bookmarks.delete(id);
      else state.bookmarks.add(id);
      saveBookmarks();
      // 就地更新，避免整页重绘把已展开的卡片收起、丢失滚动位置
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
  const main = $('#main');
  const report = state.report || {};
  const items = report.items || [];
  const stats = state.stats || {};
  const types = [...new Set(items.map((i) => i.type))];
  const topics = [...new Set(items.flatMap((i) => i.tags || []))].slice(0, 12);

  let filtered = clientFilter(items);
  if (state.type !== 'all') filtered = filtered.filter((i) => i.type === state.type);
  if (state.topic !== 'all') filtered = filtered.filter((i) => (i.tags || []).includes(state.topic));

  main.innerHTML = `
    <section class="hero">
      <div class="hero-head">
        <h2 class="hero-title">今日研究导读</h2>
        <div class="hero-meta">
          <span class="pill">${esc(report.date || '')}</span>
          <span class="pill">${items.length} 篇解析</span>
          <span class="pill">6 维评分</span>
        </div>
      </div>
      <p class="hero-summary">${esc(report.summary || '暂无导读')}</p>
      <div class="hero-stats">
        <div class="hero-stat"><b>${items.length}</b><span>今日解析</span></div>
        <div class="hero-stat"><b>${stats.total_papers || 0}</b><span>累计收录</span></div>
        <div class="hero-stat"><b>${stats.total_reports || 0}</b><span>报告天数</span></div>
        <div class="hero-stat"><b>${stats.avg_scores ? stats.avg_scores.total : 0}</b><span>平均总分</span></div>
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
          <p>每天自动抓取 Agent 领域重要论文，用通俗中文做 500 字以上的深度拆解，并从 6 个维度打分，帮助读者系统学习 AI 知识。</p>
          <p class="muted">内容由自动化脚本生成，管理员可通过配置控制选题方向。</p>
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
    selectDate(this.dataset.date);
  });
  bindBookmarkClicks();
  bindCards($('#feed'));
}

function renderBookmarkList() {
  const all = state.report ? state.report.items || [] : [];
  const saved = all.filter((i) => state.bookmarks.has(i.id));
  return saved.length ? saved.map((i) => `<div class="bookmark-item" role="button" tabindex="0" data-id="${esc(i.id)}">${esc(i.title)}</div>`).join('')
    : '<p class="muted">暂无收藏（仅显示当日）</p>';
}

function bindBookmarkClicks() {
  bindActivate(document.querySelectorAll('.bookmark-item'), function () {
    const card = document.querySelector(`.card[data-id="${CSS.escape(this.dataset.id)}"]`);
    if (card) {
      card.classList.add('open');
      const head = card.querySelector('.card-head');
      if (head) head.setAttribute('aria-expanded', 'true');
      const reduce = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
      card.scrollIntoView({ behavior: reduce ? 'auto' : 'smooth', block: 'center' });
    }
  });
}

// 全部解析：单一阅读面。分类不是独立页面，而是列表内的主题筛选。
async function ensureCatalog() {
  // 短时缓存避免搜索时反复请求，但回到页面时失效，做到新论文自动可见
  if (!state.catalog || Date.now() - state.catalogAt > 60000) {
    state.catalog = await api('catalog');
    state.catalogAt = Date.now();
  }
  return state.catalog;
}

async function renderAll() {
  const main = $('#main');
  const catalog = await ensureCatalog().catch(() => null);
  if (!catalog) {
    main.innerHTML = '<div class="empty">内容加载失败，稍后重试或检查网络连接。</div>';
    return;
  }

  let list = [...catalog];
  if (state.type !== 'all') list = list.filter((i) => i.type === state.type);
  if (state.topic !== 'all') list = list.filter((i) => (i.tags || []).includes(state.topic));
  list = clientFilter(list);
  const total = (i) => (i.scores || {}).total || 0;
  if (state.sort === 'latest') {
    list.sort((a, b) => (b.date || '').localeCompare(a.date || '') || total(b) - total(a));
  } else {
    list.sort((a, b) => total(b) - total(a) || (b.date || '').localeCompare(a.date || ''));
  }

  // 只有成规模的主题才配叫“分类”；单篇标签留在搜索里，不占筛选位
  const counts = new Map();
  catalog.forEach((i) => (i.tags || []).forEach((t) => counts.set(t, (counts.get(t) || 0) + 1)));
  const allTopics = [...counts.entries()].sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0]));
  const shownTopics = allTopics.filter(([, c]) => c >= 2);

  const types = [...new Set(catalog.map((i) => i.type))];
  const typeChips = [['all', '全部'], ...types.map((t) => [t, TYPE_LABEL[t] || t])].map(([v, l]) =>
    `<button class="chip" type="button" data-type="${esc(v)}" aria-pressed="${state.type === v}">${l}</button>`
  ).join('');
  const topicChips = shownTopics.map(([t, c]) =>
    `<button class="chip" type="button" data-topic="${esc(t)}" aria-pressed="${state.topic === t}">${esc(t)} <span class="count">${c}</span></button>`
  ).join('');

  main.innerHTML = `
    <section class="hero"><div class="hero-head">
      <h2 class="hero-title">全部解析</h2>
      <div class="hero-meta">
        <span class="pill">${catalog.length} 篇收录</span>
        <span class="pill">${shownTopics.length} 个常用主题</span>
      </div>
    </div>
      <p class="hero-summary">所有日期的解析按时间倒序排列，点击任意条目展开完整拆解。主题用筛选而不是页面分级，少一次跳转。</p>
    </section>
    <div class="filters">
      <span class="filter-label">排序</span><div class="filter-group" id="sort-group">
        <button class="chip" type="button" data-sort="latest" aria-pressed="${state.sort === 'latest'}">最新</button>
        <button class="chip" type="button" data-sort="total" aria-pressed="${state.sort === 'total'}">评分</button>
      </div>
      <span class="filter-label">类型</span><div class="filter-group" id="type-group">${typeChips}</div>
    </div>
    <div class="filters">
      <span class="filter-label">主题</span><div class="filter-group" id="topic-group">
        <button class="chip" type="button" data-topic="all" aria-pressed="${state.topic === 'all'}">全部</button>
        ${topicChips || '<span class="muted">暂无成规模主题</span>'}
      </div>
      ${allTopics.length > shownTopics.length ? `<span class="filter-hint">其余 ${allTopics.length - shownTopics.length} 个单篇主题可用顶部搜索查找</span>` : ''}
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
  main.querySelectorAll('[data-topic]').forEach((el) => el.addEventListener('click', () => {
    state.topic = el.dataset.topic; state.limit = 20; renderAll();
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
}

async function renderStats() {
  const main = $('#main');
  main.innerHTML = '<div class="loading">加载统计数据…</div>';
  let s;
  try {
    s = await api('stats');
  } catch (e) {
    main.innerHTML = '<div class="empty">统计数据加载失败，稍后重试。</div>';
    return;
  }
  state.stats = s;
  const avg = s.avg_scores || {};
  const maxTag = Math.max(1, ...s.top_tags.map((t) => t.count));
  const maxTrend = Math.max(1, ...s.trend.map((t) => t.count));
  const barRows = [...DIM_KEYS, 'total'].map((k) => {
    const v = avg[k] || 0;
    const max = k === 'total' ? 30 : 5;
    return `<div class="bar-row"><span class="name">${k === 'total' ? '总分' : DIMENSIONS[k]}</span>
      <div class="track"><div class="fill" style="width:${(v / max * 100).toFixed(0)}%"></div></div><span class="val">${v}</span></div>`;
  }).join('');
  main.innerHTML = `
    <section class="hero"><div class="hero-head"><h2 class="hero-title">全局统计</h2>
      <div class="hero-meta"><span class="pill">${esc((s.date_range || []).join(' ~ '))}</span></div></div>
      <p class="hero-summary">汇总所有每日报告，观察研究热度、评分分布与主题趋势。</p></section>
    <div class="stat-grid" style="margin-top:18px">
      <div class="stat-card"><div class="num">${s.total_papers}</div><div class="lbl">累计收录</div></div>
      <div class="stat-card"><div class="num">${s.total_reports}</div><div class="lbl">报告天数</div></div>
      <div class="stat-card"><div class="num">${avg.total || 0}</div><div class="lbl">平均总分（满分 30）</div></div>
      <div class="stat-card"><div class="num">${s.top_tags.length}</div><div class="lbl">热门主题</div></div>
    </div>
    <div class="panel-grid">
      <div class="panel"><h3>6 维评分雷达</h3>${radarSVG(avg)}</div>
      <div class="panel"><h3>各维度平均分</h3>${barRows}</div>
      <div class="panel"><h3>热门主题</h3><div class="tag-cloud">${s.top_tags.map((t) =>
        `<span style="font-size:${(11 + t.count / maxTag * 6).toFixed(0)}px">${esc(t.name)} · ${t.count}</span>`).join('')}</div></div>
      <div class="panel"><h3>每日论文数趋势</h3>${s.trend.map((t) =>
        `<div class="trend-row"><span>${esc(t.date)}</span><div class="track"><div class="fill" style="width:${(t.count / maxTrend * 100).toFixed(0)}%"></div></div><span>${t.count} 篇</span></div>`).join('')}</div>
    </div>`;
}

async function renderSpecials() {
  const main = $('#main');
  main.innerHTML = '<div class="loading">加载专题报告…</div>';
  let reports;
  try {
    reports = await api('special-reports');
  } catch (e) {
    main.innerHTML = '<div class="empty">专题数据加载失败，稍后重试。</div>';
    return;
  }
  // 预加载论文目录：列表里把论文编号换成可读标题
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
    <div class="feed" style="margin-top:18px">${reports.length ? reports.map((r) => specialCard(r)).join('') : '<div class="empty">暂无专题报告，敬请期待。</div>'}</div>
    <div id="paper-modal" class="modal" style="display:none"></div>`;
  bindCards(main);
  main.querySelectorAll('.paper-link').forEach((el) => {
    el.addEventListener('click', (e) => { e.stopPropagation(); openPaperModal(el.dataset.pid); });
  });
  main.addEventListener('click', (e) => {
    if (e.target.id === 'paper-modal') closePaperModal();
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

// 模态是独立任务：Esc 可退出，Tab 不跑到背景内容里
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

function refreshCurrentView() {
  if (state.view === 'today') renderToday();
  else if (state.view === 'all') renderAll();
  else if (state.view === 'stats') renderStats();
  else if (state.view === 'specials') renderSpecials();
}

async function selectDate(date) {
  state.current = date;
  state.type = 'all';
  state.topic = 'all';
  state.report = await api('report?date=' + encodeURIComponent(date));
  renderToday();
}

function switchView(view) {
  state.view = view;
  document.querySelectorAll('.tab').forEach((t) => {
    const selected = t.dataset.view === view;
    t.classList.toggle('active', selected);
    t.setAttribute('aria-selected', String(selected));
  });
  refreshCurrentView();
}

function bindGlobal() {
  $('#theme-toggle').addEventListener('click', () => {
    const dark = document.documentElement.dataset.theme !== 'dark';
    localStorage.setItem('af-theme', dark ? 'dark' : 'light');
    applyTheme(dark ? 'dark' : 'light');
  });
  $('#search').addEventListener('input', (e) => {
    state.query = e.target.value.trim().toLowerCase();
    refreshCurrentView();
  });
  $('#tabbar').querySelectorAll('.tab').forEach((tab) =>
    tab.addEventListener('click', () => switchView(tab.dataset.view))
  );
}

async function init() {
  applyTheme();
  bindGlobal();
  // 用户未显式选择时，跟随系统外观变化
  window.matchMedia('(prefers-color-scheme: dark)').addEventListener('change', () => {
    if (!localStorage.getItem('af-theme')) applyTheme();
  });
  // 从配置读取类型显示名；新增类型只改配置即可，无需改前端代码
  try {
    const topics = await api('topics');
    if (topics.type_labels) TYPE_LABEL = topics.type_labels;
  } catch (e) { /* 配置接口不可用时用内置兜底 */ }
  document.addEventListener('visibilitychange', () => {
    if (!document.hidden) state.catalogAt = 0;
  });
  try {
    state.reports = await api('reports');
    state.stats = await api('stats');
  } catch (e) {
    $('#main').innerHTML = '<div class="empty">无法加载数据，请确认后端服务已启动。</div>';
    return;
  }
  if (state.reports.length) {
    state.current = state.reports[0].date;
    state.report = await api('report?date=' + encodeURIComponent(state.current));
  }
  renderToday();
}

init();
