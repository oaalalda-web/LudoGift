import os, json, hmac, hashlib, sqlite3, secrets, time, math, random, threading
from urllib.parse import parse_qsl
from contextlib import contextmanager
import requests
from dotenv import load_dotenv
load_dotenv()
from fastapi import FastAPI, Header, HTTPException
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

BOT_TOKEN = os.getenv("BOT_TOKEN", "")
BOT_API_BASE = os.getenv("BOT_API_BASE", "https://mechagram.dev").rstrip("/")
BOT_USERNAME = os.getenv("BOT_USERNAME", "LudoGiftBot").lstrip("@")
APP_URL = os.getenv("APP_URL", "")
OWNER_ID = int(os.getenv("OWNER_ID", "0"))
ADMIN_SECRET = os.getenv("ADMIN_SECRET", "")
DB_PATH = os.getenv("DATABASE_PATH", "bot.db")
AUTO_WITHDRAW_DEFAULT = os.getenv("AUTO_WITHDRAW", "0") == "1"
WITHDRAW_RESERVE = int(os.getenv("BOT_WITHDRAW_RESERVE", "100"))
BIG_WIN_THRESHOLD = int(os.getenv("BIG_WIN_THRESHOLD", "500"))

app = FastAPI(title="LudoGift API")
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
app.mount("/static", StaticFiles(directory=os.path.join(BASE_DIR, "static")), name="static")

@contextmanager
def db():
    conn = sqlite3.connect(DB_PATH, timeout=30)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()

def init_db():
    with db() as c:
        c.executescript("""
        CREATE TABLE IF NOT EXISTS users(
          user_id INTEGER PRIMARY KEY, username TEXT DEFAULT '', first_name TEXT DEFAULT '',
          balance INTEGER NOT NULL DEFAULT 0, best_win INTEGER NOT NULL DEFAULT 0,
          total_won INTEGER NOT NULL DEFAULT 0, total_lost INTEGER NOT NULL DEFAULT 0,
          streamer INTEGER NOT NULL DEFAULT 0, created_at INTEGER NOT NULL
        );
        CREATE TABLE IF NOT EXISTS admins(
          user_id INTEGER PRIMARY KEY, username TEXT DEFAULT '', granted_by INTEGER NOT NULL, created_at INTEGER NOT NULL
        );
        CREATE TABLE IF NOT EXISTS transactions(
          id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, kind TEXT, amount INTEGER,
          note TEXT, created_at INTEGER
        );
        CREATE TABLE IF NOT EXISTS orders(
          payload TEXT PRIMARY KEY, user_id INTEGER, amount INTEGER, status TEXT, charge_id TEXT UNIQUE
        );
        CREATE TABLE IF NOT EXISTS withdrawals(
          id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, amount INTEGER,
          destination TEXT, status TEXT DEFAULT 'pending', created_at INTEGER
        );
        CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT);
        CREATE TABLE IF NOT EXISTS crash_games(
          id TEXT PRIMARY KEY, user_id INTEGER, wager INTEGER, crash_at REAL,
          status TEXT, created_at INTEGER
        );
        CREATE TABLE IF NOT EXISTS inventory(
          id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL,
          item_key TEXT NOT NULL, item_name TEXT NOT NULL, rarity TEXT NOT NULL,
          emoji TEXT NOT NULL, sell_value INTEGER NOT NULL, acquired_at INTEGER NOT NULL,
          status TEXT NOT NULL DEFAULT 'owned'
        );
        CREATE INDEX IF NOT EXISTS idx_inventory_user ON inventory(user_id,status);
        CREATE TABLE IF NOT EXISTS broadcasts(
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          message TEXT NOT NULL,
          photo_url TEXT DEFAULT '',
          button_text TEXT DEFAULT '',
          button_url TEXT DEFAULT '',
          status TEXT NOT NULL DEFAULT 'draft',
          total INTEGER NOT NULL DEFAULT 0,
          sent INTEGER NOT NULL DEFAULT 0,
          failed INTEGER NOT NULL DEFAULT 0,
          stop_requested INTEGER NOT NULL DEFAULT 0,
          created_at INTEGER NOT NULL,
          finished_at INTEGER
        );
        """)
        c.execute("INSERT OR IGNORE INTO settings(key,value) VALUES('boost','1.0')")
        c.execute("INSERT OR IGNORE INTO settings(key,value) VALUES('auto_withdraw',?)",
                  ("1" if AUTO_WITHDRAW_DEFAULT else "0",))

init_db()

def ensure_user(u):
    uid = int(u["id"])
    with db() as c:
        c.execute("""INSERT INTO users(user_id,username,first_name,created_at) VALUES(?,?,?,?)
          ON CONFLICT(user_id) DO UPDATE SET username=excluded.username, first_name=excluded.first_name""",
          (uid, u.get("username",""), u.get("first_name","Игрок"), int(time.time())))

def get_setting(key, default=""):
    with db() as c:
        row = c.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
        return row["value"] if row else default

def set_setting(key, value):
    with db() as c:
        c.execute("INSERT INTO settings(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                  (key, str(value)))

def auth_user(init_data):
    if not BOT_TOKEN:
        raise HTTPException(503, "BOT_TOKEN не настроен")
    if not init_data:
        raise HTTPException(401, "Откройте приложение из Mechagram")
    try:
        pairs = dict(parse_qsl(init_data, keep_blank_values=True))
        received_hash = pairs.pop("hash")
        auth_date = int(pairs.get("auth_date", "0"))
        if auth_date <= 0 or int(time.time()) - auth_date > 3600 or auth_date > int(time.time()) + 60:
            raise ValueError("expired")
        data_check = "\n".join(f"{k}={v}" for k,v in sorted(pairs.items()))
        secret = hmac.new(b"WebAppData", BOT_TOKEN.encode(), hashlib.sha256).digest()
        expected = hmac.new(secret, data_check.encode(), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(expected, received_hash):
            raise ValueError("bad hash")
        user = json.loads(pairs["user"])
        ensure_user(user)
        return user
    except Exception:
        raise HTTPException(401, "Не удалось проверить данные аккаунта")

def current_user(x_telegram_init_data):
    return auth_user(x_telegram_init_data)

def api_call(method, payload):
    if not BOT_TOKEN:
        raise HTTPException(503, "BOT_TOKEN не настроен")
    r = requests.post(f"{BOT_API_BASE}/bot{BOT_TOKEN}/{method}", json=payload, timeout=15)
    data = r.json()
    if not data.get("ok"):
        raise HTTPException(502, data.get("description", "Ошибка Bot API"))
    return data["result"]

class Deposit(BaseModel):
    amount: int = Field(ge=1, le=100000)
class GameBet(BaseModel):
    amount: int = Field(ge=1, le=1000000)
class CaseOpen(BaseModel):
    case_type: str = "starter"
class UpgradeBet(BaseModel):
    amount: int = Field(ge=1, le=1000000)
    target: str = "rare"
class ExtraGameBet(BaseModel):
    amount: int = Field(ge=1, le=1000000)
    target: float = 2.0
    choice: str = "red"
class WithdrawRequest(BaseModel):
    amount: int = Field(ge=1, le=1000000)
    destination: str = Field(min_length=2, max_length=120)
class AdminUnlock(BaseModel):
    password: str
class AdminGrant(BaseModel):
    user_id: int
    amount: int
class AdminRoleChange(BaseModel):
    identifier: str = Field(min_length=1, max_length=80)
class AdminBoost(BaseModel):
    multiplier: float = Field(ge=0.1, le=5.0)
class AdminAuto(BaseModel):
    enabled: bool
class AdminStreamer(BaseModel):
    user_id: int
    enabled: bool
class BroadcastCreate(BaseModel):
    message: str = Field(min_length=1, max_length=4000)
    photo_url: str = Field(default="", max_length=1000)
    button_text: str = Field(default="", max_length=64)
    button_url: str = Field(default="", max_length=1000)

@app.get("/")
def index():
    return FileResponse("static/index.html")

@app.get("/api/profile")
def profile(x_telegram_init_data: str = Header(default=""), tg_web_app_data: str = Header(default="")):
    u = current_user(x_telegram_init_data)
    with db() as c:
        row = c.execute("SELECT * FROM users WHERE user_id=?", (u["id"],)).fetchone()
        recent = c.execute("SELECT kind,amount,note,created_at FROM transactions WHERE user_id=? ORDER BY id DESC LIMIT 12",(u["id"],)).fetchall()
    return {"id":u["id"],"username":u.get("username",""),"name":u.get("first_name","Игрок"),
            "balance":row["balance"],"best_win":row["best_win"],"total_won":row["total_won"],
            "total_lost":row["total_lost"],"streamer":bool(row["streamer"]),
            "history":[dict(x) for x in recent]}

@app.get("/api/leaderboard")
def leaderboard(x_telegram_init_data: str = Header(default="")):
    current_user(x_telegram_init_data)
    with db() as c:
        rows = c.execute("""SELECT username,first_name,best_win,total_won,balance
          FROM users ORDER BY best_win DESC, total_won DESC LIMIT 30""").fetchall()
    return {"leaders":[dict(x) for x in rows]}

@app.post("/api/deposit")
def deposit(data: Deposit, x_telegram_init_data: str = Header(default="")):
    u = current_user(x_telegram_init_data)
    payload = "lg_" + secrets.token_urlsafe(16)
    with db() as c:
        c.execute("INSERT INTO orders(payload,user_id,amount,status) VALUES(?,?,?,'created')",
                  (payload,u["id"],data.amount))
    link = api_call("createInvoiceLink", {
        "title":"Пополнение LudoGift", "description":f"{data.amount} игровых звёзд на баланс",
        "payload":payload, "currency":"XTR", "prices":[{"label":f"{data.amount} ⭐","amount":data.amount}]
    })
    return {"url":link}

def debit(c, uid, amount):
    cur = c.execute("UPDATE users SET balance=balance-? WHERE user_id=? AND balance>=?",(amount,uid,amount))
    if cur.rowcount != 1:
        raise HTTPException(400,"Недостаточно звёзд на балансе")

def credit(c, uid, amount, note):
    c.execute("UPDATE users SET balance=balance+?, total_won=total_won+?, best_win=MAX(best_win,?) WHERE user_id=?",
              (amount,amount,amount,uid))
    c.execute("INSERT INTO transactions(user_id,kind,amount,note,created_at) VALUES(?,?,?,?,?)",
              (uid,"win",amount,note,int(time.time())))

def record_wager(c, uid, amount, note):
    c.execute("INSERT INTO transactions(user_id,kind,amount,note,created_at) VALUES(?,?,?,?,?)",
              (uid,"wager",-amount,note,int(time.time())))

def log_loss(c, uid, amount, note):
    if amount > 0:
        c.execute("UPDATE users SET total_lost=total_lost+? WHERE user_id=?",(amount,uid))

CASE_TYPES = {
    "starter": {"name":"Стартовый кейс", "price":25, "item_chance":0.07,
                "items":[("gold_ticket","Золотой билет","Редкий","🎟️",75,55),("pixel_cat","Пиксельный кот","Обычный","🐱",35,45)]},
    "gold": {"name":"Золотой кейс", "price":100, "item_chance":0.13,
             "items":[("gold_ticket","Золотой билет","Редкий","🎟️",150,45),("neon_dragon","Неоновый дракон","Эпический","🐉",350,35),("star_crown","Звёздная корона","Легендарный","👑",800,20)]},
    "diamond": {"name":"Алмазный кейс", "price":250, "item_chance":0.20,
                "items":[("neon_dragon","Неоновый дракон","Эпический","🐉",500,40),("star_crown","Звёздная корона","Легендарный","👑",1200,40),("cosmic_gift","Космический подарок","Мифический","💎",3000,20)]}
}

@app.get("/api/inventory")
def get_inventory(x_telegram_init_data: str = Header(default="")):
    u = current_user(x_telegram_init_data or tg_web_app_data)
    with db() as c:
        rows=c.execute("SELECT id,item_key,item_name,rarity,emoji,sell_value,acquired_at FROM inventory WHERE user_id=? AND status='owned' ORDER BY id DESC",(u["id"],)).fetchall()
    return {"items":[dict(x) for x in rows]}

@app.post("/api/inventory/{item_id}/sell")
def sell_inventory_item(item_id:int, x_telegram_init_data: str = Header(default="")):
    u=current_user(x_telegram_init_data); uid=u["id"]
    with db() as c:
        item=c.execute("SELECT * FROM inventory WHERE id=? AND user_id=? AND status='owned'",(item_id,uid)).fetchone()
        if not item: raise HTTPException(404,"Предмет не найден или уже продан")
        cur=c.execute("UPDATE inventory SET status='sold' WHERE id=? AND user_id=? AND status='owned'",(item_id,uid))
        if cur.rowcount!=1: raise HTTPException(409,"Предмет уже продан")
        credit(c,uid,item["sell_value"],f"Продажа: {item['item_name']}")
        bal=c.execute("SELECT balance FROM users WHERE user_id=?",(uid,)).fetchone()["balance"]
    return {"ok":True,"sold":item["item_name"],"amount":item["sell_value"],"balance":bal}

@app.post("/api/case")
def open_case(data: CaseOpen, x_telegram_init_data: str = Header(default="")):
    u=current_user(x_telegram_init_data); uid=u["id"]
    if data.case_type not in CASE_TYPES: raise HTTPException(400,"Неизвестный кейс")
    case=CASE_TYPES[data.case_type]; bet=case["price"]; prize=0; dropped=None
    with db() as c:
        debit(c,uid,bet)
        record_wager(c,uid,bet,case["name"])
        if random.random() < case["item_chance"]:
            pool=case["items"]
            chosen=random.choices(pool,weights=[x[5] for x in pool],k=1)[0]
            key,name,rarity,emoji,sell_value,_weight=chosen
            cur=c.execute("INSERT INTO inventory(user_id,item_key,item_name,rarity,emoji,sell_value,acquired_at,status) VALUES(?,?,?,?,?,?,?,'owned')",
                          (uid,key,name,rarity,emoji,sell_value,int(time.time())))
            dropped={"id":cur.lastrowid,"name":name,"rarity":rarity,"emoji":emoji,"sell_value":sell_value}
            c.execute("INSERT INTO transactions(user_id,kind,amount,note,created_at) VALUES(?,?,?,?,?)",
                      (uid,"item",0,f"Выпал предмет: {name}",int(time.time())))
            log_loss(c,uid,bet,case["name"])
        else:
            prize=random.choices([0,int(bet*.5),bet,bet*2,bet*5,bet*12],weights=[34,18,24,15,7,2])[0]
            if prize: credit(c,uid,prize,case["name"])
            log_loss(c,uid,max(0,bet-prize),case["name"])
        bal=c.execute("SELECT balance FROM users WHERE user_id=?",(uid,)).fetchone()["balance"]
    if dropped:
        notify_all(f"🎉 {u.get('first_name','Игрок')} выбил коллекционный предмет {dropped['emoji']} {dropped['name']} ({dropped['rarity']}) из кейса {case['name']}!")
        notify_owner(f"🎁 NFT-предмет: {u.get('first_name','')} (ID {uid}) выбил {dropped['name']}")
    elif prize >= BIG_WIN_THRESHOLD:
        notify_big_win(u,case["name"],prize,bet)
    else:
        notify_owner(f"🎁 Кейсы: игрок {u.get('first_name','')} (ID {uid}) — кейс {case['name']}, ставка {bet} ⭐, результат {prize} ⭐")
    return {"prize":prize,"item":dropped,"balance":bal,
            "message":f"Выпал предмет: {dropped['name']}" if dropped else ("Пусто" if not prize else f"Выигрыш {prize} ⭐"),
            "case_name":case["name"],"price":bet}

@app.post("/api/upgrade")
def upgrade(data: UpgradeBet, x_telegram_init_data: str = Header(default="")):
    u=current_user(x_telegram_init_data); uid=u["id"]; bet=data.amount
    targets={"rare":(0.45,2.0),"epic":(0.22,4.0),"legendary":(0.08,10.0)}
    if data.target not in targets: raise HTTPException(400,"Неизвестная редкость")
    chance,mult=targets[data.target]
    with db() as c:
        debit(c,uid,bet)
        record_wager(c,uid,bet,"Апгрейд")
        win=random.random() < chance
        payout=int(bet*mult*float(get_setting("boost","1.0"))) if win else 0
        if payout: credit(c,uid,payout,"Апгрейд")
        log_loss(c,uid,max(0,bet-payout),"Апгрейд")
        bal=c.execute("SELECT balance FROM users WHERE user_id=?",(uid,)).fetchone()["balance"]
    if payout >= BIG_WIN_THRESHOLD: notify_big_win(u,"Апгрейд",payout,bet)
    else: notify_owner(f"⬆️ Апгрейд: игрок {u.get('first_name','')} (ID {uid}) — {'победа' if win else 'проигрыш'}, ставка {bet} ⭐, выплата {payout} ⭐")
    return {"win":win,"payout":payout,"chance":chance,"balance":bal}

@app.post("/api/battle")
def battle(data: GameBet, x_telegram_init_data: str = Header(default="")):
    u=current_user(x_telegram_init_data); uid=u["id"]; bet=data.amount
    with db() as c:
        debit(c,uid,bet)
        record_wager(c,uid,bet,"Битва")
        win=random.random() < 0.48
        payout=bet*2 if win else 0
        if payout: credit(c,uid,payout,"Битва")
        log_loss(c,uid,max(0,bet-payout),"Битва")
        bal=c.execute("SELECT balance FROM users WHERE user_id=?",(uid,)).fetchone()["balance"]
    if payout >= BIG_WIN_THRESHOLD: notify_big_win(u,"Битва",payout,bet)
    else: notify_owner(f"⚔️ Битва: игрок {u.get('first_name','')} (ID {uid}) — {'победа' if win else 'проигрыш'}, ставка {bet} ⭐, выплата {payout} ⭐")
    return {"win":win,"payout":payout,"balance":bal}

@app.post("/api/crash/start")
def crash_start(data: GameBet, x_telegram_init_data: str = Header(default="")):
    u=current_user(x_telegram_init_data); uid=u["id"]; bet=data.amount
    gid=secrets.token_urlsafe(10)
    # A crash point is fixed on the server and never sent to the client.
    crash_at=min(20.0, max(1.0, random.expovariate(1/1.8)+1))
    with db() as c:
        debit(c,uid,bet)
        record_wager(c,uid,bet,"Краш")
        c.execute("INSERT INTO crash_games VALUES(?,?,?,?,'active',?)",(gid,uid,bet,crash_at,int(time.time())))
    return {"game_id":gid,"started_at":int(time.time()),"balance":get_balance(uid)}

def get_balance(uid):
    with db() as c:
        return c.execute("SELECT balance FROM users WHERE user_id=?",(uid,)).fetchone()["balance"]

@app.post("/api/crash/cashout")
def crash_cashout(data: dict, x_telegram_init_data: str = Header(default="")):
    u=current_user(x_telegram_init_data); uid=u["id"]
    gid=str(data.get("game_id",""))
    with db() as c:
        g=c.execute("SELECT * FROM crash_games WHERE id=? AND user_id=? AND status='active'",(gid,uid)).fetchone()
        if not g: raise HTTPException(400,"Раунд уже завершён")
        elapsed=max(0,time.time()-g["created_at"])
        server_mult=min(20.0,1.0+elapsed*0.12)
        if server_mult >= g["crash_at"]:
            cur=c.execute("UPDATE crash_games SET status='crashed' WHERE id=? AND status='active'",(gid,))
            if cur.rowcount != 1: raise HTTPException(400,"Раунд уже завершён")
            log_loss(c,uid,g["wager"],"Краш")
            notify_owner(f"📉 Краш: игрок {u.get('first_name','')} (ID {uid}) проиграл {g['wager']} ⭐")
            bal=c.execute("SELECT balance FROM users WHERE user_id=?",(uid,)).fetchone()["balance"]
            return {"win":False,"payout":0,"balance":bal}
        payout=int(g["wager"]*server_mult)
        cur=c.execute("UPDATE crash_games SET status='cashed' WHERE id=? AND status='active'",(gid,))
        if cur.rowcount != 1: raise HTTPException(400,"Раунд уже завершён")
        credit(c,uid,payout,"Краш")
        if payout >= BIG_WIN_THRESHOLD: notify_big_win(u,"Краш",payout,g["wager"])
        else: notify_owner(f"📈 Краш: игрок {u.get('first_name','')} (ID {uid}) выиграл {payout} ⭐")
        bal=c.execute("SELECT balance FROM users WHERE user_id=?",(uid,)).fetchone()["balance"]
        return {"win":True,"payout":payout,"multiplier":round(server_mult,2),"balance":bal}

@app.post("/api/withdraw")
def withdraw(data: WithdrawRequest, x_telegram_init_data: str = Header(default="")):
    u=current_user(x_telegram_init_data); uid=u["id"]
    with db() as c:
        debit(c,uid,data.amount)
        cur=c.execute("INSERT INTO withdrawals(user_id,amount,destination,status,created_at) VALUES(?,?,?,'pending',?)",
                      (uid,data.amount,data.destination,int(time.time())))
        c.execute("INSERT INTO transactions(user_id,kind,amount,note,created_at) VALUES(?,?,?,?,?)",
                  (uid,"withdraw",-data.amount,"Заявка на вывод",int(time.time())))
        wid=cur.lastrowid
    notify_owner(f"📤 Заявка на вывод #{wid}\nИгрок: {u.get('first_name')} (@{u.get('username','')}, ID {uid})\nСумма: {data.amount} ⭐\nРеквизиты: {data.destination}")
    return {"ok":True,"request_id":wid,"balance":get_balance(uid)}

def notify_owner(message):
    try:
        requests.post(f"{BOT_API_BASE}/bot{BOT_TOKEN}/sendMessage",
                     json={"chat_id":OWNER_ID,"text":message},timeout=10)
    except Exception:
        pass

def notify_all(message):
    """Send a public event to every player known to this Mini App, in background."""
    if not BOT_TOKEN: return
    def worker():
        with db() as c:
            ids=[r[0] for r in c.execute("SELECT user_id FROM users").fetchall()]
        for uid in ids:
            try:
                requests.post(f"{BOT_API_BASE}/bot{BOT_TOKEN}/sendMessage",
                              json={"chat_id":uid,"text":message},timeout=8)
            except Exception:
                pass
            time.sleep(0.06)
    threading.Thread(target=worker,daemon=True).start()

def notify_big_win(user,game,payout,bet):
    name=user.get("first_name") or "Игрок"
    notify_all(f"🏆 КРУПНАЯ ПОБЕДА!\n{name} выиграл {payout} ⭐ в игре «{game}» со ставки {bet} ⭐!")
    notify_owner(f"🏆 Крупная победа: {name} (ID {user['id']}) — {game}: выплата {payout} ⭐ со ставки {bet} ⭐")

def is_owner_id(uid):
    return int(uid) == OWNER_ID

def is_admin(u):
    uid = int(u["id"])
    if uid == OWNER_ID:
        return
    with db() as c:
        row = c.execute("SELECT 1 FROM admins WHERE user_id=?", (uid,)).fetchone()
    if not row:
        raise HTTPException(403,"Нет доступа")

def require_owner(u):
    if int(u["id"]) != OWNER_ID:
        raise HTTPException(403,"Только владелец может управлять администраторами")

@app.post("/api/admin/unlock")
def admin_unlock(data: AdminUnlock, x_telegram_init_data: str = Header(default="")):
    u=current_user(x_telegram_init_data); is_admin(u)
    if not ADMIN_SECRET: raise HTTPException(503,"Задай ADMIN_SECRET в переменных Railway")
    if not hmac.compare_digest(data.password,ADMIN_SECRET): raise HTTPException(403,"Неверное секретное слово")
    return {"ok":True}

@app.get("/api/admin/admins")
def admin_list(x_telegram_init_data: str = Header(default="")):
    u = current_user(x_telegram_init_data); is_admin(u); require_owner(u)
    with db() as c:
        rows = c.execute("SELECT a.user_id, a.username, a.granted_by, a.created_at, u.first_name FROM admins a LEFT JOIN users u ON u.user_id=a.user_id ORDER BY a.created_at DESC").fetchall()
    return {"admins":[dict(r) for r in rows]}

@app.post("/api/admin/admins")
def admin_add(data: AdminRoleChange, x_telegram_init_data: str = Header(default="")):
    u = current_user(x_telegram_init_data); is_admin(u); require_owner(u)
    raw = data.identifier.strip()
    with db() as c:
        if raw.startswith("@") or not raw.lstrip("+").isdigit():
            username = raw.lstrip("@").lower()
            row = c.execute("SELECT user_id,username FROM users WHERE lower(username)=?", (username,)).fetchone()
        else:
            uid = int(raw)
            if uid <= 0:
                raise HTTPException(400,"Некорректный Mechagram ID")
            row = c.execute("SELECT user_id,username FROM users WHERE user_id=?", (uid,)).fetchone()
            if not row:
                c.execute("INSERT INTO users(user_id,username,first_name,created_at) VALUES(?,?,?,?)",
                          (uid,"","Игрок",int(time.time())))
                row = {"user_id":uid,"username":""}
        if not row:
            raise HTTPException(404,"Пользователь с таким username не найден. Он должен хотя бы раз запустить бота /start.")
        uid = int(row["user_id"])
        if uid == OWNER_ID:
            raise HTTPException(400,"Владелец уже имеет полный доступ")
        c.execute("INSERT OR IGNORE INTO admins(user_id,username,granted_by,created_at) VALUES(?,?,?,?)",
                  (uid,row["username"] or "",int(u["id"]),int(time.time())))
    return {"ok":True,"user_id":uid,"username":row["username"] or ""}

@app.delete("/api/admin/admins/{admin_id}")
def admin_remove(admin_id: int, x_telegram_init_data: str = Header(default="")):
    u = current_user(x_telegram_init_data); is_admin(u); require_owner(u)
    if admin_id == OWNER_ID:
        raise HTTPException(400,"Нельзя снять права владельца")
    with db() as c:
        cur = c.execute("DELETE FROM admins WHERE user_id=?", (admin_id,))
    if cur.rowcount == 0:
        raise HTTPException(404,"Администратор не найден")
    return {"ok":True}

@app.get("/api/admin/withdrawals")
def admin_withdrawals(x_telegram_init_data: str = Header(default="")):
    u=current_user(x_telegram_init_data); is_admin(u)
    with db() as c:
        rows=c.execute("""SELECT w.*,u.username,u.first_name FROM withdrawals w
          JOIN users u ON u.user_id=w.user_id WHERE w.status='pending' ORDER BY w.id DESC""").fetchall()
    return {"requests":[dict(x) for x in rows]}

@app.post("/api/admin/withdrawals/{wid}/{action}")
def admin_withdraw_action(wid:int,action:str,x_telegram_init_data: str = Header(default="")):
    u=current_user(x_telegram_init_data); is_admin(u)
    if action not in ("approve","cancel"): raise HTTPException(400,"Неверное действие")
    with db() as c:
        w=c.execute("SELECT * FROM withdrawals WHERE id=? AND status='pending'",(wid,)).fetchone()
        if not w: raise HTTPException(404,"Заявка не найдена")
        if action=="cancel":
            c.execute("UPDATE users SET balance=balance+? WHERE user_id=?",(w["amount"],w["user_id"]))
            c.execute("UPDATE withdrawals SET status='cancelled' WHERE id=?",(wid,))
        else:
            c.execute("UPDATE withdrawals SET status='approved' WHERE id=?",(wid,))
    return {"ok":True}

@app.post("/api/admin/grant")
def admin_grant(data:AdminGrant,x_telegram_init_data:str=Header(default="")):
    u=current_user(x_telegram_init_data); is_admin(u)
    if abs(data.amount)>10000000: raise HTTPException(400,"Слишком большая сумма")
    with db() as c:
        exists=c.execute("SELECT 1 FROM users WHERE user_id=?",(data.user_id,)).fetchone()
        if not exists: raise HTTPException(404,"Игрок не найден")
        if data.amount < 0:
            debit(c,data.user_id,-data.amount)
            c.execute("INSERT INTO transactions(user_id,kind,amount,note,created_at) VALUES(?,?,?,?,?)",
                      (data.user_id,"admin",data.amount,"Списано администратором",int(time.time())))
        elif data.amount > 0:
            c.execute("UPDATE users SET balance=balance+? WHERE user_id=?",(data.amount,data.user_id))
            c.execute("INSERT INTO transactions(user_id,kind,amount,note,created_at) VALUES(?,?,?,?,?)",
                      (data.user_id,"admin",data.amount,"Выдано администратором",int(time.time())))
    return {"ok":True}

@app.post("/api/admin/boost")
def admin_boost(data:AdminBoost,x_telegram_init_data:str=Header(default="")):
    u=current_user(x_telegram_init_data); is_admin(u); set_setting("boost",data.multiplier)
    return {"ok":True,"multiplier":data.multiplier}

@app.post("/api/admin/auto-withdraw")
def admin_auto(data:AdminAuto,x_telegram_init_data:str=Header(default="")):
    u=current_user(x_telegram_init_data); is_admin(u); set_setting("auto_withdraw",int(data.enabled))
    return {"ok":True,"enabled":data.enabled}

@app.post("/api/admin/streamer")
def admin_streamer(data:AdminStreamer,x_telegram_init_data:str=Header(default="")):
    u=current_user(x_telegram_init_data); is_admin(u)
    with db() as c:
        cur=c.execute("UPDATE users SET streamer=? WHERE user_id=?",(int(data.enabled),data.user_id))
        if cur.rowcount != 1: raise HTTPException(404,"Игрок не найден")
    return {"ok":True}


@app.post("/api/game/{game}")
def extra_game(game: str, data: ExtraGameBet, x_telegram_init_data: str = Header(default="")):
    """Server-side resolution for the additional mini games."""
    allowed = {"keno", "limbo", "slot", "cards", "darts", "cow", "plinko"}
    if game not in allowed:
        raise HTTPException(404, "Игра не найдена")
    u = current_user(x_telegram_init_data); uid = u["id"]; bet = data.amount
    boost = float(get_setting("boost", "1.0"))
    details = {}
    if game == "keno":
        chosen = random.sample(range(1, 26), 10)
        drawn = random.sample(range(1, 26), 10)
        hits = len(set(chosen) & set(drawn))
        table = {0:0,1:0,2:0,3:0,4:0,5:0.5,6:1,7:2,8:5,9:15,10:30}
        mult = table[hits]; details = {"hits":hits,"numbers":sorted(drawn),"chosen":sorted(chosen),"multiplier":mult}
    elif game == "limbo":
        target = float(data.target)
        target = min(20.0, max(1.1, target))
        win = random.random() < (0.985 / target)
        mult = target if win else 0
        details = {"target":target,"multiplier":mult}
    elif game == "slot":
        symbols = ["🍒","🍋","🍇","⭐","💎"]
        reels = [random.choice(symbols) for _ in range(3)]
        mult = (12 if reels[0] == reels[1] == reels[2] == "💎" else
                8 if reels[0] == reels[1] == reels[2] else
                3 if len(set(reels)) == 1 else
                1.5 if len(set(reels)) == 2 else 0)
        details = {"reels":reels,"multiplier":mult}
    elif game == "cards":
        choice = str(data.choice)
        choice = choice if choice in ("red","black") else "red"
        card = random.choice(["red","black"])
        mult = 1.95 if card == choice else 0
        details = {"choice":choice,"card":card,"multiplier":mult}
    elif game == "darts":
        score = random.choices([0, 1, 2, 3, 5, 10], weights=[20,22,22,20,12,4])[0]
        mult = {0:0,1:0,2:0.5,3:1,5:2,10:5}[score]
        details = {"score":score,"multiplier":mult}
    elif game == "cow":
        mult = random.choices([0,0.5,1,1.5,2,3,5,10], weights=[30,15,20,14,10,6,4,1])[0]
        details = {"multiplier":mult,"cow":random.choice(["🐄","🐮","🐄✨"])}
    else:  # plinko
        bucket = random.choices(range(9), weights=[1,3,8,15,24,24,15,8,2])[0]
        multipliers = [10,5,2,1.5,1,1,1.5,5,10]
        mult = multipliers[bucket]
        details = {"bucket":bucket,"multiplier":mult}
    payout = int(bet * mult * boost) if mult > 0 else 0
    with db() as c:
        debit(c, uid, bet)
        game_name={"keno":"Кено","limbo":"Лимбо","slot":"Мини-слот","cards":"Карты","darts":"Дартс","cow":"Коровка","plinko":"Плинко"}[game]
        record_wager(c,uid,bet,game_name)
        if payout: credit(c, uid, payout, game_name)
        log_loss(c, uid, max(0,bet-payout), game_name)
        bal = c.execute("SELECT balance FROM users WHERE user_id=?", (uid,)).fetchone()["balance"]
    if payout >= BIG_WIN_THRESHOLD: notify_big_win(u,game_name,payout,bet)
    return {"win":payout>0,"payout":payout,"balance":bal,**details}

@app.get("/api/admin/overview")
def admin_overview(x_telegram_init_data: str = Header(default="")):
    u=current_user(x_telegram_init_data); is_admin(u)
    with db() as c:
        users=c.execute("SELECT COUNT(*) n, COALESCE(SUM(balance),0) balance FROM users").fetchone()
        tx=c.execute("SELECT COALESCE(SUM(CASE WHEN kind='wager' THEN -amount ELSE 0 END),0) wagers, COALESCE(SUM(CASE WHEN kind='win' THEN amount ELSE 0 END),0) wins FROM transactions WHERE kind IN ('wager','win')").fetchone()
        recent=c.execute("SELECT user_id,username,first_name,balance,best_win,total_won,total_lost FROM users ORDER BY created_at DESC LIMIT 20").fetchall()
    return {"users":users["n"],"total_balance":users["balance"],"wagers":tx["wagers"],"wins":tx["wins"],
            "auto_withdraw":get_setting("auto_withdraw","0")=="1","players":[dict(r) for r in recent],"is_owner":int(u["id"])==OWNER_ID}

@app.post("/api/admin/player")
def admin_player(data: dict, x_telegram_init_data: str = Header(default="")):
    u=current_user(x_telegram_init_data); is_admin(u)
    uid=int(data.get("user_id",0))
    with db() as c:
        row=c.execute("SELECT user_id,username,first_name,balance,best_win,total_won,total_lost,streamer FROM users WHERE user_id=?",(uid,)).fetchone()
    if not row: raise HTTPException(404,"Игрок не найден")
    return {"player":dict(row)}

@app.post("/api/admin/setting")
def admin_setting(data: dict, x_telegram_init_data: str = Header(default="")):
    u=current_user(x_telegram_init_data); is_admin(u)
    key=str(data.get("key",""))
    if key not in ("boost","auto_withdraw"): raise HTTPException(400,"Недопустимая настройка")
    value=data.get("value")
    if key=="boost":
        value=float(value)
        if not 0.1 <= value <= 5: raise HTTPException(400,"Буст должен быть от 0.1 до 5")
    else:
        value="1" if bool(value) else "0"
    set_setting(key,value)
    return {"ok":True,"key":key,"value":value}

# Broadcasts are sent from this same Railway process. A small delay is used
# between recipients to avoid flooding the platform API.
_broadcast_lock = threading.Lock()


def _broadcast_send_one(row, user_id):
    payload = {"chat_id": user_id}
    if row["button_text"] and row["button_url"]:
        payload["reply_markup"] = {"inline_keyboard": [[{
            "text": row["button_text"], "url": row["button_url"]
        }]]}
    if row["photo_url"]:
        payload.update({"photo": row["photo_url"], "caption": row["message"][:1024]})
        method = "sendPhoto"
    else:
        payload["text"] = row["message"]
        method = "sendMessage"
    try:
        response = requests.post(f"{BOT_API_BASE}/bot{BOT_TOKEN}/{method}", json=payload, timeout=20)
        data = response.json()
        return response.ok and bool(data.get("ok"))
    except Exception:
        return False


def _run_broadcast(broadcast_id):
    if not _broadcast_lock.acquire(blocking=False):
        with db() as c:
            c.execute("UPDATE broadcasts SET status='interrupted',finished_at=? WHERE id=? AND status='running'",
                      (int(time.time()), broadcast_id))
        return
    try:
        with db() as c:
            campaign = c.execute("SELECT * FROM broadcasts WHERE id=?", (broadcast_id,)).fetchone()
            if not campaign: return
            recipients = [r[0] for r in c.execute("SELECT user_id FROM users ORDER BY user_id").fetchall()]
            c.execute("UPDATE broadcasts SET total=? WHERE id=?", (len(recipients), broadcast_id))
        for user_id in recipients:
            with db() as c:
                state = c.execute("SELECT stop_requested,status FROM broadcasts WHERE id=?", (broadcast_id,)).fetchone()
            if not state or state["stop_requested"] or state["status"] != "running":
                break
            ok = _broadcast_send_one(campaign, user_id)
            with db() as c:
                c.execute("UPDATE broadcasts SET sent=sent+?, failed=failed+? WHERE id=?",
                          (1 if ok else 0, 0 if ok else 1, broadcast_id))
            time.sleep(0.10)
        with db() as c:
            current = c.execute("SELECT stop_requested FROM broadcasts WHERE id=?", (broadcast_id,)).fetchone()
            final_status = "stopped" if current and current["stop_requested"] else "finished"
            c.execute("UPDATE broadcasts SET status=?,finished_at=? WHERE id=?",
                      (final_status, int(time.time()), broadcast_id))
    finally:
        _broadcast_lock.release()


@app.post("/api/admin/broadcast/create")
def admin_broadcast_create(data: BroadcastCreate, x_telegram_init_data: str = Header(default="")):
    u=current_user(x_telegram_init_data); is_admin(u)
    message = data.message.strip()
    if not message: raise HTTPException(400,"Текст рассылки не может быть пустым")
    photo = data.photo_url.strip()
    button_text = data.button_text.strip()
    button_url = data.button_url.strip()
    if photo and not photo.startswith("https://"):
        raise HTTPException(400,"Ссылка на фото должна начинаться с https://")
    if photo and len(message) > 1024:
        raise HTTPException(400,"Для рассылки с фото текст должен быть не длиннее 1024 символов")
    if bool(button_text) != bool(button_url):
        raise HTTPException(400,"Заполни и текст кнопки, и ссылку")
    if button_url and not button_url.startswith(("https://", "http://")):
        raise HTTPException(400,"Ссылка кнопки должна начинаться с http:// или https://")
    with db() as c:
        cur=c.execute("INSERT INTO broadcasts(message,photo_url,button_text,button_url,status,created_at) VALUES(?,?,?,?, 'draft', ?)",
                      (message,photo,button_text,button_url,int(time.time())))
        bid=cur.lastrowid
        total=c.execute("SELECT COUNT(*) FROM users").fetchone()[0]
    return {"ok":True,"id":bid,"recipients":total,"status":"draft"}


@app.post("/api/admin/broadcast/{broadcast_id}/start")
def admin_broadcast_start(broadcast_id:int, x_telegram_init_data: str = Header(default="")):
    u=current_user(x_telegram_init_data); is_admin(u)
    if _broadcast_lock.locked(): raise HTTPException(409,"Другая рассылка ещё выполняется")
    with db() as c:
        active=c.execute("SELECT 1 FROM broadcasts WHERE status='running' LIMIT 1").fetchone()
        if active: raise HTTPException(409,"Другая рассылка ещё выполняется")
        row=c.execute("SELECT * FROM broadcasts WHERE id=?",(broadcast_id,)).fetchone()
        if not row: raise HTTPException(404,"Рассылка не найдена")
        if row["status"] != "draft": raise HTTPException(400,"Эту рассылку уже запускали")
        c.execute("UPDATE broadcasts SET status='running',stop_requested=0 WHERE id=?",(broadcast_id,))
    threading.Thread(target=_run_broadcast,args=(broadcast_id,),daemon=True).start()
    return {"ok":True,"status":"running"}


@app.post("/api/admin/broadcast/{broadcast_id}/stop")
def admin_broadcast_stop(broadcast_id:int, x_telegram_init_data: str = Header(default="")):
    u=current_user(x_telegram_init_data); is_admin(u)
    with db() as c:
        row=c.execute("SELECT status FROM broadcasts WHERE id=?",(broadcast_id,)).fetchone()
        if not row: raise HTTPException(404,"Рассылка не найдена")
        if row["status"] == "running":
            c.execute("UPDATE broadcasts SET stop_requested=1 WHERE id=?",(broadcast_id,))
    return {"ok":True,"status":"stopping" if row["status"]=="running" else row["status"]}


@app.get("/api/admin/broadcast/status")
def admin_broadcast_status(x_telegram_init_data: str = Header(default="")):
    u=current_user(x_telegram_init_data); is_admin(u)
    with db() as c:
        row=c.execute("SELECT * FROM broadcasts ORDER BY id DESC LIMIT 1").fetchone()
        total=c.execute("SELECT COUNT(*) FROM users").fetchone()[0]
    return {"latest":dict(row) if row else None,"users":total}


@app.post("/api/admin/broadcast/stop-latest")
def admin_broadcast_stop_latest(x_telegram_init_data: str = Header(default="")):
    u=current_user(x_telegram_init_data); is_admin(u)
    with db() as c:
        row=c.execute("SELECT id,status FROM broadcasts ORDER BY id DESC LIMIT 1").fetchone()
        if not row: raise HTTPException(404,"Рассылок ещё нет")
        if row["status"] == "running":
            c.execute("UPDATE broadcasts SET stop_requested=1 WHERE id=?",(row["id"],))
    return {"ok":True,"status":"stopping" if row["status"]=="running" else row["status"]}


_crash_reaper_started = False

def _crash_reaper():
    while True:
        try:
            now=time.time()
            with db() as c:
                rows=c.execute("SELECT id,user_id,wager,crash_at,created_at FROM crash_games WHERE status='active'").fetchall()
                for game in rows:
                    server_mult=min(20.0,1.0+max(0.0,now-game["created_at"])*0.12)
                    if server_mult >= game["crash_at"]:
                        cur=c.execute("UPDATE crash_games SET status='crashed' WHERE id=? AND status='active'",(game["id"],))
                        if cur.rowcount == 1:
                            log_loss(c,game["user_id"],game["wager"],"Краш")
        except Exception:
            pass
        time.sleep(1)


@app.on_event("startup")
def startup():
    global _crash_reaper_started
    init_db()
    # A Railway restart cannot resume an in-flight broadcast worker.
    with db() as c:
        c.execute("UPDATE broadcasts SET status='interrupted',finished_at=? WHERE status='running'",(int(time.time()),))
    if not _crash_reaper_started:
        threading.Thread(target=_crash_reaper,daemon=True).start()
        _crash_reaper_started=True
