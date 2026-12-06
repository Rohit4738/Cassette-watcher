# Cassette Watcher

A static GitHub Pages dashboard and GitHub Actions monitor for **public** Epic Games Store promotions data.

## What it monitors

- Epic's public `freeGamesPromotions` feed for India (`IN`) and the United States (`US`)
- Newly appearing promoted catalog entries
- Changes to public titles, slugs, images, categories and promotion windows
- Differences between regional feeds
- A timestamped change history

It does **not** access private Epic systems, bypass authentication, or guarantee an early reveal. It can only detect identifying information after Epic makes it available in the public feed.

## Repository setup

This project is intended for the repository `Rohit4738/Cassette-watcher`.

1. Keep the project files and folders at the repository root, including the hidden `.github` folder.
2. Open **Settings → Pages**.
3. Under **Build and deployment**, choose **Deploy from a branch**.
4. Select branch `main` and folder `/docs`, then save.
5. Open **Actions → Monitor Epic Games promotions** and run it once using **Run workflow**.
6. Once Pages finishes deploying, open the published URL shown in **Settings → Pages**.

The website is served from `docs/`. The workflow updates `docs/data/` when meaningful public catalog data changes. A small comparison baseline is stored in `.cache/`.

## Monitoring frequency

The workflow scheduler wakes every 15 minutes. The Python monitor uses the next known free-game promotion boundary in the cached Epic feed and skips Epic network requests until two hours before that boundary. GitHub Actions scheduled runs can be delayed, so this is not guaranteed real-time monitoring. Manual runs and code pushes perform an immediate scan.

Each catalog entry includes `firstDetectedAt`, the time Cassette Watcher first observed it. Epic's public feed does not expose a reliable internal product-creation timestamp, so this must not be interpreted as the time Epic created the entry.

## Optional Discord alerts

Discord notifications are not enabled in this version. They can be added later using a GitHub Actions repository secret. Never commit a Discord webhook URL into the repository.

## Data source

`https://store-site-backend-static.ak.epicgames.com/freeGamesPromotions`

This is a publicly accessible Epic promotions endpoint used by community projects, not a documented stability guarantee. Epic may change its response format, so the parser may need maintenance.

## Run locally

Requires Python 3.10+:

```bash
python scripts/monitor.py
```

The script writes its results to `docs/data/`.
\n\n## Scan schedule\n\nGitHub Actions runs one scheduled scan every day at 7:30 PM India Standard Time (19:30 IST / 14:00 UTC). GitHub may delay scheduled runs during busy periods. Manual runs are also available.\n\nEach catalog entry's `firstDetectedAt` value is when Cassette Watcher first observed it, not Epic's internal product-creation time.