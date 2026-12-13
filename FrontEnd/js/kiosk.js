/* =====================================================================
   Kiosk: salon önündeki bilet doğrulama ekranı.
   Yönetici "Kiosk Modunu Başlat" deyince bu cihaza kısıtlı bir anahtar verilir
   (localStorage) ve yönetici oturumu kapatılır. Kiosk açıkken sitenin geri
   kalanı yüklenmez; menüler gizlidir. Çıkmak için kiosk başlatılırken
   belirlenen çıkış şifresi girilir. İstekler oturum çerezi yerine
   X-Kiosk-Anahtar başlığıyla gider; bu anahtar sadece bilet doğrulayabilir.
   USB QR okuyucu klavye gibi çalışır: okuttuğu metni kutuya yazıp Enter'a basar.
   ===================================================================== */
(function (DC) {
    "use strict";

    const ANAHTAR = "dc-kiosk";
    const $ = id => document.getElementById(id);
    const SONUC_SURE_MS = { basarili: 6000, hata: 8000 };
    let geriDonus = null;
    let durdu = false;           // yönetici kioskü duraklattı mı
    let kapaniyor = false;
    const DURUM_MS = 10000;      // yönetici duraklatınca / kapatınca en geç 10 sn'de fark edilir
    let mesgul = false;
    let tarayici = null;          // kamera ile QR okuma
    const KAMERA_ANAHTAR = "dc-kiosk-kamera";

    function bilgi() {
        try { return JSON.parse(localStorage.getItem(ANAHTAR) || "null"); } catch (e) { return null; }
    }

    async function kioskApi(yol, body) {
        const b = bilgi();
        let res;
        try {
            res = await fetch("/api" + yol, {
                method: body === undefined ? "GET" : "POST",
                credentials: "omit",                     // oturum çerezi gönderilmez
                headers: { "Content-Type": "application/json", "Accept": "application/json", "X-Kiosk-Anahtar": (b && b.anahtar) || "" },
                body: body === undefined ? undefined : JSON.stringify(body),
            });
        } catch (e) {
            throw new DC.ApiError({ hata: "Sunucuya ulaşılamadı. Lütfen görevliye başvurun.", kod: "ag_hatasi" }, 0);
        }
        const veri = (res.headers.get("content-type") || "").includes("json") ? await res.json() : {};
        if (!res.ok || veri.ok === false) throw new DC.ApiError(veri, res.status);
        return veri;
    }

    const kiosk = {
        acik: false,

        aktifMi() { const b = bilgi(); return !!(b && b.anahtar); },

        kaydet(anahtar, ad) {
            try { localStorage.setItem(ANAHTAR, JSON.stringify({ anahtar, ad })); } catch (e) { /* gizli sekme */ }
        },

        temizle() {
            try { localStorage.removeItem(ANAHTAR); } catch (e) { /* yok say */ }
        },

        async baslat() {
            kiosk.acik = true;
            document.body.classList.add("kiosk-modu");
            $("kiosk-view").style.display = "";
            $("ksAd").textContent = (bilgi() || {}).ad || "";
            kiosk.saat();
            setInterval(kiosk.saat, 1000);
            history.replaceState({}, "", location.pathname);

            $("ksForm").addEventListener("submit", e => { e.preventDefault(); kiosk.dogrula(); });
            $("ksCikisBtn").addEventListener("click", () => {
                $("kioskCikisForm").reset();
                $("kioskCikisHata").textContent = "";
                DC.modal("kioskCikisModal").show();
            });
            $("kioskCikisForm").addEventListener("submit", e => { e.preventDefault(); kiosk.cikis(); });
            tarayici = DC.qrKamera.olustur($("ksVideo"), kod => {
                if (mesgul || durdu || $("ksSonuc").style.display !== "none") return;
                $("ksKod").value = kod;
                kiosk.dogrula();
            });
            $("ksKameraBtn").addEventListener("click", () => (tarayici.acik ? kiosk.kameraKapat() : kiosk.kameraAc()));
            // Kamera bir önceki açılışta açıktıysa (izin verilmişse) kendiliğinden açılır
            try { if (localStorage.getItem(KAMERA_ANAHTAR) === "1") kiosk.kameraAc(true); } catch (e) { /* yok say */ }
            $("kioskCikisModal").addEventListener("shown.bs.modal", () => $("kioskCikisSifre").focus());
            $("kioskCikisModal").addEventListener("hidden.bs.modal", () => kiosk.odak());

            // Kutu her zaman odakta kalsın (USB okuyucu nereye yazacağını bilmez)
            document.addEventListener("click", () => setTimeout(kiosk.odak, 50));
            setInterval(kiosk.odak, 2000);
            // Sağ tık menüsü ve sürükleme kapalı
            document.addEventListener("contextmenu", e => e.preventDefault());
            document.addEventListener("dragstart", e => e.preventDefault());
            // İlk dokunuşta tam ekran (tarayıcılar sadece kullanıcı etkileşimiyle izin verir)
            const tamEkran = () => {
                if (!document.fullscreenElement && document.documentElement.requestFullscreen) {
                    document.documentElement.requestFullscreen().catch(() => {});
                }
            };
            document.addEventListener("pointerdown", tamEkran);
            document.addEventListener("keydown", tamEkran);

            kiosk.odak();
            await kiosk.durumKontrol();
            setInterval(kiosk.durumKontrol, DURUM_MS);
        },

        /** Kurulum bağlantısıyla (#kiosk-kur=...) açılan cihaz: anahtarı kaydeder ve kiosk ekranına geçer. */
        async kurulumdanBaslat(anahtar) {
            kiosk.kaydet(anahtar, "");
            history.replaceState(null, "", location.pathname);
            // Bu tarayıcıda açık bir oturum varsa kapatılır; kiosk oturumla değil anahtarla çalışır
            try { await DC.api("/auth/cikis/", { method: "POST" }); } catch (e) { /* oturum yoksa sorun değil */ }
            kiosk.baslat();
        },

        async durumKontrol() {
            try {
                const r = await kioskApi("/kiosk/durum/");
                $("ksAd").textContent = r.kiosk.ad;
                kiosk.duraklat(!!r.kiosk.duraklatildi);
            } catch (e) {
                if (e.durum === 401) kiosk.kapandi();
            }
        },

        /** Yönetici kioskü duraklatınca ekranda "hizmet dışı" yazar; okutma kapanır. */
        duraklat(durum) {
            if (durum === durdu || kapaniyor) return;
            durdu = durum;
            $("ksDurdu").hidden = !durum;
            $("ksKod").disabled = durum;
            $("ksOnaylaBtn").disabled = durum;
            if (durum) {
                clearTimeout(geriDonus);
                $("ksBekle").style.display = "none";
                $("ksSonuc").style.display = "none";
                if (tarayici) tarayici.beklet(true);
            } else {
                kiosk.bekle();
            }
        },

        async kameraAc(sessiz) {
            const hata = $("ksKameraHata");
            hata.textContent = "";
            $("ksKameraBtn").disabled = true;
            try {
                await tarayici.baslat();
                $("ksIkon").hidden = true;
                $("ksKameraKutu").hidden = false;
                $("ksAltYazi").textContent = "QR kodu kameraya gösterin, okuyucuya tutun veya bilet numaranızı yazın.";
                $("ksKameraBtn").innerHTML = `<i class="fa-solid fa-video-slash me-2"></i><span>Kamerayı kapat</span>`;
                try { localStorage.setItem(KAMERA_ANAHTAR, "1"); } catch (e) { /* yok say */ }
            } catch (e) {
                if (!sessiz) hata.textContent = e.message;
            } finally {
                $("ksKameraBtn").disabled = false;
                kiosk.odak();
            }
        },

        kameraKapat() {
            tarayici.durdur();
            $("ksKameraKutu").hidden = true;
            $("ksIkon").hidden = false;
            $("ksAltYazi").textContent = "QR kodu okuyucuya tutun veya bilet numaranızı yazın.";
            $("ksKameraBtn").innerHTML = `<i class="fa-solid fa-camera me-2"></i><span>Kamerayla okut</span>`;
            $("ksKameraHata").textContent = "";
            try { localStorage.removeItem(KAMERA_ANAHTAR); } catch (e) { /* yok say */ }
            kiosk.odak();
        },

        saat() {
            const d = new Date();
            $("ksSaat").textContent = d.toLocaleTimeString("tr-TR", { hour: "2-digit", minute: "2-digit" });
        },

        odak() {
            if (!kiosk.acik || durdu || document.querySelector(".modal.show")) return;
            const k = $("ksKod");
            if (document.activeElement !== k) k.focus({ preventScroll: true });
        },

        async dogrula() {
            const kod = $("ksKod").value.trim();
            if (!kod || mesgul || durdu) return;
            mesgul = true;
            $("ksOnaylaBtn").disabled = true;
            try {
                const r = await kioskApi("/kiosk/dogrula/", { kod });
                kiosk.sonucGoster(r);
            } catch (e) {
                if (e.durum === 401) { kiosk.kapandi(); return; }
                if (e.kod === "kiosk_duraklatildi") { kiosk.duraklat(true); return; }
                kiosk.sonucGoster({ basarili: false, sonuc: "hata", mesaj: e.message });
            } finally {
                $("ksKod").value = "";
                $("ksOnaylaBtn").disabled = false;
                mesgul = false;
            }
        },

        sonucGoster(r) {
            const b = r.bilet;
            const uyari = r.sonuc === "erken" || r.sonuc === "gec";
            const sinif = r.basarili ? "basarili" : uyari ? "uyari" : "hata";
            const ikon = r.basarili ? "fa-circle-check" : uyari ? "fa-clock" : "fa-circle-xmark";
            const baslik = r.basarili ? "Biletiniz onaylandı" : uyari ? "Giriş şu an yapılamıyor" : "Bilet onaylanamadı";
            const bilet = b ? `
                <div class="kiosk-bilet">
                    <div class="kiosk-bilet-film">${DC.esc(b.film)}</div>
                    <div class="kiosk-bilet-grid">
                        <div><span>Salon</span><strong>${DC.esc(b.salon)}</strong></div>
                        <div><span>Seans</span><strong>${DC.esc(b.saat)}</strong></div>
                        <div><span>Koltuk</span><strong>${DC.esc(b.koltuk)}</strong></div>
                    </div>
                    <div class="kiosk-bilet-alt">${DC.esc(b.tarih)} · ${DC.esc(b.dil)} · ${DC.esc(b.bilet_no)}</div>
                </div>` : "";
            const s = $("ksSonuc");
            s.className = "kiosk-kart kiosk-sonuc " + sinif;
            s.innerHTML = `
                <div class="kiosk-sonuc-ikon"><i class="fa-solid ${ikon}"></i></div>
                <h1 class="kiosk-baslik">${baslik}</h1>
                <p class="kiosk-alt">${DC.esc(r.basarili ? "İyi seyirler! Bilet bilgileriniz aşağıda." : r.mesaj)}</p>
                ${bilet}
                <button type="button" class="kiosk-btn kiosk-btn-ikincil" onclick="DC.kiosk.bekle()"><span>Tamam</span></button>`;
            $("ksBekle").style.display = "none";
            s.style.display = "";
            if (tarayici) tarayici.beklet(true);
            clearTimeout(geriDonus);
            geriDonus = setTimeout(kiosk.bekle, r.basarili ? SONUC_SURE_MS.basarili : SONUC_SURE_MS.hata);
        },

        bekle() {
            clearTimeout(geriDonus);
            if (durdu) return;
            $("ksSonuc").style.display = "none";
            $("ksBekle").style.display = "";
            if (tarayici) tarayici.beklet(false);
            kiosk.odak();
        },

        /** Kiosk uzaktan kapatıldıysa veya anahtar geçersizse normal siteye dön. */
        kapandi() {
            if (kapaniyor) return;
            kapaniyor = true;
            $("ksDurdu").hidden = true;
            kiosk.temizle();
            if (tarayici) tarayici.durdur();
            const s = $("ksSonuc");
            s.className = "kiosk-kart kiosk-sonuc hata";
            s.innerHTML = `<div class="kiosk-sonuc-ikon"><i class="fa-solid fa-power-off"></i></div>
                <h1 class="kiosk-baslik">Kiosk kapatıldı</h1><p class="kiosk-alt">Bu ekran yönetici tarafından kapatıldı.</p>`;
            $("ksBekle").style.display = "none";
            s.style.display = "";
            setTimeout(() => location.replace(location.pathname), 4000);
        },

        async cikis() {
            const sifre = $("kioskCikisSifre").value;
            const hata = $("kioskCikisHata");
            hata.textContent = "";
            if (!sifre) { hata.textContent = "Çıkış şifresini girin."; return; }
            const btn = $("kioskCikisForm").querySelector("[type=submit]");
            DC.butonYukleniyor(btn, true);
            try {
                await kioskApi("/kiosk/cikis/", { sifre });
                kiosk.temizle();
                try { localStorage.removeItem(KAMERA_ANAHTAR); } catch (e) { /* yok say */ }
                if (tarayici) tarayici.durdur();
                if (document.fullscreenElement) document.exitFullscreen().catch(() => {});
                location.replace(location.pathname);
            } catch (e) {
                DC.butonYukleniyor(btn, false);
                if (e.durum === 401) { kiosk.kapandi(); return; }
                hata.textContent = e.message;
                $("kioskCikisSifre").value = "";
            }
        },
    };

    DC.kiosk = kiosk;
})(window.DC);
