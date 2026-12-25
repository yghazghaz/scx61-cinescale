const paths = {
  search: '<circle cx="11" cy="11" r="7"/><path d="m20 20-4-4"/>',
  film: '<rect x="3" y="3" width="18" height="18" rx="2"/><path d="M7 3v18m10-18v18M3 8h4M3 16h4m10-8h4m-4 8h4M7 12h10"/>',
  bookmark: '<path d="M6 5a1 1 0 0 1 1-1h10a1 1 0 0 1 1 1v15l-6-4-6 4z"/>',
  star: '<path d="m12 3 2.7 5.5 6.1.9-4.4 4.3 1 6.1-5.4-2.9-5.4 2.9 1-6.1-4.4-4.3 6.1-.9z"/>',
  arrow: '<path d="M4 12h15m-6-6 6 6-6 6"/>',
  left: '<path d="m15 18-6-6 6-6"/>',
  right: '<path d="m9 18 6-6-6-6"/>',
  info: '<circle cx="12" cy="12" r="9"/><path d="M12 11v5m0-8h.01"/>',
  plus: '<path d="M12 5v14M5 12h14"/>',
  check: '<path d="m5 12 5 5 9-10"/>',
  close: '<path d="m6 6 12 12M18 6 6 18"/>',
  sliders: '<path d="M4 7h16M4 17h16M8 4v6m8 4v6"/>',
  spark: '<path d="M12 2c0 6-4 10-10 10 6 0 10 4 10 10 0-6 4-10 10-10-6 0-10-4-10-10Z"/>',
  chart: '<path d="M3 3v18h18M8 16v-4m5 4V7m5 9v-7"/>',
  stack: '<path d="m12 3 9 5-9 5-9-5 9-5zM3 12l9 5 9-5M3 16l9 5 9-5"/>',
  database: '<ellipse cx="12" cy="5" rx="8" ry="3"/><path d="M4 5v14c0 4 16 4 16 0V5M4 12c0 4 16 4 16 0"/>',
  key: '<circle cx="8" cy="15" r="4"/><path d="m11 12 8-8 2 2-2 2 1 1-2 2-1-1-4 4"/>',
  external: '<path d="M14 4h6v6m0-6-9 9m7-1v7H5V6h7"/>',
  user: '<circle cx="12" cy="8" r="3"/><path d="M5 21v-2a7 7 0 0 1 14 0v2"/>',
};

const icon = (name, extra = '') => `<svg class="icon ${extra}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${paths[name]}</svg>`;
const esc = (value) => String(value ?? '').replace(/[&<>"']/g, (character) => ({
  '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;',
})[character]);
const format = new Intl.NumberFormat('en-US');
const main = document.getElementById('main');
const header = document.getElementById('header');
const footer = document.getElementById('footer');
const dialog = document.getElementById('dialog');
const movies = new Map();
let home;
let admin;
let routeVersion = 0;
let toastTimer;
let searchTimer;
let searchVersion = 0;
let selectedDataset = '3w';
let busy = false;

async function api(path, body) {
  const response = await fetch(path, body === undefined ? undefined : {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body),
  });
  const data = await response.json();
  if (!response.ok) throw new Error(data.error || 'Something went wrong. Try again.');
  return data;
}

function cache(items) {
  for (const movie of items) movies.set(movie.id, { ...movies.get(movie.id), ...movie });
}

async function refreshHome() {
  home = await api('/api/home');
  for (const movie of movies.values()) delete movie.prediction;
  cache([home.featured, ...home.popular, ...home.watchlist, ...home.rated, ...home.picks]);
}

function navLink(href, label, active, extra = '') {
  return `<a href="${href}" data-nav class="${extra}${active ? ' active' : ''}"${active ? ' aria-current="page"' : ''}>${label}</a>`;
}

function renderShell() {
  const path = location.pathname;
  const inAdmin = path.startsWith('/admin');
  header.innerHTML = `<div class="wrap header-inner">
    <a href="/" data-nav class="brand" aria-label="CineScale home"><span class="brand-icon">${icon('film')}</span>Cine<span>Scale</span></a>
    <nav class="main-nav" aria-label="Main navigation">
      ${navLink('/', 'Discover', path === '/' || path === '/recommendations')}
      ${navLink('/browse', 'Browse', path === '/browse')}
      ${navLink('/watchlist', `My List${path === '/watchlist' && home?.watchlist.length ? `<span class="nav-count">${home.watchlist.length}</span>` : ''}`, path === '/watchlist')}
    </nav>
    <div class="header-actions">
      <button class="icon-button search-trigger" type="button" data-action="search" aria-label="Search movies" title="Search movies">${icon('search')}</button>
      ${navLink('/admin', `${icon('chart')}<span>Admin</span>`, inAdmin, 'admin-link')}
      <button class="avatar" type="button" data-action="taste" aria-label="Taste profile" title="Taste profile">${home?.me.profile === 'personal' ? 'ME' : 'D'}</button>
    </div>
  </div>`;
  footer.innerHTML = `<div class="wrap footer-inner"><div><a href="/" data-nav class="brand footer-logo"><span class="brand-icon">${icon('film')}</span>Cine<span>Scale</span></a><p>A movie discovery project by the SCx61 team.</p></div><div class="footer-links"><a href="https://grouplens.org/datasets/movielens/100k/" target="_blank" rel="noreferrer">MovieLens 100K ${icon('external')}</a><a href="/admin" data-nav>Project dashboard ${icon('arrow')}</a></div></div>`;
}

function metadata(movie, includeRating = false) {
  const values = [movie.year, ...movie.genres.slice(0, 2)].filter(Boolean).map(esc);
  if (includeRating && movie.average !== null) values.push(`<span class="rating">${icon('star', 'solid')} ${movie.average.toFixed(1)}</span>`);
  return values.join('<span class="dot" aria-hidden="true"></span>');
}

function poster(movie, lazy = true) {
  if (movie.art) return `<img src="${esc(movie.art)}" alt="" ${lazy ? 'loading="lazy"' : ''} decoding="async">`;
  const style = Math.max(0, home.genres.indexOf(movie.genres[0])) % 6;
  return `<div class="poster-fallback palette-${style}" aria-hidden="true">${icon('film')}<span>${esc(movie.title)}</span></div>`;
}

function card(movie, lazy) {
  const saved = home.me.saved.includes(movie.id);
  return `<article class="movie-card">
    <button type="button" class="movie-open" data-movie="${movie.id}" aria-label="View ${esc(movie.title)}">
      <span class="poster">${poster(movie, lazy)}</span>
      <span class="movie-title" title="${esc(movie.title)}">${esc(movie.title)}</span>
      <span class="movie-meta"><span>${movie.year || 'Year unknown'}${movie.genres[0] ? ` <span class="middot">·</span> ${esc(movie.genres[0])}` : ''}</span><span class="rating">${movie.average === null ? '' : `${icon('star', 'solid')} ${movie.average.toFixed(1)}`}</span></span>
    </button>
    <button type="button" class="save-icon ${saved ? 'saved' : ''}" data-save="${movie.id}" aria-pressed="${saved}" aria-label="${saved ? 'Remove' : 'Save'} ${esc(movie.title)} ${saved ? 'from' : 'to'} My List" title="${saved ? 'Remove from' : 'Save to'} My List">${icon(saved ? 'check' : 'bookmark')}</button>
  </article>`;
}

function grid(items, lazy = true) {
  return `<div class="movie-grid">${items.map((movie) => card(movie, lazy)).join('')}</div>`;
}

function zero(title, description, action = '') {
  return `<div class="empty"><span class="empty-icon">${icon('film')}</span><h2>${title}</h2><p>${description}</p>${action}</div>`;
}

function sourceText() {
  if (home.source === 'personal') return 'Ranked by the CineScale ALS model using films you’ve rated.';
  if (home.source === 'community') return 'Community favorites until you rate your first film.';
  return 'Personalized by the CineScale ALS model using the demo viewer’s ratings.';
}

function homePage() {
  const movie = home.featured;
  const saved = home.me.saved.includes(movie.id);
  return `<section class="hero ${movie.id === 89 ? 'hero-wide' : ''}" aria-labelledby="feature-title">
      ${movie.backdrop ? `<img class="hero-art" src="${esc(movie.backdrop)}" alt="" fetchpriority="high">` : ''}
      <div class="hero-shade"></div>
      <div class="wrap hero-inner"><div class="hero-content">
        <p class="eyebrow hero-kicker"><span></span> Featured film</p>
        <h1 id="feature-title">${esc(movie.title)}</h1>
        <div class="hero-meta">${metadata(movie, true)}</div>
        ${movie.synopsis ? `<p class="hero-description">${esc(movie.synopsis)}</p>` : ''}
        <div class="button-row"><button class="button primary" data-movie="${movie.id}">${icon('info')} Film details</button>
        <button class="button ghost" data-save="${movie.id}" aria-pressed="${saved}">${icon(saved ? 'check' : 'plus')} ${saved ? 'In My List' : 'My List'}</button></div>
      </div></div>
    </section>
    <div class="wrap shelves">
      <section class="shelf" aria-labelledby="picks-title">
        <div class="section-head"><div><h2 id="picks-title"><span class="section-mark">${icon('spark')}</span>Recommended for you</h2><p>${sourceText()}</p></div>
        <a class="text-link" href="/recommendations" data-nav>View all ${icon('arrow')}</a></div>
        ${home.picks.length ? grid(home.picks.slice(0, 6), false) : zero('No more picks yet', 'Try the browse page to find more films.')}
      </section>
      <section class="shelf" aria-labelledby="popular-title">
        <div class="section-head"><div><h2 id="popular-title">Most rated</h2><p>The films with the most ratings in MovieLens 100K.</p></div><a class="text-link" href="/browse" data-nav>Browse films ${icon('arrow')}</a></div>
        ${grid(home.popular.slice(0, 6))}
      </section>
    </div>`;
}

function picksPage() {
  return `<div class="wrap inner-page"><div class="page-head"><div><p class="eyebrow accent">${icon('spark')} Your recommendations</p><h1>Recommended for you</h1><p>${sourceText()}</p></div><button class="button ghost" data-action="taste">${icon('sliders')} Taste profile</button></div>
    ${home.picks.length ? grid(home.picks) : zero('No more picks yet', 'Try browsing the catalog for a film to rate.', '<a href="/browse" data-nav class="button primary">Browse films</a>')}</div>`;
}

function watchlistPage() {
  const count = home.watchlist.length;
  return `<div class="wrap inner-page"><div class="page-head"><div><p class="eyebrow accent">${icon('bookmark')} Watchlist</p><h1>My List</h1><p>${count ? `${count} saved ${count === 1 ? 'film' : 'films'}` : 'Keep track of the films you want to watch.'}</p></div></div>
  ${count ? grid(home.watchlist) : zero('Your list is empty', 'Save a film with the bookmark button to find it here later.', '<a href="/browse" data-nav class="button primary">Browse films</a>')}</div>`;
}

function queryOptions() {
  const params = new URLSearchParams(location.search);
  return { q: params.get('q') || '', genre: params.get('genre') || '', sort: params.get('sort') || 'popular', page: params.get('page') || '1' };
}

function queryPath(path, options) {
  const params = new URLSearchParams();
  for (const [key, value] of Object.entries(options)) {
    if (value && !(key === 'page' && Number(value) === 1) && !(key === 'sort' && value === 'popular')) params.set(key, value);
  }
  return params.size ? `${path}?${params}` : path;
}

function pagination(result, options) {
  const pages = Math.ceil(result.total / result.size);
  if (pages <= 1 && result.page === 1) return '';
  const link = (page, direction, label) => `<a class="button ghost" href="${esc(queryPath(location.pathname, { ...options, page }))}" data-nav aria-label="${label} page">${icon(direction)} ${label}</a>`;
  return `<nav class="pagination" aria-label="Pages">${result.page > 1 ? link(Math.min(result.page - 1, pages || 1), 'left', 'Previous') : '<span></span>'}<span>Page ${result.page} of ${Math.max(1, pages)}</span>${result.page < pages ? link(result.page + 1, 'right', 'Next') : '<span></span>'}</nav>`;
}

function catalogControls(options, editing = false) {
  const genres = ['','Action','Adventure','Animation','Comedy','Crime','Drama','Horror','Sci-Fi'];
  return `<form class="catalog-filters" id="catalog-form">
    <label class="input-shell">${icon('search')}<span class="sr-only">Search catalog</span><input type="search" name="q" placeholder="Search by title or year" value="${esc(options.q)}" maxlength="100"></label>
    <label class="select-shell"><span class="sr-only">Genre</span><select name="genre"><option value="">All genres</option>${home.genres.map((genre) => `<option${genre === options.genre ? ' selected' : ''}>${esc(genre)}</option>`).join('')}</select></label>
    <label class="select-shell"><span class="sr-only">Sort by</span><select name="sort">${Object.entries({ popular: 'Most rated', rating: 'Top rated', title: 'Title A–Z', year: 'Newest first' }).map(([value, label]) => `<option value="${value}"${options.sort === value ? ' selected' : ''}>${label}</option>`).join('')}</select></label>
    <button class="button ${editing ? 'ghost' : 'primary'}" type="submit">Search</button>
  </form>${editing ? '' : `<div class="genre-list" aria-label="Browse genres">${genres.map((genre) => {
    const active = options.genre === genre;
    return `<a href="${esc(queryPath('/browse', { ...options, genre, page: 1 }))}" class="genre-pill ${active ? 'active' : ''}" data-nav${active ? ' aria-current="true"' : ''}>${genre || 'All films'}</a>`;
  }).join('')}</div>`}`;
}

function browsePage(result, options) {
  return `<div class="wrap inner-page"><div class="page-head"><div><p class="eyebrow accent">${icon('film')} MovieLens catalog</p><h1>Browse films</h1><p>Find a film by title, year, or genre.</p></div></div>
  ${catalogControls(options)}<p class="results-count">${format.format(result.total)} ${result.total === 1 ? 'film' : 'films'}</p>
  ${result.items.length ? grid(result.items) : zero('No films found', 'Try another title, year, or genre.', '<a href="/browse" data-nav class="button ghost">Clear filters</a>')}
  ${pagination(result, options)}</div>`;
}

function adminNav(catalog) {
  return `<div class="admin-nav" aria-label="Admin navigation">${navLink('/admin', `${icon('chart')} Overview`, !catalog)}${navLink('/admin/catalog', `${icon('film')} Catalog`, catalog)}</div>`;
}

function stat(label, value, detail, glyph) {
  return `<div class="stat panel"><div class="stat-label">${icon(glyph)} ${label}</div><strong>${value}</strong><p>${detail}</p></div>`;
}

function benchmarkChart() {
  const max = Math.ceil(Math.max(...admin.datasets.flatMap((row) => [row.local.seconds, row.cluster.seconds])) / 10) * 10;
  return `<div class="chart" aria-label="Median Spark ALS fit time in seconds" role="group">
    ${admin.datasets.map((row) => `<button type="button" class="chart-row ${row.key === selectedDataset ? 'chosen' : ''}" data-dataset="${row.key}" aria-pressed="${row.key === selectedDataset}" aria-label="MovieLens 2M, ${row.workers} workers, local ${row.local.seconds.toFixed(2)} seconds, cluster ${row.cluster.seconds.toFixed(2)} seconds">
    <strong>${row.key.toUpperCase()}</strong><span class="chart-tracks"><span class="bar-track"><i class="bar local" style="--bar:${row.local.seconds / max * 100}%"></i><span>${row.local.seconds.toFixed(2)} s</span></span><span class="bar-track"><i class="bar cluster" style="--bar:${row.cluster.seconds / max * 100}%"></i><span>${row.cluster.seconds.toFixed(2)} s</span></span></span></button>`).join('')}
    <div class="axis" aria-hidden="true">${Array.from({ length: 6 }, (_, index) => `<span>${max / 5 * index} s</span>`).join('')}</div></div>`;
}

function comparison() {
  const detail = admin.datasets.find((row) => row.key === selectedDataset);
  return `<p class="eyebrow accent">MovieLens 2M</p><div class="dataset-title">${format.format(detail.ratings)} <span>ratings</span></div>
    <dl class="dataset-detail"><div><dt>Spark local</dt><dd>${detail.local.seconds.toFixed(2)} s</dd></div><div><dt>${detail.workers} workers</dt><dd>${detail.cluster.seconds.toFixed(2)} s</dd></div><div><dt>Test RMSE</dt><dd>${detail.local.rmse.toFixed(6)}</dd></div><div><dt>Held-out ratings scored</dt><dd>${format.format(detail.local.scored)}</dd></div><div><dt>Fits per mode</dt><dd>${detail.local.runs}</dd></div></dl>`;
}

function adminPage() {
  const spark = admin.verification;
  return `<div class="wrap inner-page admin-page"><div class="page-head"><div><p class="eyebrow accent">${icon('chart')} CineScale project</p><h1>Admin dashboard</h1><p>Monitor the cinema catalog and present the project’s measured results.</p></div><a href="/" data-nav class="button ghost">Cinema ${icon('arrow')}</a></div>
  ${adminNav(false)}
  <div class="stats">
    ${stat('Catalog titles', format.format(admin.model.items), `${format.format(admin.model.items - admin.hidden)} visible in Cinema`, 'film')}
    ${stat('Training dataset', format.format(admin.model.ratings), `${format.format(admin.model.users)} MovieLens users`, 'database')}
    ${stat('Live model RMSE', admin.model.rmse.toFixed(4), `${format.format(admin.model.scored)} held-out ratings scored`, 'spark')}
    ${stat('Recorded Spark fits', admin.trials, 'MovieLens 2M · 3 configurations', 'stack')}
  </div>
  <div class="dashboard-grid">
    <section class="panel chart-panel" aria-labelledby="chart-title"><div class="panel-head"><div><h2 id="chart-title">Spark ALS fit time</h2><p>Median of three fits per mode · MovieLens 2M · 3W and 5W indicate worker counts</p></div></div>
      <div class="legend"><span><i class="local"></i>Spark local</span><span><i class="cluster"></i>Cluster</span></div>
      ${benchmarkChart()}</section>
    <section class="panel comparison" id="comparison" aria-label="Selected dataset">${comparison()}</section>
  </div>
  <div class="dashboard-grid secondary-panels">
    <section class="panel"><h2>Model verification</h2><p>Both trainers used the same 100K holdout. The cinema uses the project’s NumPy ALS-WR baseline for live scoring.</p><dl class="dataset-detail"><div><dt>NumPy ALS-WR RMSE</dt><dd>${admin.model.rmse.toFixed(6)}</dd></div><div><dt>Spark MLlib ALS RMSE</dt><dd>${spark.rmse.toFixed(6)}</dd></div><div><dt>Absolute difference</dt><dd>${Math.abs(spark.rmse - admin.model.rmse).toFixed(6)}</dd></div><div><dt>Model settings</dt><dd>Rank ${admin.model.rank} · ${admin.model.iterations} iterations</dd></div></dl></section>
    <section class="panel"><h2>2M locality follow-up</h2><p>Separate shared-host run with rotated trial order.</p><dl class="dataset-detail">${admin.locality.map((row) => `<div><dt>${esc(row.label)}</dt><dd>${row.seconds.toFixed(2)} s</dd></div>`).join('')}</dl><p class="admin-note">The default locality wait gave the lowest median in this separate session.</p></section>
  </div></div>`;
}

function adminCatalogPage(result, options) {
  return `<div class="wrap inner-page admin-page"><div class="page-head"><div><p class="eyebrow accent">${icon('film')} CineScale project</p><h1>Manage catalog</h1><p>Choose the home page feature and control which films appear in the cinema.</p></div>${admin.unlocked ? '<span class="status live">Editing enabled</span>' : `<button class="button primary" data-action="unlock">${icon('key')} Unlock editing</button>`}</div>
  ${adminNav(true)}${catalogControls(options, true)}<p class="results-count">${format.format(result.total)} ${result.total === 1 ? 'film' : 'films'}</p>
  ${result.items.length ? `<div class="panel table-panel"><table><thead><tr><th scope="col">Film</th><th scope="col">MovieLens rating</th><th scope="col">Visibility</th>${admin.unlocked ? '<th scope="col">Actions</th>' : ''}</tr></thead><tbody>${result.items.map((movie) => `<tr>
    <td><div class="table-film"><span class="table-poster">${poster(movie)}</span><div><strong>${esc(movie.title)}</strong><small>${movie.year || '—'}${movie.genres[0] ? ` · ${esc(movie.genres[0])}` : ''}</small></div></div></td><td>${movie.average === null ? '—' : `<span class="rating">${icon('star', 'solid')} ${movie.average.toFixed(1)}</span> <small>(${format.format(movie.votes)})</small>`}</td><td><span class="status ${movie.hidden ? 'hidden' : movie.featured ? 'featured' : 'live'}">${movie.hidden ? 'Hidden' : movie.featured ? 'Featured' : 'Visible'}</span></td>
    ${admin.unlocked ? `<td><div class="table-actions">${movie.featured ? '—' : movie.hidden ? `<button class="button small ghost" data-catalog="restore" data-id="${movie.id}">Restore</button>` : `<button class="button small ghost" data-catalog="feature" data-id="${movie.id}">Feature</button><button class="button small ghost" data-catalog="hide" data-id="${movie.id}">Hide</button>`}</div></td>` : ''}</tr>`).join('')}</tbody></table></div>` : zero('No films found', 'Try another title, year, or genre.')}
  ${pagination(result, options)}</div>`;
}

async function render(options = {}) {
  const version = ++routeVersion;
  const path = location.pathname;
  if (options.loading) main.innerHTML = '<div class="wrap loading" role="status">Loading CineScale…</div>';
  try {
    if (!home) await refreshHome();
    let html;
    if (path === '/admin' || path === '/admin/catalog') {
      admin = await api('/api/admin');
      if (path === '/admin/catalog') {
        const filters = queryOptions();
        const result = await api(queryPath('/api/admin/movies', filters));
        if (version !== routeVersion) return;
        html = adminCatalogPage(result, filters);
      } else html = adminPage();
    } else if (path === '/browse') {
      const filters = queryOptions();
      const result = await api(queryPath('/api/movies', filters));
      if (version !== routeVersion) return;
      cache(result.items);
      html = browsePage(result, filters);
    } else if (path === '/watchlist') html = watchlistPage();
    else if (path === '/recommendations') html = picksPage();
    else html = homePage();
    if (version !== routeVersion) return;
    renderShell();
    main.innerHTML = html;
    const heading = main.querySelector('h1');
    document.title = path === '/' ? 'CineScale · Find your next film' : `${heading.textContent} · CineScale`;
    if (options.focus) main.focus({ preventScroll: true });
  } catch (error) {
    if (version !== routeVersion) return;
    renderShell();
    main.innerHTML = `<div class="wrap inner-page">${zero('CineScale couldn’t load', esc(error.message), '<button class="button primary" data-action="retry">Try again</button>')}</div>`;
  }
}

function navigate(href) {
  if (dialog.open) dialog.close();
  const next = new URL(href, location.origin);
  if (next.href !== location.href) history.pushState({}, '', next.pathname + next.search);
  window.scrollTo({ top: 0, behavior: 'instant' });
  render({ loading: true, focus: true });
}

function notify(message, error = false) {
  const toast = document.getElementById('toast');
  toast.textContent = message;
  toast.classList.toggle('error', error);
  toast.classList.add('visible');
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => toast.classList.remove('visible'), 3000);
}

function showDialog(kind, content) {
  dialog.className = `dialog-${kind}`;
  dialog.innerHTML = `<button type="button" class="icon-button dialog-close" data-action="close" aria-label="Close dialog" autofocus>${icon('close')}</button>${content}`;
  if (!dialog.open) dialog.showModal();
}

function movieDialog(id, focus) {
  const movie = movies.get(id);
  if (!movie) return;
  const saved = home.me.saved.includes(id);
  const score = home.me.ratings[id] || 0;
  showDialog('movie', `<div class="detail-layout" data-detail="${id}"><div class="detail-art poster">${poster(movie, false)}</div><div class="detail-content">
    <div class="eyebrow accent">Film details</div><h2 id="dialog-title">${esc(movie.title)}</h2><div class="hero-meta">${metadata(movie, true)}</div>
    ${movie.synopsis ? `<p>${esc(movie.synopsis)}</p>` : ''}
    <div class="detail-votes">${format.format(movie.votes)} MovieLens ratings${movie.prediction !== undefined ? ` · ALS estimate ${movie.prediction.toFixed(2)}` : ''}</div>
    <button class="button primary detail-save" data-save="${id}" aria-pressed="${saved}">${icon(saved ? 'check' : 'plus')} ${saved ? 'In My List' : 'Add to My List'}</button>
    <div class="rate-block"><h3>Rate this film</h3><p>${score ? `You rated this ${score} out of 5.` : 'Your rating helps shape your recommendations.'}</p><div class="stars" role="group" aria-label="Your rating">${[1, 2, 3, 4, 5].map((value) => `<button type="button" class="star-button ${value <= score ? 'selected' : ''}" data-rate="${value}" data-id="${id}" aria-label="${value} ${value === 1 ? 'star' : 'stars'}" aria-pressed="${value === score}">${icon('star')}</button>`).join('')}${score ? `<button class="text-link clear-rating" data-rate="0" data-id="${id}">Clear</button>` : ''}</div></div>
    </div></div>`);
  if (focus) (dialog.querySelector(focus) || dialog.querySelector('.star-button'))?.focus();
}

function tasteDialog() {
  const demo = home.me.profile === 'demo';
  showDialog('taste', `<div class="simple-dialog"><p class="eyebrow accent">${icon('sliders')} Recommendations</p><h2 id="dialog-title">Taste profile</h2>
    <p>Pick the ratings CineScale should use to recommend your next film.</p>
    <div class="profile-options"><button class="profile-option ${demo ? 'selected' : ''}" data-profile="demo" aria-pressed="${demo}">${icon('film')}<span><strong>Demo viewer</strong><small>Preview recommendations for an existing MovieLens user.</small></span>${demo ? icon('check') : ''}</button>
    <button class="profile-option ${demo ? '' : 'selected'}" data-profile="personal" aria-pressed="${!demo}">${icon('user')}<span><strong>My ratings</strong><small>${Object.keys(home.me.ratings).length} ${Object.keys(home.me.ratings).length === 1 ? 'film' : 'films'} rated in this browser.</small></span>${!demo ? icon('check') : ''}</button></div>
    ${home.rated.length ? `<div class="rated-list"><h3>Your rated films</h3>${home.rated.map((movie) => `<button class="rated-row" data-movie="${movie.id}"><span>${esc(movie.title)}</span><span class="rating">${icon('star', 'solid')} ${home.me.ratings[movie.id]}/5</span></button>`).join('')}</div>` : ''}
    <a class="text-link" href="/browse" data-nav>Browse films to rate ${icon('arrow')}</a></div>`);
}

function searchDialog() {
  showDialog('search', `<div class="simple-dialog"><p class="eyebrow accent">MovieLens catalog</p><h2 id="dialog-title">Find a film</h2><form id="quick-search" class="input-shell">${icon('search')}<label class="sr-only" for="quick-query">Search films</label><input id="quick-query" name="q" placeholder="Try Blade Runner, or 1982" maxlength="100" autocomplete="off" type="search"><button class="button small primary" type="submit">Search</button></form><div id="search-results" class="search-results" aria-live="polite"></div></div>`);
  dialog.querySelector('input').focus();
}

async function quickSearch(value, version) {
  const results = dialog.querySelector('#search-results');
  if (!results || !value) return;
  try {
    const data = await api(queryPath('/api/movies', { q: value }));
    if (version !== searchVersion || !dialog.open || !results.isConnected) return;
    cache(data.items);
    results.innerHTML = data.items.length ? data.items.slice(0, 6).map((movie) => `<button class="search-result" data-movie="${movie.id}"><span class="table-poster">${poster(movie)}</span><span><strong>${esc(movie.title)}</strong><small>${movie.year || '—'}${movie.genres[0] ? ` · ${esc(movie.genres[0])}` : ''}</small></span>${icon('right')}</button>`).join('') : '<p>No matching films.</p>';
  } catch (error) {
    if (version === searchVersion && results.isConnected) results.textContent = error.message;
  }
}

function unlockDialog() {
  showDialog('unlock', `<div class="simple-dialog"><p class="eyebrow accent">${icon('key')} Admin access</p><h2 id="dialog-title">Unlock catalog editing</h2><p>Enter the admin passphrase for this CineScale site.</p><form id="unlock-form"><label for="passphrase">Admin passphrase</label><input id="passphrase" name="password" type="password" required autocomplete="current-password"><p id="unlock-error" class="form-error" role="alert"></p><button class="button primary" type="submit">Unlock editing</button></form></div>`);
  dialog.querySelector('input').focus();
}

async function changeMovie(id, change, trigger) {
  const openMovie = Number(dialog.querySelector('[data-detail]')?.dataset.detail);
  const message = change.saved === true ? 'Added to My List.' : change.saved === false ? 'Removed from My List.' : change.rating ? 'Rating saved. Your picks have been updated.' : 'Rating cleared.';
  await api(`/api/me/movies/${id}`, change);
  await refreshHome();
  await render();
  if (dialog.open && openMovie === id) movieDialog(id, change.saved !== undefined ? '.detail-save' : '.star-button[aria-pressed="true"]');
  else if (trigger) {
    const equivalent = [...main.querySelectorAll(`[data-save="${id}"]`)].find((button) => button.className.split(' ')[0] === trigger.className.split(' ')[0]);
    (equivalent || main).focus({ preventScroll: true });
  }
  notify(message);
}

async function mutate(trigger, work) {
  if (busy) return;
  busy = true;
  trigger.disabled = true;
  try { await work(); }
  catch (error) { notify(error.message, true); }
  finally { busy = false; trigger.disabled = false; }
}

document.addEventListener('click', (event) => {
  const target = event.target.closest('button, a[data-nav]');
  if (!target) {
    if (event.target === dialog) dialog.close();
    return;
  }
  if (target.matches('a[data-nav]')) {
    if (!event.metaKey && !event.ctrlKey && !event.shiftKey && !event.altKey && event.button === 0) {
      event.preventDefault();
      navigate(target.href);
    }
    return;
  }
  const { action, movie, save, rate, id, catalog, profile, dataset } = target.dataset;
  if (action === 'close') dialog.close();
  if (action === 'search') searchDialog();
  if (action === 'taste' && home) tasteDialog();
  if (action === 'unlock') unlockDialog();
  if (action === 'retry') render({ loading: true });
  if (movie) movieDialog(Number(movie));
  if (save) mutate(target, () => changeMovie(Number(save), { saved: !home.me.saved.includes(Number(save)) }, target));
  if (rate) mutate(target, () => changeMovie(Number(id), { rating: Number(rate) || null }));
  if (profile) mutate(target, async () => {
    await api('/api/me/profile', { mode: profile });
    await refreshHome();
    dialog.close();
    await render();
    notify(profile === 'demo' ? 'Demo profile selected.' : 'Your taste profile is active.');
  });
  if (dataset) {
    selectedDataset = dataset;
    for (const row of main.querySelectorAll('[data-dataset]')) {
      row.classList.toggle('chosen', row === target);
      row.setAttribute('aria-pressed', row === target);
    }
    document.getElementById('comparison').innerHTML = comparison();
  }
  if (catalog) mutate(target, async () => {
    await api(`/api/admin/movies/${id}`, { action: catalog });
    await refreshHome();
    await render();
    notify({ feature: 'Home page feature updated.', hide: 'Film hidden from the cinema.', restore: 'Film restored to the cinema.' }[catalog]);
  });
});

document.addEventListener('input', (event) => {
  if (event.target.id !== 'quick-query') return;
  clearTimeout(searchTimer);
  const value = event.target.value.trim();
  const version = ++searchVersion;
  dialog.querySelector('#search-results').innerHTML = '';
  if (value) searchTimer = setTimeout(() => quickSearch(value, version), 160);
});

document.addEventListener('change', (event) => {
  if (event.target.matches('#catalog-form select')) event.target.form.requestSubmit();
});

document.addEventListener('submit', async (event) => {
  const form = event.target;
  if (!['catalog-form', 'quick-search', 'unlock-form'].includes(form.id)) return;
  event.preventDefault();
  const values = Object.fromEntries(new FormData(form));
  if (form.id === 'unlock-form') {
    const button = form.querySelector('button');
    if (button.disabled) return;
    button.disabled = true;
    try {
      await api('/api/admin/unlock', values);
      dialog.close();
      await render();
      notify('Catalog editing unlocked.');
    } catch (error) { form.querySelector('#unlock-error').textContent = error.message; }
    finally { button.disabled = false; }
    return;
  }
  navigate(queryPath(form.id === 'quick-search' ? '/browse' : location.pathname, { ...values, q: values.q.trim() }));
});

window.addEventListener('popstate', () => {
  if (dialog.open) dialog.close();
  render({ focus: true });
});

render();
