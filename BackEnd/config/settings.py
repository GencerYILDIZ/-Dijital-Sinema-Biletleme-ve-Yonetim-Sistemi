"""
DuckCine – Django ayarları.

Tüm gizli/ortama bağlı değerler .env dosyasından okunur (bkz. .env.example).
Veritabanı olarak sadece PostgreSQL kullanılır; bağlantı adresi .env'deki DATABASE_URL satırıdır.
"""
import os
import sys
from datetime import timedelta
from pathlib import Path
from urllib.parse import urlparse, unquote

# WebSite/
# ├── BackEnd/   ← BASE_DIR (Django projesi)
# └── FrontEnd/  ← FRONTEND_DIR (index.html, css, js, img, sound)
BASE_DIR = Path(__file__).resolve().parent.parent
FRONTEND_DIR = BASE_DIR.parent / "FrontEnd"

try:
    from dotenv import load_dotenv

    load_dotenv(BASE_DIR / ".env")
except ImportError:  # python-dotenv kurulu değilse ortam değişkenleri yine okunur
    pass


def env(key, default=None):
    return os.environ.get(key, default)


def env_bool(key, default=False):
    val = os.environ.get(key)
    if val is None:
        return default
    return val.strip().lower() in ("1", "true", "yes", "on", "evet")


def env_list(key, default=""):
    return [x.strip() for x in os.environ.get(key, default).split(",") if x.strip()]


SECRET_KEY = env("SECRET_KEY", "dev-only-insecure-key-change-me")
# Güvenlik: .env'de DEBUG yazılmazsa site hata ayıklama modu KAPALI açılır (yayın için güvenli taraf).
# Bilgisayarda geliştirirken .env'de DEBUG=True yazın.
DEBUG = env_bool("DEBUG", False)
if not DEBUG and SECRET_KEY == "dev-only-insecure-key-change-me" and "test" not in sys.argv:
    sys.exit(
        "\n[DuckCine] DEBUG kapalıyken varsayılan SECRET_KEY kullanılamaz.\n"
        "  .env dosyasına uzun ve rastgele bir SECRET_KEY yazın (geliştirme için DEBUG=True da yazabilirsiniz).\n"
    )
ALLOWED_HOSTS = env_list("ALLOWED_HOSTS", "localhost,127.0.0.1")
CSRF_TRUSTED_ORIGINS = env_list("CSRF_TRUSTED_ORIGINS", "")

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    # DuckCine uygulamaları
    "core",
    "accounts",
    "cinema",
    "orders",
    "support",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "core.middleware.JsonExceptionMiddleware",
    "core.middleware.SonGorulmeMiddleware",
    "core.dil.DilMiddleware",
]

# Son bu kadar saniye içinde siteyi kullanan üye "çevrimiçi" sayılır. Açık sayfa 30 sn'de bir
# bildirim kontrolü yaptığı için 2 dakika, sekmesi açık kullanıcıyı güvenle yakalar.
CEVRIMICI_SANIYE = 120

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        # e-posta şablonları BackEnd/templates'te, tek sayfa uygulama FrontEnd/index.html
        "DIRS": [BASE_DIR / "templates", FRONTEND_DIR],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "core.context_processors.statik_surum",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"
ASGI_APPLICATION = "config.asgi.application"


# --- Veritabanı -------------------------------------------------------------
# DATABASE_URL=postgres://kullanici:sifre@localhost:5432/duckcine
def _postgres_parcala(url):
    """
    postgres://kullanici:sifre@sunucu:port/veritabani
    urlparse yerine elle ayrıştırılır ki şifrede ? : @ / # gibi karakterler
    olsa bile (URL kodlaması yapmadan) doğru okunsun.
    """
    govde = url.split("://", 1)[1]
    kimlik, _, adres = govde.rpartition("@")          # son @ işaretinden böl
    kullanici, _, sifre = kimlik.partition(":")       # ilk : işaretinden böl
    sunucu_port, _, veritabani = adres.partition("/")
    veritabani = veritabani.split("?", 1)[0]
    sunucu, _, port = sunucu_port.partition(":")
    return {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": unquote(veritabani),
        "USER": unquote(kullanici),
        # Şifre .env'de ayrıca DB_PASSWORD olarak verilirse o kullanılır
        "PASSWORD": env("DB_PASSWORD") or unquote(sifre),
        "HOST": sunucu or "localhost",
        "PORT": port or "5432",
        "ATOMIC_REQUESTS": False,
        "CONN_MAX_AGE": 60,
    }


def _db_from_url(url):
    p = urlparse(url)
    if p.scheme in ("postgres", "postgresql"):
        return _postgres_parcala(url.strip())
    sys.exit(
        f"\nDATABASE_URL geçersiz: '{p.scheme}://' ile başlıyor. Proje sadece PostgreSQL kullanır.\n"
        "Doğru biçim: DATABASE_URL=postgres://duckcine:SIFRE@localhost:5432/duckcine\n"
    )


def _windows_libpq_ayarla():
    """
    Windows'ta "Akıllı Uygulama Denetimi" (Smart App Control) pip ile gelen imzasız
    psycopg-binary DLL'ini engelleyebiliyor. Bu durumda PostgreSQL kurulumunun kendi
    (imzalı) libpq.dll'ini kullanmak için psycopg'nin saf Python sürümüne geçeriz.
    PostgreSQL farklı bir yere kurulduysa .env'de PG_BIN=...\\bin verilebilir.
    """
    import glob

    if sys.platform != "win32":
        return
    adaylar = []
    if env("PG_BIN"):
        adaylar.append(env("PG_BIN"))
    for kok in (r"C:\Program Files\PostgreSQL", r"C:\Program Files (x86)\PostgreSQL"):
        # en yeni sürüm önce (ör. 17, 16, 15)
        klasorler = glob.glob(os.path.join(kok, "*", "bin"))
        klasorler.sort(key=lambda p: [int(x) if x.isdigit() else 0 for x in os.path.basename(os.path.dirname(p)).split(".")], reverse=True)
        adaylar.extend(klasorler)
    for klasor in adaylar:
        if os.path.isfile(os.path.join(klasor, "libpq.dll")):
            os.environ["PATH"] = klasor + os.pathsep + os.environ.get("PATH", "")
            try:
                os.add_dll_directory(klasor)
            except (AttributeError, OSError):
                pass
            os.environ.setdefault("PSYCOPG_IMPL", "python")
            return
    print(
        "UYARI: PostgreSQL'in libpq.dll dosyası bulunamadı. PostgreSQL'in kurulu olduğu "
        "klasördeki bin yolunu .env dosyasına PG_BIN=C:\\...\\PostgreSQL\\17\\bin şeklinde yazın."
    )


DATABASE_URL = (env("DATABASE_URL") or "").strip()
if not DATABASE_URL:
    # Eskiden burada sessizce boş bir SQLite dosyası açılıyordu; kullanıcılar "kayboldu" sanılıyordu.
    # Artık PostgreSQL bağlantısı yoksa proje açıkça uyarıp durur.
    sys.exit(
        "\nVeritabanı ayarı bulunamadı (DATABASE_URL yok).\n"
        f"Şu dosya eksik ya da içinde DATABASE_URL satırı yok: {BASE_DIR / '.env'}\n"
        "Çözüm: eski projedeki .env dosyasını bu klasöre kopyalayın veya .env.example'ı .env adıyla\n"
        "kopyalayıp DATABASE_URL satırına PostgreSQL şifrenizi yazın.\n"
    )
_windows_libpq_ayarla()
DATABASES = {"default": _db_from_url(DATABASE_URL)}

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# --- Kullanıcı & kimlik doğrulama ------------------------------------------
AUTH_USER_MODEL = "accounts.Kullanici"
AUTHENTICATION_BACKENDS = ["accounts.backends.EmailVeyaKullaniciAdiBackend"]

PASSWORD_HASHERS = [
    # Argon2 kuruluysa (argon2-cffi) ilk o kullanılır; değilse PBKDF2'ye düşer.
    "django.contrib.auth.hashers.Argon2PasswordHasher",
    "django.contrib.auth.hashers.PBKDF2PasswordHasher",
    "django.contrib.auth.hashers.PBKDF2SHA1PasswordHasher",
    "django.contrib.auth.hashers.ScryptPasswordHasher",
]
try:
    import argon2  # noqa: F401
except ImportError:
    PASSWORD_HASHERS = PASSWORD_HASHERS[1:]

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator", "OPTIONS": {"min_length": 8}},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

PASSWORD_RESET_TIMEOUT = 60 * 60  # şifre sıfırlama bağlantısı 1 saat geçerli
SESSION_COOKIE_AGE = 60 * 60 * 24 * 14  # "Beni hatırla" işaretliyse 14 gün
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
CSRF_COOKIE_SAMESITE = "Lax"
CSRF_COOKIE_HTTPONLY = False  # ön yüz X-CSRFToken başlığı için çerezi okuyabilmeli

if not DEBUG:
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_CONTENT_TYPE_NOSNIFF = True
    SECURE_REFERRER_POLICY = "same-origin"
    X_FRAME_OPTIONS = "DENY"

# --- Önbellek (rate limiting bunu kullanır) --------------------------------
CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
        "LOCATION": "duckcine",
    }
}
if env("REDIS_URL"):
    CACHES["default"] = {"BACKEND": "django.core.cache.backends.redis.RedisCache", "LOCATION": env("REDIS_URL")}

# --- Dil / saat ------------------------------------------------------------
LANGUAGE_CODE = "tr"
TIME_ZONE = "Europe/Istanbul"
USE_I18N = True
USE_TZ = True

# --- Statik & medya --------------------------------------------------------
STATIC_URL = "static/"
STATICFILES_DIRS = [FRONTEND_DIR]          # /static/css/..., /static/js/..., /static/img/...
STATIC_ROOT = BASE_DIR / "staticfiles"
MEDIA_URL = "media/"
MEDIA_ROOT = BASE_DIR / "media"            # yüklenen afişler ve PDF faturalar
FILE_UPLOAD_MAX_MEMORY_SIZE = 5 * 1024 * 1024
DATA_UPLOAD_MAX_MEMORY_SIZE = 6 * 1024 * 1024
AFIS_MAX_BOYUT = 5 * 1024 * 1024           # afiş yükleme sınırı (5 MB)

# Testler gerçek media klasörünü kirletmesin (sahte fatura/afiş dosyaları)
import sys as _sys  # noqa: E402
if len(_sys.argv) > 1 and _sys.argv[1] == "test":
    import tempfile as _tempfile
    MEDIA_ROOT = Path(_tempfile.mkdtemp(prefix="duckcine-test-media-"))

# --- E-posta ---------------------------------------------------------------
# Geliştirmede mailler terminale yazılır. Mailtrap/Gmail için .env'de
# EMAIL_BACKEND=django.core.mail.backends.smtp.EmailBackend ve SMTP ayarlarını verin.
EMAIL_BACKEND = env("EMAIL_BACKEND", "django.core.mail.backends.console.EmailBackend")
EMAIL_HOST = env("EMAIL_HOST", "sandbox.smtp.mailtrap.io")
EMAIL_PORT = int(env("EMAIL_PORT", "2525"))
EMAIL_HOST_USER = env("EMAIL_HOST_USER", "")
EMAIL_HOST_PASSWORD = env("EMAIL_HOST_PASSWORD", "")
EMAIL_USE_TLS = env_bool("EMAIL_USE_TLS", True)
EMAIL_USE_SSL = env_bool("EMAIL_USE_SSL", False)  # 465 portu için True, TLS False yapın
EMAIL_TIMEOUT = int(env("EMAIL_TIMEOUT", "15"))
if EMAIL_USE_SSL:
    EMAIL_USE_TLS = False  # ikisi aynı anda açık olamaz
DEFAULT_FROM_EMAIL = env("DEFAULT_FROM_EMAIL", "DuckCine <no-reply@duckcine.local>")

# --- DuckCine iş kuralları -------------------------------------------------
DUCKCINE = {
    "SITE_ADI": env("SITE_ADI", "DuckCine"),
    "SITE_URL": env("SITE_URL", "http://127.0.0.1:8000"),
    "REZERVASYON_SURESI": timedelta(minutes=int(env("REZERVASYON_DAKIKA", "10"))),
    "DOGRULAMA_KODU_SURESI": timedelta(minutes=5),
    "DOGRULAMA_KODU_DENEME": 5,  # bir kod için en fazla yanlış deneme
    "IPTAL_SON_SAAT": int(env("IPTAL_SON_SAAT", "2")),  # seanstan kaç saat öncesine kadar iptal
    "KDV_ORANI": 20,  # fiyatlar KDV dahil
    "TEK_SEFERDE_MAX_KOLTUK": 10,
    "SATICI": {
        "unvan": env("SATICI_UNVAN", "DuckCine Sinemacılık A.Ş."),
        "vergi_dairesi": env("SATICI_VD", "Kadıköy"),
        "vergi_no": env("SATICI_VKN", "1234567890"),
        "adres": env("SATICI_ADRES", "Örnek Mah. Sinema Cad. No:1 Kadıköy / İstanbul"),
    },
    # Ödeme sağlayıcısı: "sandbox" (yerleşik sahte POS). iyzico/stripe adaptörü
    # orders/payments.py içine aynı arayüzle eklenebilir.
    "ODEME_SAGLAYICI": env("ODEME_SAGLAYICI", "sandbox"),
    # Simülasyonda herhangi bir kart numarası kabul edilsin mi? (True → gerçek kart doğrulaması)
    "SANDBOX_LUHN_KONTROL": env_bool("SANDBOX_LUHN_KONTROL", False),
    # Yerel Gemma: "ollama" (varsayılan) veya "lmstudio"
    "BOT_SAGLAYICI": env("BOT_SAGLAYICI", "ollama"),
    "OLLAMA_URL": env("OLLAMA_URL", "http://localhost:11434"),
    "OLLAMA_MODEL": env("OLLAMA_MODEL", "gemma4"),  # tam ad bulunamazsa ilk gemma modeli seçilir
    "LMSTUDIO_URL": env("LMSTUDIO_URL", "http://localhost:1234"),
    "LMSTUDIO_MODEL": env("LMSTUDIO_MODEL", ""),
    # İlk soruda model belleğe yüklenirken (CPU'da) 30-60 sn sürebilir
    "OLLAMA_TIMEOUT": float(env("OLLAMA_TIMEOUT", "90")),
    "BOT_AKTIF": env_bool("BOT_AKTIF", True),
    # Rate limiting: (istek sayısı, saniye)
    "RATE_LIMITS": {
        "giris": (5, 60),
        "kayit": (5, 60 * 10),
        "kod": (10, 60 * 5),
        "kod_gonder": (3, 60),
        "sifre_sifirla": (3, 60 * 10),
        "rezervasyon": (20, 60),
        "odeme": (10, 60),
        "destek": (5, 60 * 10),
        "bot": (20, 60),
        "kiosk": (30, 60),          # salon önü kiosku: dakikada 30 okutma (tahmin denemelerine karşı)
        "bilet_dogrula": (120, 60), # görevli ekranı
        "kiosk_cikis": (5, 60 * 5), # kiosk çıkış şifresi: 5 dakikada 5 deneme
    },
}

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {"console": {"class": "logging.StreamHandler"}},
    "loggers": {"duckcine": {"handlers": ["console"], "level": env("LOG_LEVEL", "INFO")}},
}
