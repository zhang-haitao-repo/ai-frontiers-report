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
const TYPE_LABEL = { paper: '论文', blog: '博客', forum: '论坛', repo: '开源' };

const state = {
  view: 'today',
  reports: [],
  current: null,
  report: null,
  stats: null,
  type: 'all',
  topic: 'all',
  query: '',
  sort: 'total',
  period: 'all',
  categoryView: null,
  bookmarks: new Set(JSON.parse(localStorage.getItem('af-bookmarks') || '[]')),
};

function saveBookmarks() {
  localStorage.setItem('af-bookmarks', JSON.stringify([...state.bookmarks]));
}

function applyTheme() {
  if (localStorage.getItem('af-theme') === 'dark') document.documentElement.dataset.theme = 'dark';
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
    <div class="card-head">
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
        <button class="save-btn ${saved ? 'saved' : ''}" data-id="${esc(item.id)}">${saved ? '★ 已收藏' : '☆ 收藏'}</button>
        <span class="expand-hint">点击展开深度解析 ▾</span>
      </div>
    </div>
    ${detailHTML(item)}
  </article>`;
}

function bindCards(container) {
  container.querySelectorAll('.card-head, .rank-row').forEach((el) => {
    el.addEventListener('click', () => {
      const parent = el.closest('.card, .rank-entry');
      if (parent) parent.classList.toggle('open');
    });
  });
  container.querySelectorAll('.save-btn').forEach((el) => {
    el.addEventListener('click', (e) => {
      e.stopPropagation();
      const id = el.dataset.id;
      if (state.bookmarks.has(id)) state.bookmarks.delete(id);
      else state.bookmarks.add(id);
      saveBookmarks();
      refreshCurrentView();
    });
  });
}

function addChip(parent, value, label, active, onClick) {
  const btn = document.createElement('button');
  btn.className = 'chip' + (active ? ' active' : '');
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
    grid += `<polygon points="${pts}" fill="none" stroke="var(--border)" stroke-width="1"/>`;
  }
  for (let i = 0; i < n; i++) {
    const [x, y] = point(i, 5);
    grid += `<line x1="${cx}" y1="${cy}" x2="${x.toFixed(1)}" y2="${y.toFixed(1)}" stroke="var(--border)"/>`;
  }
  const dataPts = DIM_KEYS.map((k, i) => point(i, Number((scores || {})[k]) || 0).map((v) => v.toFixed(1)).join(',')).join(' ');
  let labels = '';
  for (let i = 0; i < n; i++) {
    const [x, y] = point(i, 6.5);
    labels += `<text class="radar-label" x="${x.toFixed(1)}" y="${y.toFixed(1)}" text-anchor="middle" dominant-baseline="middle">${DIMENSIONS[DIM_KEYS[i]]}</text>`;
  }
  return `<div class="radar-wrap"><svg viewBox="0 0 240 230" width="240">${grid}
    <polygon points="${dataPts}" fill="rgba(79,70,229,.25)" stroke="var(--accent)" stroke-width="2"/>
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
        <div class="hero-stat"><b>${items.length}</b><span>今日论文</span></div>
        <div class="hero-stat"><b>${stats.total_papers || 0}</b><span>累计论文</span></div>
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

  $('#archive').innerHTML = state.reports.map((r) =>
    `<div class="archive-item ${r.date === state.current ? 'active' : ''}" data-date="${esc(r.date)}">${esc(r.date)} · ${r.count} 篇</div>`
  ).join('');
  $('#archive').querySelectorAll('.archive-item').forEach((el) =>
    el.addEventListener('click', () => selectDate(el.dataset.date))
  );
  bindBookmarkClicks();
  bindCards($('#feed'));
}

function renderBookmarkList() {
  const all = state.report ? state.report.items || [] : [];
  const saved = all.filter((i) => state.bookmarks.has(i.id));
  return saved.length ? saved.map((i) => `<div class="bookmark-item" data-id="${esc(i.id)}">${esc(i.title)}</div>`).join('')
    : '<p class="muted">暂无收藏（仅显示当日）</p>';
}

function bindBookmarkClicks() {
  document.querySelectorAll('.bookmark-item').forEach((el) => {
    el.addEventListener('click', () => {
      const card = document.querySelector(`.card[data-id="${CSS.escape(el.dataset.id)}"]`);
      if (card) { card.classList.add('open'); card.scrollIntoView({ behavior: 'smooth', block: 'center' }); }
    });
  });
}

async function renderLeaderboard() {
  const main = $('#main');
  main.innerHTML = '<div class="loading">加载排行数据…</div>';
  let items;
  try {
    items = await api(`leaderboard?sort=${state.sort}&period=${state.period}&limit=60`);
  } catch (e) {
    main.innerHTML = '<div class="empty">排行数据加载失败。</div>';
    return;
  }
  items = clientFilter(items);
  const sortOptions = [...DIM_KEYS, 'total'].map((k) =>
    `<option value="${k}" ${state.sort === k ? 'selected' : ''}>${k === 'total' ? '总分' : DIMENSIONS[k]}</option>`
  ).join('');
  const periodOptions = [['all', '全部时间'], ['7d', '近 7 天'], ['30d', '近 30 天']].map(([v, l]) =>
    `<option value="${v}" ${state.period === v ? 'selected' : ''}>${l}</option>`
  ).join('');
  main.innerHTML = `
    <div class="hero"><div class="hero-head">
      <h2 class="hero-title">论文排行榜</h2>
      <div class="controls">
        <label>排序</label><select id="sort-select">${sortOptions}</select>
        <label>范围</label><select id="period-select">${periodOptions}</select>
      </div>
    </div>
    <p class="hero-summary">跨全部报告按 6 维评分排序，点击条目展开完整解析。</p></div>
    <div class="rank-list" style="margin-top:18px">${items.length ? items.map((item, idx) => {
      const total = (item.scores || {}).total || 0;
      const rank = idx + 1;
      const medal = rank <= 3 ? `rank-${rank}` : '';
      return `<div class="rank-entry ${medal}" data-id="${esc(item.id)}">
        <div class="rank-row">
          <div class="rank-medal">${rank}</div>
          <div class="rank-main">
            <h3>${esc(item.title)}</h3>
            <div class="meta">${esc(item.date || '')} · ${esc(item.source || '')} · ${esc((item.tags || []).slice(0, 2).join(' / '))}</div>
          </div>
          <div class="rank-score"><b>${total}</b><span>/ 30 分</span></div>
        </div>
        ${detailHTML(item)}
      </div>`;
    }).join('') : '<div class="empty">没有匹配的内容。</div>'}</div>`;
  $('#sort-select').addEventListener('change', (e) => { state.sort = e.target.value; renderLeaderboard(); });
  $('#period-select').addEventListener('change', (e) => { state.period = e.target.value; renderLeaderboard(); });
  bindCards(main);
}

async function renderCategories() {
  const main = $('#main');
  if (state.categoryView) {
    main.innerHTML = '<div class="loading">加载分类论文…</div>';
    let items;
    try {
      items = await api('category?name=' + encodeURIComponent(state.categoryView));
    } catch (e) {
      main.innerHTML = '<div class="empty">加载失败。</div>';
      return;
    }
    items = clientFilter(items);
    main.innerHTML = `
      <div class="controls"><button class="chip back-btn" id="cat-back">← 返回分类总览</button>
        <span class="pill">${esc(state.categoryView)} · ${items.length} 篇</span></div>
      <div class="feed">${items.length ? items.map(cardHTML).join('') : '<div class="empty">该分类暂无论文。</div>'}</div>`;
    $('#cat-back').addEventListener('click', () => { state.categoryView = null; renderCategories(); });
    bindCards(main);
    return;
  }
  main.innerHTML = '<div class="loading">加载分类数据…</div>';
  let cats;
  try {
    cats = await api('categories');
  } catch (e) {
    main.innerHTML = '<div class="empty">分类数据加载失败。</div>';
    return;
  }
  const filtered = state.query ? cats.filter((c) => c.name.toLowerCase().includes(state.query)) : cats;
  const max = Math.max(1, ...filtered.map((c) => c.count));
  main.innerHTML = `
    <section class="hero"><div class="hero-head"><h2 class="hero-title">分类专区</h2>
      <div class="hero-meta"><span class="pill">${cats.length} 个主题分区</span></div></div>
      <p class="hero-summary">按研究主题自动归类，点击卡片查看该主题下的全部论文与解析。</p></section>
    <div class="cat-grid" style="margin-top:18px">${filtered.length ? filtered.map((c) => `
      <div class="cat-card" data-name="${esc(c.name)}">
        <div class="cat-icon">${esc(c.name.slice(0, 1))}</div>
        <h3>${esc(c.name)}</h3>
        <div class="meta">${c.count} 篇 · 平均 ${c.avg_score}/30 分</div>
        <div class="cat-bar"><i style="width:${(c.count / max * 100).toFixed(0)}%"></i></div>
      </div>`).join('') : '<div class="empty">没有匹配的分类。</div>'}</div>`;
  main.querySelectorAll('.cat-card').forEach((el) =>
    el.addEventListener('click', () => { state.categoryView = el.dataset.name; renderCategories(); })
  );
}

async function renderStats() {
  const main = $('#main');
  main.innerHTML = '<div class="loading">加载统计数据…</div>';
  let s;
  try {
    s = await api('stats');
  } catch (e) {
    main.innerHTML = '<div class="empty">统计数据加载失败。</div>';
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
      <div class="stat-card"><div class="num">${s.total_papers}</div><div class="lbl">累计论文</div></div>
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
    main.innerHTML = '<div class="empty">专题数据加载失败。</div>';
    return;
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

function specialCard(r) {
  const routes = (r.method_map || []).length;
  const papers = (r.related_papers || []).length;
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
        <div class="hero-stat"><b>${papers}</b><span>核心论文</span></div>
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
            <p>${esc(m.detailed_desc || m.desc || '')}</p>
            <p class="route-insight">${esc(m.key_insight || '')}</p>
            <div class="route-pros"><span>优势</span>${esc(m.pros || '')}</div>
            <div class="route-cons"><span>局限</span>${esc(m.cons || '')}</div>
            ${(m.use_cases || []).length ? `<div class="route-cases"><span>适用场景</span>${m.use_cases.map((c) => esc(c)).join(' · ')}</div>` : ''}
            ${(m.papers || []).length ? `<div class="route-papers">${m.papers.map((p) => `<button class="paper-link" data-pid="${esc(p)}">论文 ↗</button>`).join('')}</div>` : ''}
          </div>`).join('')}</div>
      </div>
      ${(r.selection_guide || []).length ? `<div class="section"><h4>选型建议</h4><ul>${r.selection_guide.map((x) => `<li>${esc(x)}</li>`).join('')}</ul></div>` : ''}
      ${papers ? `<div class="section"><h4>核心论文（${papers} 篇）· 点击查看完整拆解</h4><div class="paper-list">${r.related_papers.map((p) => `<button class="paper-link paper-item" data-pid="${esc(p)}">${esc(p)} ↗</button>`).join('')}</div></div>` : ''}
    </div>
  </article>`;
}

let paperIndex = null;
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
  if (!item) {
    modal.innerHTML = `<div class="modal-inner"><p>未找到论文 ${esc(pid)}</p><button class="chip" onclick="closePaperModal()">关闭</button></div>`;
  } else {
    modal.innerHTML = `<div class="modal-inner">
      <button class="modal-close" onclick="closePaperModal()">✕</button>
      <div class="card-top"><span class="badge ${esc(item.type)}">${TYPE_LABEL[item.type] || esc(item.type)}</span>
        <span class="total-score">总分 ${(item.scores || {}).total || 0}/30</span><span class="source">${esc(item.source || '')}</span></div>
      <h2>${esc(item.title)}</h2>
      ${detailHTML(item)}
    </div>`;
  }
  modal.style.display = 'flex';
  document.body.style.overflow = 'hidden';
}
function closePaperModal() {
  const modal = $('#paper-modal');
  if (modal) modal.style.display = 'none';
  document.body.style.overflow = '';
}

function refreshCurrentView() {
  if (state.view === 'today') renderToday();
  else if (state.view === 'leaderboard') renderLeaderboard();
  else if (state.view === 'categories') renderCategories();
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
  document.querySelectorAll('.tab').forEach((t) => t.classList.toggle('active', t.dataset.view === view));
  refreshCurrentView();
}

function bindGlobal() {
  $('#theme-toggle').addEventListener('click', () => {
    const dark = document.documentElement.dataset.theme === 'dark';
    if (dark) delete document.documentElement.dataset.theme;
    else document.documentElement.dataset.theme = 'dark';
    localStorage.setItem('af-theme', dark ? 'light' : 'dark');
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
