/* =====================================================================
   Arayüz çevirisi (Türkçe → İngilizce)
   Site Türkçe yazılmıştır. İngilizce seçiliyse (html lang="en") ekrana gelen
   her yazı js/ceviri-en.js sözlüğünde aranır ve çevrilir:
     - Birebir eşleşme:   "Biletlerim"            → "My Tickets"
     - Kalıp ({0}, {1}):  "{0} seans"             → "{0} shows"   (sayılar/adlar korunur)
     - Takvim kelimeleri: "Cuma", "Kasım" ...     → "Friday", "November"
   Sonradan eklenen içerik (liste, bildirim, hata mesajı) MutationObserver ile
   yakalanır. Kullanıcının yazdığı alanlar (input/textarea) değiştirilmez.
   Kodda doğrudan metin gereken yerlerde DC.t("...") kullanılır.
   ===================================================================== */
(function (DC) {
    "use strict";

    const EN = document.documentElement.lang === "en";
    const SOZLUK = DC.CEVIRI_EN || {};
    const KALIPLAR = [];
    const onbellek = new Map();

    // "{0} seans" gibi anahtarları düzenli ifadeye çevir
    Object.keys(SOZLUK).forEach(k => {
        if (!/\{\d\}/.test(k)) return;
        const parcalar = k.split(/(\{\d\})/);
        const sira = [];
        // Sabit yazısı kısa kalıplarda ("Koltuk {0}") değişken parça boşluksuz olmalı;
        // yoksa "Koltuk seçerken ..." gibi başka cümleleri de yakalar.
        // Ayraçlı kalıplar ("{0} – Seanslar", "{0} · {1}: ...", "Son görülme: {0}") ad/cümle taşıyabilir.
        const kisa = k.replace(/\{\d\}/g, "").replace(/[^\p{L}]/gu, "").length < 12 && !/[–·:(“"]/.test(k);
        const kaynak = parcalar.map(p => {
            const m = p.match(/^\{(\d)\}$/);
            if (m) { sira.push(+m[1]); return kisa ? "(\\S*)" : "([\\s\\S]*?)"; }
            return p.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
        }).join("");
        KALIPLAR.push({ re: new RegExp("^" + kaynak + "$"), sira, hedef: SOZLUK[k], uzunluk: k.length });
    });
    KALIPLAR.sort((a, b) => b.uzunluk - a.uzunluk);    // en özel kalıp önce

    const TAKVIM = {
        Pazartesi: "Monday", Salı: "Tuesday", Çarşamba: "Wednesday", Perşembe: "Thursday", Cuma: "Friday", Cumartesi: "Saturday", Pazar: "Sunday",
        Pzt: "Mon", Sal: "Tue", Çar: "Wed", Per: "Thu", Cum: "Fri", Cmt: "Sat", Paz: "Sun",
        Ocak: "January", Şubat: "February", Mart: "March", Nisan: "April", Mayıs: "May", Haziran: "June", Temmuz: "July",
        Ağustos: "August", Eylül: "September", Ekim: "October", Kasım: "November", Aralık: "December",
        Oca: "Jan", Şub: "Feb", Mar: "Mar", Nis: "Apr", May: "May", Haz: "Jun", Tem: "Jul", Ağu: "Aug", Eyl: "Sep", Eki: "Oct", Kas: "Nov", Ara: "Dec",
        Bugün: "Today", Yarın: "Tomorrow",
    };
    const TAKVIM_RE = new RegExp("(^|[^\\p{L}])(" + Object.keys(TAKVIM).sort((a, b) => b.length - a.length).join("|") + ")(?=$|[^\\p{L}])", "gu");

    function cevir(metin) {
        if (!EN || !metin) return metin;
        const anahtar = metin.replace(/\s+/g, " ").trim();
        if (!anahtar || !/[A-Za-zÇĞİÖŞÜçğıöşü%]/.test(anahtar)) return metin;
        if (onbellek.has(anahtar)) return bosluklariKoru(metin, onbellek.get(anahtar));
        let sonuc = null;
        if (Object.prototype.hasOwnProperty.call(SOZLUK, anahtar)) sonuc = SOZLUK[anahtar];
        if (sonuc === null) {
            for (const k of KALIPLAR) {
                const m = anahtar.match(k.re);
                if (!m) continue;
                sonuc = k.hedef.replace(/\{(\d)\}/g, (_, i) => {
                    const deger = m[1 + k.sira.indexOf(+i)] || "";
                    return cevir(deger);           // içteki parça da çevrilebilir (ör. gün adı)
                });
                break;
            }
        }
        if (sonuc === null) {
            const yuzde = anahtar.match(/^%\s?(-?[\d.,]+)$/);          // Türkçede yüzde işareti önde
            if (yuzde) sonuc = yuzde[1] + "%";
        }
        if (sonuc === null) {
            const sayili = anahtar.match(/^(.*\S) \((\d+)\)$/);       // "Üyeler (3)" gibi düğme yazıları
            if (sayili && Object.prototype.hasOwnProperty.call(SOZLUK, sayili[1])) sonuc = `${SOZLUK[sayili[1]]} (${sayili[2]})`;
        }
        if (sonuc === null) {
            // Takvim kelimeleri sadece tarih gibi duran yazılarda (rakam içeren ya da tek kelime) çevrilir
            const tarihMi = /\d/.test(anahtar) || Object.prototype.hasOwnProperty.call(TAKVIM, anahtar);
            const t = tarihMi ? anahtar.replace(TAKVIM_RE, (_, on, k) => on + TAKVIM[k]) : anahtar;
            sonuc = t.replace(/%(\d[\d.,]*)/g, "$1%");
        }
        onbellek.set(anahtar, sonuc);
        return bosluklariKoru(metin, sonuc);
    }

    function bosluklariKoru(asil, yeni) {
        const bas = asil.match(/^\s*/)[0], son = asil.match(/\s*$/)[0];
        return bas + yeni + son;
    }

    DC.t = cevir;

    if (!EN) return;

    // ------------------------------------------------------------ tarih ve sayı biçimleri
    const TR = l => l === "tr-TR" || l === "tr" || (Array.isArray(l) && l[0] === "tr-TR");
    const tarihAsil = { d: Date.prototype.toLocaleDateString, t: Date.prototype.toLocaleTimeString, s: Date.prototype.toLocaleString };
    Date.prototype.toLocaleDateString = function (l, o) { return tarihAsil.d.call(this, TR(l) || l === undefined ? "en-GB" : l, o); };
    Date.prototype.toLocaleTimeString = function (l, o) { return tarihAsil.t.call(this, TR(l) || l === undefined ? "en-GB" : l, o); };
    Date.prototype.toLocaleString = function (l, o) { return tarihAsil.s.call(this, TR(l) || l === undefined ? "en-GB" : l, o); };
    const sayiAsil = Number.prototype.toLocaleString;
    Number.prototype.toLocaleString = function (l, o) { return sayiAsil.call(this, TR(l) || l === undefined ? "en-US" : l, o); };

    // ------------------------------------------------------------ DOM çevirisi
    const ATLA = new Set(["SCRIPT", "STYLE", "TEXTAREA", "CODE", "PRE", "NOSCRIPT"]);
    const OZNITELIK = ["placeholder", "title", "aria-label", "alt", "data-bs-original-title"];

    function dugumCevir(n) {
        if (n.nodeType === 3) {
            const p = n.parentNode;
            if (!p || ATLA.has(p.nodeName) || p.closest && p.closest("[data-cevirme]")) return;
            const y = cevir(n.data);
            if (y !== n.data) n.data = y;
            return;
        }
        if (n.nodeType !== 1 || n.hasAttribute("data-cevirme")) return;
        if (ATLA.has(n.nodeName) && n.nodeName !== "TEXTAREA") return;
        OZNITELIK.forEach(a => {
            const v = n.getAttribute(a);
            if (v) { const y = cevir(v); if (y !== v) n.setAttribute(a, y); }
        });
        if (n.nodeName === "INPUT" && (n.type === "button" || n.type === "submit") && n.value) n.value = cevir(n.value);
        if (n.nodeName === "OPTGROUP" && n.label) n.label = cevir(n.label);
        if (n.nodeName === "TEXTAREA") return;          // kullanıcının yazdığı metin değişmez (sadece ipucu çevrildi)
        for (let c = n.firstChild; c; c = c.nextSibling) dugumCevir(c);
    }

    function baslat() {
        document.title = cevir(document.title);
        dugumCevir(document.body);
        new MutationObserver(kayitlar => {
            for (const k of kayitlar) {
                if (k.type === "characterData") dugumCevir(k.target);
                else if (k.type === "attributes") dugumCevir(k.target.nodeType === 1 ? kopyasiz(k.target) : k.target);
                else k.addedNodes.forEach(dugumCevir);
            }
        }).observe(document.body, { childList: true, subtree: true, characterData: true, attributes: true, attributeFilter: OZNITELIK });
    }
    // Öznitelik değişince sadece o öğenin öznitelikleri çevrilsin (alt ağaç zaten izleniyor)
    function kopyasiz(el) {
        OZNITELIK.forEach(a => {
            const v = el.getAttribute(a);
            if (v) { const y = cevir(v); if (y !== v) el.setAttribute(a, y); }
        });
        return document.createTextNode("");
    }

    // Tarayıcının kendi pencereleri (confirm/alert) de çevrilsin
    const onayAsil = window.confirm.bind(window), uyariAsil = window.alert.bind(window);
    window.confirm = m => onayAsil(cevir(String(m)));
    window.alert = m => uyariAsil(cevir(String(m)));

    if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", baslat);
    else baslat();
})(window.DC);
