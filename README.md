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

GitHub Actions is scheduled every five minutes from **7:30 PM through 10:00 PM India Standard Time**, every day. The cron schedule uses UTC (14:00–16:30 UTC). GitHub may delay scheduled runs during busy periods, so exact start times are not guaranteed. Manual workflow runs are also available.

The dashboard displays Epic's public catalog creation and last-modified timestamps only when those fields are present in the feed. `firstDetectedAt` is the time Cassette Watcher first observed an entry; it is not Epic's internal creation time.

The bottom notification highlights a public upcoming 100% offer when one is exposed, or a mystery placeholder when Epic has not exposed the title. These are clues, not confirmation of a future mystery giveaway.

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


## Scan schedule

GitHub Actions runs one scheduled scan every day at 7:30 PM India Standard Time (19:30 IST / 14:00 UTC). GitHub may delay scheduled runs during busy periods. Manual runs are also available.

Each catalog entry's `firstDetectedAt` value is when Cassette Watcher first observed it, not Epic's internal product-creation time.