# CineScale Cinema

Run these commands from the `scx61-cinescale` checkout in PowerShell or Bash.

```text
python -m pip install -r requirements.txt
python -m src.cinema.server
```

Open [Cinema](http://127.0.0.1:8787) or the [admin dashboard](http://127.0.0.1:8787/admin). Keep the server terminal open. The site uses the official MovieLens 100K ZIP in `data/raw/100k` or the copy in the parent workspace. If neither exists, run `python -m src.cinema.server --download` once, or pass `--archive PATH` to use an existing official ZIP. The launcher verifies the project’s documented archive checksum. Once the archive is available, the cinema runs offline and needs no Spark cluster.

This edition is a loopback presentation site. Watchlists, ratings, profile choices, and catalog changes use SQLite. The default database lives at `data/raw/cinema/site.sqlite3`, and `--database PATH` selects another. Visitor data follows the browser’s local CineScale cookie. Set `CINESCALE_ADMIN_PASSWORD` before launch to choose the admin passphrase. Otherwise, the server generates one and prints it in the terminal.

## Presentation walkthrough

1. Open **Discover**. **Recommended for you** starts with a real MovieLens profile so the audience can see ranked picks immediately. Open a recommendation to see its community rating and its separate ALS estimate.
2. Save a film and open **My List**. From film details, rate a title to switch to your own profile. The model folds your rating into the existing movie factors and ranks films you have yet to rate. Use the profile button to return to the demo viewer.
3. Open **Browse** to search by title or year, filter by genre, and sort the 1,682-film catalog.
4. Open **Admin** and select a bar pair to compare the local and selected cluster fit times (3 or 5 workers), held-out RMSE, and number of ratings scored. The 2M worker comparison and the separate locality run are shown separately.
5. Open **Admin → Catalog**, select **Unlock editing**, and enter the passphrase from the terminal. Feature a film to change the home page, or hide and restore it to demonstrate catalog control. Feature **Blade Runner** to return to the original home page.

## Where the results come from

Live recommendations use the same MovieLens 100K holdout, NumPy ALS-WR trainer, and default parameters as the serial project baseline. The demo viewer uses MovieLens user 2, with already-rated films excluded. Personal recommendations use the same ALS-WR user update with the trained movie factors. Ranked model picks require at least 45 historical ratings per film. The personal profile starts with community favorites until the visitor rates a film the model knows.

The recorded admin comparisons are calculated from `benchmarks/worker_comparison_2m.csv` and `benchmarks/locality_experiment.csv`. The separate [Spark control dashboard](dashboard.md) runs the team’s live Docker and Spark commands. MovieLens data is provided by [GroupLens Research](https://grouplens.org/datasets/movielens/100k/).

## Hosted presentation

Open the [public cinema](https://cinescale-cinema.blueraccoon64.chatgpt.site).

Use the local admin dashboard for the current 2M measurements. The hosted snapshot updates separately from GitHub. The Sites deployment uses the same interface, an export of the trained ALS item factors and demo rankings, and the recorded benchmark summary. The hosted Worker calculates personal rankings from visitor ratings, and its D1 database stores each browser’s watchlist and ratings along with shared catalog settings. The hosted and local databases are separate. The build keeps the raw MovieLens archive in the workspace and stores the hosted admin passphrase in `data/raw/cinema/hosted-admin-passphrase.txt`.

## Artwork

The files in `src/cinema/static/art` were generated with the built-in image generator and packaged as WebP. The feature prompt called for an original 35 mm Blade Runner-inspired still, with a lone detective silhouetted against an amber futuristic skyline and negative space for the heading. Three poster-atlas prompts specified six independent 2:3 photographic concepts each, with distinct film-inspired palettes, no lettering, and original compositions. The selected titles cover the demo picks, the most-rated shelf, and several additional catalog films. Remaining titles use a typographic cover.
