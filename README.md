# Epic Watch

A static GitHub Pages dashboard plus a GitHub Actions monitor for **public** Epic Games Store promotions data.

## What it checks

- Public `freeGamesPromotions` feed for India (`IN`) and the United States (`US`)
- Newly appearing promoted catalog entries
- Changes to public titles, slugs, images, categories and promotion windows
- Regional differences between the two feeds
- A timestamped change history

It does **not** access private Epic systems, bypass authentication, or guarantee that a mystery game's identity will be published early. It can only detect changes after they become visible in the public feed.

## Setup

1. Create a new **public** GitHub repository named `epic-watch`.
2. Upload the contents of this project to the repository's root. Keep the `.github` folder.
3. Open **Settings → Pages**.
4. Under **Build and deployment**, choose **Deploy from a branch**.
5. Select branch `main` and folder `/docs`, then save.
6. Open **Actions → Monitor Epic Games promotions** and run it once with **Run workflow**.
7. After the first successful run, open the Pages URL shown in **Settings → Pages**.

The site is served from `docs/`. The workflow updates `docs/data/` when meaningful data changes. It also stores a small comparison state in `.cache/`.

## Monitoring frequency

The workflow is scheduled every five minutes. GitHub supports a five-minute minimum for scheduled workflows, but scheduled jobs can be delayed, especially during busy periods. It is not a guaranteed real-time alert service.

## Optional Discord alerts

This starter does not send messages anywhere. If you later want Discord notifications, add a webhook secret and a separate notification step. Never put a webhook URL directly in source code.

## Data source

`https://store-site-backend-static.ak.epicgames.com/freeGamesPromotions`

This is a community-used, publicly accessible endpoint, not a documented stability guarantee from Epic. The response schema may change, so the parser is defensive and may need maintenance.

## Local test

Requires Python 3.10+:

```bash
python scripts/monitor.py
```

The script writes monitoring data to `docs/data/`.
