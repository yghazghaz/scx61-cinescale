"""Package the CineScale presentation for a Sites Worker without copying raw ratings."""

import argparse
import base64
import hashlib
import json
import secrets
import shutil
from pathlib import Path

from data.download import verify_archive

from ..model import DEFAULT_FEATURE, FEATURE_ART, ROOT, CinemaModel, benchmark_report


HOSTED = Path(__file__).parent
STATIC = HOSTED.parent / "static"


def json_text(value):
    return json.dumps(value, ensure_ascii=True, allow_nan=False, separators=(",", ":"))


def pack_assets():
    types = {"index.html": "text/html", "app.js": "text/javascript", "styles.css": "text/css"}
    assets = {f"/{name}": [f"{mime}; charset=utf-8", (STATIC / name).read_text(encoding="utf-8")]
              for name, mime in types.items()}
    for artwork in sorted((STATIC / "art").glob("*.webp")):
        assets[f"/art/{artwork.name}"] = ["image/webp", base64.b64encode(artwork.read_bytes()).decode()]
    return assets


def export_model(archive):
    verify_archive(archive, "100k")
    model = CinemaModel(archive)
    demo, _ = model.recommend({}, set(), "demo", limit=len(model.movies))
    return {
        "movies": list(model.movies.values()), "genres": model.genres,
        "popular": model.popular, "community": model.community,
        "model": model.info, "benchmarks": benchmark_report(),
        "defaultFeature": DEFAULT_FEATURE, "featureArt": FEATURE_ART,
        "demo": [[movie["id"], movie["prediction"]] for movie in demo],
        "factors": model.factors.tolist(), "factorIds": model.movie_ids.tolist(),
        "supported": model.movie_ids[model.support].tolist(),
    }


def write(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8", newline="\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project-id", required=True)
    parser.add_argument("--checkout", type=Path, required=True)
    parser.add_argument("--archive", type=Path, required=True)
    parser.add_argument("--passphrase-file", type=Path, required=True)
    args = parser.parse_args()
    checkout = args.checkout.resolve()
    passphrase = args.passphrase_file.resolve()
    if passphrase.is_relative_to(checkout):
        parser.error("Keep the passphrase file outside the hosted source checkout.")
    if not passphrase.exists():
        passphrase.parent.mkdir(parents=True, exist_ok=True)
        with passphrase.open("x", encoding="ascii") as file:
            file.write(secrets.token_urlsafe(24) + "\n")
    password = passphrase.read_bytes().strip()
    if len(password) < 32:
        parser.error("Use a passphrase of at least 32 characters.")
    definitions = {"snapshot": export_model(args.archive), "files": pack_assets(),
                   "administratorHash": hashlib.sha256(password).hexdigest()}
    manifest = {"project_id": args.project_id, "d1": "DB", "r2": None}
    data_js = "".join(f"const {name} = {json_text(value)};\n" for name, value in definitions.items())
    worker = data_js + (HOSTED / "worker.mjs").read_text(encoding="utf-8")
    write(checkout / "worker/index.mjs", worker)
    write(checkout / ".openai/hosting.json", json_text(manifest) + "\n")
    write(checkout / ".gitignore", "/dist/\n")
    write(checkout / "README.md", "# CineScale Cinema\n\nHosted SCx61 capstone demo. The Worker uses the exported CineScale ALS model and aggregate benchmark results. MovieLens ratings are from GroupLens Research.\n\n```text\nnode build.mjs\n```\n")
    shutil.copytree(HOSTED / "schema", checkout / "drizzle", dirs_exist_ok=True)
    write(checkout / "build.mjs", """import { copyFileSync, mkdirSync } from 'node:fs';
mkdirSync('dist/.openai', { recursive: true });
mkdirSync('dist/server', { recursive: true });
copyFileSync('.openai/hosting.json', 'dist/.openai/hosting.json');
copyFileSync('worker/index.mjs', 'dist/server/index.js');
""")


if __name__ == "__main__":
    main()
