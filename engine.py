"""Analiz ve haftalık program motoru. Yapay zekâ GEREKTİRMEZ; saf kurallarla çalışır."""
DAYS = ["Pazartesi","Salı","Çarşamba","Perşembe","Cuma","Cumartesi","Pazar"]
PER_HOUR = 20

def net(d, y): return round(d - y / 3, 2)
def _r5(x): return max(5, int(5 * round(x / 5)))

def analyze(exams):
    n = len(exams); res = {}
    for i, ex in enumerate(exams):
        w = 0.6 ** (n - 1 - i)
        for (s, t), (wr, bl) in ex["topics"].items():
            r = res.setdefault((s, t), dict(subject=s, topic=t, sw=0, ww=0, hist=[]))
            r["sw"] += w * (wr + 0.5 * bl); r["ww"] += w; r["hist"].append(wr + bl)
    topics = []
    for r in res.values():
        r["score"] = round(r["sw"] / r["ww"], 2); r["seen"] = len(r["hist"]); r["last"] = r["hist"][-1]
        r["trend"] = r["hist"][-1] - r["hist"][0] if r["seen"] > 1 else 0
        lab = "Zayıf" if r["score"] >= 2.5 else "Orta" if r["score"] >= 1 else "İyi"
        r["label"] = "Belirsiz" if lab == "İyi" and r["seen"] < 2 else lab
        r["low"] = r["seen"] < 2
        # Özellik 1: Akıllı Soru Tahmin Skoru (%)
        r["predict_risk"] = min(95, max(10, int(r["score"] * 25)))
        topics.append(r)
    topics.sort(key=lambda r: -r["score"])
    by = {}
    for r in topics: by.setdefault(r["subject"], []).append(r)
    nets = {}
    for ex in exams:
        for s, (d, y, b) in ex["subjects"].items(): nets.setdefault(s, []).append(net(d, y))
    totals = [round(sum(net(d, y) for d, y, b in ex["subjects"].values()), 2) for ex in exams]
    return dict(topics=topics, by=by, nets=nets, totals=totals, n=n)

def calculate_badges(streak_days, total_solved, exam_count):
    badges = []
    if streak_days >= 3: badges.append(("🔥 Alev Alıyorsun", "3 gün aralıksız çalışma serisi!"))
    if streak_days >= 7: badges.append(("⚡ Maraton Koşucusu", "1 haftalık kesintisiz disiplin!"))
    if total_solved >= 100: badges.append(("📐 Soru Canavarı", "100+ soru barajı aşıldı!"))
    if total_solved >= 500: badges.append(("👑 LGS Şampiyonu", "500+ soru çözüldü!"))
    if exam_count >= 3: badges.append(("📊 Deneme Kurdu", "3+ deneme analizi tamamlandı!"))
    return badges

def build_plan(topics, strong, weak, wd, we, weekend_on, carry):
    budgets = [wd * PER_HOUR] * 5 + [we * PER_HOUR if weekend_on else 0]
    total = sum(budgets); tasks = []
    if total > 0 and topics:
        items = []
        for t in topics:
            w = t["score"] + 0.3 + carry.get((t["subject"], t["topic"]), 0)
            w *= 1.3 if t["subject"] in weak else 0.8 if t["subject"] in strong else 1
            items.append((w, t))
        items.sort(key=lambda x: -x[0])
        sel = items[:max(1, min(len(items), int(total // 12), 14))]
        W = sum(w for w, _ in sel)
        alloc = [min(60, max(10, _r5(total * w / W))) for w, _ in sel]
        while sum(alloc) > total * 1.05:
            if max(alloc) > 10: alloc[alloc.index(max(alloc))] -= 5
            elif len(alloc) > 1: alloc.pop(); sel.pop()
            else: break
        chunks = []
        for (w, t), a in zip(sel, alloc):
            parts = -(-a // 25)
            chunks += [(t, _r5(a / parts))] * parts
        chunks.sort(key=lambda c: -c[1])
        load = [0] * 6; cnt = [0] * 6; has = [set() for _ in range(6)]; placed = []
        for t, c in chunks:
            days = [d for d in range(6) if budgets[d] > 0]
            key = (t["subject"], t["topic"])
            ok = [d for d in days if key not in has[d] and cnt[d] < 4] or [d for d in days if key not in has[d]]
            if not ok: continue
            d = min(ok, key=lambda d: load[d] / budgets[d])
            load[d] += c; cnt[d] += 1; has[d].add((t["subject"], t["topic"])); placed.append((d, t, c))
        placed.sort(key=lambda x: (x[0], x[1]["subject"]))
        seen, last, k = {}, {}, {}
        for i, (d, t, c) in enumerate(placed):
            key = (t["subject"], t["topic"]); seen[key] = seen.get(key, 0) + 1; last[key] = i
        for i, (d, t, c) in enumerate(placed):
            key = (t["subject"], t["topic"]); k[key] = k.get(key, 0) + 1
            if k[key] == 1 and t["label"] in ("Zayıf", "Orta"): kind = "Konu tekrarı + soru çözümü"
            elif i == last[key] and seen[key] > 1 and t["label"] == "Zayıf": kind = "Yanlış analizi + soru çözümü"
            else: kind = "Soru çözümü"
            tasks.append(dict(day=d, subject=t["subject"], topic=t["topic"], kind=kind, count=c, note=f"Risk: %{t['predict_risk']} - 4dk kuralı"))
            
    for d in range(6):
        if budgets[d] > 0:
            tasks.append(dict(day=d, subject="Paragraf & İngilizce", topic="Günlük Paragraf (15 dk) + 10 İngilizce Kelime", kind="Rutin", count=16, note="Pruva/Mozaik testleri."))

    for topic, kind, note in [("Haftalık genel tekrar", "Tekrar", "Genel göz at."),
                              ("Önceki yanlışların incelenmesi", "Yanlış analizi", "Yanlışları yeniden çöz."),
                              ("Eksik kalan konuların tamamlanması", "Telafi", "Kalan görevleri bitir."),
                              ("Yeni haftanın değerlendirilmesi", "Planlama", "Yeni haftaya hazırlan.")]:
        tasks.append(dict(day=6, subject="Genel", topic=topic, kind=kind, count=0, note=note))
    return tasks

def make_notes(a, prev_pct):
    out = []
    for t in [t for t in a["topics"] if t["last"] > 0][:2]:
        out.append(f"Önemli: {t['topic']} ({t['subject']}) konusundan risk oranı %{t['predict_risk']}. Bu hafta odaklanıldı.")
    if prev_pct is not None: out.append(f"Geçen haftaki görev tamamlama oranınız: %{prev_pct}.")
    return out