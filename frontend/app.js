const $ = (s) => document.querySelector(s);
const TYPE_LABEL = { paper: '论文', blog: '博客', forum: '论坛', repo: '开源' };

const state = {
  reports: [],
  current: null,
  report: null,
  type: 'all',
  topic: 'all',
  query: '',
  bookmarks: new Set(JSON.parse(localStorage.getItem('af-bookmarks') || '[]')),
};

function saveBookmarks() {
  localStorage.setItem('af-bookmarks', JSON.stringify([...state.bookmarks]));
}

function applyTheme() {
  if (localStorage.getItem('af-theme') === 'dark') {
    document.documentElement.dataset.theme = 'dark';
  }
}

async function api(path) {
  const res = await fetch('./api/' + path);
  if (!res.ok) throw new Error('API failed: ' + path);
  return res.json();
}

async function init() {
  applyTheme();
  bind();
  try {
    state.reports = await api('reports');
  } catch (e) {
    $('#feed').innerHTML = '<div class="empty">无法加载数据，请确认后端服务已启动。</div>';
    return;
  }
  renderArchive();
  if (state.reports.length) {
    await selectDate(state.reports[0].date);
  } else {
    $('#feed').innerHTML = '<div class="empty">暂无报告。运行 scripts/daily_update.py 生成一份。</div>';
  }
}

function bind() {
  $('#theme-toggle').addEventListener('click', () => {
    const dark = document.documentElement.dataset.theme === 'dark';
    if (dark) delete document.documentElement.dataset.theme;
    else document.documentElement.dataset.theme = 'dark';
    localStorage.setItem('af-theme', dark ? 'light' : 'dark');
  });
  $('#search').addEventListener('input', (e) => {
    state.query = e.target.value.trim().toLowerCase();
    renderFeed();
  });
}

async function selectDate(date) {
  state.current = date;
  state.type = 'all';
  state.topic = 'all';
  state.query = '';
  $('#search').value = '';
  state.report = await api('report?date=' + encodeURIComponent(date));
  renderHero();
  renderFilters();
  renderFeed();
  renderArchive();
  renderBookmarks();
}

function renderHero() {
  const r = state.report || {};
  $('#hero-date').textContent = r.date || '';
  $('#hero-count').textContent = ((r.items || []).length) + ' 篇解析';
  $('#hero-summary').textContent = r.summary || '暂无导读';
}

function addChip(parent, value, label, active, onClick) {
  const btn = document.createElement('button');
  btn.className = 'chip' + (active ? ' active' : '');
  btn.textContent = label;
  btn.addEventListener('click', () => onClick(value));
  parent.appendChild(btn);
}

function renderFilters() {
  const items = (state.report && state.report.items) || [];
  const types = [...new Set(items.map((i) => i.type))];
  const topics = [...new Set(items.flatMap((i) => i.tags || []))].slice(0, 12);

  const typeBox = $('#type-filters');
  typeBox.innerHTML = '';
  addChip(typeBox, 'all', '全部', state.type === 'all', (v) => { state.type = v; renderFilters(); renderFeed(); });
  types.forEach((t) => addChip(typeBox, t, TYPE_LABEL[t] || t, state.type === t, (v) => { state.type = v; renderFilters(); renderFeed(); }));

  const topicBox = $('#topic-filters');
  topicBox.innerHTML = '';
  addChip(topicBox, 'all', '全部', state.topic === 'all', (v) => { state.topic = v; renderFilters(); renderFeed(); });
  topics.forEach((t) => addChip(topicBox, t, t, state.topic === t, (v) => { state.topic = v; renderFilters(); renderFeed(); }));
}

function filteredItems() {
  return ((state.report && state.report.items) || []).filter((i) => {
    if (state.type !== 'all' && i.type !== state.type) return false;
    if (state.topic !== 'all' && !(i.tags || []).includes(state.topic)) return false;
    if (state.query) {
      const hay = [i.title, i.oneline, i.source, ...(i.tags || [])].join(' ').toLowerCase();
      if (!hay.includes(state.query)) return false;
    }
    return true;
  });
}

function renderFeed() {
  const items = filteredItems();
  const feed = $('#feed');
  if (!items.length) {
    feed.innerHTML = '<div class="empty">没有匹配的内容，换个关键词或筛选条件试试。</div>';
    return;
  }
  feed.innerHTML = items.map(itemCard).join('');
  feed.querySelectorAll('.card-head').forEach((el) => {
    el.addEventListener('click', () => el.parentElement.classList.toggle('open'));
  });
  feed.querySelectorAll('.save-btn').forEach((el) => {
    el.addEventListener('click', (e) => {
      e.stopPropagation();
      const id = el.dataset.id;
      if (state.bookmarks.has(id)) state.bookmarks.delete(id);
      else state.bookmarks.add(id);
      saveBookmarks();
      renderFeed();
      renderBookmarks();
    });
  });
}

function itemCard(i) {
  const saved = state.bookmarks.has(i.id);
  const impact = Math.max(0, Math.min(5, Number(i.impact) || 0));
  const stars = '★'.repeat(impact) + '☆'.repeat(5 - impact);
  const tags = (i.tags || []).map((t) => `<span class="tag">${esc(t)}</span>`).join('');
  const minutes = i.reading_time || i.readingTime || 5;
  return `
  <article class="card" data-id="${esc(i.id)}">
    <div class="card-head">
      <div class="card-top">
        <span class="badge ${esc(i.type)}">${TYPE_LABEL[i.type] || esc(i.type)}</span>
        <span class="stars">${stars}</span>
        <span class="source">${esc(i.source || '')}</span>
        <span class="date">${esc(i.published || '')}</span>
        <span class="reading">${minutes} 分钟</span>
      </div>
      <h2>${esc(i.title)}</h2>
      <p class="oneline">${esc(i.oneline || '')}</p>
      <div class="tags">${tags}</div>
      <div class="card-actions">
        <button class="save-btn ${saved ? 'saved' : ''}" data-id="${esc(i.id)}">${saved ? '★ 已收藏' : '☆ 收藏'}</button>
        <span class="expand-hint">点击展开深度解析 ▾</span>
      </div>
    </div>
    <div class="detail">
      ${section('背景', i.background)}
      ${section('核心方法', i.method)}
      ${section('关键结论', i.findings, true)}
      ${section('一句话解读', i.takeaway)}
      ${section('实践建议', i.practice)}
      ${i.url ? `<a class="original" href="${esc(i.url)}" target="_blank" rel="noopener">阅读原文 ↗</a>` : ''}
    </div>
  </article>`;
}

function section(title, content, list) {
  if (!content) return '';
  if (list && Array.isArray(content)) {
    return `<div class="section"><h4>${title}</h4><ul>${content.map((x) => `<li>${esc(x)}</li>`).join('')}</ul></div>`;
  }
  return `<div class="section"><h4>${title}</h4><p>${esc(content)}</p></div>`;
}

function renderArchive() {
  const box = $('#archive');
  box.innerHTML = state.reports.map((r) => `
    <div class="archive-item ${r.date === state.current ? 'active' : ''}" data-date="${esc(r.date)}">
      ${esc(r.date)} · ${r.count} 篇
    </div>`).join('');
  box.querySelectorAll('.archive-item').forEach((el) => {
    el.addEventListener('click', () => selectDate(el.dataset.date));
  });
}

function renderBookmarks() {
  const box = $('#bookmarks');
  $('#bookmark-count').textContent = state.bookmarks.size ? `(${state.bookmarks.size})` : '';
  const items = ((state.report && state.report.items) || []).filter((i) => state.bookmarks.has(i.id));
  if (!items.length) {
    box.innerHTML = '<p class="muted">暂无收藏（可跨日期保留）</p>';
    return;
  }
  box.innerHTML = items.map((i) => `<div class="bookmark-item" data-id="${esc(i.id)}">${esc(i.title)}</div>`).join('');
  box.querySelectorAll('.bookmark-item').forEach((el) => {
    el.addEventListener('click', () => {
      const card = [...document.querySelectorAll('.card')].find((c) => c.dataset.id === el.dataset.id);
      if (card) { card.classList.add('open'); card.scrollIntoView({ behavior: 'smooth', block: 'center' }); }
    });
  });
}

function esc(s) {
  return String(s == null ? '' : s).replace(/[&<>"']/g, (c) => ({
    '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;',
  }[c]));
}

init();
