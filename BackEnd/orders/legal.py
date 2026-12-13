"""
Yasal metinler. Ön Bilgilendirme Formu ve Mesafeli Satış Sözleşmesi siparişe göre
doldurulur (alıcı, ürün, tutar). Metinler akademik proje için örnektir; gerçek
kullanımda bir hukukçu tarafından gözden geçirilmelidir.
"""
from django.conf import settings
from django.utils import timezone


def _satici():
    s = settings.DUCKCINE["SATICI"]
    return f"{s['unvan']}, {s['adres']} (V.D.: {s['vergi_dairesi']}, VKN: {s['vergi_no']})"


KVKK = """KİŞİSEL VERİLERİN KORUNMASI HAKKINDA AYDINLATMA METNİ

{satici} ("Şirket") olarak, 6698 sayılı Kişisel Verilerin Korunması Kanunu ("KVKK") kapsamında veri sorumlusu sıfatıyla kişisel verilerinizi aşağıda açıklanan şekilde işlemekteyiz.

1. İşlenen veriler: Ad soyad, e-posta, telefon (isteğe bağlı), bilet ve ödeme işlem kayıtları, giriş kayıtları (IP, tarih).
2. Amaçlar: Üyelik oluşturma, bilet satışı ve faturalandırma, müşteri desteği, hesap güvenliği (2FA, kötüye kullanım tespiti), yasal yükümlülüklerin yerine getirilmesi.
3. Hukuki sebep: Sözleşmenin kurulması ve ifası (KVKK m.5/2-c), hukuki yükümlülük (m.5/2-ç), meşru menfaat (m.5/2-f). Kart kaydetme yalnızca açık rızanıza (m.5/1) dayanır.
4. Kart bilgileri: Kart numarası ve CVV Şirket sunucularında saklanmaz; ödeme kuruluşu tarafından işlenir. Kart kaydetmeyi seçerseniz yalnızca ödeme kuruluşunun verdiği bir anahtar (token) ve kartın son 4 hanesi tutulur.
5. Aktarım: Veriler yalnızca ödeme kuruluşu, e-posta hizmet sağlayıcısı ve yasal olarak yetkili kurumlarla paylaşılır.
6. Haklarınız (KVKK m.11): Verilerinizin işlenip işlenmediğini öğrenme, düzeltilmesini veya silinmesini isteme, işlemeye itiraz etme vb. Başvurularınızı Yardım & Destek bölümünden iletebilirsiniz.
"""

KULLANIM = """KULLANIM SÖZLEŞMESİ

1. {site} üyeliği 18 yaşını doldurmuş veya veli izni olan kişilere açıktır.
2. Hesap güvenliğinden (şifre, 2FA kodu) üye sorumludur.
3. İPTAL VE SİTE BAKİYESİ: Satın alınan biletler seanstan en geç {iptal_saat} saat öncesine kadar "Biletlerim" sayfasından iptal edilebilir. Üyenin kendi isteğiyle yaptığı iptallerde bilet bedeli YALNIZCA SİTE BAKİYESİ olarak iade edilir; nakit olarak, banka hesabına veya ödeme yapılan karta iade yapılmaz. Site bakiyesi yalnızca {site} üzerinden bilet alımında kullanılabilir; nakde çevrilemez ve başka bir üyeye devredilemez. Üye, bilet satın alırken ve iptal ederken bu koşulu kabul etmiş sayılır. Seansın {site} tarafından iptal edilmesi veya gösterimin yapılamaması hâlinde ise yasal zorunluluk gereği bedel ödeme yapılan karta iade edilir.
4. Yaş sınırlı filmlerde salon girişinde kimlik kontrolü yapılabilir; yaş şartını sağlamayan izleyici salona alınmaz ve bu durumda iade yapılmaz.
5. Sistemi kötüye kullanmak (otomatik bot ile koltuk tutmak, güvenlik açığı aramak vb.) üyeliğin kapatılma sebebidir.
"""


def on_bilgilendirme(siparis):
    s = siparis.seans
    yerel = timezone.localtime(s.baslangic)
    koltuklar = ", ".join(b.koltuk.kod for b in siparis.biletler.select_related("koltuk"))
    return f"""ÖN BİLGİLENDİRME FORMU

SATICI: {_satici()}
ALICI: {siparis.kullanici.ad_soyad} – {siparis.kullanici.email}

HİZMET: Sinema bileti – "{s.film.ad}", {s.salon.ad}, {yerel:%d.%m.%Y %H:%M}, koltuk(lar): {koltuklar}
ADET: {siparis.biletler.count()}   BİRİM FİYAT: {s.fiyat} TL   TOPLAM (KDV dahil): {siparis.tutar} TL

ÖDEME: Kredi/banka kartı ve/veya site bakiyesi ile peşin.
İFA: Bilet, ödeme onayından hemen sonra elektronik olarak "Biletlerim" sayfasında ve e-posta ile teslim edilir.
CAYMA HAKKI: Mesafeli Sözleşmeler Yönetmeliği m.15/1-g uyarınca belirli bir tarihte yapılması gereken eğlence ve dinlenme hizmetlerinde cayma hakkı bulunmamaktadır. Bununla birlikte {settings.DUCKCINE['SITE_ADI']}, seanstan {settings.DUCKCINE['IPTAL_SON_SAAT']} saat öncesine kadar ücretsiz iptal imkânı sunar. İPTAL HÂLİNDE BİLET BEDELİ YALNIZCA SİTE BAKİYESİ OLARAK İADE EDİLİR; BANKA HESABINA VEYA KARTA İADE YAPILMAZ (Kullanım Sözleşmesi md. 3).
ŞİKÂYET: Yardım & Destek bölümü veya tüketici hakem heyetleri / tüketici mahkemeleri.
"""


def mesafeli_satis(siparis):
    s = siparis.seans
    yerel = timezone.localtime(s.baslangic)
    return f"""MESAFELİ SATIŞ SÖZLEŞMESİ

MADDE 1 – TARAFLAR
SATICI: {_satici()}
ALICI: {siparis.kullanici.ad_soyad}, {siparis.kullanici.email}

MADDE 2 – KONU
İşbu sözleşmenin konusu, ALICI'nın {settings.DUCKCINE['SITE_ADI']} üzerinden elektronik ortamda satın aldığı "{s.film.ad}" filminin {yerel:%d.%m.%Y %H:%M} tarihli, {s.salon.ad} seansına ait {siparis.biletler.count()} adet biletin ({siparis.tutar} TL, KDV dahil) satışı ve teslimine ilişkin olarak 6502 sayılı Tüketicinin Korunması Hakkında Kanun ve Mesafeli Sözleşmeler Yönetmeliği hükümleri gereğince tarafların hak ve yükümlülüklerinin belirlenmesidir.

MADDE 3 – TESLİM
Bilet, ödemenin onaylanmasıyla elektronik olarak teslim edilmiş sayılır.

MADDE 4 – CAYMA HAKKI VE İPTAL
Yönetmelik m.15/1-g gereği cayma hakkı yoktur. SATICI, seanstan {settings.DUCKCINE['IPTAL_SON_SAAT']} saat öncesine kadar ALICI'nın kendi isteğiyle yaptığı iptallerde bilet bedelini YALNIZCA SİTE BAKİYESİ olarak iade eder; banka hesabına veya karta iade yapılmaz. Site bakiyesi sonraki bilet alımlarında kullanılabilir, nakde çevrilemez ve devredilemez. ALICI bu koşulu ödeme adımında kabul eder. Seansın SATICI tarafından iptal edilmesi veya gösterimin yapılamaması hâlinde bedel ödemenin yapıldığı karta iade edilir.

MADDE 5 – YÜRÜRLÜK
ALICI, ödeme adımında bu sözleşmeyi onayladığında sözleşme yürürlüğe girer. Sipariş No: {siparis.siparis_no}
"""


def genel_metin(tip):
    ayar = settings.DUCKCINE
    if tip == "kvkk":
        return KVKK.format(satici=_satici())
    if tip == "kullanim":
        return KULLANIM.format(site=ayar["SITE_ADI"], iptal_saat=ayar["IPTAL_SON_SAAT"])
    return None
