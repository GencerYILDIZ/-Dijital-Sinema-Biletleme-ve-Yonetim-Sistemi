/* =====================================================================
   Bilet Doğrulama (yönetici): canlı giriş akışı, görevli doğrulaması,
   kiosk cihazları ve kiosk modunu başlatma.
   Akış 5 saniyede bir yenilenir; sayfadan çıkınca yenileme durur.
   ===================================================================== */
(function (DC) {
    "use strict";

    const $ = id => document.getElementById(id);
    const YENILEME_MS = 5000;
    let zamanlayici = null;
    let sonId = null;            // yeni kayıt gelince satırı vurgulamak için
    let filtre = { sonuc: "", salon: "", q: "" };
    let araGecikme = null;
    let yukleniyor = false;
    let tarayici = null;
    let kioskModu = "bu-cihaz";  // kiosk penceresi: "bu-cihaz" (bu bilgisayar kiosk olur) veya "ekle" (başka cihaz)
    let duraklatildi = false;    // canlı akış yenilenmesi durduruldu mu
    let sonVeri = null;          // temizle için son liste
    let arsivGun = "";           // Kaldırılan Kayıtlar: seçili gün ("" = tümü)
    let arsivKayitlar = [];
    const arsivSecili = new Set();

    const ROZET = {
        onaylandi: ["dg-ok", "fa-circle-check"],
        kullanilmis: ["dg-red", "fa-rotate-left"],
        iptal: ["dg-red", "fa-ban"],
        odenmemis: ["dg-red", "fa-hourglass-half"],
        erken: ["dg-uyari", "fa-clock"],
        gec: ["dg-uyari", "fa-calendar-xmark"],
        bulunamadi: ["dg-red", "fa-circle-question"],
        gecersiz_qr: ["dg-red", "fa-triangle-exclamation"],
    };

    function bugun() {
        const d = new Date();
        return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
    }

    const dg = {
        baglan() {
            $("dgGun").value = bugun();
            $("dgGun").addEventListener("change", () => { sonId = null; dg.yukle(); });
            $("dgSonucFiltre").addEventListener("click", e => {
                const b = e.target.closest("[data-sonuc]");
                if (!b) return;
                $("dgSonucFiltre").querySelectorAll("button").forEach(x => x.classList.toggle("active", x === b));
                filtre.sonuc = b.dataset.sonuc;
                dg.yukle();
            });
            $("dgSalon").addEventListener("change", () => { filtre.salon = $("dgSalon").value; dg.yukle(); });
            $("dgAra").addEventListener("input", () => {
                clearTimeout(araGecikme);
                araGecikme = setTimeout(() => { filtre.q = $("dgAra").value.trim(); dg.yukle(); }, 300);
            });
            $("dgForm").addEventListener("submit", e => { e.preventDefault(); dg.dogrula(true); });
            $("dgSorgulaBtn").addEventListener("click", () => dg.dogrula(false));
            tarayici = DC.qrKamera.olustur($("dgVideo"), kod => {
                $("dgKod").value = kod;
                dg.dogrula(true);
            });
            $("dgKameraBtn").addEventListener("click", () => (tarayici.acik ? dg.kameraKapat() : dg.kameraAc()));
            $("dgDuraklatBtn").addEventListener("click", () => dg.akisDuraklat(!duraklatildi));
            $("dgTemizleBtn").addEventListener("click", () => dg.akisTemizle());
            $("dgSekmeAkis").addEventListener("click", () => dg.sekme("akis"));
            $("dgSekmeArsiv").addEventListener("click", () => dg.sekme("arsiv"));
            $("dgArsivHepsi").addEventListener("change", e => {
                arsivSecili.clear();
                if (e.target.checked) arsivKayitlar.forEach(k => arsivSecili.add(k.id));
                dg.arsivCiz();
            });
            $("dgArsivListe").addEventListener("change", e => {
                const c = e.target.closest("[data-arsiv-id]");
                if (!c) return;
                const id = +c.dataset.arsivId;
                c.checked ? arsivSecili.add(id) : arsivSecili.delete(id);
                dg._arsivSecimGuncelle();
            });
            $("dgArsivGunler").addEventListener("click", e => {
                const b = e.target.closest("[data-gun]");
                if (!b) return;
                arsivGun = b.dataset.gun;
                arsivSecili.clear();
                dg.arsivYukle();
            });
            $("dgArsivGeriAl").addEventListener("click", () => dg.arsivGeriAl());
            $("dgArsivSeciliSil").addEventListener("click", () => dg.arsivKaliciSil("secili"));
            $("dgArsivHepsiniSil").addEventListener("click", () => dg.arsivKaliciSil("hepsi"));
            $("dgOtomatikSil").addEventListener("change", e => dg.otomatikSilAyarla(e.target.checked));
            $("dgKioskBaslatBtn").addEventListener("click", () => dg.kioskPenceresi("bu-cihaz"));
            $("dgKioskEkleBtn").addEventListener("click", () => dg.kioskPenceresi("ekle"));
            $("kioskKurulumKopyala").addEventListener("click", async () => {
                const g = $("kioskKurulumLink");
                try { await navigator.clipboard.writeText(g.value); } catch (e) { g.select(); document.execCommand("copy"); }
                DC.toast("Bağlantı kopyalandı.");
            });
            $("kioskBaslatModal").addEventListener("shown.bs.modal", () => $("kioskAd").focus());
            $("kioskBaslatForm").addEventListener("submit", e => { e.preventDefault(); dg.kioskBaslat(); });
        },

        async ac() {
            if (!$("dgGun").value) $("dgGun").value = bugun();
            dg.salonlariYukle();
            await Promise.all([dg.yukle(), dg.kiosklariYukle()]);
            dg.kapat();
            zamanlayici = setInterval(() => {
                if (document.hidden) return;
                if (!duraklatildi) dg.yukle(true);
                dg.kiosklariYukle();
            }, YENILEME_MS);
            setTimeout(() => $("dgKod").focus(), 100);
        },

        kapat() {
            if (zamanlayici) { clearInterval(zamanlayici); zamanlayici = null; }
        },

        /** Sayfadan çıkınca (DC.go) kamera da kapanır. */
        kapatTumu() {
            dg.kapat();
            if (tarayici && tarayici.acik) dg.kameraKapat();
        },

        async kameraAc() {
            const btn = $("dgKameraBtn");
            $("dgKameraHata").textContent = "";
            btn.disabled = true;
            try {
                await tarayici.baslat();
                $("dgKameraKutu").hidden = false;
                btn.classList.add("active");
                btn.title = "Kamerayı kapat";
            } catch (e) {
                $("dgKameraHata").textContent = e.message;
            } finally {
                btn.disabled = false;
            }
        },

        kameraKapat() {
            tarayici.durdur();
            $("dgKameraKutu").hidden = true;
            $("dgKameraBtn").classList.remove("active");
            $("dgKameraBtn").title = "Kamerayla okut";
        },

        async salonlariYukle() {
            try {
                const r = await DC.api("/admin/salonlar/");
                const secili = $("dgSalon").value;
                $("dgSalon").innerHTML = `<option value="">Tüm salonlar</option>` +
                    r.salonlar.map(s => `<option value="${s.id}">${DC.esc(s.ad)}</option>`).join("");
                $("dgSalon").value = secili;
            } catch (e) { /* filtre olmadan da çalışır */ }
        },

        async yukle(sessiz) {
            if (yukleniyor) return;
            yukleniyor = true;
            const p = new URLSearchParams({ gun: $("dgGun").value || bugun() });
            if (filtre.sonuc) p.set("sonuc", filtre.sonuc);
            if (filtre.salon) p.set("salon", filtre.salon);
            if (filtre.q) p.set("q", filtre.q);
            if (!sessiz) $("dgAkis").innerHTML = `<div class="text-center py-5"><div class="spinner-border text-purple"></div></div>`;
            try {
                const r = await DC.api("/admin/girisler/?" + p.toString());
                dg.ozetCiz(r.ozet);
                sonVeri = { kayitlar: r.kayitlar, son_id: r.son_id, gun: r.gun, kaldirilan: r.kaldirilan || 0 };
                dg.akisCiz(r.kayitlar, r.son_id);
                const s = new Date();
                $("dgGuncelleme").innerHTML = `<i class="fa-solid fa-rotate me-1"></i>Son güncelleme: ${s.toLocaleTimeString("tr-TR")}`;
            } catch (e) {
                if (!sessiz) $("dgAkis").innerHTML = `<div class="text-danger text-center py-4">${DC.esc(e.message)}</div>`;
            } finally {
                yukleniyor = false;
            }
        },

        ozetCiz(o) {
            const oran = o.beklenen ? Math.round((o.giren / o.beklenen) * 100) : 0;
            const kart = (ikon, renk, deger, etiket, ek = "") => `
                <div class="dg-stat">
                    <div class="dg-stat-ikon ${renk}"><i class="fa-solid ${ikon}"></i></div>
                    <div class="dg-stat-metin"><div class="dg-stat-deger">${deger}</div><div class="dg-stat-etiket">${etiket}</div>${ek}</div>
                </div>`;
            $("dgOzet").innerHTML =
                kart("fa-door-open", "dg-ok", `${o.giren}<span class="dg-stat-bolu"> / ${o.beklenen}</span>`, "Salona giren / beklenen",
                    `<div class="progress dg-progress" role="progressbar" aria-label="Giriş oranı" aria-valuenow="${oran}" aria-valuemin="0" aria-valuemax="100"><div class="progress-bar bg-success" style="width:${oran}%"></div></div>`) +
                kart("fa-circle-check", "dg-mor", o.onaylanan, "Onaylanan okutma") +
                kart("fa-circle-xmark", "dg-red", o.reddedilen, "Reddedilen deneme") +
                kart("fa-display", "dg-mavi", o.aktif_kiosk, "Çalışan kiosk");
        },

        /** Canlı akışı durdurur / sürdürür. Duraklatılınca liste yerinde kalır, yeni okutmalar gelmez. */
        akisDuraklat(durum) {
            duraklatildi = !!durum;
            const btn = $("dgDuraklatBtn");
            btn.setAttribute("aria-pressed", String(duraklatildi));
            btn.classList.toggle("btn-outline-warning", !duraklatildi);
            btn.classList.toggle("btn-success", duraklatildi);
            btn.innerHTML = duraklatildi
                ? `<i class="fa-solid fa-play me-1"></i><span>Başlat</span>`
                : `<i class="fa-solid fa-pause me-1"></i><span>Duraklat</span>`;
            $("dgDurduRozet").hidden = !duraklatildi;
            $("dgCanliNokta").classList.toggle("durdu", duraklatildi);
            if (!duraklatildi) dg.yukle(true);
        },

        /** Ekrandaki akışı temizler: kayıtlar silinmez, "Kaldırılan Kayıtlar" sekmesine taşınır. */
        async akisTemizle() {
            if (!sonVeri || !sonVeri.kayitlar.length) { DC.toast("Temizlenecek kayıt yok."); return; }
            if (!(await DC.onayla("Canlı akış temizlensin mi? Kayıtlar silinmez; \"Kaldırılan Kayıtlar\" sekmesine taşınır, oradan geri alabilir veya kalıcı silebilirsiniz.", "Temizle"))) return;
            try {
                const r = await DC.api("/admin/girisler/temizle/", { method: "POST", body: { gun: $("dgGun").value || bugun(), son_id: sonVeri.son_id } });
                DC.toast(r.mesaj);
                dg.yukle(true);
            } catch (e) { DC.toast(e.message, "err"); }
        },

        sekme(ad) {
            const arsiv = ad === "arsiv";
            $("dgAkisPanel").hidden = arsiv;
            $("dgArsivPanel").hidden = !arsiv;
            $("dgSekmeAkis").classList.toggle("active", !arsiv);
            $("dgSekmeArsiv").classList.toggle("active", arsiv);
            $("dgSekmeAkis").setAttribute("aria-selected", String(!arsiv));
            $("dgSekmeArsiv").setAttribute("aria-selected", String(arsiv));
            if (arsiv) { arsivSecili.clear(); dg.arsivYukle(); }
        },

        // ---------------------------------------------------------- Kaldırılan Kayıtlar
        async arsivYukle() {
            $("dgArsivListe").innerHTML = `<div class="text-center py-4"><div class="spinner-border text-purple"></div></div>`;
            try {
                const r = await DC.api("/admin/girisler/kaldirilan/" + (arsivGun ? `?gun=${arsivGun}` : ""));
                arsivKayitlar = r.kayitlar;
                $("dgArsivSayi").textContent = r.toplam;
                $("dgOtomatikSil").checked = r.ayar.otomatik_sil;
                $("dgArsivBilgi").textContent = r.ayar.otomatik_sil
                    ? `Açık: kaldırılan kayıtlar ${r.ayar.sure_saat} saat sonra silinir.`
                    : "Kapalı: kayıtlar siz silene kadar burada kalır.";
                if (r.otomatik_silinen) DC.toast(`${r.otomatik_silinen} eski kayıt kendiliğinden silindi.`);
                const gunAdi = g => new Date(g + "T00:00").toLocaleDateString("tr-TR", { day: "2-digit", month: "long", year: "numeric", weekday: "short" });
                if (arsivGun && !r.gunler.some(g => g.gun === arsivGun)) arsivGun = "";
                $("dgArsivGunler").innerHTML = `<button type="button" class="dg-gun-hap ${arsivGun ? "" : "secili"}" data-gun="">Tümü (${r.toplam})</button>` +
                    r.gunler.map(g => `<button type="button" class="dg-gun-hap ${g.gun === arsivGun ? "secili" : ""}" data-gun="${g.gun}">${DC.esc(gunAdi(g.gun))} (${g.adet})</button>`).join("");
                $("dgArsivHepsiniSilMetin").textContent = arsivGun ? "Bu günü kalıcı sil" : "Tümünü kalıcı sil";
                $("dgArsivHepsiniSil").disabled = !arsivKayitlar.length;
                dg.arsivCiz();
            } catch (e) {
                $("dgArsivListe").innerHTML = `<div class="text-danger text-center py-4">${DC.esc(e.message)}</div>`;
            }
        },

        arsivCiz() {
            const kutu = $("dgArsivListe");
            if (!arsivKayitlar.length) {
                kutu.innerHTML = `<div class="dg-bos"><i class="fa-solid fa-box-archive"></i><div>Kaldırılan kayıt yok.</div><div class="small">Canlı akışta "Temizle"ye bastığınızda kayıtlar buraya taşınır.</div></div>`;
                dg._arsivSecimGuncelle();
                return;
            }
            kutu.innerHTML = arsivKayitlar.map(k => {
                const [renk, ikon] = ROZET[k.sonuc] || ["dg-red", "fa-circle-xmark"];
                const b = k.bilet;
                const detay = b
                    ? `<span><i class="fa-solid fa-film"></i>${DC.esc(b.film)}</span><span><i class="fa-solid fa-location-dot"></i>${DC.esc(b.salon)}</span><span><i class="fa-solid fa-chair"></i>${DC.esc(b.koltuk)}</span>`
                    : "";
                return `
                    <div class="dg-arsiv-satir ${renk}">
                        <input class="form-check-input m-0" type="checkbox" data-arsiv-id="${k.id}" ${arsivSecili.has(k.id) ? "checked" : ""} aria-label="Kaydı seç">
                        <div class="dg-arsiv-zaman">${DC.esc(k.tarih)}<br>${DC.esc(k.saat)}</div>
                        <div class="min-w-0">
                            <div class="dg-satir-ust"><span class="dg-kisi">${DC.esc(b ? b.kisi : (k.girilen || "—"))}</span><span class="dg-sonuc-rozet"><i class="fa-solid ${ikon} me-1"></i>${DC.esc(k.sonuc_metin)}</span></div>
                            <div class="dg-satir-detay">${detay}</div>
                            <div class="dg-satir-alt"><span class="dg-bilet-no">${DC.esc(b ? b.bilet_no : "")}</span><span>${DC.esc(k.kaynak)}</span>${k.kaldirma ? `<span>Kaldırıldı: ${DC.esc(DC.tarihSaat(k.kaldirma))}</span>` : ""}</div>
                        </div>
                        <div></div>
                    </div>`;
            }).join("");
            dg._arsivSecimGuncelle();
        },

        _arsivSecimGuncelle() {
            const n = arsivSecili.size;
            $("dgArsivSecili").textContent = n ? `(${n} seçili)` : "";
            $("dgArsivGeriAl").disabled = !n;
            $("dgArsivSeciliSil").disabled = !n;
            $("dgArsivHepsi").checked = n > 0 && n === arsivKayitlar.length;
        },

        async arsivGeriAl() {
            if (!arsivSecili.size) return;
            try {
                const r = await DC.api("/admin/girisler/geri-al/", { method: "POST", body: { idler: [...arsivSecili] } });
                DC.toast(r.mesaj);
                arsivSecili.clear();
                dg.arsivYukle();
                dg.yukle(true);
            } catch (e) { DC.toast(e.message, "err"); }
        },

        async arsivKaliciSil(kapsam) {
            let govde, metin;
            if (kapsam === "secili") {
                if (!arsivSecili.size) return;
                govde = { idler: [...arsivSecili] };
                metin = `Seçilen ${arsivSecili.size} kayıt kalıcı olarak silinsin mi? Bu işlem geri alınamaz.`;
            } else if (arsivGun) {
                govde = { gun: arsivGun };
                metin = `${arsivGun.split("-").reverse().join(".")} gününe ait ${arsivKayitlar.length} kaldırılmış kayıt kalıcı olarak silinsin mi? Bu işlem geri alınamaz.`;
            } else {
                govde = { hepsi: true };
                metin = "Kaldırılan bütün kayıtlar kalıcı olarak silinsin mi? Bu işlem geri alınamaz.";
            }
            if (!(await DC.onayla(metin, "Kalıcı Sil"))) return;
            try {
                const r = await DC.api("/admin/girisler/kalici-sil/", { method: "POST", body: govde });
                DC.toast(r.mesaj);
                arsivSecili.clear();
                dg.arsivYukle();
                dg.yukle(true);
            } catch (e) { DC.toast(e.message, "err"); }
        },

        async otomatikSilAyarla(acik) {
            try {
                await DC.api("/admin/girisler/ayar/", { method: "POST", body: { otomatik_sil: acik } });
                DC.toast(acik ? "Kaldırılan kayıtlar 24 saat sonra kendiliğinden silinecek." : "Otomatik silme kapatıldı.");
                dg.arsivYukle();
            } catch (e) {
                $("dgOtomatikSil").checked = !acik;
                DC.toast(e.message, "err");
            }
        },

        akisCiz(kayitlar, yeniSonId) {
            const kutu = $("dgAkis");
            const kaldirilan = (sonVeri && sonVeri.kaldirilan) || 0;
            const temizId = kaldirilan;
            const not = $("dgTemizNot");
            not.hidden = !kaldirilan;
            $("dgArsivSayi").textContent = kaldirilan;
            if (kaldirilan) {
                not.innerHTML = `<span><i class="fa-solid fa-box-archive me-2"></i>Bu günden ${kaldirilan} kayıt canlı akıştan kaldırıldı.</span>
                    <button type="button" class="btn btn-link btn-sm p-0" onclick="DC.dogrulama.sekme('arsiv')">Kaldırılan kayıtları gör</button>`;
            }
            if (!kayitlar.length) {
                kutu.innerHTML = temizId
                    ? `<div class="dg-bos"><i class="fa-solid fa-broom"></i><div>Akış temizlendi.</div><div class="small">Yeni okutmalar burada anında görünür.</div></div>`
                    : `<div class="dg-bos"><i class="fa-solid fa-ticket"></i><div>Bu gün için kayıt yok.</div><div class="small">Kiosktan veya görevli ekranından okutulan biletler burada anında görünür.</div></div>`;
                sonId = yeniSonId;
                return;
            }
            const oncekiSon = sonId;
            kutu.innerHTML = kayitlar.map(k => {
                const [renk, ikon] = ROZET[k.sonuc] || ["dg-red", "fa-circle-xmark"];
                const b = k.bilet;
                const yeni = oncekiSon !== null && k.id > oncekiSon ? " dg-yeni" : "";
                const kisi = b ? `<span class="dg-kisi">${DC.esc(b.kisi)}</span>` : `<span class="dg-kisi text-secondary">${DC.esc(k.girilen || "—")}</span>`;
                const detay = b
                    ? `<span><i class="fa-solid fa-film"></i>${DC.esc(b.film)}</span><span><i class="fa-solid fa-location-dot"></i>${DC.esc(b.salon)}</span><span><i class="fa-solid fa-chair"></i>${DC.esc(b.koltuk)}</span><span><i class="fa-regular fa-clock"></i>${DC.esc(b.seans)}</span>`
                    : "";
                return `
                    <div class="dg-satir ${renk}${yeni}">
                        <div class="dg-satir-ikon"><i class="fa-solid ${ikon}"></i></div>
                        <div class="dg-satir-govde">
                            <div class="dg-satir-ust">${kisi}<span class="dg-sonuc-rozet">${DC.esc(k.sonuc_metin)}</span></div>
                            <div class="dg-satir-detay">${detay}</div>
                            <div class="dg-satir-alt"><span class="dg-bilet-no">${DC.esc(b ? b.bilet_no : "")}</span><span>${DC.esc(k.kaynak)}</span></div>
                        </div>
                        <div class="dg-satir-saat">${DC.esc(k.saat)}</div>
                    </div>`;
            }).join("");
            sonId = yeniSonId;
        },

        async dogrula(onayla) {
            const kod = $("dgKod").value.trim();
            const kutu = $("dgSonuc");
            if (!kod) { $("dgKod").focus(); return; }
            const btn = onayla ? $("dgOnaylaBtn") : $("dgSorgulaBtn");
            DC.butonYukleniyor(btn, true);
            try {
                const r = await DC.api("/admin/bilet-dogrula/", { method: "POST", body: { kod, onayla } });
                kutu.innerHTML = dg.sonucKarti(r, onayla);
                if (onayla) { $("dgKod").value = ""; dg.yukle(true); }
                if (tarayici && tarayici.acik) { tarayici.beklet(true); setTimeout(() => tarayici.beklet(false), 2500); }
            } catch (e) {
                kutu.innerHTML = `<div class="dg-sonuc dg-red"><i class="fa-solid fa-circle-xmark"></i><div>${DC.esc(e.message)}</div></div>`;
            } finally {
                DC.butonYukleniyor(btn, false);
                $("dgKod").focus();
            }
        },

        sonucKarti(r, onayla) {
            const renk = r.basarili ? (onayla ? "dg-ok" : "dg-mavi") : (r.sonuc === "erken" || r.sonuc === "gec" ? "dg-uyari" : "dg-red");
            const ikon = r.basarili ? (onayla ? "fa-circle-check" : "fa-circle-info") : "fa-circle-xmark";
            const b = r.bilet;
            const detay = b ? `
                <div class="dg-sonuc-detay">
                    <div class="fw-bold">${DC.esc(b.film)}</div>
                    <div>${DC.esc(b.tarih)} ${DC.esc(b.saat)} · ${DC.esc(b.salon)} · Koltuk <strong>${DC.esc(b.koltuk)}</strong></div>
                    <div class="text-secondary">${DC.esc(b.kisi || "")} · ${DC.esc(b.bilet_no)}</div>
                </div>` : "";
            const onayBtn = r.basarili && !onayla
                ? `<button type="button" class="btn btn-sm btn-success fw-bold mt-2" onclick="DC.dogrulama.dogrula(true)"><i class="fa-solid fa-door-open me-1"></i>Girişi Onayla</button>`
                : "";
            return `<div class="dg-sonuc ${renk}"><i class="fa-solid ${ikon}"></i><div><div class="fw-bold">${DC.esc(r.mesaj)}</div>${detay}${onayBtn}</div></div>`;
        },

        /** Kiosk penceresi: "bu-cihaz" bu bilgisayarı kiosk yapar, "ekle" başka cihaz için kurulum bağlantısı verir. */
        kioskPenceresi(mod) {
            kioskModu = mod;
            const ekle = mod === "ekle";
            ["kioskAd", "kioskSifre", "kioskSifre2"].forEach(id => { $(id).value = ""; $(id).classList.remove("is-invalid"); });
            $("kioskBaslatHata").textContent = "";
            $("kioskBaslatBaslikMetin").textContent = ekle ? "Kiosk Ekle" : "Kiosk Modunu Başlat";
            $("kioskBaslatBtnMetin").textContent = ekle ? "Ekle" : "Başlat";
            $("kioskMaddeEkle").hidden = !ekle;
            $("kioskMaddeBuCihaz").hidden = ekle;
            DC.modal("kioskBaslatModal").show();
        },

        kurulumGoster(r) {
            $("kioskKurulumAd").textContent = `${r.kiosk.ad} hazır`;
            $("kioskKurulumQr").innerHTML = r.kurulum_qr;       // sunucunun ürettiği SVG
            $("kioskKurulumLink").value = r.kurulum_linki;
            DC.modal("kioskKurulumModal").show();
        },

        async kiosklariYukle() {
            try {
                const r = await DC.api("/admin/kiosklar/");
                const kutu = $("dgKiosklar");
                if (!r.kiosklar.length) {
                    kutu.innerHTML = `<div class="small text-secondary">Henüz kiosk yok. "Ekle" ile başka bir cihaz için, "Kiosk Modunu Başlat" ile bu bilgisayar için kiosk açabilirsiniz.</div>`;
                    return;
                }
                const DURUM = {
                    calisiyor: ["dg-kd-ok", "Çalışıyor"],
                    duraklatildi: ["dg-kd-uyari", "Duraklatıldı"],
                    kapali: ["dg-kd-kapali", "Kapalı"],
                };
                const btn = (ikon, baslik, renk, islem) =>
                    `<button type="button" class="btn btn-sm ${renk}" onclick="DC.dogrulama.${islem}" title="${baslik}" aria-label="${baslik}"><i class="fa-solid ${ikon}"></i></button>`;
                kutu.innerHTML = r.kiosklar.map(k => {
                    const son = k.son_kullanim ? DC.goreceZaman(k.son_kullanim) : "hiç";
                    const cevrimici = k.aktif && k.son_kullanim && (Date.now() - new Date(k.son_kullanim).getTime()) < 120000;
                    const [renk, metin] = DURUM[k.durum] || DURUM.kapali;
                    let dugmeler = "";
                    if (k.durum === "calisiyor") dugmeler += btn("fa-pause", "Duraklat", "btn-outline-warning", `kioskDuraklat(${k.id}, true)`);
                    if (k.durum === "duraklatildi") dugmeler += btn("fa-play", "Devam ettir", "btn-outline-success", `kioskDuraklat(${k.id}, false)`);
                    if (k.aktif) dugmeler += btn("fa-power-off", "Kapat", "btn-outline-danger", `kioskKapat(${k.id})`);
                    else dugmeler += btn("fa-play", "Başlat", "btn-outline-success", `kioskAc(${k.id})`);
                    dugmeler += btn("fa-trash-can", "Sil", "btn-outline-secondary", `kioskSil(${k.id})`);
                    return `
                        <div class="dg-kiosk ${k.aktif ? "" : "kapali"}">
                            <span class="dg-nokta ${cevrimici && k.durum === "calisiyor" ? "acik" : ""}" title="${cevrimici ? "Çevrimiçi" : "Çevrimdışı"}"></span>
                            <div class="flex-grow-1 min-w-0">
                                <div class="fw-bold text-truncate">${DC.esc(k.ad)}</div>
                                <div class="small"><span class="dg-kiosk-durum ${renk}">${metin}</span>${k.aktif ? `<span class="text-secondary ms-2">Son etkinlik: ${DC.esc(son)}</span>` : ""}</div>
                            </div>
                            <div class="dg-kiosk-dugmeler">${dugmeler}</div>
                        </div>`;
                }).join("");
            } catch (e) { /* bir sonraki yenilemede tekrar denenir */ }
        },

        async _kioskIslem(yol, secenek = { method: "POST" }) {
            try {
                const r = await DC.api(yol, secenek);
                if (r.mesaj) DC.toast(r.mesaj);
                dg.kiosklariYukle();
                dg.yukle(true);
                return r;
            } catch (e) { DC.toast(e.message, "err"); return null; }
        },

        kioskDuraklat(id, durum) {
            return dg._kioskIslem(`/admin/kiosklar/${id}/duraklat/`, { method: "POST", body: { durum } });
        },

        async kioskKapat(id) {
            if (!(await DC.onayla("Bu kiosk kapatılsın mı? Cihaz birkaç saniye içinde kiosk ekranından çıkar.", "Kapat"))) return;
            dg._kioskIslem(`/admin/kiosklar/${id}/kapat/`);
        },

        async kioskAc(id) {
            if (!(await DC.onayla("Kiosk yeniden başlatılsın mı? Size yeni bir kurulum bağlantısı verilir; kiosk olacak cihazda bu bağlantıyı açın.", "Başlat"))) return;
            const r = await dg._kioskIslem(`/admin/kiosklar/${id}/ac/`);
            if (r) dg.kurulumGoster(r);
        },

        async kioskSil(id) {
            if (!(await DC.onayla("Bu kiosk silinsin mi? Açıksa kapanır ve listeden kaldırılır; giriş kayıtları silinmez.", "Sil"))) return;
            dg._kioskIslem(`/admin/kiosklar/${id}/`, { method: "DELETE" });
        },

        async kioskBaslat() {
            const giris = $("kioskAd");
            const ad = giris.value.trim();
            const sifre = $("kioskSifre").value;
            const hataKutu = $("kioskBaslatHata");
            ["kioskAd", "kioskSifre", "kioskSifre2"].forEach(id => $(id).classList.remove("is-invalid"));
            hataKutu.textContent = "";
            if (!ad) {
                giris.classList.add("is-invalid");
                giris.nextElementSibling.textContent = "Kiosk için bir ad yazın (ör. Salon önü 1).";
                return;
            }
            if (sifre.length < 4) {
                $("kioskSifre").classList.add("is-invalid");
                hataKutu.textContent = "Çıkış şifresi en az 4 karakter olmalı.";
                return;
            }
            if (sifre !== $("kioskSifre2").value) {
                $("kioskSifre2").classList.add("is-invalid");
                hataKutu.textContent = "Şifreler aynı değil.";
                return;
            }
            const btn = $("kioskBaslatForm").querySelector("[type=submit]");
            DC.butonYukleniyor(btn, true);
            try {
                const r = await DC.api("/admin/kiosklar/", { method: "POST", body: { ad, cikis_sifresi: sifre } });
                if (kioskModu === "ekle") {
                    DC.butonYukleniyor(btn, false);
                    DC.modal("kioskBaslatModal").hide();
                    dg.kurulumGoster(r);
                    dg.kiosklariYukle();
                    return;
                }
                DC.kiosk.kaydet(r.anahtar, r.kiosk.ad);
                // Bu cihazdaki yönetici oturumu kapanır; diğer cihazlar etkilenmez
                try { await DC.api("/auth/cikis/", { method: "POST" }); } catch (e) { /* yine de devam */ }
                location.replace(location.pathname);
            } catch (e) {
                DC.butonYukleniyor(btn, false);
                hataKutu.textContent = e.message;
            }
        },
    };

    DC.dogrulama = dg;
})(window.DC);
