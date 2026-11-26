"""Belge okuma (OCR) sağlayıcısı. Yapılandırılmamışsa SAHTE sonuç üretmez; açık hata verir (geliştirme modu)."""
import os, json, base64, re, urllib.request, urllib.error
from curriculum import CURRICULUM, QCOUNT

class OCRError(Exception): pass
def available(): return bool(os.environ.get("ANTHROPIC_API_KEY"))
def _fold(s): return s.replace("İ", "i").lower().translate(str.maketrans("çğıöşü", "cgiosu"))
_KEYS = [("turkce", "Türkçe"), ("mat", "Matematik"), ("fen", "Fen Bilimleri"), ("inkilap", "T.C. İnkılap Tarihi ve Atatürkçülük"),
         ("tarih", "T.C. İnkılap Tarihi ve Atatürkçülük"), ("ataturk", "T.C. İnkılap Tarihi ve Atatürkçülük"), ("din", "Din Kültürü ve Ahlak Bilgisi"), ("ing", "İngilizce")]
def _sub(name):
    n = _fold(str(name))
    return next((v for k, v in _KEYS if k in n), None)
PROMPT = ("Bu bir LGS deneme sınavı sonuç belgesidir. Yalnızca JSON döndür, başka metin yazma. Şema: "
 '{"name": "deneme adı veya null", "date": "YYYY-MM-DD veya null", "subjects": {"<ders>": {"d": doğru, "y": yanlış, "b": boş}}, '
 '"topics": {"<ders>": {"<konu>": yanlış_sayısı}}}. Ders adları şunlardan biri olmalı: ' + ", ".join(CURRICULUM) +
 ". Konu adları şu listeden olmalı: " + json.dumps(CURRICULUM, ensure_ascii=False) +
 ". Belgede olmayan hiçbir bilgiyi tahmin etme veya uydurma; yoksa o alanı atla. Öğrenci adı gibi kişisel bilgileri yazma.")

def parse(text):
    m = re.search(r"\{.*\}", text, re.S)
    try: j = json.loads(m.group(0))
    except (AttributeError, ValueError): raise OCRError("Belge okunamadı.")
    def num(x):
        try: return str(max(0, int(x)))
        except (TypeError, ValueError): return ""
    subs = {s: ("", "", "") for s in CURRICULUM}; tops = {(s, t): "" for s, ts in CURRICULUM.items() for t in ts}
    for k, v in (j.get("subjects") or {}).items():
        s = _sub(k)
        if s and isinstance(v, dict): subs[s] = (num(v.get("d")), num(v.get("y")), num(v.get("b")))
    for k, v in (j.get("topics") or {}).items():
        s = _sub(k)
        if s and isinstance(v, dict):
            for t, w in v.items():
                tt = next((x for x in CURRICULUM[s] if _fold(x) == _fold(str(t))), None)
                if tt: tops[(s, tt)] = num(w)
    return dict(id=None, ocr=True, name=str(j.get("name") or ""), date=str(j.get("date") or ""), subjects=subs, topics=tops)

def read_exam(data, mime):
    key = os.environ.get("ANTHROPIC_API_KEY")
    if not key: raise OCRError("Geliştirme modu: belge okuma servisi ayarlanmamış (ANTHROPIC_API_KEY yok).")
    block = {"type": "document" if mime == "application/pdf" else "image", "source": {"type": "base64", "media_type": mime, "data": base64.b64encode(data).decode()}}
    body = {"model": os.environ.get("ANTHROPIC_MODEL", "claude-sonnet-5-5"), "max_tokens": 2000, "messages": [{"role": "user", "content": [block, {"type": "text", "text": PROMPT}]}]}
    req = urllib.request.Request("https://api.anthropic.com/v1/messages", json.dumps(body).encode(), {"content-type": "application/json", "x-api-key": key, "anthropic-version": "2023-06-01"})
    try: resp = json.load(urllib.request.urlopen(req, timeout=90))
    except urllib.error.HTTPError as e: raise OCRError(f"Okuma servisi hata verdi ({e.code}). API anahtarını kontrol et.")
    except Exception: raise OCRError("Okuma servisine ulaşılamadı.")
    return parse("".join(b.get("text", "") for b in resp.get("content", [])))
