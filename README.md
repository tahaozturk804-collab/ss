# ROTA

## Çalıştırma (bilgisayarında Python 3.10+ kurulu olmalı)
1. Klasörün içinde bir terminal/komut istemi aç.
2. `pip install -r requirements.txt`
3. `python app.py`
4. Tarayıcıda şunu aç: http://localhost:5000

İlk kullanım: Kayıt ol → Öğrenci seç → Profili doldur → Deneme ekle (en az 2 deneme analizi netleştirir) → "Haftalık programı oluştur".
Veli: Kayıt ol → Veli seç → öğrencinin Profil sayfasındaki davet kodunu yaz.

Canlıya alırken: `SECRET_KEY` ortam değişkenini uzun rastgele bir değerle ayarla. Veriler `lgs.db` dosyasındadır, yedeklemek için kopyala.
Kontrol testi: `python test_smoke.py`

## Dosyalar
- app.py: sayfalar, giriş/kayıt, veritabanı
- engine.py: analiz ve haftalık program kuralları (yapay zekâsız çalışır, saat yoktur)
- curriculum.py: ders/konu listesi (burayı kendin düzenle)
- templates/: sayfalar, static/style.css: tasarım

## Fotoğraf/PDF okuma (isteğe bağlı)
console.anthropic.com adresinden bir API anahtarı al. Programı başlatmadan önce (Windows komut istemi):
`set ANTHROPIC_API_KEY=anahtarın` sonra `python app.py`. Anahtar ayarlı değilse sayfa açıkça "geliştirme modu" der, manuel giriş çalışır.

## Bildirimler
Haftalık özet, haftanın programı bittiğinde (Pazar ve sonrası ilk girişte) öğrenciye ve velisine uygulama içinde bildirim olarak gelir (menüde kırmızı sayı). Denemek için Bildirimler sayfasından özet oluşturabilirsin.

## Yedek
Gelişimim > "Verileri indir (Excel)": denemeler, konular, görevler ve yanlış defteri CSV olarak iner (Türkçe Excel'de doğrudan açılır). Yanlış defteri fotoğrafları `uploads/` klasöründedir; tam yedek için `lgs.db` ve `uploads/` klasörünü kopyala.

## Telefondan kullanma (aynı Wi-Fi)
`set HOST=0.0.0.0` sonra `python app.py`; telefonda `http://BİLGİSAYARIN-IP-ADRESİ:5000`. Yalnızca ev ağında kullan.

## Henüz yok (sıradaki adımlar)
Yapay zekâ ile soru üretimi, Android'e dönüştürme.

## Telefona uygulama olarak kurma (APK) – özet
1. Uygulamayı internette bir sunucuya koy (kolayı: PythonAnywhere). Ortam değişkenleri: `PRODUCTION=1`, `SECRET_KEY=uzun-rastgele-metin`, istersen `REGISTER_CODE=yalnizca-bizim-kod` (yalnız kodu bilenler öğrenci kaydı açabilir).
2. Tarayıcıda siteyi aç; telefonda "Ana ekrana ekle/Uygulamayı yükle" çıkıyorsa PWA hazır demektir.
3. pwabuilder.com → site adresini yaz → Android paketi (sideload/test) → inen zipteki **.apk** dosyasını arkadaşlara gönder. Zipteki `assetlinks.json` içeriğini proje klasörüne `assetlinks.json` adıyla kaydedip sunucuya yükle (uygulamada adres çubuğu görünmesin diye).
4. Telefonda ".apk" açılırken "bilinmeyen kaynaklardan yüklemeye izin ver" istenir.
