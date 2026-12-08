# LudoGift update notes

## Added
- PRO admin broadcast composer: text, optional HTTPS photo URL, optional URL button.
- Recipient count and preview confirmation before launch.
- Delivery counters, failure counters, status refresh and stop request.
- `/admin` bot menu now opens PRO admin and shows/stops the latest broadcast.
- Broadcast worker sends at a conservative 0.1-second interval and records progress in SQLite.

## Fixed / hardened
- Mini App `initData` is rejected if older than one hour or too far in the future.
- Crash cashout is computed from server time, not the client-supplied multiplier.
- A background crash resolver settles rounds if the player closes the Mini App.
- Every game wager is recorded; admin wager totals and player net-loss stats are more consistent.
- Admin balance grants now reject unknown users; streamer status returns 404 for unknown users.
- Local `.env` loading is enabled with `python-dotenv`; `DATABASE_PATH` defaults to a local file.
- `ADMIN_SECRET` no longer has a weak hard-coded default; configure a long secret.
- Bot balance and optional owner withdrawal use the documented Mechagram `getMyStarBalance` / `withdrawStarBalance` methods. Automatic withdrawal remains off by default.

## Broadcast limits
- Audience is the users table: accounts that have opened the Mini App and passed server authentication. Users who only sent `/start` but never opened the app are not yet in this list.
- Photo is supplied as a public HTTPS URL; with a photo, caption length is limited to 1024 characters.
- One URL button is supported per campaign.
- If Railway restarts during a campaign, status becomes `interrupted`; the campaign is not resumed automatically.

## Before deployment
Set `BOT_TOKEN`, `BOT_API_BASE=https://mechagram.dev`, `APP_URL` (public HTTPS), `OWNER_ID` (bot owner's Mechagram numeric ID), and a strong `ADMIN_SECRET`. For Railway, mount a volume at `/var/data` and set `DATABASE_PATH=/var/data/bot.db`.

- Добавлены кейсы со звёздными выплатами и коллекционными предметами, инвентарь и продажа предметов за игровые звёзды.
- Добавлены общие уведомления о редких выпадениях и крупных победах (порог `BIG_WIN_THRESHOLD`).
