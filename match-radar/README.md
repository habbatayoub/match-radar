# Match Radar

Polls the matches you pick every 5 minutes, scores how "hot" each one is, and sends you a Telegram message when a game starts heating up. Runs free on GitHub Actions, so your laptop can be off.

Leagues (priority order): La Liga, Premier League, Serie A, Bundesliga. Change them in `settings.json`.

## One-time setup

1. **Create a GitHub repo** and upload all these files (keep the folder structure, including `.github/workflows`).
   Use a **public** repo if you can: public repos get unlimited Actions minutes. A private repo has a monthly free allowance that a 5-minute schedule may exceed; check GitHub's billing page. Secrets are never stored in the code, so public is safe for keys, but your picks and logs would be visible.
2. **API-Football key:** sign up at api-football.com (free plan), copy the key from your dashboard.
3. **Telegram bot:** message `@BotFather` on Telegram, send `/newbot`, copy the token. Then send any message to your new bot and open `https://api.telegram.org/bot<TOKEN>/getUpdates` in a browser: your chat id is the number under `"chat":{"id":...}`.
4. In the repo: **Settings > Secrets and variables > Actions > New repository secret**, add:
   `API_FOOTBALL_KEY`, `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID`.

## Every match day

1. **Actions > Pick matches > Run workflow** with the ids box empty. It writes `data/today.md` with today's matches, kickoff times in your timezone, and fixture IDs.
2. Run **Pick matches** again with the IDs you want, for example `1208021 1208025`.
   (`-1208021` removes one, `clear` empties the list.)
3. Done. The **Tick** workflow runs every 5 minutes, only calls the API while a picked match is live, and alerts you:
   - 🌤 silent message: warming up
   - 🔥 loud message: heating up, tune in

## First thing to verify (important)

Run **Tick** manually (Actions > Tick > Run workflow) while a picked match is live and open the log:
- `stat types available: [...]` shows which stats the API really gives you. The calculator needs shots on goal, total shots, corners and fouls.
- `requests left today` shows your budget.
- If you see `[warn] no statistics in fixtures?ids ...`, the multi-match call does not include stats and the script falls back to one extra call per match. That still works, but costs more of your 100 daily requests.

## Tuning

Every number is in `settings.json`. Each tick saves its snapshots to `data/matches/<id>.json`. After a game:

    python -m src.replay data/matches/<id>.json

prints the heat curve and the minutes where you would have been alerted, using the current settings. Change a number, replay, compare with the moments you actually wanted. Try it now on the demo:

    python tests/simulate.py
    python -m src.replay examples/demo_match.json

The shipped numbers are starting guesses. In simulation an average match sits around heat 5-8, "warming" starts at 9, "hot" at 14.

## Files

- `settings.json`: leagues, weights, thresholds, cooldown, daily alert cap
- `src/heat.py`: the heat calculator
- `src/tick.py`: one poll (run by the schedule)
- `src/picker.py`: match list and picks
- `src/replay.py`: replay saved matches for tuning
- `data/`: picks, saved match logs, today's list
