/* =====================================================================
   Admin Paneli › Seanslar ve Geçmiş Seanslar
   - Seanslar: önce film seçilir; filmin gelecek seansları günlere göre
     listelenir. Seans ekle, satışa aç/kapat, düzenle (salon, tarih, saat,
     dil, fiyat), tek tek ya da toplu sil (seçerek veya "son N seans").
   - Geçmiş Seanslar: geçmiş seans kayıtları; satılan bilet, doluluk, hasılat.
   ===================================================================== */
(function (DC) {
    "use strict";

    let secenekler = null;        // { filmler: [...], salonlar: [...] } filtre listeleri
    let gelecek = [];             // Seanslar sekmesinde açık filmin gelecek seansları
    let aktifFilm = null;         // Seanslar sekmesinde açık film (null → film listesi)
    const secili = new Set();     // toplu silme için seçilen seans id'leri
    const acikGunler = new Set(); // açılmış gün başlıkları (YYYY-AA-GG)
    let gecmis = [];              // Geçmiş sekmesindeki satırlar
    let gecmisGun = 30;           // hızlı aralık
    let duzenlenen = null;        // düzenleme penceresindeki seans
    const PARCA = 60;             // listeler uzamasın diye bir seferde gösterilen satır sayısı
    let gsGoster = PARCA;

    const $ = id => document.getElementById(id);
    const yuzde = n => `%${Number(n || 0).toLocaleString("tr-TR", { maximumFractionDigits: 1 })}`;
    const bekle = `<div class="text-center py-4"><div class="spinner-border text-purple"></div></div>`;

    function isoGun(d) {
        const x = new Date(d);
        x.setMinutes(x.getMinutes() - x.getTimezoneOffset());
        return x.toISOString().slice(0, 10);
    }

    /** Doluluk çubuğu: uzunluk = doluluk; rakamlar yanında yazı olarak durur (renk tek başına anlam taşımaz). */
    function dolulukCubuk(satilan, kapasite, oran) {
        return `<div class="ist-cubuk" title="${satilan}/${kapasite} koltuk satıldı (${yuzde(oran)})">
                    <div class="ist-cubuk-ray"><div class="ist-cubuk-dolu" style="width:${Math.min(100, oran)}%"></div></div>
                    <span class="ist-cubuk-yazi">${yuzde(oran)}</span>
                </div>`;
    }

    const sn = {
        // ---------------------------------------------------------- ortak
        async secenekleriYukle(zorla) {
            if (secenekler && !zorla) return secenekler;
            const [f, s] = await Promise.all([DC.api("/admin/filmler/"), DC.api("/admin/salonlar/")]);
            secenekler = { filmler: f.filmler, salonlar: s.salonlar };
            ["gs", "is"].forEach(on => {
                const fs = $(on + "Film"), ss = $(on + "Salon");
                if (!fs) return;
                const fSecili = fs.value, sSecili = ss.value;
                fs.innerHTML = `<option value="">Tüm filmler</option>` +
                    secenekler.filmler.map(x => `<option value="${x.id}">${DC.esc(x.ad)}</option>`).join("");
                ss.innerHTML = `<option value="">Tüm salonlar</option>` +
                    secenekler.salonlar.map(x => `<option value="${x.id}">${DC.esc(x.ad)}${x.aktif ? "" : " (pasif)"}</option>`).join("");
                fs.value = fSecili; ss.value = sSecili;
            });
            return secenekler;
        },

        _sorgu(on, ek) {
            const p = new URLSearchParams(ek || {});
            [["film", "Film"], ["salon", "Salon"], ["dil", "Dil"]].forEach(([k, id]) => {
                const v = $(on + id).value;
                if (v) p.set(k, v);
            });
            return p.toString();
        },

        // ---------------------------------------------------------- Seanslar: film listesi
        /** Sekme açılınca: önce film listesi. Başka yerden bir film istendiyse doğrudan o film açılır. */
        async gelecekYukle() {
            const bekleyen = sn._bekleyenFilm;
            sn._bekleyenFilm = null;
            if (bekleyen) return sn.filmAc(bekleyen);
            if (aktifFilm) return sn.filmAc(aktifFilm.id);
            return sn.filmListesi();
        },

        /** Filmler sekmesindeki "Seanslar" düğmesi buraya getirir. */
        filmeGit(id) {
            const btn = $("adminSeansTabBtn");
            if (btn.classList.contains("active")) { sn.filmAc(id); return; }
            sn._bekleyenFilm = id;
            bootstrap.Tab.getOrCreateInstance(btn).show();     // açılınca gelecekYukle() filmi açar
        },

        async filmListesi() {
            aktifFilm = null;
            secili.clear();
            $("snFilmDetay").style.display = "none";
            $("snFilmler").style.display = "";
            const kutu = $("snFilmListe");
            kutu.innerHTML = `<div class="col-12">${bekle}</div>`;
            try {
                await sn.secenekleriYukle(true);
                sn._filmleriCiz();
            } catch (e) { kutu.innerHTML = `<div class="col-12 text-danger text-center py-4">${DC.esc(e.message)}</div>`; }
        },

        _filmleriCiz() {
            const ara = ($("snFilmAra").value || "").toLocaleLowerCase("tr");
            const liste = secenekler.filmler
                .filter(f => f.vizyon_durumu !== "arsiv" || f.gelecek_seans)
                .filter(f => !ara || (f.ad + " " + (f.orijinal_ad || "")).toLocaleLowerCase("tr").includes(ara))
                .sort((a, b) => (b.gelecek_seans || 0) - (a.gelecek_seans || 0) || a.ad.localeCompare(b.ad, "tr"));
            const kutu = $("snFilmListe");
            if (!liste.length) {
                kutu.innerHTML = `<div class="col-12 text-secondary text-center py-5"><i class="fa-solid fa-film fa-2x mb-2 d-block"></i>${secenekler.filmler.length ? "Aramaya uyan film yok." : "Henüz film eklenmemiş."}</div>`;
                return;
            }
            kutu.innerHTML = liste.map(f => `
                <div class="col-xl-3 col-lg-4 col-sm-6">
                    <button type="button" class="admin-film-kart sn-film-kart w-100 h-100 text-start" onclick="DC.adminSeans.filmAc(${f.id})">
                        <div class="admin-film-ust">
                            ${DC.afisHtml(f, "admin-afis rounded-2")}
                            <div class="flex-grow-1 min-w-0">
                                <h6 class="fw-bold mb-1 text-truncate" title="${DC.esc(f.ad)}">${DC.esc(f.ad)}</h6>
                                <div class="mb-2">${f.dublaj ? `<span class="dil-rozet dublaj me-1">TR Dublaj</span>` : ""}${f.altyazi ? `<span class="dil-rozet altyazi">Altyazılı</span>` : ""}</div>
                                <div class="small text-${f.gelecek_seans ? "success" : "warning"}"><i class="fa-regular fa-clock me-1"></i>${f.gelecek_seans || 0} gelecek seans</div>
                                <div class="small text-secondary"><i class="fa-solid fa-ticket me-1"></i>${f.satilan || 0} bilet satıldı</div>
                            </div>
                        </div>
                        <div class="sn-film-ac small"><span>Seansları gör</span><i class="fa-solid fa-chevron-right"></i></div>
                    </button>
                </div>`).join("");
        },

        // ---------------------------------------------------------- Seanslar: seçilen filmin günleri
        async filmAc(id) {
            await sn.secenekleriYukle();
            let film = secenekler.filmler.find(x => x.id === id);
            if (!film) {                                       // yeni eklenmiş film olabilir
                await sn.secenekleriYukle(true);
                film = secenekler.filmler.find(x => x.id === id);
            }
            if (!film) { sn.filmListesi(); return; }
            if (!aktifFilm || aktifFilm.id !== id) { secili.clear(); acikGunler.clear(); sn._ekleFormHazirla(film); }
            aktifFilm = film;
            $("snFilmler").style.display = "none";
            $("snFilmDetay").style.display = "";
            $("snFilmAd").textContent = film.ad;
            const kutu = $("snGunler");
            kutu.innerHTML = bekle;
            try {
                const r = await DC.api(`/admin/filmler/${id}/seanslar/`);
                gelecek = r.seanslar.filter(s => !s.gecmis).map(s => ({
                    ...s, film: film.ad, film_dublaj: film.dublaj, film_altyazi: film.altyazi,
                    gun_adi: new Date(s.tarih + "T12:00").toLocaleDateString("tr-TR", { weekday: "long" }),
                }));
                // Artık listede olmayan seçimleri bırak
                const varOlan = new Set(gelecek.map(s => s.id));
                [...secili].forEach(x => { if (!varOlan.has(x)) secili.delete(x); });
                sn._gunleriCiz();
            } catch (e) { kutu.innerHTML = `<div class="text-danger text-center py-4">${DC.esc(e.message)}</div>`; }
        },

        _gunleriCiz() {
            const gunler = {};
            gelecek.forEach(s => (gunler[s.tarih] = gunler[s.tarih] || []).push(s));
            const gunSayisi = Object.keys(gunler).length;
            const satilan = gelecek.reduce((t, s) => t + s.satilan, 0);
            $("snFilmOzet").textContent = gelecek.length
                ? `${gelecek.length} gelecek seans · ${gunSayisi} gün · ${satilan} bilet satıldı`
                : "Bu film için gelecek seans yok.";
            const kutu = $("snGunler");
            if (!gelecek.length) {
                kutu.innerHTML = `<div class="text-secondary text-center py-5 border border-secondary rounded-3"><i class="fa-regular fa-clock fa-2x mb-2 d-block"></i>Bu film için gelecek seans yok.<br>Yukarıdaki <strong>Seans Ekle</strong> düğmesiyle ekleyebilirsiniz.</div>`;
                sn._seciliGuncelle();
                return;
            }
            kutu.innerHTML = Object.entries(gunler).map(([tarih, liste]) => {
                const acik = acikGunler.has(tarih);
                const secilebilir = liste.filter(s => !s.satilan);
                const hepsi = secilebilir.length && secilebilir.every(s => secili.has(s.id));
                const satisli = liste.filter(s => s.satilan).length;
                return `
                <div class="sn-gun ${acik ? "acik" : ""}">
                    <div class="sn-gun-baslik">
                        <input class="form-check-input sn-gun-sec m-0" type="checkbox" ${hepsi ? "checked" : ""} ${secilebilir.length ? "" : "disabled"}
                               aria-label="Bu günün seanslarını seç" title="Bu günün seanslarını seç" onchange="DC.adminSeans.gunSec('${tarih}', this.checked)">
                        <button type="button" class="sn-gun-ac" onclick="DC.adminSeans.gunAcKapa('${tarih}')" aria-expanded="${acik}">
                            <i class="fa-solid fa-chevron-right sn-gun-ok"></i>
                            <span class="fw-bold">${DC.esc(liste[0].gun)}</span>
                            <span class="text-secondary">${DC.esc(liste[0].gun_adi)}</span>
                            <span class="badge rounded-pill bg-purple">${liste.length} seans</span>
                            ${satisli ? `<span class="badge rounded-pill bg-success"><i class="fa-solid fa-ticket me-1"></i>${satisli}</span>` : ""}
                            <span class="sn-gun-saatler d-none d-md-inline">${liste.map(s => DC.esc(s.saat)).join(" · ")}</span>
                        </button>
                    </div>
                    ${acik ? `<div class="sn-gun-icerik">${liste.map(sn._satir).join("")}</div>` : ""}
                </div>`;
            }).join("");
            sn._seciliGuncelle();
        },

        _satir(s) {
            const kilit = s.satilan > 0;
            return `
                <div class="sn-satir sn-satir-secimli ${s.aktif ? "" : "kapali"}">
                    <input class="form-check-input m-0" type="checkbox" ${secili.has(s.id) ? "checked" : ""} ${kilit ? "disabled" : ""}
                           aria-label="Seansı seç" title="${kilit ? "Bileti satılmış seans silinemez" : "Seansı seç"}" onchange="DC.adminSeans.sec(${s.id}, this.checked)">
                    <div class="admin-seans-saat">${DC.esc(s.saat)}</div>
                    <div class="sn-bilgi min-w-0">
                        <div class="fw-semibold">${DC.esc(s.salon)}</div>
                        <div class="small text-secondary"><span class="dil-yazi ${s.dil}">${DC.esc(s.dil_metin)}</span> · ${DC.tl(s.fiyat)}
                            ${s.aktif ? "" : `<span class="badge bg-danger ms-1">Satışa kapalı</span>`}</div>
                    </div>
                    <div class="sn-doluluk">
                        <div class="small text-secondary mb-1">${s.satilan}/${s.kapasite} bilet</div>
                        ${dolulukCubuk(s.satilan, s.kapasite, s.kapasite ? Math.round(1000 * s.satilan / s.kapasite) / 10 : 0)}
                    </div>
                    <div class="sn-islem">
                        <div class="form-check form-switch m-0" title="Satışa açık / kapalı">
                            <input class="form-check-input" type="checkbox" ${s.aktif ? "checked" : ""} aria-label="Satışa açık"
                                   onchange="DC.adminSeans.aktiflik(${s.id}, this)">
                        </div>
                        <button class="btn btn-sm btn-outline-light" onclick="DC.adminSeans.duzenAc(${s.id})"><i class="fa-solid fa-pen me-1"></i>Düzenle</button>
                        <button class="btn btn-sm btn-outline-danger" onclick="DC.adminSeans.sil(${s.id})" title="Sil" aria-label="Sil"><i class="fa-solid fa-trash"></i></button>
                    </div>
                </div>`;
        },

        gunAcKapa(tarih) {
            if (acikGunler.has(tarih)) acikGunler.delete(tarih); else acikGunler.add(tarih);
            sn._gunleriCiz();
        },

        // ---------------------------------------------------------- seçim
        sec(id, evet) {
            if (evet) secili.add(id); else secili.delete(id);
            sn._gunleriCiz();
        },

        gunSec(tarih, evet) {
            gelecek.filter(s => s.tarih === tarih && !s.satilan).forEach(s => (evet ? secili.add(s.id) : secili.delete(s.id)));
            if (evet) acikGunler.add(tarih);          // seçilenler görünsün
            sn._gunleriCiz();
        },

        hepsiniSec(evet) {
            gelecek.filter(s => !s.satilan).forEach(s => (evet ? secili.add(s.id) : secili.delete(s.id)));
            sn._gunleriCiz();
        },

        _seciliGuncelle() {
            const secilebilir = gelecek.filter(s => !s.satilan);
            $("snSeciliSayi").textContent = secili.size;
            $("snSeciliSil").disabled = !secili.size;
            const hepsi = $("snHepsi");
            hepsi.checked = secilebilir.length > 0 && secilebilir.every(s => secili.has(s.id));
            hepsi.indeterminate = secili.size > 0 && !hepsi.checked;
            hepsi.disabled = !secilebilir.length;
        },

        // ---------------------------------------------------------- toplu silme
        async seciliSil() {
            if (!secili.size || !aktifFilm) return;
            const n = secili.size;
            if (!(await DC.onayla(`“${aktifFilm.ad}” filminin seçili ${n} seansı silinecek. Emin misiniz?`, `${n} seansı sil`))) return;
            await sn._topluSil({ idler: [...secili] }, $("snSeciliSil"));
        },

        async adetSil(e) {
            e.preventDefault();
            if (!aktifFilm) return;
            const f = $("snAdetForm");
            DC.formHataTemizle(f);
            const adet = parseInt($("snAdet").value, 10);
            const bos = gelecek.filter(s => !s.satilan).length;
            if (!adet || adet < 1) { DC.formHataGoster(f, { message: "Silinecek seans sayısını yazın.", alanlar: { adet: "Ör. 20" } }); return; }
            if (!bos) { DC.toast("Silinebilecek seans yok.", "info"); return; }
            const gercek = Math.min(adet, bos);
            const metin = `“${aktifFilm.ad}” filminin en ileri tarihli ${gercek} seansı silinecek` +
                (adet > bos ? ` (silinebilecek ${bos} seans var)` : "") + ". Emin misiniz?";
            if (!(await DC.onayla(metin, `${gercek} seansı sil`))) return;
            await sn._topluSil({ adet }, f.querySelector("[type=submit]"));
            $("snAdet").value = "";
        },

        async _topluSil(govde, btn) {
            DC.butonYukleniyor(btn, true, "Siliniyor...");
            try {
                const r = await DC.api("/admin/seanslar/toplu-sil/", { method: "POST", body: { film_id: aktifFilm.id, ...govde } });
                DC.toast(r.mesaj, r.atlanan || r.kapatilan ? "info" : "ok");
                secili.clear();
                sn._degisti();
                await sn.secenekleriYukle(true);
                await sn.filmAc(aktifFilm.id);
            } catch (e) { DC.toast(e.message, "err"); }
            finally { DC.butonYukleniyor(btn, false); }
        },

        // ---------------------------------------------------------- seans ekleme
        _ekleFormHazirla(film) {
            const f = $("snEkleForm");
            DC.formHataTemizle(f);
            $("snAtlanan").innerHTML = "";
            f.salon_id.innerHTML = secenekler.salonlar.filter(x => x.aktif)
                .map(x => `<option value="${x.id}">${DC.esc(x.ad)} (${x.kapasite} koltuk)</option>`).join("");
            // İki dil de listelenir; filmde kapalı olan dil seçilirse eklerken açılması için onay istenir
            const onceki = f.dil.value;
            const tek = film.dublaj !== film.altyazi;
            f.dil.innerHTML = (tek ? "" : `<option value="">Seçin…</option>`) +
                `<option value="dublaj">Türkçe Dublaj${film.dublaj ? "" : " (bu filmde kapalı)"}</option>` +
                `<option value="altyazi">Altyazılı (orijinal dil)${film.altyazi ? "" : " (bu filmde kapalı)"}</option>`;
            f.dil.value = tek ? (film.dublaj ? "dublaj" : "altyazi") : "";
            if (onceki && aktifFilm && aktifFilm.id === film.id) f.dil.value = onceki;
            const bugun = isoGun(new Date());
            f.tarih.min = bugun;
            if (!f.tarih.value || f.tarih.value < bugun) f.tarih.value = bugun;
            sn._ekleOnizle();
        },

        /** "3 gün × 2 saat = 6 seans eklenecek" bilgisini göster (yanlışlıkla fazla seans eklenmesin). */
        _ekleOnizle() {
            const f = $("snEkleForm");
            const saatler = f.saatler.value.split(/[,\s]+/).filter(Boolean).length;
            const gun = Math.max(1, Math.min(30, parseInt(f.gun_sayisi.value, 10) || 1));
            $("snEkleOnizleme").innerHTML = saatler
                ? `<i class="fa-solid fa-calculator me-1"></i><strong class="text-white">${gun} gün × ${saatler} saat = ${gun * saatler} seans</strong> eklenecek. Aynı salonda çakışan seanslar atlanır.`
                : `"Kaç gün" 7 ve saat "14:00, 20:30" girerseniz 7 gün boyunca her gün iki seans açılır.`;
        },

        async ekle(e) {
            e.preventDefault();
            if (!aktifFilm) return;
            const f = $("snEkleForm");
            const btn = f.querySelector("[type=submit]");
            DC.formHataTemizle(f);
            $("snAtlanan").innerHTML = "";
            const veri = {
                film_id: aktifFilm.id, salon_id: +f.salon_id.value, tarih: f.tarih.value,
                gun_sayisi: +f.gun_sayisi.value || 1, saatler: f.saatler.value, fiyat: f.fiyat.value, dil: f.dil.value,
            };
            if (!veri.dil) { DC.formHataGoster(f, { message: "Seansların dilini seçin: Türkçe Dublaj veya Altyazılı.", alanlar: { dil: "Dil seçin." } }); return; }
            if (!veri.saatler.trim()) { DC.formHataGoster(f, { message: "En az bir saat girin.", alanlar: { saatler: "Ör. 14:00, 20:30" } }); return; }
            const kapali = veri.dil === "dublaj" ? !aktifFilm.dublaj : !aktifFilm.altyazi;
            if (kapali) {
                const ad = veri.dil === "dublaj" ? "Türkçe dublaj" : "altyazılı";
                if (!(await DC.onayla(`“${aktifFilm.ad}” filminde ${ad} gösterim kapalı. Bu dil filmde açılsın ve seanslar eklensin mi?`, "Aç ve ekle"))) return;
                veri.dil_ac = true;
            }
            DC.butonYukleniyor(btn, true, "Ekleniyor...");
            try {
                const r = await DC.api("/admin/seanslar/", { method: "POST", body: veri });
                DC.toast(r.mesaj, r.olusan.length ? "ok" : "info");
                if (r.atlanan.length) {
                    $("snAtlanan").innerHTML =
                        `<div class="fw-bold mb-1"><i class="fa-solid fa-triangle-exclamation me-1"></i>Atlanan seanslar (${r.atlanan.length}):</div>` +
                        r.atlanan.slice(0, 12).map(a => `<div>• ${DC.esc(a.seans)}: ${DC.esc(a.neden)}</div>`).join("") +
                        (r.atlanan.length > 12 ? `<div>... ve ${r.atlanan.length - 12} tane daha</div>` : "");
                }
                if (r.olusan.length) {
                    f.saatler.value = "";
                    f.querySelectorAll(".saat-hizli").forEach(b => b.classList.remove("active"));
                    sn._ekleOnizle();
                    r.olusan.forEach(s => acikGunler.add(s.tarih));    // eklenen günler açık gelsin
                    sn._degisti();
                }
                await sn.secenekleriYukle(true);
                await sn.filmAc(aktifFilm.id);
                if (veri.dil_ac) { sn._ekleFormHazirla(aktifFilm); sn._degisti(); }   // açılan dil artık "kapalı" yazmasın
            } catch (err) { DC.formHataGoster(f, err); }
            finally { DC.butonYukleniyor(btn, false); }
        },

        // ---------------------------------------------------------- tek seans işlemleri
        async aktiflik(id, el) {
            try {
                const r = await DC.api(`/admin/seanslar/${id}/`, { method: "PATCH", body: { aktif: el.checked } });
                DC.toast(el.checked ? "Seans satışa açıldı." : "Seans satışa kapatıldı.");
                const s = gelecek.find(x => x.id === id);
                if (s) s.aktif = r.seans.aktif;
                sn._gunleriCiz();
                sn._degisti();
            } catch (e) { el.checked = !el.checked; DC.toast(e.message, "err"); }
        },

        async sil(id) {
            const s = gelecek.find(x => x.id === id);
            if (!s) return;
            const metin = s.satilan
                ? `${s.film} (${s.gun} ${s.saat}) seansında ${s.satilan} bilet satılmış. Seans silinmez, satışa kapatılır. Devam edilsin mi?`
                : `${s.film} (${s.gun} ${s.saat}) seansı silinecek. Emin misiniz?`;
            if (!(await DC.onayla(metin, s.satilan ? "Satışa Kapat" : "Sil"))) return;
            try {
                const r = await DC.api(`/admin/seanslar/${id}/`, { method: "DELETE" });
                DC.toast(r.mesaj, r.kapatildi ? "info" : "ok");
                secili.delete(id);
                sn._degisti();
                sn.gelecekYukle();
            } catch (e) { DC.toast(e.message, "err"); }
        },

        /** Filmler sekmesindeki sayılar ve vitrin sonradan tazelensin. */
        _degisti() {
            if (DC.admin) DC.admin._kirli = true;
        },

        // ---------------------------------------------------------- düzenleme penceresi
        duzenAc(id) {
            duzenlenen = gelecek.find(x => x.id === id);
            if (!duzenlenen) return;
            const s = duzenlenen;
            const f = $("seansDuzenForm");
            DC.formHataTemizle(f);
            $("sdFilmAd").textContent = s.film;
            f.salon_id.innerHTML = secenekler.salonlar
                .filter(x => x.aktif || x.id === s.salon_id)
                .map(x => `<option value="${x.id}">${DC.esc(x.ad)} (${x.kapasite} koltuk)</option>`).join("");
            f.salon_id.value = s.salon_id;
            f.tarih.value = s.tarih;
            f.tarih.min = isoGun(new Date());
            f.saat.value = s.saat;
            f.dil.innerHTML =
                (s.film_dublaj || s.dil === "dublaj" ? `<option value="dublaj">Türkçe Dublaj</option>` : "") +
                (s.film_altyazi || s.dil === "altyazi" ? `<option value="altyazi">Altyazılı</option>` : "");
            f.dil.value = s.dil;
            f.fiyat.value = s.fiyat;
            f.aktif.checked = s.aktif;
            // Bilet satılmışsa müşteriler bu bilgilere göre bilet aldı: salon/tarih/saat/dil kilitli
            const kilit = s.satilan > 0;
            ["salon_id", "tarih", "saat", "dil"].forEach(k => (f[k].disabled = kilit));
            $("sdSatisNot").style.display = kilit ? "" : "none";
            $("sdSatisNot").innerHTML = kilit
                ? `<i class="fa-solid fa-lock me-1"></i>Bu seansta ${s.satilan} bilet satıldı. Müşteriler bu bilgilere göre bilet aldığı için salon, tarih, saat ve dil değiştirilemez; sadece fiyat ve satış durumu değişebilir.`
                : "";
            DC.modal("seansDuzenModal").show();
        },

        async duzenKaydet(btn) {
            const s = duzenlenen;
            if (!s) return;
            const f = $("seansDuzenForm");
            DC.formHataTemizle(f);
            const veri = {};
            if (+f.salon_id.value !== s.salon_id) veri.salon_id = +f.salon_id.value;
            if (f.tarih.value !== s.tarih) veri.tarih = f.tarih.value;
            if (f.saat.value !== s.saat) veri.saat = f.saat.value;
            if (f.dil.value !== s.dil) veri.dil = f.dil.value;
            if (+f.fiyat.value !== s.fiyat) veri.fiyat = f.fiyat.value;
            if (f.aktif.checked !== s.aktif) veri.aktif = f.aktif.checked;
            if ((veri.tarih || veri.salon_id) && !veri.saat) veri.saat = f.saat.value;   // sunucu tarih+saati birlikte değerlendirir
            if (!Object.keys(veri).length) { DC.modal("seansDuzenModal").hide(); return; }
            DC.butonYukleniyor(btn, true, "Kaydediliyor...");
            try {
                const r = await DC.api(`/admin/seanslar/${s.id}/`, { method: "PATCH", body: veri });
                DC.modal("seansDuzenModal").hide();
                DC.toast(r.mesaj);
                sn.gelecekYukle();
                DC.admin._filmSayisiYenile && DC.admin._filmSayisiYenile();
            } catch (e) { DC.formHataGoster(f, e); }
            finally { DC.butonYukleniyor(btn, false); }
        },

        // ---------------------------------------------------------- Geçmiş Seanslar
        async gecmisYukle() {
            const kutu = $("gsListe");
            kutu.innerHTML = `<tr><td colspan="8">${bekle}</td></tr>`;
            try {
                await sn.secenekleriYukle();
                const ek = { gecmis: 1 };
                if ($("gsBas").value) ek.bas = $("gsBas").value;
                if ($("gsBit").value) ek.bit = $("gsBit").value;
                if (!ek.bas && !ek.bit) {
                    const bas = new Date(); bas.setDate(bas.getDate() - (gecmisGun - 1));
                    ek.bas = isoGun(bas);
                }
                const r = await DC.api("/admin/seanslar/?" + sn._sorgu("gs", ek));
                gecmis = r.seanslar;
                gsGoster = PARCA;
                const o = r.ozet;
                const kutucuk = (baslik, deger, alt) => `
                    <div class="col-6 col-md-3"><div class="ist-kpi"><div class="ist-kpi-baslik">${baslik}</div><div class="ist-kpi-deger">${deger}</div>${alt ? `<div class="ist-kpi-alt">${alt}</div>` : ""}</div></div>`;
                $("gsOzet").innerHTML =
                    kutucuk("Seans", o.seans.toLocaleString("tr-TR"), `${DC.esc(new Date(r.bas + "T12:00").toLocaleDateString("tr-TR"))} – ${DC.esc(new Date(r.bit + "T12:00").toLocaleDateString("tr-TR"))}`) +
                    kutucuk("Satılan bilet", o.bilet.toLocaleString("tr-TR"), o.seans ? `seans başına ${(o.bilet / o.seans).toLocaleString("tr-TR", { maximumFractionDigits: 1 })} kişi` : "") +
                    kutucuk("Ortalama doluluk", yuzde(o.doluluk)) +
                    kutucuk("Hasılat", DC.tl(o.hasilat));
                $("gsNot").textContent = r.kesildi ? `Bu aralıkta ${r.toplam} seans var; en yeni 1000 tanesi gösteriliyor. Daha dar bir aralık seçin.` :
                    "Doluluk, satılan biletin salonun bugünkü koltuk sayısına oranıdır. Satışa kapatılmış ve bilet satılmamış seanslar özete katılmaz.";
                sn._gecmisCiz();
            } catch (e) { kutu.innerHTML = `<tr><td colspan="8" class="text-danger text-center py-4">${DC.esc(e.message)}</td></tr>`; }
        },

        _gecmisCiz() {
            const sira = $("gsSirala").value;
            const liste = [...gecmis];
            if (sira === "doluluk_cok") liste.sort((a, b) => b.doluluk - a.doluluk);
            if (sira === "doluluk_az") liste.sort((a, b) => a.doluluk - b.doluluk);
            const fazla = sn._dahaFazla(liste.length, gsGoster, "gs");
            $("gsListe").innerHTML = (liste.length ? liste.slice(0, gsGoster).map(s => `
                <tr class="${s.aktif ? "" : "opacity-50"}">
                    <td class="text-nowrap">${DC.esc(s.gun)}<div class="small text-secondary">${DC.esc(s.gun_adi)}</div></td>
                    <td class="fw-bold text-purple">${DC.esc(s.saat)}</td>
                    <td class="text-truncate" style="max-width:220px" title="${DC.esc(s.film)}">${DC.esc(s.film)}</td>
                    <td class="d-none d-md-table-cell">${DC.esc(s.salon)}</td>
                    <td class="d-none d-lg-table-cell"><span class="dil-yazi ${s.dil}">${DC.esc(s.dil_metin)}</span></td>
                    <td class="text-nowrap">${s.satilan}/${s.kapasite}</td>
                    <td class="ist-doluluk-kol">${dolulukCubuk(s.satilan, s.kapasite, s.doluluk)}</td>
                    <td class="d-none d-md-table-cell text-end text-nowrap">${DC.tl(s.hasilat)}</td>
                </tr>`).join("")
                : `<tr><td colspan="8" class="text-secondary text-center py-5">Bu aralıkta geçmiş seans yok.</td></tr>`)
                + (fazla ? `<tr><td colspan="8">${fazla}</td></tr>` : "");
        },

        _dahaFazla(toplam, gosterilen, on) {
            if (toplam <= gosterilen) return "";
            return `<div class="text-center my-2"><button type="button" class="btn btn-sm btn-outline-light" onclick="DC.adminSeans.dahaFazla('${on}')">
                        Daha fazla göster <span class="text-secondary">(${gosterilen} / ${toplam})</span></button></div>`;
        },

        dahaFazla(on) {
            if (on === "gs") { gsGoster += PARCA; sn._gecmisCiz(); }
        },

        // ---------------------------------------------------------- bağlantılar
        baglan() {
            $("adminSeansTabBtn").addEventListener("shown.bs.tab", () => sn.gelecekYukle());
            $("adminGecmisTabBtn").addEventListener("shown.bs.tab", () => sn.gecmisYukle());
            // Seanslar: film listesi ↔ film detayı
            $("snFilmAra").addEventListener("input", () => secenekler && sn._filmleriCiz());
            $("snGeri").addEventListener("click", () => sn.filmListesi());
            $("snHepsi").addEventListener("change", e => sn.hepsiniSec(e.target.checked));
            $("snSeciliSil").addEventListener("click", () => sn.seciliSil());
            $("snAdetForm").addEventListener("submit", sn.adetSil);
            const ef = $("snEkleForm");
            ef.addEventListener("submit", sn.ekle);
            ef.querySelectorAll(".saat-hizli").forEach(b => b.addEventListener("click", () => {
                const mevcut = ef.saatler.value.split(",").map(t => t.trim()).filter(Boolean);
                const saat = b.textContent.trim();
                const i = mevcut.indexOf(saat);
                if (i >= 0) mevcut.splice(i, 1); else mevcut.push(saat);
                mevcut.sort();
                ef.saatler.value = mevcut.join(", ");
                b.classList.toggle("active", i < 0);
                sn._ekleOnizle();
            }));
            ef.saatler.addEventListener("input", () => {
                const mevcut = ef.saatler.value.split(",").map(t => t.trim());
                ef.querySelectorAll(".saat-hizli").forEach(b => b.classList.toggle("active", mevcut.includes(b.textContent.trim())));
                sn._ekleOnizle();
            });
            ef.gun_sayisi.addEventListener("input", () => sn._ekleOnizle());
            // Filmler sekmesine dönünce, burada yapılan değişikliklerle film kartları ve vitrin tazelensin
            document.querySelector('[data-bs-target="#adminFilmTab"]').addEventListener("shown.bs.tab", () => {
                if (DC.admin && DC.admin._kirli) { DC.admin._kirli = false; DC.admin.filmleriYukle(); DC.admin._vitriniYenile(); }
            });
            ["gsFilm", "gsSalon", "gsDil"].forEach(id => $(id).addEventListener("change", () => sn.gecmisYukle()));
            ["gsBas", "gsBit"].forEach(id => $(id).addEventListener("change", () => {
                $("gsAralik").querySelectorAll("button").forEach(b => b.classList.remove("active"));
                sn.gecmisYukle();
            }));
            $("gsSirala").addEventListener("change", () => { gsGoster = PARCA; sn._gecmisCiz(); });
            $("gsAralik").addEventListener("click", e => {
                const b = e.target.closest("button[data-gun]");
                if (!b) return;
                gecmisGun = +b.dataset.gun;
                $("gsAralik").querySelectorAll("button").forEach(x => x.classList.toggle("active", x === b));
                $("gsBas").value = ""; $("gsBit").value = "";
                sn.gecmisYukle();
            });
            $("seansDuzenForm").addEventListener("submit", e => { e.preventDefault(); $("sdKaydet").click(); });
        },
    };

    DC.adminSeans = sn;
})(window.DC);
