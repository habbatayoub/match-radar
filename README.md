# Match Radar (SportDB.dev version)

Polls the matches you pick every 5 minutes, scores how "hot" each one is from shots, xG, big chances, corners and box touches, and sends a Telegram message when a game starts heating up. Runs free on GitHub Actions.

## Secrets (repo Settings > Secrets and variables > Actions)

- `SPORTDB_API_KEY` (required): your SportDB.dev key
- `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID` (optional): without them, alerts are only printed in the Tick log

The old `API_FOOTBALL_KEY` secret is no longer used.

## Every match day

1. **Actions > Pick matches > Run workflow** with the ids box empty. It writes `data/today.md`: your leagues' matches with kickoff times in your timezone and a match id (8 characters) for each. The bottom of the file lists the competition names found for Spain, England, Italy and Germany so you can check the names in `settings.json`.
2. Run **Pick matches** again with the ids to monitor, for example `AbCd1234 EfGh5678`. `-AbCd1234` removes one, `clear` empties the list. For another day, fill the **date** box (YYYY-MM-DD, within a few days of today).
3. **Tick** runs by itself every 5 minutes (11:00-22:55 UTC). It only calls the API while a picked match is in play.

## Request budget (free plan = 1,000 requests in total, not per day)

Each tick costs 1 request for the live list plus 1 per picked match in play. One match costs roughly 30-35 requests. Check your remaining requests in the SportDB dashboard.

## What to verify on the first live match

Open the Tick log (Actions > Tick > the run > Poll picked matches):
- A line like `[A vs B] ~34' 1-0 heat 8.2 trend 3.1 -> cold` means it works.
- The minute is estimated from the kickoff clock because the feed gives no minute. It can be off by a few minutes (stoppages, late kickoff). That only blurs the timing, not the stats.
- Check that the numbers in `data/matches/<id>.json` change from one snapshot to the next. If they never change, the feed does not update live and this source is not suitable.

## Tuning

All numbers are in `settings.json`. After a game:

    python -m src.replay data/matches/<id>.json

prints the heat curve and the minutes where you would have been alerted with the current settings. Demo: `python tests/simulate.py` then `python -m src.replay examples/demo_match.json`.

The shipped numbers are starting guesses. In simulation a normal match sits around heat 4-9, "warming" starts at 10 and "hot" at 16 (slightly lower for La Liga, higher for Bundesliga).
