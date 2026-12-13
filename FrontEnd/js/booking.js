/* =====================================================================
   Bilet alma penceresi – sayfa yenilemeden, tek pencerede 3 adım:
     1) Tarih → saat → koltuk (koltuk haritası 4 sn'de bir sunucudan yenilenir)
     2) Ödeme (koltuklar 10 dk rezerve; kayıtlı kart veya yeni kart)
     3) Başarı: tren bileti kartı + fatura
   Giriş yapmamış kullanıcı "Ödemeye Geç" deyince giriş penceresi açılır,
   girişten sonra seçtiği koltuklarla kaldığı yerden devam eder.
   ===================================================================== */
(function (DC) {
    "use strict";

    const YOKLAMA_MS = 4000;
    const s = {};       // pencere durumu
    function sifirla() {
        Object.assign(s, {
            film: null, gunler: [], gunIndex: -1, seans: null, fiyat: 0, dil: "",
            secili: new Map(),      // koltuk_id -> kod
            harita: null, siparis: null, adim: 1, kartlar: [],
            yoklama: null, sayac: null, odemede: false, biletler: [],
        });
    }
    sifirla();

    const $ = id => document.getElementById(id);

    const booking = {
        siparisNo() { return s.siparis && s.siparis.siparis_no; },

        async open(filmId, seansId) {
            // Misafir: kayıt sayfasına yönlendir, üye olunca/giriş yapınca buraya geri dön
            if (!DC.state.user) {
                DC.auth.uyelikGerekli(() => booking.open(filmId, seansId), booking._filmAdi(filmId));
                return;
            }
            booking._temizle(false);
            sifirla();
            booking._adim(1);
            $("bookingModalTitle").textContent = "Bilet Al";
            $("date-times-container").innerHTML = `<div class="spinner-border spinner-border-sm text-purple"></div>`;
            $("session-times-container").innerHTML = `<span class="text-secondary small">Önce tarih seçin.</span>`;
            $("seatArea").style.display = "none"; $("seatPlaceholder").style.display = "";
            $("bookingError").textContent = "";
            booking._ozet();
            DC.modal("bookingModal").show();
            try {
                const r = await DC.api(`/filmler/${filmId}/seanslar/`);
                s.film = r.film;
                s.gunler = r.gunler;
                $("bookingModalTitle").textContent = `${r.film.ad} – Bilet Al`;
                booking._dilCiz();
                booking._gunleriCiz();
                // Belirli bir seans istendiyse (öneri motorundan) onu seç; yoksa seansı olan ilk gün
                let gi = s.gunler.findIndex(g => g.seanslar.some(x => x.id === seansId));
                if (gi < 0) gi = s.gunler.findIndex(g => booking._seanslar(g).length);
                if (gi >= 0) {
                    booking.gunSec(gi);
                    if (seansId) booking.seansSec(seansId);
                }
            } catch (e) {
                $("bookingError").textContent = e.message;
            }
        },

        _filmAdi(filmId) {
            return (DC.movies && DC.movies.ad(filmId)) || "";
        },

        /** Seçili dil filtresine uyan seanslar ("" = hepsi). */
        _seanslar(g) {
            return s.dil ? g.seanslar.filter(x => x.dil === s.dil) : g.seanslar;
        },

        /** Dil seçimi: Tümü / Türkçe Dublaj / Altyazılı + film dublajlı değilse açık uyarı. */
        _dilCiz() {
            const f = s.film || {};
            const kutu = $("dilSecim");
            const not = $("dilNot");
            const secenek = (deger, metin, ikon, var_) => `
                <button type="button" class="dil-secenek ${s.dil === deger ? "active" : ""}" data-dil="${deger}" ${var_ ? "" : "disabled"}>
                    <i class="fa-solid ${ikon} me-1"></i>${metin}${var_ ? "" : " (yok)"}
                </button>`;
            // Film hangi dilleri destekliyorsa sadece o seçenekler gösterilir
            kutu.innerHTML =
                (f.dublaj && f.altyazi ? secenek("", "Tümü", "fa-layer-group", f.dublaj_var || f.altyazi_var) : "") +
                (f.dublaj ? secenek("dublaj", "Türkçe Dublaj", "fa-microphone", f.dublaj_var) : "") +
                (f.altyazi ? secenek("altyazi", "Altyazılı", "fa-closed-captioning", f.altyazi_var) : "");
            kutu.querySelectorAll(".dil-secenek").forEach(b => b.addEventListener("click", () => booking.dilSec(b.dataset.dil)));
            let metin = "";
            if (!f.dublaj) metin = "Bu filmde Türkçe dublaj yoktur. Tüm seanslar orijinal dilde ve Türkçe altyazılıdır.";
            else if (!f.altyazi) metin = "Bu film yalnızca Türkçe dublajlı gösteriliyor; altyazılı seans yoktur.";
            not.style.display = metin ? "" : "none";
            not.innerHTML = metin ? `<i class="fa-solid fa-circle-info me-2"></i>${DC.esc(metin)}` : "";
        },

        dilSec(dil) {
            s.dil = dil;
            booking._dilCiz();
            booking._gunleriCiz();
            // Seçili gün bu dilde seans içermiyorsa ilk uygun güne geç
            let gi = s.gunIndex;
            if (gi < 0 || !booking._seanslar(s.gunler[gi]).length) gi = s.gunler.findIndex(g => booking._seanslar(g).length);
            if (gi >= 0) booking.gunSec(gi);
            else {
                $("session-times-container").innerHTML = `<span class="text-secondary small">Bu dilde seans yok.</span>`;
            }
        },

        _gunleriCiz() {
            $("date-times-container").innerHTML = s.gunler.map((g, i) => {
                const n = booking._seanslar(g).length;
                return `
                <button type="button" class="date-card" data-i="${i}" ${n ? "" : "disabled"}
                        aria-label="${DC.esc(g.gun_adi)} ${g.gun_no} ${DC.esc(g.ay)}">
                    <span class="dc-gun">${DC.esc(i < 2 ? g.gun : g.gun_kisa)}</span>
                    <span class="dc-no">${g.gun_no}</span>
                    <span class="dc-ay">${DC.esc(g.ay)}</span>
                    <span class="dc-adet">${n ? n + " seans" : "seans yok"}</span>
                </button>`;
            }).join("");
            $("date-times-container").querySelectorAll(".date-card").forEach(b => b.addEventListener("click", () => booking.gunSec(+b.dataset.i)));
        },

        gunSec(i) {
            s.gunIndex = i;
            document.querySelectorAll(".date-card").forEach(b => b.classList.toggle("active", +b.dataset.i === i));
            const g = s.gunler[i];
            const simdi = Date.now();
            $("selectedDayTitle").textContent = `${g.gun_adi}, ${g.gun_no} ${g.ay}`;
            const liste = booking._seanslar(g);
            $("session-times-container").innerHTML = liste.length
                ? liste.map(x => {
                    const gecti = new Date(x.baslangic).getTime() <= simdi;
                    const doluluk = x.kapasite ? Math.round(100 * (x.kapasite - x.bos_koltuk) / x.kapasite) : 0;
                    const dolu = x.bos_koltuk === 0;
                    const durum = dolu ? "Seans dolu" : x.bos_koltuk <= 5 ? `Son ${x.bos_koltuk} koltuk!` : `${x.bos_koltuk} boş koltuk`;
                    const renk = dolu ? "bg-danger" : doluluk >= 80 ? "bg-warning" : "bg-success";
                    return `<button type="button" class="session-card ${x.bos_koltuk <= 5 && !dolu ? "az" : ""}" data-id="${x.id}" ${gecti || dolu ? "disabled" : ""}>
                        <span class="sc-saat">${x.saat}</span>
                        <span class="sc-dil ${x.dil}"><i class="fa-solid ${x.dil === "altyazi" ? "fa-closed-captioning" : "fa-microphone"} me-1"></i>${DC.esc(x.dil_kisa)}</span>
                        <span class="sc-salon"><i class="fa-solid fa-location-dot me-1"></i>${DC.esc(x.salon)}</span>
                        <span class="sc-fiyat">${DC.tl(x.fiyat)}</span>
                        <span class="sc-bar"><span class="${renk}" style="width:${doluluk}%"></span></span>
                        <span class="sc-durum">${durum}</span>
                    </button>`;
                }).join("")
                : `<span class="text-secondary small">Bu tarihte seans yok.</span>`;
            $("session-times-container").querySelectorAll(".session-card").forEach(b => b.addEventListener("click", () => booking.seansSec(+b.dataset.id)));
            booking._yoklamaDurdur();
            s.seans = null;
            s.secili.clear();
            $("seatArea").style.display = "none"; $("seatPlaceholder").style.display = "";
            booking._ozet();
        },

        async seansSec(id) {
            const g = s.gunler[s.gunIndex];
            const x = g && g.seanslar.find(y => y.id === id);
            if (!x) return;
            if (!s.seans || s.seans.id !== id) s.secili.clear();
            s.seans = x;
            s.fiyat = x.fiyat;
            document.querySelectorAll(".session-card").forEach(b => b.classList.toggle("active", +b.dataset.id === id));
            $("seatArea").style.display = ""; $("seatPlaceholder").style.display = "none";
            $("seatGrid").innerHTML = `<div class="spinner-border text-purple"></div>`;
            $("bookingError").textContent = "";
            await booking._haritaYukle(true);
            booking._yoklamaBaslat();
        },

        async _haritaYukle(ilk) {
            if (!s.seans) return;
            try {
                const r = await DC.api(`/seanslar/${s.seans.id}/koltuklar/`);
                s.harita = r;
                if (!r.satista) {
                    $("bookingError").textContent = "Bu seans artık satışa kapalı.";
                }
                booking._haritaCiz(ilk);
            } catch (e) {
                if (ilk) $("seatGrid").innerHTML = `<div class="text-danger">${DC.esc(e.message)}</div>`;
            }
        },

        _haritaCiz() {
            const r = s.harita;
            const maks = Math.max(...r.siralar.map(x => x.koltuklar.length));
            const grid = $("seatGrid");
            const genislik = window.innerWidth < 576 ? 30 : 38;
            grid.style.gridTemplateColumns = `22px repeat(${maks}, ${genislik}px) 22px`;
            const kaybedilen = [];
            let html = "";
            r.siralar.forEach(sira => {
                html += `<div class="seat-row-label">${sira.sira}</div>`;
                sira.koltuklar.forEach(k => {
                    if (k.durum === "yok") { html += `<span></span>`; return; }   // silinmiş koltuğun yeri
                    let sinif = "available";
                    if (k.durum === "pasif") sinif = "disabled-seat";
                    else if (k.durum === "dolu") {
                        sinif = "occupied";
                        if (s.secili.has(k.id)) { s.secili.delete(k.id); kaybedilen.push(k.kod); sinif += " just-taken"; }
                    } else if (s.secili.has(k.id) || k.durum === "secili") {
                        sinif = "selected";
                        s.secili.set(k.id, k.kod);
                    }
                    const tikla = (sinif === "available" || sinif === "selected") ? `onclick="DC.booking.koltuk(${k.id},'${k.kod}',this)"` : "";
                    html += `<button type="button" class="seat ${sinif}" ${tikla} aria-label="Koltuk ${k.kod}" ${sinif.startsWith("occupied") ? "disabled" : ""}>${k.kod}</button>`;
                });
                for (let i = sira.koltuklar.length; i < maks; i++) html += `<span></span>`;
                html += `<div class="seat-row-label">${sira.sira}</div>`;
            });
            grid.innerHTML = html;
            $("seatLiveInfo").innerHTML = `<i class="fa-solid fa-circle text-success" style="font-size:.5rem"></i> canlı · ${r.bos_koltuk} boş koltuk`;
            if (kaybedilen.length) {
                $("bookingError").textContent = `Seçtiğiniz ${kaybedilen.join(", ")} koltuğu az önce başka biri tarafından alındı.`;
            }
            booking._ozet();
        },

        koltuk(id, kod, el) {
            if (s.secili.has(id)) {
                s.secili.delete(id);
                el.className = "seat available";
            } else {
                if (s.secili.size >= 10) { $("bookingError").textContent = "Tek seferde en fazla 10 koltuk seçebilirsiniz."; return; }
                s.secili.set(id, kod);
                el.className = "seat selected";
            }
            $("bookingError").textContent = "";
            booking._ozet();
        },

        _ozet() {
            const kodlar = [...s.secili.values()].sort((a, b) => a.localeCompare(b, "tr", { numeric: true }));
            $("selectedSeatsText").textContent = kodlar.length ? kodlar.join(", ") : "-";
            const dilEl = $("selectedDilText");
            if (dilEl) {
                dilEl.parentElement.style.display = s.seans ? "" : "none";
                dilEl.textContent = s.seans ? s.seans.dil_metin : "";
                dilEl.className = "sc-dil-yazi " + (s.seans ? s.seans.dil : "");
            }
            $("totalPriceText").textContent = DC.tl(kodlar.length * s.fiyat);
            if (s.adim === 1) $("bookingNextBtn").disabled = !(s.seans && kodlar.length && (!s.harita || s.harita.satista));
        },

        _yoklamaBaslat() {
            booking._yoklamaDurdur();
            s.yoklama = setInterval(() => { if (!document.hidden && s.adim === 1) booking._haritaYukle(false); }, YOKLAMA_MS);
        },
        _yoklamaDurdur() { clearInterval(s.yoklama); s.yoklama = null; },

        // ------------------------------------------------ adımlar
        _adim(n) {
            s.adim = n;
            // 1. adımda geniş (iki sütun), ödeme ve sonuçta dar pencere
            const dlg = $("bookingDialog");
            if (dlg) { dlg.classList.toggle("modal-xl", n === 1); dlg.classList.toggle("modal-lg", n !== 1); }
            [1, 2, 3].forEach(i => { $("bookingStep" + i).style.display = i === n ? "" : "none"; });
            document.querySelectorAll("#bookingSteps .dc-step").forEach(el => {
                const i = +el.dataset.step;
                el.classList.toggle("active", i === n);
                el.classList.toggle("done", i < n);
            });
            const geri = $("bookingBackBtn"), ileri = $("bookingNextBtn");
            ileri.className = "btn btn-purple";
            if (n === 1) { geri.innerHTML = "İptal"; ileri.innerHTML = "Ödemeye Geç <i class='fa-solid fa-arrow-right ms-1'></i>"; booking._ozet(); }
            if (n === 2) { geri.innerHTML = "<i class='fa-solid fa-arrow-left me-1'></i>Koltuklara Dön"; ileri.innerHTML = "Ödemeyi Onayla ve Bilet Al"; ileri.className = "btn btn-success fw-bold"; ileri.disabled = false; }
            if (n === 3) {
                geri.innerHTML = "<i class='fa-solid fa-file-pdf me-2'></i>E-Arşiv Fatura İndir"; geri.className = "btn btn-outline-info fw-bold";
                ileri.innerHTML = "Biletlerimi Gör"; ileri.disabled = false;
            } else {
                geri.className = "btn btn-secondary";
            }
        },

        async next() {
            if (s.adim === 1) return booking._rezerveEt();
            if (s.adim === 2) return booking._ode();
            if (s.adim === 3) { booking.close(); DC.go("tickets"); }
        },

        async back() {
            if (s.adim === 1) return booking.close();
            if (s.adim === 2) {
                await booking._rezervasyonBirak();
                booking._adim(1);
                await booking._haritaYukle(false);
                booking._yoklamaBaslat();
                return;
            }
            if (s.adim === 3 && s.biletler.length) {
                window.open(`/api/biletler/${s.biletler[0].id}/fatura/`, "_blank");
            }
        },

        async _rezerveEt() {
            if (!DC.state.user) {
                // Pencereyi gizle (durum korunur), giriş yap, sonra devam et
                booking._yoklamaDurdur();
                DC.modal("bookingModal").hide();
                DC.auth.girisAc(() => {
                    DC.modal("bookingModal").show();
                    booking._haritaYukle(false).then(() => { booking._yoklamaBaslat(); booking._rezerveEt(); });
                }, "Bilet almak için giriş yapın. Seçtiğiniz koltuklar korunacak.");
                return;
            }
            const btn = $("bookingNextBtn");
            DC.butonYukleniyor(btn, true, "Koltuklar ayrılıyor...");
            $("bookingError").textContent = "";
            try {
                const r = await DC.api("/rezervasyon/", { method: "POST", body: { seans_id: s.seans.id, koltuklar: [...s.secili.keys()] } });
                s.siparis = r.siparis;
                booking._yoklamaDurdur();
                DC.butonYukleniyor(btn, false);
                booking._adim(2);
                booking._odemeHazirla();
            } catch (e) {
                DC.butonYukleniyor(btn, false);
                booking._adim(1);
                $("bookingError").textContent = e.message;
                if (e.kod === "koltuk_dolu") {
                    (e.veri.dolu_koltuklar || []).forEach(id => s.secili.delete(id));
                    await booking._haritaYukle(false);
                }
            }
        },

        async _odemeHazirla() {
            const sp = s.siparis;
            $("orderSummary").innerHTML = `
                <div class="fw-bold text-white mb-1">${DC.esc(sp.film)}</div>
                <div class="text-secondary"><i class="fa-regular fa-calendar me-2"></i>${new Date(sp.seans.baslangic).toLocaleDateString("tr-TR", { weekday: "long", day: "numeric", month: "long" })} · ${sp.seans.saat}</div>
                <div class="text-secondary"><i class="fa-solid fa-location-dot me-2"></i>${DC.esc(sp.seans.salon)}</div>
                <div class="text-secondary"><i class="fa-solid ${sp.seans.dil === "altyazi" ? "fa-closed-captioning" : "fa-microphone"} me-2"></i>Dil: <strong class="text-warning">${DC.esc(sp.seans.dil_metin)}</strong></div>
                <div class="text-secondary"><i class="fa-solid fa-couch me-2"></i>Koltuk: <strong class="text-white">${sp.koltuklar.join(", ")}</strong></div>`;
            $("paymentModalTotal").textContent = DC.tl(sp.tutar);
            $("paymentError").textContent = "";
            $("onBilgiCheck").checked = false;
            $("mesafeliCheck").checked = false;
            $("saveCardCheck").checked = false;      // KVKK: varsayılan işaretsiz
            $("saveCardNameWrap").style.display = "none";
            booking._sayacBaslat(sp.kalan_saniye);
            const sel = $("paymentMethodSelect");
            sel.innerHTML = `<option value="new">Yeni Kart Gir</option>`;
            try {
                const { kartlar } = await DC.api("/kartlar/");
                s.kartlar = kartlar;
                sel.innerHTML = kartlar.map(k => `<option value="${k.id}">${DC.esc(k.kart_adi || k.marka)} ${k.maskeli} (${k.son_kullanma})</option>`).join("") +
                    `<option value="new">Yeni Kart Gir</option>`;
            } catch (e) { /* kart listesi alınamazsa yeni kart */ }
            booking._yontemDegisti();
            // Site bakiyesi: iptal edilen biletlerin ücreti; varsa varsayılan olarak kullanılır
            s.bakiye = 0;
            try { s.bakiye = (await DC.api("/bakiye/")).bakiye || 0; } catch (e) { /* bakiye alınamazsa kartla devam */ }
            $("odemeBakiye").hidden = !(s.bakiye > 0);
            $("bakiyeKullanCheck").checked = s.bakiye > 0;
            booking._bakiyeGuncelle();
        },

        /** Bakiye anahtarına göre özet ve kart alanını günceller. */
        _bakiyeGuncelle() {
            const sp = s.siparis;
            if (!sp) return;
            const kullan = $("bakiyeKullanCheck").checked && s.bakiye > 0;
            const dusen = kullan ? Math.min(s.bakiye, sp.tutar) : 0;
            const kalan = Math.round((sp.tutar - dusen) * 100) / 100;
            $("odemeBakiyeTutar").textContent = DC.tl(s.bakiye);
            $("odemeBakiyeOzet").textContent = !kullan ? "Bakiyeniz bu ödemede kullanılmayacak."
                : kalan <= 0 ? "Tutarın tamamı bakiyenizden ödenecek; kart gerekmez."
                : `Bakiyeden ${DC.tl(dusen)}, karttan ${DC.tl(kalan)} ödenecek.`;
            $("kartAlani").hidden = kullan && kalan <= 0;
            $("paymentModalTotal").textContent = !kullan || dusen <= 0 ? DC.tl(sp.tutar)
                : kalan <= 0 ? `${DC.tl(sp.tutar)} (bakiyeden)` : `${DC.tl(kalan)} (karttan)`;
            s.kartGerekli = !(kullan && kalan <= 0);
            s.bakiyeKullan = kullan;
        },

        _yontemDegisti() {
            $("newCardDetails").style.display = $("paymentMethodSelect").value === "new" ? "" : "none";
        },

        _sayacBaslat(saniye) {
            clearInterval(s.sayac);
            const bitis = Date.now() + saniye * 1000;
            const guncelle = () => {
                const kalan = Math.max(0, Math.round((bitis - Date.now()) / 1000));
                $("timerText").textContent = `${String(Math.floor(kalan / 60)).padStart(2, "0")}:${String(kalan % 60).padStart(2, "0")}`;
                $("reservationTimer").classList.toggle("urgent", kalan <= 60);
                if (kalan <= 0) {
                    clearInterval(s.sayac);
                    s.siparis = null;
                    booking._adim(1);
                    $("bookingError").textContent = "Rezervasyon süreniz doldu, koltuklar serbest bırakıldı. Lütfen tekrar seçin.";
                    booking._haritaYukle(false).then(booking._yoklamaBaslat);
                }
            };
            guncelle();
            s.sayac = setInterval(guncelle, 1000);
        },

        async _ode() {
            const form = $("paymentForm");
            const hata = $("paymentError");
            DC.formHataTemizle(form);
            if (!$("onBilgiCheck").checked || !$("mesafeliCheck").checked) {
                hata.textContent = "Devam etmek için Ön Bilgilendirme Formu ve Mesafeli Satış Sözleşmesi'ni onaylayın.";
                return;
            }
            const btn = $("bookingNextBtn");
            const yontem = $("paymentMethodSelect").value;
            const govde = {
                siparis_no: s.siparis.siparis_no,
                on_bilgilendirme_onay: true,
                mesafeli_satis_onay: true,
            };
            if (s.bakiyeKullan) govde.bakiye_kullan = true;
            DC.butonYukleniyor(btn, true, "Ödeme alınıyor...");
            s.odemede = true;
            try {
                if (!s.kartGerekli) {
                    /* tamamı bakiyeden: kart bilgisi gönderilmez */
                } else if (yontem === "new") {
                    let tok;
                    try {
                        tok = await DC.kartTokenAl("pay");
                    } catch (e) {
                        DC.formHataGoster(form, e);
                        return;
                    }
                    govde.kart_token = tok.kart_token;
                    govde.kart_kaydet = $("saveCardCheck").checked;
                    govde.kart_adi = $("saveCardName").value;
                } else {
                    govde.kart_id = +yontem;
                }
                const r = await DC.api("/odeme/", { method: "POST", body: govde });
                clearInterval(s.sayac);
                s.siparis = null;
                s.biletler = r.biletler;
                booking._basari(r);
                if (s.bakiyeKullan) DC.auth.yenile();          // menüdeki bakiye güncellensin
            } catch (e) {
                if (["odeme_reddedildi", "sure_doldu"].includes(e.kod)) {
                    // Rezervasyon sunucuda kaldırıldı → koltuk seçimine dön
                    clearInterval(s.sayac);
                    s.siparis = null;
                    booking._adim(1);
                    $("bookingError").textContent = e.message;
                    await booking._haritaYukle(false);
                    booking._yoklamaBaslat();
                } else {
                    DC.formHataGoster(form, e);
                }
            } finally {
                s.odemede = false;
                DC.butonYukleniyor(btn, false);
                if (s.adim !== 2) booking._adim(s.adim);   // adım değiştiyse buton metinlerini yenile
            }
        },

        _basari(r) {
            booking._adim(3);
            const u = DC.state.user;
            $("email-sent-info").innerHTML = `<i class="fa-solid fa-envelope me-1"></i>Biletiniz ve e-Arşiv faturanız <strong>${DC.esc(u ? u.email : "")}</strong> adresine gönderildi.`;
            const grup = DC.tickets.grupla(r.biletler)[0];
            $("successTicketContentContainer").innerHTML = DC.tickets.kart(grup, true);
            DC.sesCal();
            if (u) {
                u.aktif_bilet_sayisi = r.aktif_bilet_sayisi;
                u.okunmamis_bildirim = r.okunmamis_bildirim;
                DC.auth.renderNavbar();
            }
            DC.notif.yukle();
            DC.toast("Biletiniz hazır! İyi seyirler 🍿");
        },

        async _rezervasyonBirak() {
            if (!s.siparis) return;
            const no = s.siparis.siparis_no;
            s.siparis = null;
            clearInterval(s.sayac);
            try { await DC.api(`/rezervasyon/${no}/`, { method: "DELETE" }); } catch (e) { /* süre zaten dolmuş olabilir */ }
        },

        _temizle(gizle = true) {
            booking._yoklamaDurdur();
            clearInterval(s.sayac);
            if (s.siparis && s.adim === 2 && !s.odemede) booking._rezervasyonBirak();
            if (gizle) DC.modal("bookingModal").hide();
        },

        close() { booking._temizle(true); },

        baglan() {
            $("bookingStep2").querySelector(".dc-card-fields").innerHTML = DC.kartAlanlari("pay");
            DC.kartBicimle("pay");
            $("paymentMethodSelect").addEventListener("change", booking._yontemDegisti);
            $("bakiyeKullanCheck").addEventListener("change", booking._bakiyeGuncelle);
            $("saveCardCheck").addEventListener("change", e => { $("saveCardNameWrap").style.display = e.target.checked ? "" : "none"; });
            $("paymentForm").addEventListener("submit", e => { e.preventDefault(); booking._ode(); });
            ["onBilgiCheck", "mesafeliCheck"].forEach(id => $(id).addEventListener("change", () => { $("paymentError").textContent = ""; }));
            // Sekme kapanırken bekleyen rezervasyonu bırak
            window.addEventListener("pagehide", () => {
                if (s.siparis && s.adim === 2) {
                    fetch(`/api/rezervasyon/${s.siparis.siparis_no}/`, {
                        method: "DELETE", keepalive: true, credentials: "same-origin",
                        headers: { "X-CSRFToken": (document.cookie.match(/csrftoken=([^;]+)/) || [])[1] || "" },
                    });
                }
            });
            window.addEventListener("resize", () => { if (s.harita && s.adim === 1) booking._haritaCiz(); });
        },
    };

    DC.booking = booking;
})(window.DC);
