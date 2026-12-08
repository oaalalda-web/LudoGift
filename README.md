# LudoGift Mini App

Telegram/Mechagram Mini App starter with a FastAPI backend, SQLite, bot polling, XTR invoices, leaderboard, game endpoints, profile, withdrawal requests and owner tools.

## Important
- This is a starter implementation. Test with a separate bot and test accounts before using it with real users.
- Set `ADMIN_SECRET` to a long random secret before opening the Mini App admin panel.
- Automatic owner withdrawal is optional and disabled by default. Mechagram documents `getMyStarBalance` and `withdrawStarBalance`; test with a separate bot and keep a reserve for refunds before enabling it.
- User withdrawal requests are reviewed by the owner. The approval button marks the request as issued; the actual user payout is not automated by the supplied Bot API.
- The API guide supplied with the project says native Mechagram NFT gift transfer methods are not supported. The case rewards here are app-internal virtual items/credits, not transferable NFTs.
- The game logic here is an MVP example, not a certified provably-fair gambling system. Review local law, platform terms, age controls and payment rules before launching real-money wagering.

## Run locally
1. Create a bot in Mechagram BotFather and copy its token.
2. Copy `.env.example` to `.env`, fill in `BOT_TOKEN`, `APP_URL`, `OWNER_ID`, and a strong `ADMIN_SECRET`.
3. Install: `pip install -r requirements.txt`
4. Run: `python bot.py`
5. Expose the web server through a public HTTPS host. `APP_URL` must be the exact HTTPS URL of this app.

## Railway
1. Upload this project to GitHub and deploy the repository as a Railway service.
2. Add a Railway Volume mounted at `/var/data`.
3. Add variables from `.env.example`; set `DATABASE_PATH=/var/data/bot.db`, `APP_URL` to the public Railway HTTPS domain, and your bot token.
4. Deploy. The start command is `python bot.py`; the service runs the web API and bot polling in one process.
5. Set the bot's Mini App/menu button to the deployed HTTPS URL if your platform setup requires it. The `/start` command already includes a Web App button.

## Payment flow
- The Mini App requests an invoice link from the backend.
- The bot validates `pre_checkout_query`.
- The internal balance is credited only after `successful_payment`.
- Never credit a balance based only on the Mini App invoice callback.

## Admin
- Bot command: `/admin` (only `OWNER_ID`).
- Mini App: Settings → Admin panel → enter `ADMIN_SECRET`.
- Set `OWNER_ID` to your own Mechagram numeric user ID (the example value `0` is not usable).
- `AUTO_WITHDRAW=0` keeps automatic owner withdrawals off; `BOT_WITHDRAW_RESERVE` is the balance kept on the bot for possible refunds.
- Use `/admin` in the bot for owner controls. The PRO admin panel includes broadcast creation, preview confirmation, status and stop controls. Broadcast supports text, an optional HTTPS photo URL and one URL button.
- Broadcasts are sent only to users already registered in the Mini App database. A restart during a campaign marks it as interrupted; it does not resume automatically. With a photo, caption text is limited to 1024 characters.
- The crash game resolves expired rounds on the server even if the player closes the Mini App.


## Кейсы, коллекция и крупные победы

- В Mini App есть стартовый (25 ⭐), золотой (100 ⭐) и алмазный (250 ⭐) кейсы. Внутри могут выпасть игровые звёзды или коллекционные предметы LudoGift.
- Предметы хранятся в таблице `inventory`, доступны в разделе «Инвентарь» и продаются за указанную внутриигровую цену. Это внутриигровые NFT-подобные предметы, не настоящие Telegram Gifts и не переводятся в профиль Mechagram.
- При выпадении коллекционного предмета и при выплате от `BIG_WIN_THRESHOLD` всем известным Mini App пользователям отправляется сообщение в личный чат бота. Получатели — пользователи, которые хотя бы раз нажали `/start` или открыли Mini App и попали в базу; доставка зависит от того, что они не заблокировали бота.
- `BIG_WIN_THRESHOLD=500` — порог крупной выплаты в звёздах; его можно изменить в Railway Variables. Рассылка идёт в фоне, с небольшой паузой между сообщениями.
