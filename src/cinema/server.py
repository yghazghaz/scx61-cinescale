"""Run the CineScale Cinema presentation site on loopback."""

import argparse
import json
import os
import re
import secrets
import sqlite3
from contextlib import closing, contextmanager
from http.cookies import CookieError, SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit
from urllib.request import urlretrieve

from data.download import verify_archive

from .model import DEFAULT_FEATURE, FEATURE_ART, ROOT, CinemaModel, benchmark_report


STATIC = Path(__file__).with_name("static")
PAGES = {"/", "/browse", "/watchlist", "/recommendations", "/admin", "/admin/catalog"}
TOKEN = re.compile(r"[\w-]{43}", re.ASCII)
ARCHIVE_URL = "https://files.grouplens.org/datasets/movielens/ml-100k.zip"


class Store:
    def __init__(self, path):
        self.path = path
        path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS visitor_movies (
                    visitor TEXT, movie INTEGER, saved INTEGER NOT NULL DEFAULT 0,
                    rating INTEGER CHECK(rating BETWEEN 1 AND 5),
                    updated TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    PRIMARY KEY (visitor, movie)
                );
                CREATE TABLE IF NOT EXISTS profiles (visitor TEXT PRIMARY KEY, mode TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS hidden_movies (movie INTEGER PRIMARY KEY);
                CREATE TABLE IF NOT EXISTS settings (name TEXT PRIMARY KEY, value INTEGER NOT NULL);
            """)

    @contextmanager
    def connect(self):
        with closing(sqlite3.connect(self.path, timeout=10)) as db, db:
            yield db

    def visitor(self, visitor):
        with self.connect() as db:
            rows = db.execute("SELECT movie, saved, rating FROM visitor_movies WHERE visitor = ? "
                              "ORDER BY updated DESC, movie", (visitor,)).fetchall()
            profile = db.execute("SELECT mode FROM profiles WHERE visitor = ?", (visitor,)).fetchone()
        return {"profile": profile[0] if profile else "demo", "saved": [movie for movie, saved, _ in rows if saved],
                "ratings": {movie: score for movie, _, score in rows if score is not None}}

    def profile(self, db, visitor, mode):
        db.execute("INSERT INTO profiles VALUES (?, ?) ON CONFLICT(visitor) DO UPDATE SET mode = excluded.mode",
                   (visitor, mode))

    def save(self, visitor, movie, body):
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            saved, rating = db.execute("SELECT saved, rating FROM visitor_movies WHERE visitor = ? AND movie = ?",
                                       (visitor, movie)).fetchone() or (0, None)
            saved, rating = body.get("saved", saved), body.get("rating", rating)
            if saved or rating is not None:
                db.execute("INSERT INTO visitor_movies (visitor, movie, saved, rating) VALUES (?, ?, ?, ?) "
                           "ON CONFLICT(visitor, movie) DO UPDATE SET saved = excluded.saved, "
                           "rating = excluded.rating, updated = CURRENT_TIMESTAMP", (visitor, movie, saved, rating))
            else:
                db.execute("DELETE FROM visitor_movies WHERE visitor = ? AND movie = ?", (visitor, movie))
            if "rating" in body:
                self.profile(db, visitor, "personal")

    def catalog_settings(self):
        with self.connect() as db:
            db.execute("BEGIN")
            feature = db.execute("SELECT value FROM settings WHERE name = 'featured'").fetchone()
            hidden = {movie for movie, in db.execute("SELECT movie FROM hidden_movies")}
        return (feature[0] if feature else DEFAULT_FEATURE), hidden

    def manage_movie(self, movie, action):
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            if action == "feature":
                if db.execute("SELECT 1 FROM hidden_movies WHERE movie = ?", (movie,)).fetchone():
                    raise ValueError("Restore the film before featuring it.")
                db.execute("INSERT INTO settings VALUES ('featured', ?) "
                           "ON CONFLICT(name) DO UPDATE SET value = excluded.value", (movie,))
            elif action == "hide":
                featured = db.execute("SELECT value FROM settings WHERE name = 'featured'").fetchone()
                if movie == (featured[0] if featured else DEFAULT_FEATURE):
                    raise ValueError("Feature another film before hiding this one.")
                db.execute("INSERT OR IGNORE INTO hidden_movies VALUES (?)", (movie,))
            else:
                db.execute("DELETE FROM hidden_movies WHERE movie = ?", (movie,))


class Handler(BaseHTTPRequestHandler):
    def allowed(self):
        return self.headers.get("Host") in self.server.hosts

    def cookie(self, name):
        try:
            cookie = SimpleCookie(self.headers.get("Cookie", "")).get(name)
        except CookieError:
            return ""
        return cookie.value if cookie else ""

    def visitor_id(self):
        value = self.cookie("cinescale_visitor")
        if TOKEN.fullmatch(value):
            return value
        value = secrets.token_urlsafe(32)
        self.new_cookie = f"cinescale_visitor={value}; Path=/; Max-Age=31536000; HttpOnly; SameSite=Strict"
        return value

    def is_admin(self):
        return secrets.compare_digest(self.cookie("cinescale_admin").encode(), self.server.admin_token.encode())

    def send_content(self, status, content, content_type, asset=False):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(content)))
        self.send_header("Cache-Control", "public, max-age=3600" if asset else "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy", "default-src 'self'; style-src 'self' 'unsafe-inline'; "
                         "frame-ancestors 'none'; base-uri 'none'; form-action 'self'")
        if getattr(self, "new_cookie", None):
            self.send_header("Set-Cookie", self.new_cookie)
        self.end_headers()
        self.wfile.write(content)

    def send_json(self, status, payload):
        self.send_content(status, json.dumps(payload, allow_nan=False).encode(), "application/json")

    def asset(self, path, content_type, cache=False):
        if not path.is_file():
            return self.send_json(404, {"error": "File not found."})
        self.send_content(200, path.read_bytes(), content_type, asset=cache)

    def do_GET(self):
        if not self.allowed():
            return self.send_json(403, {"error": "Use this site’s loopback address."})
        url = urlsplit(self.path)
        path = url.path
        if path in PAGES:
            self.visitor_id()
            return self.asset(STATIC / "index.html", "text/html; charset=utf-8")
        if path in ("/app.js", "/styles.css"):
            mime = "text/javascript" if path.endswith(".js") else "text/css"
            return self.asset(STATIC / path[1:], f"{mime}; charset=utf-8")
        if re.fullmatch(r"/art/(?:\d+|blade-runner-wide)\.webp", path):
            return self.asset(STATIC / path[1:], "image/webp", cache=True)
        if path == "/api/home":
            return self.home()
        if path in ("/api/movies", "/api/admin/movies"):
            return self.catalog(parse_qs(url.query), admin=path == "/api/admin/movies")
        if path == "/api/admin":
            _, hidden = self.server.store.catalog_settings()
            return self.send_json(200, {**self.server.benchmarks, "model": self.server.model.info,
                                        "hidden": len(hidden), "unlocked": self.is_admin()})
        return self.send_json(404, {"error": "Page not found."})

    def home(self):
        model, store = self.server.model, self.server.store
        visitor = store.visitor(self.visitor_id())
        feature_id, hidden = store.catalog_settings()
        picks, source = model.recommend(visitor["ratings"], hidden, visitor["profile"])
        feature = model.movies[feature_id]
        return self.send_json(200, {
            "featured": {**feature, "backdrop": FEATURE_ART if feature_id == DEFAULT_FEATURE else feature["art"]},
            "picks": picks, "source": source, "me": visitor, "genres": model.genres,
            "popular": [model.movies[movie] for movie in model.popular if movie not in hidden][:12],
            "watchlist": [model.movies[movie] for movie in visitor["saved"] if movie not in hidden],
            "rated": [model.movies[movie] for movie in visitor["ratings"] if movie not in hidden],
        })

    def catalog(self, query, admin):
        model = self.server.model
        featured, hidden = self.server.store.catalog_settings()
        term = query.get("q", [""])[0].casefold()[:100]
        genre = query.get("genre", [""])[0]
        sort = query.get("sort", ["popular"])[0]
        try:
            page = max(1, min(1000, int(query.get("page", ["1"])[0])))
        except ValueError:
            return self.send_json(400, {"error": "Invalid page."})
        ids = model.community if sort == "rating" else model.popular
        items = [model.movies[movie] for movie in ids if (admin or movie not in hidden)
                 and (not genre or genre in model.movies[movie]["genres"])
                 and (not term or term in f'{model.movies[movie]["title"]} {model.movies[movie]["year"]}'.casefold())]
        if sort == "title":
            items.sort(key=lambda movie: movie["title"].casefold())
        if sort == "year":
            items.sort(key=lambda movie: -(movie["year"] or 0))
        size = 12 if admin else 24
        total = len(items)
        items = items[(page - 1) * size:page * size]
        if admin:
            items = [{**movie, "hidden": movie["id"] in hidden, "featured": movie["id"] == featured} for movie in items]
        return self.send_json(200, {"items": items, "total": total, "page": page, "size": size})

    def body(self):
        length = int(self.headers.get("Content-Length", "0"))
        if not 0 < length <= 4096:
            raise ValueError("Invalid request size.")
        data = json.loads(self.rfile.read(length))
        if not isinstance(data, dict):
            raise ValueError("Expected an object.")
        return data

    def do_POST(self):
        if not self.allowed() or self.headers.get("Origin") != f'http://{self.headers.get("Host")}' or (
            self.headers.get_content_type() != "application/json"
        ):
            return self.send_json(403, {"error": "Open the site locally to make changes."})
        path = urlsplit(self.path).path
        try:
            body = self.body()
            store = self.server.store
            if path == "/api/admin/unlock":
                password = body.get("password")
                if not isinstance(password, str) or not secrets.compare_digest(password.encode(), self.server.password):
                    return self.send_json(403, {"error": "That admin passphrase is incorrect."})
                self.new_cookie = f"cinescale_admin={self.server.admin_token}; Path=/; Max-Age=28800; HttpOnly; SameSite=Strict"
            elif path == "/api/me/profile":
                mode = body.get("mode")
                if mode not in ("demo", "personal"):
                    raise ValueError("Choose the demo profile or your own ratings.")
                with store.connect() as db:
                    store.profile(db, self.visitor_id(), mode)
            elif match := re.fullmatch(r"/api/(me|admin)/movies/(\d{1,6})", path):
                role, movie = match[1], int(match[2])
                if movie not in self.server.model.movies:
                    return self.send_json(404, {"error": "Film not found."})
                if role == "admin":
                    if not self.is_admin():
                        return self.send_json(403, {"error": "Unlock catalog controls first."})
                    action = body.get("action")
                    if action not in ("feature", "hide", "restore"):
                        raise ValueError("Choose feature, hide, or restore.")
                    store.manage_movie(movie, action)
                else:
                    if movie in store.catalog_settings()[1]:
                        return self.send_json(404, {"error": "Film not found."})
                    if not body or set(body) - {"saved", "rating"}:
                        raise ValueError("Choose a watchlist action or rating.")
                    if "saved" in body and type(body["saved"]) is not bool:
                        raise ValueError("Invalid watchlist action.")
                    score = body.get("rating")
                    if score is not None and (type(score) is not int or not 1 <= score <= 5):
                        raise ValueError("Choose a rating from 1 to 5.")
                    store.save(self.visitor_id(), movie, body)
            else:
                return self.send_json(404, {"error": "Page not found."})
        except ValueError as error:
            return self.send_json(400, {"error": str(error)})
        return self.send_json(200, {"ok": True})

    def log_message(self, *_args):
        pass


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8787)
    parser.add_argument("--archive", type=Path, help="Path to the official MovieLens 100K ZIP")
    parser.add_argument("--download", action="store_true", help="Fetch the official ZIP if absent")
    parser.add_argument("--database", type=Path, default=ROOT / "data/raw/cinema/site.sqlite3")
    args = parser.parse_args()
    local = ROOT / "data/raw/100k/ml-100k.zip"
    sibling = ROOT.parent / "data/raw/100k/ml-100k.zip"
    archive = args.archive or (local if local.is_file() or not sibling.is_file() else sibling)
    try:
        if not archive.is_file():
            if not args.download:
                parser.error("MovieLens ZIP missing. Use --download or --archive PATH.")
            archive.parent.mkdir(parents=True, exist_ok=True)
            partial = archive.with_suffix(".download")
            try:
                urlretrieve(ARCHIVE_URL, partial)
                verify_archive(partial, "100k")
                partial.replace(archive)
            finally:
                partial.unlink(missing_ok=True)
        verify_archive(archive, "100k")
        model = CinemaModel(archive)
        benchmarks = benchmark_report()
        store = Store(args.database)
    except (OSError, ValueError, sqlite3.Error) as error:
        parser.exit(1, f"Cinema startup failed: {error}\n")
    password = os.environ.get("CINESCALE_ADMIN_PASSWORD")
    with ThreadingHTTPServer(("127.0.0.1", args.port), Handler) as server:
        server.hosts = {f"{host}:{server.server_port}" for host in ("127.0.0.1", "localhost")}
        server.model, server.store, server.benchmarks = model, store, benchmarks
        server.admin_token = secrets.token_urlsafe(32)
        generated_password = secrets.token_urlsafe(9) if not password else None
        server.password = (password or generated_password).encode()
        print(f"CineScale Cinema: http://127.0.0.1:{server.server_port}", flush=True)
        if generated_password:
            print(f"Admin catalog passphrase: {generated_password}", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
