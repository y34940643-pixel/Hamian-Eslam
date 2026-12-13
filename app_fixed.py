from flask import Flask, render_template, request, jsonify, session
import sqlite3, os, random, time, uuid
from functools import wraps

BASE = "/storage/emulated/0/Download/Hamian_Eslam_Complete_Pydroid/Hamian_Eslam_Complete"
DB_PATH = os.path.join(BASE, "database.db")
app = Flask(__name__, template_folder=os.path.join(BASE, "templates"))
app.secret_key = os.environ.get("HAMIAN_SECRET", "replace-this-secret-key")
ADMIN_PASSWORD = os.environ.get("HAMIAN_ADMIN_PASSWORD", "1234")

QUESTIONS = [
    {"q":"کدام سوره به «قلب قرآن» معروف است؟","options":["سوره بقره","سوره یس","سوره حمد","سوره رحمن"],"answer":1},
    {"q":"قرآن کریم دارای چند سوره است؟","options":["۱۱۰ سوره","۱۲۰ سوره","۱۱۴ سوره","۱۰۸ سوره"],"answer":2},
    {"q":"کوتاه‌ترین سوره قرآن کریم کدام است؟","options":["کوثر","توحید","عصر","نصر"],"answer":0},
    {"q":"کدام سوره بدون بسم‌الله آغاز می‌شود؟","options":["انفال","توبه","احزاب","نمل"],"answer":1},
    {"q":"طولانی‌ترین سوره قرآن کدام است؟","options":["آل عمران","نساء","مائده","بقره"],"answer":3}
]

def connect():
    c = sqlite3.connect(DB_PATH)
    c.row_factory = sqlite3.Row
    return c

def init_db():
    with connect() as c:
        c.executescript("""
        CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY AUTOINCREMENT,name TEXT NOT NULL,phone TEXT UNIQUE NOT NULL,score INTEGER NOT NULL DEFAULT 0);
        CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY,value TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS tasks(id INTEGER PRIMARY KEY AUTOINCREMENT,title TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS maddahis(id INTEGER PRIMARY KEY AUTOINCREMENT,title TEXT NOT NULL,artist TEXT,url TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS counters(owner TEXT PRIMARY KEY,count INTEGER NOT NULL DEFAULT 0);
        CREATE TABLE IF NOT EXISTS task_checks(owner TEXT NOT NULL,task_id INTEGER NOT NULL,day TEXT NOT NULL,PRIMARY KEY(owner,task_id,day));
        """)
        defaults = {
            "prize1":"کمک‌هزینه سفر مشهد مقدس",
            "prize2":"قرآن نفیس به همراه جایزه نقدی",
            "prize3":"کارت هدیه فرهنگی"
        }
        for k,v in defaults.items():
            c.execute("INSERT OR IGNORE INTO settings VALUES(?,?)",(k,v))
        if c.execute("SELECT COUNT(*) FROM tasks").fetchone()[0] == 0:
            c.executemany("INSERT INTO tasks(title) VALUES(?)",[
                ("قرائت روزانه یک صفحه قرآن کریم",),
                ("فرستادن ۱۰۰ صلوات به نیت تعجیل در فرج",),
                ("شرکت در مسابقه هفتگی قرآنی",)])
        if c.execute("SELECT COUNT(*) FROM maddahis").fetchone()[0] == 0:
            c.execute("INSERT INTO maddahis(title,artist,url) VALUES(?,?,?)",
                ("تلاوت و مناجات نمونه","مجموعه حامیان اسلام","https://server8.mp3quran.net/afs/001.mp3"))

def owner_key():
    if session.get("user_id"):
        return "user:" + str(session["user_id"])
    if not session.get("guest_id"):
        session["guest_id"] = uuid.uuid4().hex
    return "guest:" + session["guest_id"]

def admin_only(fn):
    @wraps(fn)
    def wrapped(*a,**kw):
        if not session.get("is_admin"):
            return jsonify(ok=False,error="ابتدا وارد مدیریت شوید."),401
        return fn(*a,**kw)
    return wrapped

@app.route("/")
def index():
    return render_template("index.html")

@app.get("/api/data")
def data():
    with connect() as c:
        settings = {r["key"]:r["value"] for r in c.execute("SELECT * FROM settings")}
        tasks = [dict(r) for r in c.execute("SELECT id,title FROM tasks ORDER BY id")]
        maddahis = [dict(r) for r in c.execute("SELECT id,title,artist,url FROM maddahis ORDER BY id DESC")]
        rows = c.execute("SELECT count FROM counters WHERE owner=?",(owner_key(),)).fetchone()
        count = rows["count"] if rows else 0
        day = time.strftime("%Y-%m-%d")
        checked = [r["task_id"] for r in c.execute("SELECT task_id FROM task_checks WHERE owner=? AND day=?",(owner_key(),day))]
    return jsonify(settings=settings,tasks=tasks,maddahis=maddahis,salawat=count,checked=checked)

@app.post("/api/auth/send")
def send_code():
    d=request.get_json(silent=True) or {}
    name=(d.get("name") or "").strip()
    phone=(d.get("phone") or "").strip()
    if len(name)<2 or len(phone)<10:
        return jsonify(ok=False,error="نام و شماره موبایل معتبر وارد کنید."),400
    code=f"{random.randint(0,9999):04d}"
    session["pending"]={"name":name,"phone":phone}
    session["otp"]=code
    session["otp_time"]=time.time()
    # آزمایشی: برای پیامک واقعی باید پنل پیامکی متصل شود.
    return jsonify(ok=True,demo_code=code,message="کد آزمایشی؛ پیامک واقعی ارسال نشده است.")

@app.post("/api/auth/verify")
def verify():
    d=request.get_json(silent=True) or {}
    if not session.get("pending") or time.time()-session.get("otp_time",0)>300:
        return jsonify(ok=False,error="کد منقضی شده؛ دوباره درخواست کد بدهید."),400
    if str(d.get("code","")).strip()!=session.get("otp"):
        return jsonify(ok=False,error="کد تأیید اشتباه است."),400
    p=session["pending"]
    with connect() as c:
        c.execute("INSERT INTO users(name,phone) VALUES(?,?) ON CONFLICT(phone) DO UPDATE SET name=excluded.name",(p["name"],p["phone"]))
        u=c.execute("SELECT id,name,phone,score FROM users WHERE phone=?",(p["phone"],)).fetchone()
    session["user_id"]=u["id"]
    for k in ("pending","otp","otp_time"): session.pop(k,None)
    return jsonify(ok=True,user=dict(u))

@app.get("/api/me")
def me():
    if not session.get("user_id"): return jsonify(user=None)
    with connect() as c:
        u=c.execute("SELECT id,name,phone,score FROM users WHERE id=?",(session["user_id"],)).fetchone()
    return jsonify(user=dict(u) if u else None)

@app.post("/api/logout")
def logout():
    session.pop("user_id",None)
    return jsonify(ok=True)

@app.get("/api/leaderboard")
def leaderboard():
    with connect() as c:
        rows=c.execute("SELECT name,score FROM users ORDER BY score DESC,id LIMIT 20").fetchall()
    return jsonify(users=[dict(r) for r in rows])

@app.post("/api/quiz/start")
def quiz_start():
    session["quiz_index"]=0
    session["quiz_score"]=0
    session["quiz_done"]=False
    return jsonify(question=public_question(0),total=len(QUESTIONS))

def public_question(i):
    q=QUESTIONS[i]
    return {"q":q["q"],"options":q["options"],"number":i+1}

@app.post("/api/quiz/answer")
def quiz_answer():
    if session.get("quiz_done"): return jsonify(ok=False,error="این مسابقه تمام شده؛ دوباره شروع کنید."),400
    i=session.get("quiz_index",0)
    if i>=len(QUESTIONS): return jsonify(ok=False,error="مسابقه تمام شده است."),400
    d=request.get_json(silent=True) or {}
    try: choice=int(d.get("choice"))
    except (TypeError,ValueError): return jsonify(ok=False,error="پاسخ نامعتبر است."),400
    if choice<0 or choice>=len(QUESTIONS[i]["options"]): return jsonify(ok=False,error="گزینه نامعتبر است."),400
    if choice==QUESTIONS[i]["answer"]: session["quiz_score"]=session.get("quiz_score",0)+1
    i+=1
    session["quiz_index"]=i
    if i==len(QUESTIONS):
        score=session.get("quiz_score",0)
        session["quiz_done"]=True
        if session.get("user_id"):
            with connect() as c:
                c.execute("UPDATE users SET score=MAX(score,?) WHERE id=?",(score,session["user_id"]))
        return jsonify(done=True,score=score,total=len(QUESTIONS))
    return jsonify(done=False,question=public_question(i))

@app.post("/api/salawat")
def salawat():
    d=request.get_json(silent=True) or {}
    delta=int(d.get("delta",1))
    if delta not in (1,-1): return jsonify(ok=False),400
    owner=owner_key()
    with connect() as c:
        c.execute("INSERT OR IGNORE INTO counters(owner,count) VALUES(?,0)",(owner,))
        c.execute("UPDATE counters SET count=MAX(0,count+?) WHERE owner=?",(delta,owner))
        count=c.execute("SELECT count FROM counters WHERE owner=?",(owner,)).fetchone()["count"]
    return jsonify(ok=True,count=count)

@app.post("/api/tasks/<int:task_id>/check")
def task_check(task_id):
    owner=owner_key(); day=time.strftime("%Y-%m-%d")
    with connect() as c:
        exists=c.execute("SELECT id FROM tasks WHERE id=?",(task_id,)).fetchone()
        if not exists: return jsonify(ok=False,error="وظیفه پیدا نشد."),404
        c.execute("INSERT OR IGNORE INTO task_checks(owner,task_id,day) VALUES(?,?,?)",(owner,task_id,day))
    return jsonify(ok=True)

@app.post("/api/admin/login")
def admin_login():
    d=request.get_json(silent=True) or {}
    if str(d.get("password",""))!=ADMIN_PASSWORD:
        return jsonify(ok=False,error="رمز مدیریت اشتباه است."),401
    session["is_admin"]=True
    return jsonify(ok=True)

@app.post("/api/admin/logout")
def admin_logout():
    session.pop("is_admin",None)
    return jsonify(ok=True)

@app.get("/api/admin/users")
@admin_only
def admin_users():
    with connect() as c: rows=c.execute("SELECT id,name,phone,score FROM users ORDER BY id DESC").fetchall()
    return jsonify(users=[dict(r) for r in rows])

@app.delete("/api/admin/users/<int:uid>")
@admin_only
def delete_user(uid):
    with connect() as c: c.execute("DELETE FROM users WHERE id=?",(uid,))
    return jsonify(ok=True)

@app.post("/api/admin/prizes")
@admin_only
def save_prizes():
    d=request.get_json(silent=True) or {}
    with connect() as c:
        for k in ("prize1","prize2","prize3"):
            c.execute("INSERT INTO settings(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",(k,str(d.get(k,""))[:300]))
    return jsonify(ok=True)

@app.post("/api/admin/tasks")
@admin_only
def add_task():
    title=((request.get_json(silent=True) or {}).get("title") or "").strip()
    if not title: return jsonify(ok=False,error="عنوان وظیفه را وارد کنید."),400
    with connect() as c: cur=c.execute("INSERT INTO tasks(title) VALUES(?)",(title[:300],))
    return jsonify(ok=True,id=cur.lastrowid)

@app.delete("/api/admin/tasks/<int:tid>")
@admin_only
def delete_task(tid):
    with connect() as c: c.execute("DELETE FROM tasks WHERE id=?",(tid,))
    return jsonify(ok=True)

@app.post("/api/admin/maddahis")
@admin_only
def add_maddahi():
    d=request.get_json(silent=True) or {}
    title=(d.get("title") or "").strip(); artist=(d.get("artist") or "نامشخص").strip(); url=(d.get("url") or "").strip()
    if not title or not url.startswith(("https://","http://")): return jsonify(ok=False,error="عنوان و لینک معتبر لازم است."),400
    with connect() as c: cur=c.execute("INSERT INTO maddahis(title,artist,url) VALUES(?,?,?)",(title[:200],artist[:200],url[:1000]))
    return jsonify(ok=True,id=cur.lastrowid)

@app.delete("/api/admin/maddahis/<int:mid>")
@admin_only
def delete_maddahi(mid):
    with connect() as c: c.execute("DELETE FROM maddahis WHERE id=?",(mid,))
    return jsonify(ok=True)

if __name__=="__main__":
    init_db()
    print("\\nسامانه جامع حامیان اسلام آماده است.")
    print("در مرورگر باز کنید: http://127.0.0.1:5000")
    app.run(host="127.0.0.1",port=5000,debug=False)
