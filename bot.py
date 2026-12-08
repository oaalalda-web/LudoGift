import os, threading, time, requests, uuid
import telebot
from telebot.types import InlineKeyboardMarkup, InlineKeyboardButton, WebAppInfo
from telebot import apihelper
import uvicorn
from app import app, BOT_TOKEN, BOT_API_BASE, APP_URL, OWNER_ID, WITHDRAW_RESERVE, get_setting, db, ensure_user

if not BOT_TOKEN:
    raise RuntimeError("Укажите BOT_TOKEN в переменных окружения")
if OWNER_ID <= 0:
    raise RuntimeError("Укажите OWNER_ID — свой числовой ID Mechagram")
if not APP_URL.startswith("https://"):
    raise RuntimeError("APP_URL должен быть публичным HTTPS-адресом Mini App")

apihelper.API_URL = BOT_API_BASE + "/bot{0}/{1}"
apihelper.FILE_URL = BOT_API_BASE + "/file/bot{0}/{1}"
bot = telebot.TeleBot(BOT_TOKEN)

def is_owner(uid):
    if int(uid) == OWNER_ID:
        return True
    with db() as c:
        return c.execute("SELECT 1 FROM admins WHERE user_id=?", (int(uid),)).fetchone() is not None

@bot.message_handler(commands=["start"])
def start(m):
    # Keep every bot starter in the recipient list for public win/drop notices.
    ensure_user({"id":m.from_user.id,"username":m.from_user.username or "","first_name":m.from_user.first_name or "Игрок"})
    if m.from_user.id != OWNER_ID:
        try:
            bot.send_message(OWNER_ID, f"👤 Новый вход в LudoGift: {m.from_user.first_name} (@{m.from_user.username or 'без username'}, ID {m.from_user.id})")
        except Exception:
            pass
    kb=InlineKeyboardMarkup()
    kb.add(InlineKeyboardButton("🎁 Играть в LudoGift", web_app=WebAppInfo(url=APP_URL)))
    kb.add(InlineKeyboardButton("📢 Новости проекта", url=os.getenv("NEWS_URL","https://t.me/")))
    text=("LudoGift: игры с коллекционными предметами 🎁👑\n"
          "🎰 Открывай кейсы, апгрейдь подарки, лови момент в Краше и сражайся в Битве.\n"
          "📦 Кейсы с NFT-подобными предметами LudoGift\n"
          "⬆️ Апгрейд: рискни ради более редкого\n"
          "📈 Краш: забери, пока график не упал\n"
          "⚔️ Битва: игрок против игрока\n\n"
          "🔞 Только 18+. Это азартная игра: можно проиграть всё поставленное, "
          "играй только на то, что не жалко потерять.\n\n"
          "Жми «Играть» 👉 @"+os.getenv("BOT_USERNAME","LudoGiftBot"))
    try:
        photo=os.path.join("assets","ludogift_banner.webp")
        with open(photo,"rb") as f: bot.send_photo(m.chat.id,f,caption=text,reply_markup=kb)
    except Exception:
        bot.send_message(m.chat.id,text,reply_markup=kb)

@bot.message_handler(commands=["admin"])
def admin(m):
    if not is_owner(m.from_user.id):
        return bot.reply_to(m,"⛔ Нет доступа")
    kb=InlineKeyboardMarkup(row_width=2)
    kb.add(InlineKeyboardButton("📤 Заявки на вывод",callback_data="adm_withdrawals"),
           InlineKeyboardButton("⭐ Баланс бота",callback_data="adm_balance"))
    kb.add(InlineKeyboardButton("⚡ Автовывод: "+("ВКЛ" if get_setting("auto_withdraw","0")=="1" else "ВЫКЛ"),callback_data="adm_auto"))
    kb.add(InlineKeyboardButton("📢 Управление рассылкой",callback_data="adm_broadcast_status"))
    kb.add(InlineKeyboardButton("⏹ Остановить рассылку",callback_data="adm_broadcast_stop"))
    kb.add(InlineKeyboardButton("📊 Открыть Mini App / PRO-админку",web_app=WebAppInfo(url=APP_URL)))
    bot.send_message(m.chat.id,"👑 LudoGift — панель администратора\n\nРассылку можно создать в PRO-админке Mini App. Здесь доступны статус и остановка.",reply_markup=kb)

@bot.callback_query_handler(func=lambda q:q.data.startswith("adm_"))
def admin_callbacks(q):
    if not is_owner(q.from_user.id):
        return bot.answer_callback_query(q.id,"Нет доступа",show_alert=True)
    if q.data=="adm_withdrawals":
        with db() as c:
            rows=c.execute("""SELECT w.*,u.username,u.first_name FROM withdrawals w
              JOIN users u ON u.user_id=w.user_id WHERE w.status='pending' ORDER BY w.id DESC LIMIT 10""").fetchall()
        if not rows: bot.send_message(q.message.chat.id,"Заявок на вывод нет.")
        for w in rows:
            kb=InlineKeyboardMarkup()
            kb.row(InlineKeyboardButton("✅ Выдать",callback_data=f"wd_ok_{w['id']}"),
                   InlineKeyboardButton("❌ Отмена",callback_data=f"wd_no_{w['id']}"))
            bot.send_message(q.message.chat.id,
                f"📤 ВЫВОД #{w['id']} (pending)\nИгрок: {w['first_name']} (@{w['username']}, id {w['user_id']})\nСумма: {w['amount']} ⭐\nРеквизиты: {w['destination']}",reply_markup=kb)
    elif q.data=="adm_balance":
        try:
            r=requests.post(f"{BOT_API_BASE}/bot{BOT_TOKEN}/getMyStarBalance",json={},timeout=10).json()
            if not r.get("ok"): raise RuntimeError(r.get("description","Ошибка Bot API"))
            bot.send_message(q.message.chat.id,f"Баланс бота: {r.get('result',{}).get('amount','?')} ⭐")
        except Exception as e:
            bot.send_message(q.message.chat.id,f"Не удалось получить баланс: {e}")
    elif q.data=="adm_auto":
        new="0" if get_setting("auto_withdraw","0")=="1" else "1"
        with db() as c: c.execute("INSERT INTO settings(key,value) VALUES('auto_withdraw',?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",(new,))
        bot.send_message(q.message.chat.id,"Автовывод: "+("ВКЛЮЧЁН" if new=="1" else "ВЫКЛЮЧЕН"))
    elif q.data=="adm_broadcast_status":
        with db() as c: row=c.execute("SELECT * FROM broadcasts ORDER BY id DESC LIMIT 1").fetchone()
        if not row: bot.send_message(q.message.chat.id,"Рассылок пока нет. Создай её в PRO-админке Mini App.")
        else: bot.send_message(q.message.chat.id,f"📢 Рассылка #{row['id']}\nСтатус: {row['status']}\nВсего: {row['total']}\nОтправлено: {row['sent']}\nОшибок: {row['failed']}")
    elif q.data=="adm_broadcast_stop":
        with db() as c:
            row=c.execute("SELECT id,status FROM broadcasts ORDER BY id DESC LIMIT 1").fetchone()
            if row and row['status']=="running": c.execute("UPDATE broadcasts SET stop_requested=1 WHERE id=?",(row['id'],))
        bot.send_message(q.message.chat.id,"⏹ Запрос на остановку отправлен." if row and row['status']=="running" else "Активной рассылки нет.")
    bot.answer_callback_query(q.id)

@bot.callback_query_handler(func=lambda q:q.data.startswith("wd_"))
def withdrawal_callback(q):
    if not is_owner(q.from_user.id):
        return bot.answer_callback_query(q.id,"Нет доступа",show_alert=True)
    _,action,wid=q.data.split("_"); wid=int(wid)
    with db() as c:
        w=c.execute("SELECT * FROM withdrawals WHERE id=? AND status='pending'",(wid,)).fetchone()
        if not w: return bot.answer_callback_query(q.id,"Заявка уже обработана",show_alert=True)
        if action=="no":
            c.execute("UPDATE users SET balance=balance+? WHERE user_id=?",(w["amount"],w["user_id"]))
            c.execute("UPDATE withdrawals SET status='cancelled' WHERE id=?",(wid,))
            msg="❌ Заявка отменена, баланс возвращён."
        else:
            c.execute("UPDATE withdrawals SET status='approved' WHERE id=?",(wid,))
            msg="✅ Заявка отмечена как выданная. Перевод выполните владельцу вручную."
    bot.edit_message_reply_markup(q.message.chat.id,q.message.message_id,reply_markup=None)
    bot.send_message(q.message.chat.id,msg)
    bot.answer_callback_query(q.id)

@bot.pre_checkout_query_handler(func=lambda q:True)
def checkout(q):
    with db() as c:
        row=c.execute("SELECT user_id,amount,status FROM orders WHERE payload=?",(q.invoice_payload,)).fetchone()
    ok=bool(row) and row["user_id"]==q.from_user.id and row["amount"]==q.total_amount and q.currency=="XTR" and row["status"]=="created"
    bot.answer_pre_checkout_query(q.id,ok=ok,error_message=None if ok else "Заказ недоступен. Создайте новый счёт.")

@bot.message_handler(content_types=["successful_payment"])
def paid(m):
    p=m.successful_payment
    with db() as c:
        cur=c.execute("UPDATE orders SET status='paid',charge_id=? WHERE payload=? AND user_id=? AND status='created'",
                      (p.telegram_payment_charge_id,p.invoice_payload,m.from_user.id))
        if cur.rowcount==1:
            c.execute("UPDATE users SET balance=balance+? WHERE user_id=?",(p.total_amount,m.from_user.id))
            c.execute("INSERT INTO transactions(user_id,kind,amount,note,created_at) VALUES(?,?,?,?,?)",
                      (m.from_user.id,"deposit",p.total_amount,"Пополнение Stars",int(time.time())))
            credited=True
        else: credited=False
    if credited:
        bot.send_message(m.chat.id,f"✅ Пополнение зачислено: {p.total_amount} ⭐")
        bot.send_message(OWNER_ID,f"💳 Пополнение: {m.from_user.first_name} (id {m.from_user.id}) — {p.total_amount} ⭐")
        # Mechagram extension: withdraw only the amount above the configured reserve.
        if get_setting("auto_withdraw","0")=="1":
            try:
                balance_response=requests.post(f"{BOT_API_BASE}/bot{BOT_TOKEN}/getMyStarBalance",json={},timeout=10).json()
                if not balance_response.get("ok"):
                    raise RuntimeError(balance_response.get("description","Не удалось получить баланс"))
                available=int(balance_response.get("result",{}).get("amount",0))
                amount=max(0,available-WITHDRAW_RESERVE)
                if amount:
                    withdraw_response=requests.post(f"{BOT_API_BASE}/bot{BOT_TOKEN}/withdrawStarBalance",
                        json={"amount":amount,"request_id":"lg-"+uuid.uuid4().hex},timeout=15).json()
                    if not withdraw_response.get("ok"):
                        raise RuntimeError(withdraw_response.get("description","Вывод не выполнен"))
            except Exception as e:
                bot.send_message(OWNER_ID,f"⚠️ Автовывод не выполнен: {e}")

def run_bot():
    bot.infinity_polling(skip_pending=False,allowed_updates=["message","callback_query","pre_checkout_query"])

if __name__=="__main__":
    threading.Thread(target=run_bot,daemon=True).start()
    uvicorn.run(app,host="0.0.0.0",port=int(os.getenv("PORT","8000")))
