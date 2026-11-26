"""Çalışma serisi ve haftalık özet metni."""
import datetime as dt

def streak(cx, uid):
    days = {r[0] for r in cx.execute("select distinct t.done_on from tasks t join plans p on p.id=t.plan_id where p.user_id=? and t.done_on is not null", (uid,))}
    d = dt.date.today(); cur = 0
    if d.isoformat() not in days: d -= dt.timedelta(days=1)
    while d.isoformat() in days: cur += 1; d -= dt.timedelta(days=1)
    best = run = 0; prev = None
    for x in sorted(days):
        x = dt.date.fromisoformat(x); run = run + 1 if prev and (x - prev).days == 1 else 1; best = max(best, run); prev = x
    return cur, best

def build_summary(cx, s):
    uid = s["id"]; L = [f"{s['name']} – haftalık özet", ""]
    p = cx.execute("select * from plans where user_id=? order by id desc limit 1", (uid,)).fetchone()
    if p:
        r = cx.execute("select count(*) n, sum(status='Tamamlandı') d, sum(case when status='Tamamlandı' then count else 0 end) q from tasks where plan_id=?", (p["id"],)).fetchone()
        n, d = r["n"] or 0, r["d"] or 0
        L.append(f"Hafta ({p['week_start']}): {d}/{n} görev tamamlandı (%{round(100 * d / n) if n else 0}), {r['q'] or 0} soru çözüldü.")
        left = cx.execute("select subject, topic from tasks where plan_id=? and status!='Tamamlandı' and count>0 limit 5", (p["id"],)).fetchall()
        if left: L.append("Yapılmayan görevlerden bazıları: " + "; ".join(f"{x['subject']} – {x['topic']}" for x in left))
    else: L.append("Bu hafta için henüz program oluşturulmamış.")
    cur, best = streak(cx, uid); L.append(f"Çalışma serisi: {cur} gün (en iyi: {best} gün).")
    ex = cx.execute("select e.name, e.date, sum(es.d - es.y/3.0) net from exams e join exam_subjects es on es.exam_id=e.id where e.user_id=? group by e.id order by e.date desc, e.id desc limit 2", (uid,)).fetchall()
    if ex:
        L.append(f"Son deneme: {ex[0]['name']} ({ex[0]['date']}) – {ex[0]['net']:.1f} net" + (f" (öncekine göre {ex[0]['net'] - ex[1]['net']:+.1f})" if len(ex) > 1 else "") + ".")
    weak = cx.execute("select et.subject, et.topic, sum(et.wrong) w from exam_topics et join exams e on e.id=et.exam_id where e.user_id=? group by et.subject, et.topic having w>0 order by w desc limit 3", (uid,)).fetchall()
    if weak: L.append("En çok yanlış yapılan konular: " + "; ".join(f"{x['topic']} ({x['subject']}, {x['w']} yanlış)" for x in weak))
    om = cx.execute("select count(*) from mistakes where user_id=? and status='Açık'", (uid,)).fetchone()[0]
    L.append(f"Yanlış defterinde çözülmeyi bekleyen soru: {om}")
    return "\n".join(L)
