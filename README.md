<div align="center">

# 🦆🎬 DuckCine

### Dijital Sinema Biletleme ve Yönetim Sistemi

*„Dijitalleşmeyen sinema salonu kalmayacak.”*

![Python](https://img.shields.io/badge/Python-3.12+-3776AB?logo=python&logoColor=white)
![Django](https://img.shields.io/badge/Django-5.2-092E20?logo=django&logoColor=white)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-4169E1?logo=postgresql&logoColor=white)
![Bootstrap](https://img.shields.io/badge/Bootstrap-5-7952B3?logo=bootstrap&logoColor=white)
![JavaScript](https://img.shields.io/badge/JavaScript-F7DF1E?logo=javascript&logoColor=black)
![Testler](https://img.shields.io/badge/testler-121%20ge%C3%A7ti-success)

▶️ **[Tanıtım videosunu izle](https://youtu.be/Vz0CHqSa2mQ)**

</div>

---

> [!WARNING]
> **Bu proje bir ders çalışmasıdır.** Sistemdeki tüm kişiler, kullanıcılar, e-posta adresleri,
> faturalar, T.C. kimlik / vergi numaraları, adresler ve ödemeler **hayal ürünüdür ve yalnızca test amaçlıdır**.
> Gerçek kişi ve kurumlarla hiçbir ilgisi yoktur; gerçek ödeme alınmaz.

## 📖 Proje hakkında

DuckCine; film ve seans seçme, canlı koltuk haritasından koltuk ayırma, ödeme, PDF fatura,
bildirim ve yapay zekâ destekli yardım içeren örnek bir sinema bilet satış sistemidir.
Bir sinema işletmesinin kendi salon ve koltuk düzenine göre uyarlayabileceği bir örnek olarak hazırlanmıştır.

## ✨ Öne çıkan özellikler

| | Özellik | Açıklama |
|:-:|---|---|
| 🎟️ | **Canlı koltuk haritası** | Aynı koltuk iki kişiye satılamaz (veritabanı satır kilidi + tekillik kuralı). |
| ⏳ | **10 dakikalık rezervasyon** | Seçilen koltuklar ayrılır; ödenmezse kendiliğinden boşalır. |
| 🔐 | **Güvenli üyelik** | E-posta doğrulama, isteğe bağlı 2FA, şifremi unuttum, giriş denemesi sınırı. |
| 💳 | **Ödeme ve fatura** | Sandbox ödeme, PDF fatura, onay e-postası ve bildirim; seansa 2 saatten fazla varsa iptal. |
| 🗣️ | **Seans dili** | Türkçe Dublaj / Altyazılı seçimi; dublajı olmayan filmde uyarı. |
| 🍿 | **Bana Film Öner** | Ruh hâline ve izleyici kitlesine göre film öneren sihirbaz. |
| 🤖 | **Yapay zekâ destek** | Yerel Gemma modeli (Ollama) yalnızca onaylı bilgiye dayanarak cevap verir. |
| 🛠️ | **Yönetici paneli** | Film, seans, salon, koltuk, kullanıcı ve destek taleplerini yönetme; YouTube fragmanı ekleme. |
| 🌗 | **Açık / koyu tema** | Mobil uyumlu, tek sayfa (sayfa yenilenmeden çalışan) arayüz. |

## 🧰 Kullanılan teknolojiler

| Katman | Teknoloji |
|---|---|
| ⚙️ Arka uç | Python, Django 5.2 (JSON API) |
| 🗄️ Veritabanı | PostgreSQL |
| 🎨 Ön yüz | HTML5, CSS3, JavaScript, Bootstrap 5 |
| 📦 Ek servisler | SMTP e-posta, ReportLab (PDF fatura), Ollama + Gemma (yerel yapay zekâ) |

---

## 🚀 Kurulum (Windows)

**Gerekenler:** 🐍 Python 3.12+ · 🐘 PostgreSQL

**1️⃣ Projeyi indirin ve paketleri kurun**

```powershell
git clone https://github.com/GencerYILDIZ/-Dijital-Sinema-Biletleme-ve-Yonetim-Sistemi.git
cd -Dijital-Sinema-Biletleme-ve-Yonetim-Sistemi
python -m venv .venv
.venv\Scripts\activate
cd BackEnd
python -m pip install -r requirements.txt
copy .env.example .env
```

**2️⃣ `.env` dosyasını düzenleyin**

En azından `SECRET_KEY` ve PostgreSQL için `DATABASE_URL` satırlarını kendi bilgilerinizle doldurun.
Kendi bilgisayarınızda çalışırken `DEBUG=True` kalabilir. 🔒 `.env` gizlidir ve depoya eklenmez.

**3️⃣ Veritabanını hazırlayıp siteyi başlatın**

```powershell
python manage.py migrate          # tabloları oluşturur
python manage.py seed_demo        # örnek filmler, salonlar, seanslar ve demo hesaplar (şifreler ekrana yazılır)
python manage.py createsuperuser  # kendi yönetici hesabınızı açar
python manage.py runserver
```

🌐 Tarayıcıda **http://127.0.0.1:8000** adresini açın. Kapatmak için terminalde `Ctrl+C`.

> [!TIP]
> 💳 **Sandbox test kartları:** `4242 4242 4242 4242` (başarılı) · `4000 0000 0000 0002` (reddedilir)

### 🧪 Faydalı komutlar

| Komut | Ne yapar |
|---|---|
| `python manage.py test` | ✅ Otomatik testleri çalıştırır (121 test) |
| `python manage.py rezervasyon_temizle` | 🧹 Süresi dolan rezervasyonları boşaltır |
| `python manage.py email_test adres@ornek.com` | 📧 E-posta ayarlarını dener |
| `python manage.py bot_test` | 🤖 Yapay zekâ (Ollama/Gemma) bağlantısını dener |

---

## 🛡️ Güvenlik

### Yapılan güvenlik denemeleri

| # | Deneme | Ne yapıldı | Sonuç |
|:-:|---|---|:-:|
| 1 | 💉 **SQL Injection** | Film aramasına `' OR 1=1 --` ve `"; DROP TABLE cinema_film; --` gönderildi. | ✅ Metin yalnızca aranacak yazı olarak işlendi, tablo silinmedi |
| 2 | 🚫 **Yetkisiz erişim** | Yönetici paneline ait 30 API adresi giriş yapmamış ziyaretçi ve normal üye olarak GET/POST ile denendi. | ✅ Hepsi `401` / `403` ile reddedildi |
| 3 | 🧾 **Kod taraması** | Ham SQL, `eval`/`exec`, `pickle`, `subprocess`, `mark_safe` kullanımı arandı. | ✅ Tehlikeli kullanım yok (yalnızca sağlık kontrolü için `SELECT 1`) |
| 4 | 🖼️ **Sahte dosya yükleme** | Afiş yüklemenin dosya uzantısına ve içeriğine (ilk baytlar) baktığı doğrulandı. | ✅ Yalnızca gerçek JPG / PNG / WEBP kabul edilir |
| 5 | ⚙️ **Yayın ayarları** | `.env`'de `DEBUG` yazılmadan ve varsayılan `SECRET_KEY` ile site başlatıldı. | ✅ Site açılmayı reddedip uyarı verdi |
| 6 | 🔍 **Kişisel veri taraması** | Depoda e-posta, telefon, T.C. no, adres, konum bağlantısı ve şifre arandı. | ✅ Kişisel veri ve gömülü şifre yok |
| 7 | 🧪 **Otomatik testler** | Tüm test paketi çalıştırıldı. | ✅ 121 test geçti |

### Alınan önlemler

- 💉 **SQL Injection:** Tüm sorgular Django ORM ile parametreli yapılır.
- 🧱 **CSRF:** Django CSRF koruması açık; yalnızca özel anahtarla çalışan kiosk adresleri hariç tutulur.
- 🧼 **XSS:** Kullanıcıdan gelen her metin ekrana basılmadan önce `DC.esc` ile zararsız hale getirilir.
- 🔑 **Şifreler:** Argon2 ile saklanır; kart numarası ve CVV hiçbir zaman saklanmaz.
- ⏱️ **Deneme sınırı:** Giriş (dakikada 5), kayıt, doğrulama kodu, şifre sıfırlama, ödeme ve kiosk için ayrı sınırlar.
- 🍪 **Çerezler:** Oturum çerezi JavaScript ile okunamaz (HttpOnly, SameSite=Lax).
- 🌐 **Yayın modu:** `DEBUG` varsayılan olarak **kapalıdır**. Kapalıyken çerezler yalnızca HTTPS ile gönderilir,
  site başka sitelere gömülemez (`X-Frame-Options: DENY`) ve varsayılan `SECRET_KEY` ile açılmaz.
- 🙈 **Gizli bilgiler:** Şifreler ve anahtarlar yalnızca `.env` dosyasında tutulur; demo şifreleri koda yazılmaz.

> [!IMPORTANT]
> 🌍 **İnternete açmadan önce:** `.env` dosyasında `DEBUG=False` yapın, uzun ve rastgele bir `SECRET_KEY` yazın,
> `ALLOWED_HOSTS` satırına alan adınızı ekleyin ve demo hesapları silin ya da şifrelerini değiştirin.

---

## 📁 Klasör yapısı

```
📦 DuckCine
├── 🎨 FrontEnd/              kullanıcının gördüğü site
│   ├── index.html            tek HTML sayfası (tüm bölümler ve pencereler)
│   ├── css/                  tasarım dosyaları (tema, hesap ayarları, mobil uyum)
│   ├── js/                   her ekranın JavaScript modülü
│   └── img/ video/ sound/    logo, arka plan videosu, bildirim sesi
└── ⚙️ BackEnd/               Django projesi (komutlar burada çalışır)
    ├── manage.py
    ├── requirements.txt      gerekli Python paketleri
    ├── .env.example          .env için örnek şablon
    ├── config/               ayarlar (settings.py) ve adresler (urls.py)
    ├── core/                 ortak araçlar, komutlar, örnek veriler (seed_data)
    ├── accounts/             üyelik, giriş, 2FA, bildirimler
    ├── cinema/               film, salon, koltuk, seans, film önerisi
    ├── orders/               rezervasyon, ödeme, bilet, iptal, PDF fatura
    ├── support/              yapay zekâ yardım botu ve destek talepleri
    └── templates/emails/     e-posta şablonları
```

Her uygulama (`accounts`, `cinema`, `orders`, `support`) aynı düzendedir:
`models/` (her tablo ayrı dosyada), `tests/`, `migrations/`, `admin.py`, `views.py`.

## 🔄 Nasıl çalışır?

Django yalnızca tek bir sayfa (`index.html`) gönderir. Sonrasında ön yüz `/api/...` adreslerine
arka planda `fetch` istekleri atar ve JSON cevap alır; sayfa hiç yenilenmez.

```
🖱️ booking.js → /api/rezervasyon/ → config/urls.py → orders/views.py
   → orders/services.py → modeller → 🐘 PostgreSQL → JSON cevap → 🖥️ ekran
```

---

## 👤 Proje bilgisi

| | |
|---|---|
| 🧑‍💻 **Hazırlayan** | Gencer Yıldız |
| 📚 **Ders** | Mesleki Çözümleme I |
| 🎓 **Ders sorumlusu** | Öğr. Gör. Muhammet Esat ÖZDAĞ |
| 📅 **Yıl** | 2026 |

## 📜 Lisans

Tüm hakları saklıdır. Ayrıntılar için [LICENSE](LICENSE) dosyasına bakın.

<div align="center">

🦆 **DuckCine** · 2026

</div>
