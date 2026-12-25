// The build prepends the trained model snapshot, packaged assets and admin passphrase hash.
const pages = new Set(['/', '/browse', '/watchlist', '/recommendations', '/admin', '/admin/catalog']);
const moviesById = new Map(snapshot.movies.map(movie => [movie.id, movie]));
const factorsById = new Map(snapshot.factorIds.map((id, index) => [id, snapshot.factors[index]]));
const textEncoder = new TextEncoder();

const headers = {
  'Cache-Control': 'no-store',
  'X-Content-Type-Options': 'nosniff',
  'Referrer-Policy': 'no-referrer',
  'Content-Security-Policy': "default-src 'self'; style-src 'self' 'unsafe-inline'; base-uri 'none'; form-action 'self'",
};

class RequestError extends Error {
  constructor(status, message) {
    super(message);
    this.status = status;
  }
}

function json(data, status = 200, cookie) {
  const response = Response.json(data, { status, headers });
  if (cookie) response.headers.append('Set-Cookie', cookie);
  return response;
}

function cookie(name, token, ttl) {
  return `${name}=${token}; Path=/; Max-Age=${ttl}; Secure; HttpOnly; SameSite=Lax`;
}

function cookieValue(request, name) {
  const value = (request.headers.get('Cookie') || '').split(/;\s*/u).find(part => part.startsWith(`${name}=`));
  return value?.slice(name.length + 1) || '';
}

function randomToken() {
  return Array.from(crypto.getRandomValues(new Uint8Array(32)), byte => byte.toString(16).padStart(2, '0')).join('');
}

function visitor(request) {
  const existing = cookieValue(request, 'cinescale_visitor');
  if (/^[0-9a-f]{64}$/u.test(existing)) return { id: existing };
  const id = randomToken();
  return { id, cookie: cookie('cinescale_visitor', id, 31536000) };
}

async function sha256(value) {
  const hash = await crypto.subtle.digest('SHA-256', textEncoder.encode(value));
  return Array.from(new Uint8Array(hash), byte => byte.toString(16).padStart(2, '0')).join('');
}

async function isAdmin(request, db) {
  const token = cookieValue(request, 'cinescale_admin');
  if (!/^[0-9a-f]{64}$/u.test(token)) return false;
  return Boolean(await db.prepare('SELECT 1 FROM admin_sessions WHERE token = ? AND expires > ?')
    .bind(await sha256(token), Date.now()).first());
}

async function readJSON(request) {
  const reader = request.body?.getReader();
  const decoder = new TextDecoder();
  if (!reader) throw new RequestError(400, 'Expected an object.');
  let size = 0;
  let data = '';
  for (;;) {
    const chunk = await reader.read();
    if (chunk.done) break;
    size += chunk.value.length;
    if (size > 4096) {
      await reader.cancel();
      throw new RequestError(413, 'Invalid request size.');
    }
    data += decoder.decode(chunk.value, { stream: true });
  }
  let body;
  try { body = JSON.parse(data + decoder.decode()); }
  catch { throw new RequestError(400, 'Invalid JSON.'); }
  if (!body || typeof body !== 'object' || Array.isArray(body)) throw new RequestError(400, 'Expected an object.');
  return body;
}

function staticResponse(path) {
  const asset = files[pages.has(path) ? '/index.html' : path];
  if (!Array.isArray(asset)) return json({ error: 'Page not found.' }, 404);
  return new Response(asset[0] === 'image/webp' ? Uint8Array.from(atob(asset[1]), character => character.charCodeAt(0)) : asset[1], {
    headers: { ...headers, 'Content-Type': asset[0], 'Cache-Control': pages.has(path) ? 'no-store' : 'public, max-age=3600' },
  });
}

async function getCatalogSettings(db) {
  const [featured, hidden] = await db.batch([
    db.prepare("SELECT value FROM settings WHERE name = 'featured'"),
    db.prepare('SELECT movie FROM hidden_movies'),
  ]);
  return { featured: featured.results[0]?.value ?? snapshot.defaultFeature, hidden: new Set(hidden.results.map(row => row.movie)) };
}

function profileStatement(db, visitorId, mode) {
  return db.prepare('INSERT INTO profiles VALUES (?, ?) ON CONFLICT(visitor) DO UPDATE SET mode = excluded.mode')
    .bind(visitorId, mode);
}

// The regularized ALS normal equation is positive definite. Solve it with Cholesky.
function visitorFactor(ratings) {
  const known = Object.entries(ratings).flatMap(([id, rating]) => {
    const vector = factorsById.get(Number(id));
    return vector ? [[vector, rating]] : [];
  });
  if (!known.length) return null;
  const { rank, regularization } = snapshot.model;
  const lower = Array.from({ length: rank }, () => new Float64Array(rank));
  const solved = new Float64Array(rank);
  for (let row = 0; row < rank; row += 1) {
    let right = 0;
    for (const [vector, rating] of known) right += vector[row] * rating;
    for (let col = 0; col <= row; col += 1) {
      let value = row === col ? known.length * regularization : 0;
      for (const [vector] of known) value += vector[row] * vector[col];
      for (let i = 0; i < col; i += 1) value -= lower[row][i] * lower[col][i];
      lower[row][col] = row === col ? Math.sqrt(value) : value / lower[col][col];
    }
    for (let col = 0; col < row; col += 1) right -= lower[row][col] * solved[col];
    solved[row] = right / lower[row][row];
  }
  for (let row = rank - 1; row >= 0; row -= 1) {
    for (let col = row + 1; col < rank; col += 1) solved[row] -= lower[col][row] * solved[col];
    solved[row] /= lower[row][row];
  }
  return solved;
}

function recommendations(ratings, hidden, profile) {
  const eligible = id => !hidden.has(id) && !Object.hasOwn(ratings, id);
  if (profile === 'demo') {
    const picks = snapshot.demo.filter(([id]) => eligible(id)).slice(0, 24)
      .map(([id, prediction]) => ({ ...moviesById.get(id), prediction }));
    return { picks, source: 'demo' };
  }
  const factor = visitorFactor(ratings);
  if (!factor) return { picks: snapshot.community.filter(eligible).slice(0, 24).map(id => moviesById.get(id)), source: 'community' };
  const ranked = [];
  for (const id of snapshot.supported) {
    if (!eligible(id)) continue;
    const vector = factorsById.get(id);
    let prediction = 0;
    for (let pos = 0; pos < factor.length; pos += 1) prediction += vector[pos] * factor[pos];
    ranked.push([id, prediction]);
  }
  ranked.sort((a, b) => b[1] - a[1] || a[0] - b[0]);
  return { picks: ranked.slice(0, 24).map(([id, prediction]) => ({ ...moviesById.get(id), prediction: Number(prediction.toFixed(2)) })), source: 'personal' };
}

async function home(request, db) {
  const identity = visitor(request);
  const [{ featured, hidden }, [ratingsList, profileList]] = await Promise.all([
    getCatalogSettings(db),
    db.batch([
      db.prepare('SELECT movie, saved, rating FROM visitor_movies WHERE visitor = ? ORDER BY updated DESC, movie').bind(identity.id),
      db.prepare('SELECT mode FROM profiles WHERE visitor = ?').bind(identity.id),
    ]),
  ]);
  const saved = ratingsList.results.filter(row => row.saved).map(row => row.movie);
  const ratings = Object.fromEntries(ratingsList.results.filter(row => row.rating !== null).map(row => [row.movie, row.rating]));
  const profile = profileList.results[0]?.mode ?? 'demo';
  const feature = moviesById.get(featured);
  const visible = id => !hidden.has(id);
  return json({
    ...recommendations(ratings, hidden, profile),
    featured: { ...feature, backdrop: featured === snapshot.defaultFeature ? snapshot.featureArt : feature.art },
    me: { profile, saved, ratings }, genres: snapshot.genres,
    popular: snapshot.popular.filter(visible).slice(0, 12).map(id => moviesById.get(id)),
    watchlist: saved.filter(visible).map(id => moviesById.get(id)),
    rated: Object.keys(ratings).map(Number).filter(visible).map(id => moviesById.get(id)),
  }, 200, identity.cookie);
}

async function catalog(url, db, admin) {
  const { featured, hidden } = await getCatalogSettings(db);
  const query = (url.searchParams.get('q') || '').slice(0, 100).toLowerCase();
  const genre = url.searchParams.get('genre');
  const sort = url.searchParams.get('sort');
  const pageNumber = Number(url.searchParams.get('page') || '1');
  if (!Number.isInteger(pageNumber)) throw new RequestError(400, 'Invalid page.');
  const page = Math.max(1, Math.min(1000, pageNumber));
  const items = (sort === 'rating' ? snapshot.community : snapshot.popular).map(id => moviesById.get(id))
    .filter(movie => (admin || !hidden.has(movie.id)) && (!genre || movie.genres.includes(genre)) &&
      (!query || `${movie.title} ${movie.year}`.toLowerCase().includes(query)));
  if (sort === 'title') items.sort((a, b) => a.title.localeCompare(b.title));
  if (sort === 'year') items.sort((a, b) => b.year - a.year);
  const size = admin ? 12 : 24;
  const slice = items.slice((page - 1) * size, page * size);
  return json({ items: admin ? slice.map(movie => ({ ...movie, hidden: hidden.has(movie.id), featured: movie.id === featured })) : slice,
    total: items.length, page, size });
}

async function updateVisitor(request, db, movie, body) {
  const identity = visitor(request);
  const keys = Object.keys(body);
  const rating = Object.hasOwn(body, 'rating');
  if (!keys.length || keys.some(key => key !== 'saved' && key !== 'rating')) throw new RequestError(400, 'Choose a watchlist action or rating.');
  if (Object.hasOwn(body, 'saved') && typeof body.saved !== 'boolean') throw new RequestError(400, 'Invalid watchlist action.');
  if (rating && body.rating !== null && (!Number.isInteger(body.rating) || body.rating < 1 || body.rating > 5)) {
    throw new RequestError(400, 'Choose a rating from 1 to 5.');
  }
  if (await db.prepare('SELECT 1 FROM hidden_movies WHERE movie = ?').bind(movie).first()) throw new RequestError(404, 'Film not found.');
  const writes = [db.prepare(`INSERT INTO visitor_movies (visitor, movie, saved, rating) VALUES (?, ?, COALESCE(?, 0), ?)
    ON CONFLICT(visitor, movie) DO UPDATE SET saved = COALESCE(?, saved),
    rating = CASE WHEN ? THEN excluded.rating ELSE rating END, updated = CURRENT_TIMESTAMP`)
    .bind(identity.id, movie, body.saved === undefined ? null : Number(body.saved), body.rating ?? null,
      body.saved === undefined ? null : Number(body.saved), Number(rating)),
  db.prepare('DELETE FROM visitor_movies WHERE visitor = ? AND movie = ? AND saved = 0 AND rating IS NULL').bind(identity.id, movie)];
  if (rating) writes.push(profileStatement(db, identity.id, 'personal'));
  await db.batch(writes);
  return json({ ok: true }, 200, identity.cookie);
}

async function adminUpdate(request, db, movie, { action }) {
  if (!await isAdmin(request, db)) throw new RequestError(403, 'Unlock catalog controls first.');
  if (action === 'feature') {
    const result = await db.prepare(`INSERT INTO settings (name, value)
      SELECT 'featured', ? WHERE NOT EXISTS (SELECT 1 FROM hidden_movies WHERE movie = ?)
      ON CONFLICT(name) DO UPDATE SET value = excluded.value`).bind(movie, movie).run();
    if (!result.meta.changes) throw new RequestError(400, 'Restore the film before featuring it.');
  } else if (action === 'hide') {
    const result = await db.prepare(`INSERT OR IGNORE INTO hidden_movies
      SELECT ? WHERE ? != COALESCE((SELECT value FROM settings WHERE name = 'featured'), ?)`).bind(movie, movie, snapshot.defaultFeature).run();
    if (!result.meta.changes && !await db.prepare('SELECT 1 FROM hidden_movies WHERE movie = ?').bind(movie).first()) {
      throw new RequestError(400, 'Feature another film before hiding this one.');
    }
  } else if (action === 'restore') await db.prepare('DELETE FROM hidden_movies WHERE movie = ?').bind(movie).run();
  else throw new RequestError(400, 'Choose feature, hide, or restore.');
  return json({ ok: true });
}

async function mutate(request, url, db) {
  if (request.headers.get('Origin') !== url.origin || !request.headers.get('Content-Type')?.startsWith('application/json')) {
    throw new RequestError(403, 'Open this cinema page before making changes.');
  }
  const body = await readJSON(request);
  const path = url.pathname;
  if (path === '/api/admin/unlock') {
    if (typeof body.password !== 'string' || await sha256(body.password) !== administratorHash) {
      throw new RequestError(403, 'That admin passphrase is incorrect.');
    }
    const token = randomToken();
    await db.batch([
      db.prepare('DELETE FROM admin_sessions WHERE expires <= ?').bind(Date.now()),
      db.prepare('INSERT INTO admin_sessions VALUES (?, ?)').bind(await sha256(token), Date.now() + 28800000),
    ]);
    return json({ ok: true }, 200, cookie('cinescale_admin', token, 28800));
  }
  if (path === '/api/me/profile') {
    const identity = visitor(request);
    if (!['demo', 'personal'].includes(body.mode)) throw new RequestError(400, 'Choose the demo profile or your own ratings.');
    await profileStatement(db, identity.id, body.mode).run();
    return json({ ok: true }, 200, identity.cookie);
  }
  const match = /^\/api\/(me|admin)\/movies\/(\d{1,6})$/u.exec(path);
  if (!match) throw new RequestError(404, 'Page not found.');
  const movie = Number(match[2]);
  if (!moviesById.has(movie)) throw new RequestError(404, 'Film not found.');
  return match[1] === 'admin' ? adminUpdate(request, db, movie, body) : updateVisitor(request, db, movie, body);
}

export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    const { pathname: path } = url;
    try {
      if (request.method === 'POST') return await mutate(request, url, env.DB);
      if (request.method !== 'GET') return json({ error: 'Method not allowed.' }, 405);
      if (path === '/api/home') return await home(request, env.DB);
      if (path === '/api/movies' || path === '/api/admin/movies') return await catalog(url, env.DB, path === '/api/admin/movies');
      if (path === '/api/admin') {
        const [{ hidden }, unlocked] = await Promise.all([getCatalogSettings(env.DB), isAdmin(request, env.DB)]);
        return json({ ...snapshot.benchmarks, model: snapshot.model, hidden: hidden.size, unlocked });
      }
      return staticResponse(path);
    } catch (error) {
      if (error instanceof RequestError) return json({ error: error.message }, error.status);
      console.error(error);
      return json({ error: 'CineScale is temporarily unavailable. Try again shortly.' }, 500);
    }
  },
};
