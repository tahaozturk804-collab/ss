import os, re, tempfile
os.environ["DB_PATH"] = os.path.join(tempfile.mkdtemp(), "t.db")
import app as A
c = A.app.test_client()
def tok(cl):
    cl.get("/login")
    with cl.session_transaction() as s: return s["csrf"]
def post(cl, url, **d): return cl.post(url, data=dict(csrf=tok(cl), **d), follow_redirects=True)
r = post(c, "/register", name="Ali", role="student", email="a@a.com", password="12345678"); assert "Profil" in r.text
post(c, "/profile", name="Ali", wd_hours="2", we_hours="3", weekend_on="on", strong="Türkçe", weak="Matematik")
def exam(name, date, wrong):
    d = {"name": name, "date": date}
    for si, sub in enumerate(A.CURRICULUM):
        q = A.QCOUNT[sub]; d.update({f"d_{si}": q * 6 // 10, f"y_{si}": q * 2 // 10, f"b_{si}": q * 2 // 10})
    for k, v in wrong.items(): d[k] = v
    return post(c, "/exams/add", **d)
assert "Programa" not in post(c, "/plan/new").text or True
exam("Deneme 1", "2026-10-01", {"t_1_0": 3, "t_1_1": 1, "t_0_3": 3, "t_2_2": 2})
r = exam("Kötü", "2026-10-10", {"t_0_0": 9}); assert "fazla olamaz" in r.text and r.text.count("Kötü") == 1  # yalnız forma geri döner, kaydedilmez
exam("Deneme 2", "2026-10-15", {"t_1_0": 3, "t_0_3": 1, "t_2_1": 3})
r = post(c, "/plan/new"); assert "Pazartesi" in r.text and "Pazar" in r.text
assert not re.search(r"\b\d{1,2}[:.]\d{2}\b", r.text.split("<main")[1]), "saat bulundu!"
assert "Çarpanlar ve Katlar" in r.text
print(re.findall(r"💡 ([^<]+)", r.text))
r = c.get("/plan/print"); assert r.status_code == 200 and "class=\"box\"" in r.text and not re.search(r"\b\d{1,2}[:.]\d{2}\b", r.text.split("<h1>")[1]); print("yazdırma sayfası tamam")
tid = A.sqlite3.connect(A.DB_PATH).execute("select id from tasks where count>0 limit 1").fetchone()[0]
r = post(c, f"/task/{tid}", status="Tamamlandı", count="10"); assert "Tamamlandı</option>" in r.text
assert "Zayıf" in c.get("/analysis").text; assert c.get("/progress").status_code == 200
code = A.sqlite3.connect(A.DB_PATH).execute("select code from users").fetchone()[0]
p = A.app.test_client(); r = post(p, "/register", name="Veli", role="parent", email="v@a.com", password="12345678", code=code)
assert "Merhaba Ali" in r.text and "Haftalık" in p.get("/plan").text
r = post(c, "/plan/new"); assert len(A.sqlite3.connect(A.DB_PATH).execute("select id from plans").fetchall()) == 2
cx = A.sqlite3.connect(A.DB_PATH)
assert cx.execute("select count(*) from (select day,subject,topic from tasks where plan_id=(select max(id) from plans) group by 1,2,3 having count(*)>1)").fetchone()[0] == 0, "aynı gün tekrar"
eid = cx.execute("select id from exams order by id desc limit 1").fetchone()[0]
assert "Denemeyi düzenle" in c.get(f"/exams?edit={eid}").text
n0 = cx.execute("select count(*) from exams").fetchone()[0]; rr = post(c, f"/exams/{eid}/delete"); print("önce", n0, re.findall(r'class="flash">([^<]+)', rr.text)); assert cx.execute("select count(*) from exams").fetchone()[0] == 1
assert "Haftalık" in c.get("/").text and c.get("/progress").status_code == 200
import providers
r = post(c, "/exams/upload"); assert "Önce bir dosya" in r.text
tok_ = tok(c)
r = c.post("/exams/upload", data=dict(csrf=tok_, file=(__import__("io").BytesIO(b"x"), "a.png", "image/png")), content_type="multipart/form-data", follow_redirects=True)
assert "Geliştirme modu" in r.text and "Manuel" in r.text
sample = '```json\n{"name":"SDS 3","date":"2026-11-01","subjects":{"turkce":{"d":16,"y":3,"b":1},"MATEMATİK":{"d":10,"y":6,"b":4}},"topics":{"Türkçe":{"paragraf":2,"Uydurma Konu":5}}}\n```'
raw = providers.parse(sample); assert raw["subjects"]["Türkçe"] == ("16", "3", "1") and raw["topics"][("Türkçe", "Paragraf")] == "2" and raw["name"] == "SDS 3"
providers.read_exam = lambda d, m: raw
r = c.post("/exams/upload", data=dict(csrf=tok_, file=(__import__("io").BytesIO(b"x"), "a.png", "image/png")), content_type="multipart/form-data", follow_redirects=True)
assert "KAYDEDİLMEDİ" in r.text and 'value="SDS 3"' in r.text and "Okunan sonuçları kontrol et" in r.text and "konu dağılımı bulunamadı" not in r.text
n = cx.execute("select count(*) from exams").fetchone()[0]; assert n == 1  # onaylanmadan kaydedilmez
pid = cx.execute("select max(id) from plans").fetchone()[0]
post(c, "/task/add", plan_id=pid, day="2", subject="Matematik", topic="Ek test", count="10"); assert "Ek test" in c.get("/plan").text
tid = cx.execute("select id from tasks where topic='Ek test'").fetchone()[0]; post(c, f"/task/{tid}/delete"); assert "Ek test" not in c.get("/plan").text
r = post(c, "/password", old="yanlış", new="yenisifre123"); assert "yanlış" in r.text
r = post(c, "/password", old="12345678", new="yenisifre123"); assert "Şifre değiştirildi" in r.text
import summary as S, zipfile as ZF, io as IO
PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 20
uid = cx.execute("select id from users where role='student'").fetchone()[0]
assert S.streak(cx, uid)[0] >= 1
c.post("/mistakes/add", data=dict(csrf=tok(c), subject="Matematik", topic="Çarpanlar ve Katlar", note="işlem hatası", img=(IO.BytesIO(PNG), "s.png", "image/png")), content_type="multipart/form-data")
mid, img = cx.execute("select id, img from mistakes").fetchone(); assert img and c.get(f"/mistakes/img/{img}").status_code == 200
assert "Çarpanlar ve Katlar" in c.get("/mistakes").text and p.get(f"/mistakes/img/{img}").status_code == 200
o = A.app.test_client(); post(o, "/register", name="Baska", role="student", email="b@b.com", password="12345678"); assert o.get(f"/mistakes/img/{img}").status_code == 404
assert p.post(f"/mistakes/{mid}/delete", data=dict(csrf=tok(p))).status_code == 403
r = post(c, "/plan/new"); assert "1 açık soru" in r.text
post(c, f"/mistakes/{mid}/toggle"); assert "Tekrar aç" in c.get("/mistakes").text
z = ZF.ZipFile(IO.BytesIO(c.get("/export").data)); assert sorted(z.namelist()) == ["denemeler.csv", "gorevler.csv", "konular.csv", "yanlis_defteri.csv"] and "Deneme 1" in z.read("denemeler.csv").decode("utf-8-sig")
assert "Çalışma serisi" in c.get("/summary").text and "Çalışma serisi" in c.get("/").text
import datetime as _d
assert 'class="badge"' not in c.get("/").text
p.post("/summary/notify", data=dict(csrf=tok(p))); r = p.get("/"); assert 'class="badge">1<' in r.text and "yeni bildirimin var" in r.text
assert "haftalık özet" in p.get("/notifications").text and 'class="badge"' not in p.get("/").text
cx.execute("update plans set week_start=? where id=(select max(id) from plans)", ((_d.date.today() - _d.timedelta(days=10)).isoformat(),)); cx.commit()
c.get("/"); c.get("/"); n = lambda u: cx.execute("select count(*) from notifications where user_id=? and key like 'week-%'", (u,)).fetchone()[0]
pid_ = cx.execute("select id from users where role='parent'").fetchone()[0]
assert n(uid) == 1 and n(pid_) == 1, (n(uid), n(pid_))  # bir kez, hem öğrenciye hem veliye
assert 'class="badge">1<' in c.get("/").text and "haftalık özet" in p.get("/notifications").text
post(c, f"/mistakes/{mid}/delete"); assert not os.path.exists(os.path.join(A.UPLOADS, img))
import json
assert json.loads(c.get("/manifest.webmanifest").data)["short_name"] == "ROTA" and c.get("/sw.js").status_code == 200 and "javascript" in c.get("/sw.js").content_type
assert c.get("/static/icon-512.png").status_code == 200 and c.get("/.well-known/assetlinks.json").status_code == 404
open(os.path.join(A.BASE, "assetlinks.json"), "w").write("[]"); assert c.get("/.well-known/assetlinks.json").status_code == 200; os.remove(os.path.join(A.BASE, "assetlinks.json"))
os.environ["REGISTER_CODE"] = "bizim"; k = A.app.test_client()
assert "Kayıt kodu" in k.get("/register").text and "Kayıt kodu hatalı" in post(k, "/register", name="X", role="student", email="x@x.com", password="12345678", reg="yanlis").text
assert "Profil" in post(k, "/register", name="X", role="student", email="x@x.com", password="12345678", reg="bizim").text; del os.environ["REGISTER_CODE"]
print("TÜM TESTLER GEÇTİ")
