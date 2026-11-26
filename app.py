import os, io, csv, zipfile, sqlite3, secrets, datetime as dt
from functools import wraps
from flask import Flask, Response, send_from_directory, g, render_template, request, redirect, session, url_for, flash, abort
from werkzeug.security import generate_password_hash, check_password_hash
import engine, providers, summary
from curriculum import CURRICULUM, QCOUNT

BASE = os.path.dirname(os.path.abspath(__file__))
app = Flask(__name__)
app.config['MAX_CONTENT_LENGTH'] = 15 * 1024 * 1024
PRODUCTION = os.environ.get("PRODUCTION") == "1"
app.secret_key = os.environ.get("SECRET_KEY", "rota-guvenli-anahtar-2026")
app.config.update(SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Lax", SESSION_COOKIE_SECURE=PRODUCTION, PERMANENT_SESSION_LIFETIME=60 * 60 * 24 * 60)
DB_PATH = os.environ.get("DB_PATH", os.path.join(BASE, "lgs.db"))
UPLOADS = os.environ.get("UPLOAD_DIR", os.path.join(BASE, "uploads")); IMGEXT = {"image/jpeg": ".jpg", "image/png": ".png", "image/webp": ".webp", "audio/webm": ".webm", "audio/mp4": ".m4a", "audio/mpeg": ".mp3"}
STATUSES = ["Yapılmadı", "Devam ediyor", "Tamamlandı"]
SCHEMA = """
create table if not exists users(id integer primary key, email text unique, pw text, role text, name text, school text default '', grade int default 8,
 wd_hours real default 2, we_hours real default 3, weekend_on int default 1, strong text default '', weak text default '', goal text default '', code text, student_id int);
create table if not exists exams(id integer primary key, user_id int, name text, date text);
create table if not exists exam_subjects(exam_id int, subject text, d int, y int, b int);
create table if not exists exam_topics(exam_id int, subject text, topic text, wrong int, blank int default 0);
create table if not exists plans(id integer primary key, user_id int, week_start text, created text, notes text);
create table if not exists mistakes(id integer primary key, user_id int, subject text, topic text, note text, img text, audio text, status text default 'Açık', created text, next_review text);
create table if not exists notifications(id integer primary key, user_id int, kind text, key text, title text, body text, created text, read int default 0, unique(user_id,key));
create table if not exists tasks(id integer primary key, plan_id int, day int, subject text, topic text, kind text, count int, note text, status text default 'Yapılmadı');
create table if not exists moods(id integer primary key, user_id int, date text, energy int, focus int, unique(user_id, date));
create table if not exists pomodoro(id integer primary key, user_id int, minutes int, created text);
"""
def db():
    if "db" not in g:
        g.db = sqlite3.connect(DB_PATH); g.db.row_factory = sqlite3.Row; g.db.executescript(SCHEMA)
        for ddl in ("alter table mistakes add column audio text", "alter table mistakes add column next_review text", "alter table exam_topics add column blank int default 0"):
            try: g.db.execute(ddl)
            except sqlite3.OperationalError: pass
    return g.db

@app.teardown_appcontext
def close(e):
    d = g.pop("db", None)
    if d: d.commit(); d.close()

def me():
    if "me" not in g:
        g.me = db().execute("select * from users where id=?", (session["uid"],)).fetchone() if session.get("uid") else None
    return g.me

def student():
    u = me()
    return db().execute("select * from users where id=?", (u["student_id"],)).fetchone() if u and u["role"] == "parent" else u

def login_required(f):
    @wraps(f)
    def w(*a, **k):
        return f(*a, **k) if me() else redirect(url_for("login"))
    return w

@app.before_request
def csrf():
    if "csrf" not in session: session["csrf"] = secrets.token_hex(16)
    if request.method == "POST" and request.form.get("csrf") != session["csrf"]: abort(400)

@app.context_processor
def ctx():
    m = me(); s = student() if m else None
    cur_student = s if s else m
    streak_val = summary.streak(db(), cur_student["id"])[0] if cur_student else 0
    solved_val = db().execute("select sum(case when status='Tamamlandı' then count else 0 end) from tasks t join plans p on p.id=t.plan_id where p.user_id=?", (cur_student["id"],)).fetchone()[0] or 0 if cur_student else 0
    exam_cnt = db().execute("select count(*) from exams where user_id=?", (cur_student["id"],)).fetchone()[0] if cur_student else 0
    badges = engine.calculate_badges(streak_val, solved_val, exam_cnt)
    return dict(unread=(db().execute("select count(*) from notifications where user_id=? and read=0", (m["id"],)).fetchone()[0] if m else 0),
                csrf=session.get("csrf"), me=m, student_user=s, STATUSES=STATUSES, SUBJECTS=list(CURRICULUM), DAYS=engine.DAYS, badges=badges)

def load_exams(uid):
    out = []
    for e in db().execute("select * from exams where user_id=? order by date,id", (uid,)).fetchall():
        subs = {r["subject"]: (r["d"], r["y"], r["b"]) for r in db().execute("select * from exam_subjects where exam_id=?", (e["id"],))}
        tops = {(r["subject"], r["topic"]): (r["wrong"], r["blank"] if "blank" in r.keys() else 0) for r in db().execute("select * from exam_topics where exam_id=?", (e["id"],))}
        out.append(dict(id=e["id"], name=e["name"], date=e["date"], subjects=subs, topics=tops,
                        total=round(sum(engine.net(d, y) for d, y, b in subs.values()), 2)))
    return out

def plan_stats(pid):
    r = db().execute("select count(*) n, sum(status='Tamamlandı') d, sum(case when status='Tamamlandı' then count else 0 end) q from tasks where plan_id=?", (pid,)).fetchone()
    n, d = r["n"] or 0, r["d"] or 0
    return dict(total=n, done=d, pct=round(100 * d / n) if n else 0, solved=r["q"] or 0)

def latest_plan(uid): return db().execute("select * from plans where user_id=? order by id desc limit 1", (uid,)).fetchone()

@app.route("/manifest.webmanifest")
def manifest(): return send_from_directory(os.path.join(BASE, "static"), "manifest.webmanifest", mimetype="application/manifest+json")
@app.route("/sw.js")
def sw():
    r = send_from_directory(os.path.join(BASE, "static"), "sw.js", mimetype="application/javascript"); r.headers["Cache-Control"] = "no-cache"; return r

@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        f = request.form; role = f.get("role", "student"); sid = None
        if role == "parent":
            s = db().execute("select id from users where code=? and role='student'", (f.get("code", "").strip().upper(),)).fetchone()
            if not s: flash("Öğrenci davet kodu geçersiz."); return redirect(url_for("register"))
            sid = s["id"]
        try:
            cur = db().execute("insert into users(email,pw,role,name,code,student_id) values(?,?,?,?,?,?)",
                (f["email"].strip().lower(), generate_password_hash(f["password"]), role, f["name"].strip(),
                 secrets.token_hex(3).upper() if role == "student" else None, sid))
        except sqlite3.IntegrityError:
            flash("Bu e-posta zaten kayıtlı."); return redirect(url_for("register"))
        session.clear(); session["uid"] = cur.lastrowid
        return redirect(url_for("profile" if role == "student" else "home"))
    return render_template("auth.html", mode="register")

@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        u = db().execute("select * from users where email=?", (request.form["email"].strip().lower(),)).fetchone()
        if u and check_password_hash(u["pw"], request.form["password"]):
            session.clear(); session["uid"] = u["id"]; return redirect(url_for("home"))
        flash("E-posta veya şifre hatalı.")
    return render_template("auth.html", mode="login")

@app.post("/logout")
def logout(): session.clear(); return redirect(url_for("login"))

@app.route("/")
@login_required
def home():
    s = student(); ex = load_exams(s["id"]); a = engine.analyze(ex); p = latest_plan(s["id"])
    tt = db().execute("select * from tasks where plan_id=? and day=? order by id", (p["id"], dt.date.today().weekday())).fetchall() if p else []
    today_mood = db().execute("select * from moods where user_id=? and date=?", (s["id"], dt.date.today().isoformat())).fetchone()
    today_pomodoro = db().execute("select sum(minutes) from pomodoro where user_id=? and date(created)=?", (s["id"], dt.date.today().isoformat())).fetchone()[0] or 0
    return render_template("home.html", s=s, last=ex[-1] if ex else None, a=a, p=p, today_tasks=tt, streak=summary.streak(db(), s["id"]), st=plan_stats(p["id"]) if p else None,
                           notes=(p["notes"].split("\n") if p and p["notes"] else []), today_mood=today_mood, today_pomodoro=today_pomodoro)

@app.post("/mood")
@login_required
def save_mood():
    s = student(); f = request.form
    db().execute("insert or replace into moods(user_id, date, energy, focus) values(?,?,?,?)",
                 (s["id"], dt.date.today().isoformat(), int(f.get("energy", 3)), int(f.get("focus", 3))))
    flash("Ruh hali ve odak durumunuz kaydedildi."); return redirect(url_for("home"))

@app.post("/pomodoro/save")
@login_required
def save_pomodoro():
    s = student(); mins = int(request.form.get("minutes", 25))
    db().execute("insert into pomodoro(user_id, minutes, created) values(?,?,?)", (s["id"], mins, dt.datetime.now().isoformat()))
    return "OK"

@app.route("/profile", methods=["GET", "POST"])
@login_required
def profile():
    s = student(); parent_info = db().execute("select * from users where student_id=? and role='parent'", (s["id"],)).fetchall() if me()["role"] == "student" else None
    if request.method == "POST":
        f = request.form
        if me()["role"] == "student":
            db().execute("update users set name=?,school=?,grade=?,wd_hours=?,we_hours=?,weekend_on=?,strong=?,weak=?,goal=? where id=?",
                (f["name"], f.get("school", ""), int(f.get("grade") or 8), float(f.get("wd_hours") or 2), float(f.get("we_hours") or 0),
                 1 if f.get("weekend_on") else 0, ",".join(f.getlist("strong")), ",".join(f.getlist("weak")), f.get("goal", ""), s["id"]))
        else:
            db().execute("update users set name=? where id=?", (f["name"], me()["id"]))
        flash("Profil kaydedildi."); return redirect(url_for("profile"))
    return render_template("profile.html", s=s, subjects=list(CURRICULUM), parent_info=parent_info)

@app.route("/exams")
@login_required
def exams():
    ex = load_exams(student()["id"]); eid = request.args.get("edit", type=int)
    ed = next((e for e in ex if e["id"] == eid), None) if eid else None
    return render_template("exams.html", exams=list(reversed(ex)), C=CURRICULUM, Q=QCOUNT, today=dt.date.today().isoformat(), net=engine.net, ed=ed, ocr_ok=providers.available())

@app.post("/exams/save")
@app.post("/exams/add")
@login_required
def exam_save():
    if me()["role"] != "student": abort(403)
    f = request.form; subs, tops = {}, {}; eid = f.get("eid", type=int)
    for si, (sub, topics) in enumerate(CURRICULUM.items()):
        d, y, b = [int(f.get(f"{k}_{si}") or 0) for k in "dyb"]
        subs[sub] = (d, y, b)
        for ti, t in enumerate(topics):
            w = int(f.get(f"t_{si}_{ti}") or 0)
            bl = int(f.get(f"b_{si}_{ti}") or 0)
            tops[(sub, t)] = (w, bl)
    c = db().cursor()
    if eid:
        c.execute("update exams set name=?,date=? where id=?", (f["name"].strip(), f["date"], eid))
        c.execute("delete from exam_subjects where exam_id=?", (eid,)); c.execute("delete from exam_topics where exam_id=?", (eid,))
    else:
        eid = c.execute("insert into exams(user_id,name,date) values(?,?,?)", (me()["id"], f["name"].strip(), f["date"])).lastrowid
    c.executemany("insert into exam_subjects values(?,?,?,?,?)", [(eid, s, *v) for s, v in subs.items()])
    c.executemany("insert into exam_topics values(?,?,?,?,?)", [(eid, s, t, w, bl) for (s, t), (w, bl) in tops.items()])
    flash("Deneme kaydedildi."); return redirect(url_for("exams"))

@app.post("/exams/<int:eid>/delete")
@login_required
def exam_delete(eid):
    if me()["role"] != "student": abort(403)
    if db().execute("select 1 from exams where id=? and user_id=?", (eid, me()["id"])).fetchone():
        for t in ("exam_subjects", "exam_topics"): db().execute(f"delete from {t} where exam_id=?", (eid,))
        db().execute("delete from exams where id=?", (eid,)); flash("Deneme silindi.")
    return redirect(url_for("exams"))

@app.route("/analysis")
@login_required
def analysis():
    ex = load_exams(student()["id"]); return render_template("analysis.html", a=engine.analyze(ex), exams=ex)

@app.route("/plan")
@login_required
def plan():
    s = student(); plans = db().execute("select * from plans where user_id=? order by id desc", (s["id"],)).fetchall()
    pid = request.args.get("id", type=int) or (plans[0]["id"] if plans else None)
    p = next((x for x in plans if x["id"] == pid), None); days = [[] for _ in range(7)]
    if p:
        for t in db().execute("select * from tasks where plan_id=? order by id", (p["id"],)): days[t["day"]].append(t)
    return render_template("plan.html", plans=plans, p=p, days=days, st=plan_stats(p["id"]) if p else None,
                           today=dt.date.today().weekday(), is_latest=bool(plans) and p and p["id"] == plans[0]["id"],
                           notes=(p["notes"].split("\n") if p and p["notes"] else []))

@app.route("/plan/print")
@login_required
def plan_print():
    s = student(); pid = request.args.get("id", type=int)
    p = db().execute("select * from plans where id=? and user_id=?", (pid, s["id"])).fetchone() if pid else latest_plan(s["id"])
    days = [[] for _ in range(7)]
    for t in db().execute("select * from tasks where plan_id=? order by id", (p["id"],)): days[t["day"]].append(t)
    return render_template("print.html", s=s, p=p, days=days, notes=(p["notes"].split("\n") if p["notes"] else []))

@app.post("/plan/new")
@login_required
def plan_new():
    s = student(); ex = load_exams(s["id"])
    if not ex: flash("Önce en az bir deneme sonucu ekle."); return redirect(url_for("exams"))
    a = engine.analyze(ex); prev = latest_plan(s["id"]); carry, pct = {}, None
    if prev:
        pct = plan_stats(prev["id"])["pct"]
        for t in db().execute("select * from tasks where plan_id=? and status!='Tamamlandı' and count>0", (prev["id"],)):
            carry[(t["subject"], t["topic"])] = 0.5
    tasks = engine.build_plan(a["topics"], s["strong"].split(","), s["weak"].split(","), s["wd_hours"], s["we_hours"], s["weekend_on"], carry)
    today = dt.date.today(); ws = (today - dt.timedelta(days=today.weekday())).isoformat()
    c = db().cursor()
    pid = c.execute("insert into plans(user_id,week_start,created,notes) values(?,?,?,?)",
                    (s["id"], ws, dt.datetime.now().isoformat(), "\n".join(engine.make_notes(a, pct)))).lastrowid
    c.executemany("insert into tasks(plan_id,day,subject,topic,kind,count,note) values(?,?,?,?,?,?,?)",
                  [(pid, t["day"], t["subject"], t["topic"], t["kind"], t["count"], t["note"]) for t in tasks])
    flash("Yeni haftalık program oluşturuldu."); return redirect(url_for("plan"))

@app.post("/task/<int:tid>")
@login_required
def task_update(tid):
    s = student()
    t = db().execute("select t.*, p.user_id from tasks t join plans p on p.id=t.plan_id where t.id=?", (tid,)).fetchone()
    st = request.form.get("status", t["status"]); cnt = int(request.form.get("count") or t["count"])
    db().execute("update tasks set status=?, count=?, done_on=? where id=?", (st, cnt, dt.date.today().isoformat() if st == "Tamamlandı" else None, tid))
    return redirect(url_for("home") if request.form.get("back") == "home" else url_for("plan", id=t["plan_id"]))

@app.route("/mistakes")
@login_required
def mistakes():
    # Özellik 4: Akıllı Tekrar Hatırlatıcı (Bugün tekrar edilmesi gerekenler)
    today_str = dt.date.today().isoformat()
    rows = db().execute("select * from mistakes where user_id=? order by status='Çözüldü', id desc", (student()["id"],)).fetchall()
    return render_template("mistakes.html", rows=rows, C=CURRICULUM, today_str=today_str)

@app.post("/mistakes/add")
@login_required
def mistake_add():
    if me()["role"] != "student": abort(403)
    f = request.form; img = None; audio = None
    file = request.files.get("img")
    if file and file.filename:
        os.makedirs(UPLOADS, exist_ok=True); img = secrets.token_hex(16) + IMGEXT.get(file.mimetype, ".png"); file.save(os.path.join(UPLOADS, img))
    
    audio_file = request.files.get("audio")
    if audio_file and audio_file.filename:
        os.makedirs(UPLOADS, exist_ok=True); audio = secrets.token_hex(16) + ".webm"; audio_file.save(os.path.join(UPLOADS, audio))

    # Özellik 4: Unutma eğrisine göre ilk tekrar tarihi (3 gün sonra)
    next_rev = (dt.date.today() + dt.timedelta(days=3)).isoformat()
    db().execute("insert into mistakes(user_id,subject,topic,note,img,audio,next_review,created) values(?,?,?,?,?,?,?,?)",
                 (me()["id"], f["subject"], f.get("topic", "Genel"), f.get("note", ""), img, audio, next_rev, dt.date.today().isoformat()))
    flash("Yanlış soru ve sesli not kaydedildi."); return redirect(url_for("mistakes"))

@app.route("/mistakes/media/<name>")
@login_required
def mistake_media(name):
    return send_from_directory(UPLOADS, name)

@app.post("/mistakes/<int:mid>/toggle")
@login_required
def mistake_toggle(mid):
    m = db().execute("select * from mistakes where id=? and user_id=?", (mid, student()["id"])).fetchone()
    new_status = "Çözüldü" if m["status"] == "Açık" else "Açık"
    db().execute("update mistakes set status=? where id=?", (new_status, mid))
    return redirect(url_for("mistakes"))

@app.post("/mistakes/<int:mid>/delete")
@login_required
def mistake_delete(mid):
    db().execute("delete from mistakes where id=? and user_id=?", (mid, student()["id"]))
    return redirect(url_for("mistakes"))

@app.route("/summary")
@login_required
def summary_page():
    s = student(); return render_template("summary.html", text=summary.build_summary(db(), s), s=s)

@app.route("/notifications")
@login_required
def notifications():
    rows = db().execute("select * from notifications where user_id=? order by id desc", (me()["id"],)).fetchall()
    return render_template("notifications.html", rows=rows)

@app.route("/progress")
@login_required
def progress():
    s = student(); ex = load_exams(s["id"]); a = engine.analyze(ex)
    plans = [dict(p=p, **plan_stats(p["id"])) for p in reversed(db().execute("select * from plans where user_id=? order by id desc limit 12", (s["id"],)).fetchall())]
    return render_template("progress.html", Q=QCOUNT, ex=ex, a=a, plans=plans, hard=[], solved=0, better=[])

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=True)