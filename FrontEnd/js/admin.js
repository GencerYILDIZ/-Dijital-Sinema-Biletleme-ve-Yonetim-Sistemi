/* =====================================================================
   Admin Paneli (sadece yetkili kullanıcı)
   - Filmler & Seanslar: film ekle/düzenle/sil, afiş yükle; "Seanslar" düğmesi Seanslar sekmesinde filmi açar
   Diğer sekmeler ayrı dosyalarda: admin-seans.js (Seanslar, Geçmiş Seanslar), admin-istatistik.js,
   admin-salon.js, admin-kullanici.js, admin-destek.js
   ===================================================================== */
(function (DC) {
    "use strict";

    // ---------------------------------------------------- film yönetimi durumu
    let meta = null;            // salonlar, türler, etiketler, seçenekler
    let filmler = [];
    let filmFiltre = "";        // vizyon durumu filtresi
    let duzenlenen = null;      // düzenlenen film (yeni ise null)
    let afisSil = false;
    let seansFilm = null;       // seans penceresindeki film

    const DURUM_RENK = { vizyon: "success", yakinda: "info", arsiv: "secondary" };

    function bugunISO() {
        const d = new Date();
        d.setMinutes(d.getMinutes() - d.getTimezoneOffset());
        return d.toISOString().slice(0, 10);
    }

    function cipHtml(grup, e) {
        return `<input type="checkbox" class="btn-check" id="et-${e.slug}" value="${DC.esc(e.slug)}" data-grup="${grup}" autocomplete="off">
                <label class="btn btn-sm btn-outline-secondary text-white rounded-pill" for="et-${e.slug}">${DC.esc(e.ad)}</label>`;
    }

    const admin = {
        // ================================================= genel
        async yukle() {
            await admin.filmleriYukle();
            DC.adminDestek.rozetYenile();
            // Açık olan sekmeyi tazele
            const aktif = document.querySelector("#admin-view .nav-tabs .nav-link.active");
            if (aktif && aktif.id === "adminSalonTabBtn") DC.adminSalon.yukle();
            if (aktif && aktif.id === "adminSeansTabBtn") DC.adminSeans.gelecekYukle();
            if (aktif && aktif.id === "adminGecmisTabBtn") DC.adminSeans.gecmisYukle();
            if (aktif && aktif.id === "adminIstatistikTabBtn") DC.adminIstatistik.yukle();
            if (aktif && aktif.id === "adminKullaniciTabBtn") DC.adminKullanici.yukle();
            if (aktif && aktif.id === "adminDestekTabBtn") DC.adminDestek.yukle();
        },

        async metaYukle(zorla) {
            if (meta && !zorla) return meta;
            meta = await DC.api("/admin/meta/");
            const f = document.getElementById("filmForm");
            f.yas_siniri.innerHTML = meta.yas_sinirlari.map(y => `<option value="${y.deger}">${DC.esc(y.metin)}</option>`).join("");
            f.vizyon_durumu.innerHTML = meta.vizyon_durumlari.map(v => `<option value="${v.deger}">${DC.esc(v.metin)}</option>`).join("");
            document.getElementById("etiketMod").innerHTML = meta.etiketler.mod.map(e => cipHtml("mod", e)).join("");
            document.getElementById("etiketKitle").innerHTML = meta.etiketler.kitle.map(e => cipHtml("kitle", e)).join("");
            document.getElementById("afisMaxMb").textContent = meta.afis_max_mb;
            document.querySelector("#seansForm [name=salon_id]").innerHTML =
                meta.salonlar.map(s => `<option value="${s.id}">${DC.esc(s.ad)} (${s.kapasite} koltuk)</option>`).join("");
            return meta;
        },

        // ================================================= film listesi
        async filmleriYukle() {
            const kutu = document.getElementById("adminFilmListe");
            kutu.innerHTML = `<div class="text-center py-4"><div class="spinner-border text-purple"></div></div>`;
            try {
                await admin.metaYukle();
                const r = await DC.api("/admin/filmler/");
                filmler = r.filmler;
                admin.filmleriCiz();
            } catch (e) {
                kutu.innerHTML = `<div class="text-danger text-center py-4">${DC.esc(e.message)}</div>`;
            }
        },

        filmFiltrele(d) { filmFiltre = d; admin.filmleriCiz(); },

        filmleriCiz() {
            const sayi = d => filmler.filter(f => !d || f.vizyon_durumu === d).length;
            document.getElementById("adminFilmFiltre").innerHTML =
                `<button class="btn btn-sm ${filmFiltre === "" ? "btn-light" : "btn-outline-light"}" onclick="DC.admin.filmFiltrele('')">Tümü (${sayi("")})</button>` +
                meta.vizyon_durumlari.map(v => {
                    const renk = DURUM_RENK[v.deger] || "secondary";
                    return `<button class="btn btn-sm ${filmFiltre === v.deger ? "btn-" + renk : "btn-outline-" + renk}" onclick="DC.admin.filmFiltrele('${v.deger}')">${DC.esc(v.metin)} (${sayi(v.deger)})</button>`;
                }).join("");

            const ara = (document.getElementById("adminFilmAra").value || "").toLocaleLowerCase("tr");
            const liste = filmler.filter(f =>
                (!filmFiltre || f.vizyon_durumu === filmFiltre) &&
                (!ara || (f.ad + " " + (f.orijinal_ad || "")).toLocaleLowerCase("tr").includes(ara)));
            const kutu = document.getElementById("adminFilmListe");
            if (!liste.length) {
                kutu.innerHTML = `<div class="col-12 text-secondary text-center py-5"><i class="fa-solid fa-film fa-2x mb-2 d-block"></i>
                    ${filmler.length ? "Bu filtreye uyan film yok." : "Henüz film eklenmemiş. “Yeni Film Ekle” ile başlayın."}</div>`;
                return;
            }
            const durumMetin = d => (meta.vizyon_durumlari.find(v => v.deger === d) || {}).metin || d;
            kutu.innerHTML = liste.map(f => `
                <div class="col-xl-3 col-lg-4 col-sm-6">
                    <div class="admin-film-kart h-100">
                        <div class="admin-film-ust">
                            ${DC.afisHtml(f, "admin-afis rounded-2")}
                            <div class="flex-grow-1 min-w-0">
                                <span class="badge bg-${DURUM_RENK[f.vizyon_durumu] || "secondary"} mb-1">${DC.esc(durumMetin(f.vizyon_durumu))}</span>
                                <h6 class="fw-bold mb-1 text-truncate" title="${DC.esc(f.ad)}">${DC.esc(f.ad)}</h6>
                                <div class="small text-secondary text-truncate">${DC.esc(f.turler.join(", ") || "Tür yok")}</div>
                                <div class="small text-secondary">${f.sure_dk} dk · ${DC.esc(f.yas_siniri_metin)} · <i class="fa-solid fa-star text-warning"></i> ${f.puan.toFixed(1)}${f.fragman_url ? ` · <i class="fa-brands fa-youtube text-danger" title="Fragman eklendi"></i>` : ""}</div>
                                <div class="mt-1">${f.dublaj ? `<span class="dil-rozet dublaj me-1">TR Dublaj</span>` : ""}${f.altyazi ? `<span class="dil-rozet altyazi">Altyazılı</span>` : ""}</div>
                                <div class="small mt-1">
                                    <span class="text-${f.gelecek_seans ? "success" : "warning"}"><i class="fa-regular fa-clock me-1"></i>${f.gelecek_seans || 0} gelecek seans</span>
                                    <span class="text-secondary ms-2"><i class="fa-solid fa-ticket me-1"></i>${f.satilan || 0}</span>
                                </div>
                            </div>
                        </div>
                        <div class="admin-film-alt">
                            <button class="btn btn-sm btn-outline-light" onclick="DC.admin.filmFormAc(${f.id})"><i class="fa-solid fa-pen me-1"></i>Düzenle</button>
                            <button class="btn btn-sm btn-purple" onclick="DC.admin.seanslariAc(${f.id})"><i class="fa-regular fa-clock me-1"></i>Seanslar</button>
                            <button class="btn btn-sm btn-outline-danger" onclick="DC.admin.filmSil(${f.id})" title="Sil"><i class="fa-solid fa-trash"></i></button>
                        </div>
                    </div>
                </div>`).join("");
        },

        // ================================================= film formu
        async filmFormAc(id) {
            try { await admin.metaYukle(); } catch (e) { DC.toast(e.message, "err"); return; }
            const f = document.getElementById("filmForm");
            f.reset();
            DC.formHataTemizle(f);
            afisSil = false;
            duzenlenen = id ? filmler.find(x => x.id === id) : null;
            document.getElementById("filmFormBaslik").textContent = duzenlenen ? `Filmi Düzenle: ${duzenlenen.ad}` : "Yeni Film Ekle";
            const d = duzenlenen || { vizyon_durumu: meta.vizyon_durumlari[0].deger, yas_siniri: meta.yas_sinirlari[0].deger, etiketler: [], turler: [] };
            f.ad.value = d.ad || "";
            f.orijinal_ad.value = d.orijinal_ad || "";
            f.sure_dk.value = d.sure_dk || "";
            f.puan.value = d.puan != null ? d.puan : "";
            f.yas_siniri.value = d.yas_siniri;
            f.vizyon_durumu.value = d.vizyon_durumu;
            f.vizyon_tarihi.value = d.vizyon_tarihi || (duzenlenen ? "" : bugunISO());
            f.turler.value = (d.turler || []).join(", ");
            f.yonetmen.value = d.yonetmen || "";
            f.oyuncular.value = d.oyuncular_metin || "";
            f.konu.value = d.konu || "";
            f.konu_en.value = d.konu_en || "";
            f.fragman_url.value = d.fragman_url || "";
            f.dublaj.checked = duzenlenen ? !!d.dublaj : true;
            f.altyazi.checked = duzenlenen ? !!d.altyazi : false;
            admin._fragmanOnizle();
            f.querySelectorAll("[data-grup]").forEach(c => (c.checked = (d.etiketler || []).includes(c.value)));
            admin._afisGoster(d.afis || null);
            admin._turOnerileri();
            DC.modal("filmFormModal").show();
            setTimeout(() => f.ad.focus(), 400);
        },

        _afisGoster(url) {
            document.getElementById("afisOnizleme").innerHTML = DC.afisHtml({ afis: url, ad: document.getElementById("filmForm").ad.value || "Afiş yok" }, "rounded-3");
            document.getElementById("afisKaldirBtn").style.display = url ? "" : "none";
        },

        _turOnerileri() {
            const f = document.getElementById("filmForm");
            const secili = f.turler.value.split(",").map(t => t.trim().toLocaleLowerCase("tr")).filter(Boolean);
            document.getElementById("turOneriler").innerHTML = meta.turler
                .filter(t => !secili.includes(t.toLocaleLowerCase("tr")))
                .map(t => `<button type="button" class="btn btn-sm btn-outline-secondary text-white rounded-pill py-0 tur-oneri">+ ${DC.esc(t)}</button>`).join("");
        },

        async filmKaydet() {
            const f = document.getElementById("filmForm");
            const btn = document.getElementById("filmKaydetBtn");
            DC.formHataTemizle(f);
            const fd = new FormData();
            ["ad", "orijinal_ad", "sure_dk", "puan", "yas_siniri", "vizyon_durumu", "vizyon_tarihi", "turler", "yonetmen", "oyuncular", "konu", "konu_en", "fragman_url"]
                .forEach(k => fd.append(k, f[k].value.trim()));
            fd.append("etiketler", [...f.querySelectorAll("[data-grup]:checked")].map(c => c.value).join(","));
            fd.append("dublaj", f.dublaj.checked ? "1" : "0");
            fd.append("altyazi", f.altyazi.checked ? "1" : "0");
            const dosya = f.afis.files[0];
            if (dosya) {
                if (dosya.size > meta.afis_max_mb * 1024 * 1024) {
                    DC.formHataGoster(f, { message: `Afiş en fazla ${meta.afis_max_mb} MB olabilir.`, alanlar: { afis: `En fazla ${meta.afis_max_mb} MB.` } });
                    return;
                }
                fd.append("afis", dosya);
            } else if (afisSil) fd.append("afis_sil", "1");

            // Basit ön kontroller (asıl kontrol sunucuda)
            const alanlar = {};
            if (!f.ad.value.trim()) alanlar.ad = "Film adı zorunlu.";
            if (!(+f.sure_dk.value >= 1)) alanlar.sure_dk = "Süre girin.";
            if (!f.dublaj.checked && !f.altyazi.checked) {
                DC.formHataGoster(f, { message: "Gösterim dili seçin: Türkçe Dublaj, Altyazılı veya ikisi birden.", alanlar: { dublaj: "-", altyazi: "-" } });
                return;
            }
            if (Object.keys(alanlar).length) { DC.formHataGoster(f, { message: "Lütfen işaretli alanları doldurun.", alanlar }); return; }

            DC.butonYukleniyor(btn, true, "Kaydediliyor...");
            try {
                const yol = duzenlenen ? `/admin/filmler/${duzenlenen.id}/` : "/admin/filmler/";
                const r = await DC.apiForm(yol, fd);
                DC.modal("filmFormModal").hide();
                DC.toast(r.mesaj);
                await admin.metaYukle(true);   // yeni tür eklenmiş olabilir
                await admin.filmleriYukle();
                admin._vitriniYenile();
                if (!duzenlenen) {
                    // Yeni filmde doğrudan seans ekleme penceresine geç
                    const yeniId = r.film.id;
                    document.getElementById("filmFormModal").addEventListener("hidden.bs.modal", () => admin.seanslariAc(yeniId), { once: true });
                }
            } catch (e) {
                // Dil kutularının hatası satır içinde gösterilemediği için genel mesaja yazılır
                const dilHata = e.alanlar && (e.alanlar.dublaj || e.alanlar.altyazi);
                DC.formHataGoster(f, dilHata ? Object.assign({}, e, { message: dilHata, alanlar: e.alanlar }) : e);
            } finally {
                DC.butonYukleniyor(btn, false);
            }
        },

        async filmSil(id) {
            const film = filmler.find(x => x.id === id);
            if (!film) return;
            const metin = film.satilan
                ? `“${film.ad}” için satılmış bilet var. Film silinmez; arşive alınır ve seansları satışa kapatılır. Devam edilsin mi?`
                : `“${film.ad}” ve tüm seansları kalıcı olarak silinecek. Emin misiniz?`;
            if (!(await DC.onayla(metin, film.satilan ? "Arşive Al" : "Sil"))) return;
            try {
                const r = await DC.api(`/admin/filmler/${id}/`, { method: "DELETE" });
                DC.toast(r.mesaj, r.arsivlendi ? "info" : "ok");
                await admin.filmleriYukle();
                admin._vitriniYenile();
            } catch (e) { DC.toast(e.message, "err"); }
        },

        _vitriniYenile() {
            // Ana sayfadaki film listesi bir sonraki açılışta güncel gelsin
            if (DC.movies && DC.movies.yukle) DC.movies.yukle();
            if (DC.afisDuvari) DC.afisDuvari.sifirla();   // giriş/kayıt arka planı da güncellensin
        },

        // ================================================= seanslar
        /** Fragman alanı doluysa yanında "yeni sekmede aç" butonu göster. */
        _fragmanOnizle() {
            const f = document.getElementById("filmForm");
            const a = document.getElementById("fragmanOnizle");
            const v = (f.fragman_url.value || "").trim();
            const yt = /^(https?:\/\/)?(www\.|m\.)?(youtube\.com|youtu\.be)\//i.test(v);
            a.style.display = yt ? "" : "none";
            if (yt) a.href = /^https?:/i.test(v) ? v : "https://" + v;
        },

        /** Film kartındaki "Seanslar" düğmesi: Seanslar sekmesinde o filmi açar. */
        seanslariAc(id) { DC.adminSeans.filmeGit(id); },

        /** (Eski seans penceresi; artık Seanslar sekmesi kullanılıyor.) */
        async seanslariPencereAc(id) {
            try { await admin.metaYukle(); } catch (e) { DC.toast(e.message, "err"); return; }
            seansFilm = filmler.find(x => x.id === id);
            if (!seansFilm) return;
            document.getElementById("seansModalBaslik").textContent = `${seansFilm.ad} – Seanslar`;
            const f = document.getElementById("seansForm");
            DC.formHataTemizle(f);
            document.getElementById("seansAtlanan").innerHTML = "";
            if (!f.tarih.value || f.tarih.value < bugunISO()) f.tarih.value = bugunISO();
            // Dil listesi: sadece filmin desteklediği diller; tek dil varsa o seçili gelir
            const diller = [];
            if (seansFilm.dublaj) diller.push(`<option value="dublaj">Türkçe Dublaj</option>`);
            if (seansFilm.altyazi) diller.push(`<option value="altyazi">Altyazılı (orijinal dil)</option>`);
            f.dil.innerHTML = (diller.length > 1 ? `<option value="">Seçin…</option>` : "") + diller.join("");
            f.tarih.min = bugunISO();
            DC.modal("seansModal").show();
            admin.seanslariYukle();
        },

        async seanslariYukle() {
            const kutu = document.getElementById("seansListe");
            kutu.innerHTML = `<div class="text-center py-3"><div class="spinner-border spinner-border-sm text-purple"></div></div>`;
            const gecmis = document.getElementById("seansGecmisGoster").checked;
            try {
                const r = await DC.api(`/admin/filmler/${seansFilm.id}/seanslar/` + (gecmis ? "?gecmis=1" : ""));
                if (!r.seanslar.length) {
                    kutu.innerHTML = `<div class="text-secondary text-center py-4 border border-secondary rounded-3">Bu film için ${gecmis ? "" : "gelecek "}seans yok. Yukarıdan ekleyebilirsiniz.</div>`;
                    return;
                }
                // Güne göre grupla
                const gunler = {};
                r.seanslar.forEach(s => (gunler[s.gun] = gunler[s.gun] || []).push(s));
                kutu.innerHTML = Object.entries(gunler).map(([gun, liste]) => `
                    <div class="admin-seans-gun mb-3">
                        <div class="small fw-bold text-purple mb-2"><i class="fa-regular fa-calendar me-1"></i>${DC.esc(gun)} · ${new Date(liste[0].tarih + "T12:00").toLocaleDateString("tr-TR", { weekday: "long" })}</div>
                        ${liste.map(admin._seansSatir).join("")}
                    </div>`).join("");
            } catch (e) {
                kutu.innerHTML = `<div class="text-danger text-center py-3">${DC.esc(e.message)}</div>`;
            }
        },

        _seansSatir(s) {
            const doluluk = s.kapasite ? Math.round((s.satilan / s.kapasite) * 100) : 0;
            return `
                <div class="admin-seans-satir ${s.aktif ? "" : "kapali"} ${s.gecmis ? "gecmis" : ""}">
                    <div class="admin-seans-saat">${DC.esc(s.saat)}</div>
                    <div class="admin-seans-bilgi">
                        <div class="fw-semibold">${DC.esc(s.salon)}
                            <select class="form-select form-select-sm dc-input d-inline-block w-auto ms-1 py-0 admin-seans-dil ${s.dil}" aria-label="Seans dili"
                                    ${s.gecmis || s.satilan ? "disabled" : ""} title="${s.satilan ? "Bilet satılmış seansın dili değiştirilemez" : "Seans dili"}"
                                    onchange="DC.admin.seansGuncelle(${s.id}, {dil: this.value}, true)">
                                ${seansFilm.dublaj || s.dil === "dublaj" ? `<option value="dublaj" ${s.dil === "dublaj" ? "selected" : ""}>Türkçe Dublaj</option>` : ""}
                                ${seansFilm.altyazi || s.dil === "altyazi" ? `<option value="altyazi" ${s.dil === "altyazi" ? "selected" : ""}>Altyazılı</option>` : ""}
                            </select></div>
                        <div class="small text-secondary">${s.satilan}/${s.kapasite} bilet · %${doluluk} dolu
                            ${s.gecmis ? `<span class="badge bg-secondary ms-1">Geçmiş</span>` : ""}
                            ${!s.aktif ? `<span class="badge bg-danger ms-1">Satışa kapalı</span>` : ""}</div>
                    </div>
                    <div class="admin-seans-fiyat input-group input-group-sm">
                        <input type="number" class="form-control dc-input" min="0" step="5" value="${s.fiyat}" ${s.gecmis ? "disabled" : ""}
                               onchange="DC.admin.seansGuncelle(${s.id}, {fiyat: this.value})" aria-label="Fiyat">
                        <span class="input-group-text bg-dark text-secondary border-secondary">₺</span>
                    </div>
                    <div class="admin-seans-islem">
                        <div class="form-check form-switch m-0" title="Satışa açık / kapalı">
                            <input class="form-check-input" type="checkbox" ${s.aktif ? "checked" : ""} ${s.gecmis ? "disabled" : ""}
                                   onchange="DC.admin.seansGuncelle(${s.id}, {aktif: this.checked}, true)">
                        </div>
                        <button class="btn btn-sm btn-outline-danger" onclick="DC.admin.seansSil(${s.id}, ${s.satilan})" title="Sil"><i class="fa-solid fa-trash"></i></button>
                    </div>
                </div>`;
        },

        async seansEkle(e) {
            e.preventDefault();
            const f = document.getElementById("seansForm");
            const btn = f.querySelector("[type=submit]");
            DC.formHataTemizle(f);
            document.getElementById("seansAtlanan").innerHTML = "";
            const veri = {
                film_id: seansFilm.id,
                salon_id: +f.salon_id.value,
                tarih: f.tarih.value,
                gun_sayisi: +f.gun_sayisi.value || 1,
                saatler: f.saatler.value,
                fiyat: f.fiyat.value,
                dil: f.dil.value,
            };
            if (!veri.dil) { DC.formHataGoster(f, { message: "Seansların dilini seçin: Türkçe Dublaj veya Altyazılı.", alanlar: { dil: "Dil seçin." } }); return; }
            if (!veri.saatler.trim()) { DC.formHataGoster(f, { message: "En az bir saat girin.", alanlar: { saatler: "Ör. 14:00, 20:30" } }); return; }
            DC.butonYukleniyor(btn, true, "Ekleniyor...");
            try {
                const r = await DC.api("/admin/seanslar/", { method: "POST", body: veri });
                DC.toast(r.mesaj, r.olusan.length ? "ok" : "info");
                if (r.atlanan.length) {
                    document.getElementById("seansAtlanan").innerHTML =
                        `<div class="fw-bold mb-1"><i class="fa-solid fa-triangle-exclamation me-1"></i>Atlanan seanslar (${r.atlanan.length}):</div>` +
                        r.atlanan.slice(0, 12).map(a => `<div>• ${DC.esc(a.seans)}: ${DC.esc(a.neden)}</div>`).join("") +
                        (r.atlanan.length > 12 ? `<div>... ve ${r.atlanan.length - 12} tane daha</div>` : "");
                }
                if (r.olusan.length) f.saatler.value = "";
                admin.seanslariYukle();
                admin._filmSayisiYenile();
            } catch (err) {
                DC.formHataGoster(f, err);
            } finally {
                DC.butonYukleniyor(btn, false);
            }
        },

        async seansGuncelle(id, veri, listeYenile) {
            try {
                const r = await DC.api(`/admin/seanslar/${id}/`, { method: "PATCH", body: veri });
                DC.toast(r.mesaj);
                if (listeYenile) admin.seanslariYukle();
                admin._filmSayisiYenile();
            } catch (e) {
                DC.toast(e.message, "err");
                admin.seanslariYukle();
            }
        },

        async seansSil(id, satilan) {
            const metin = satilan
                ? "Bu seansta satılmış bilet var; seans silinmez, satışa kapatılır. Devam edilsin mi?"
                : "Bu seans silinecek. Emin misiniz?";
            if (!(await DC.onayla(metin, satilan ? "Satışa Kapat" : "Sil"))) return;
            try {
                const r = await DC.api(`/admin/seanslar/${id}/`, { method: "DELETE" });
                DC.toast(r.mesaj, r.kapatildi ? "info" : "ok");
                admin.seanslariYukle();
                admin._filmSayisiYenile();
            } catch (e) { DC.toast(e.message, "err"); }
        },

        _filmSayisiYenile() { admin._kirli = true; },

        // ================================================= bağlantılar
        baglan() {
            const f = document.getElementById("filmForm");
            f.afis.addEventListener("change", () => {
                const dosya = f.afis.files[0];
                if (!dosya) return;
                if (!/^image\/(jpeg|png|webp)$/.test(dosya.type)) {
                    DC.formHataGoster(f, { message: "Afiş JPG, PNG veya WEBP olmalı.", alanlar: { afis: "Desteklenmeyen dosya." } });
                    f.afis.value = "";
                    return;
                }
                DC.formHataTemizle(f);
                afisSil = false;
                admin._afisGoster(URL.createObjectURL(dosya));
            });
            document.getElementById("afisKaldirBtn").addEventListener("click", () => {
                f.afis.value = "";
                afisSil = !!(duzenlenen && duzenlenen.afis);
                admin._afisGoster(null);
            });
            f.turler.addEventListener("input", () => admin._turOnerileri());
            document.getElementById("turOneriler").addEventListener("click", e => {
                const b = e.target.closest(".tur-oneri");
                if (!b) return;
                const mevcut = f.turler.value.split(",").map(t => t.trim()).filter(Boolean);
                mevcut.push(b.textContent.replace(/^\+\s*/, ""));
                f.turler.value = mevcut.join(", ");
                admin._turOnerileri();
            });
            f.addEventListener("submit", e => { e.preventDefault(); admin.filmKaydet(); });
            f.fragman_url.addEventListener("input", admin._fragmanOnizle);

            const sf = document.getElementById("seansForm");
            sf.addEventListener("submit", admin.seansEkle);
            sf.querySelectorAll(".saat-hizli").forEach(b => b.addEventListener("click", () => {
                const mevcut = sf.saatler.value.split(",").map(t => t.trim()).filter(Boolean);
                const saat = b.textContent.trim();
                const i = mevcut.indexOf(saat);
                if (i >= 0) mevcut.splice(i, 1); else mevcut.push(saat);
                mevcut.sort();
                sf.saatler.value = mevcut.join(", ");
                b.classList.toggle("active", i < 0);
            }));
            sf.saatler.addEventListener("input", () => {
                const mevcut = sf.saatler.value.split(",").map(t => t.trim());
                sf.querySelectorAll(".saat-hizli").forEach(b => b.classList.toggle("active", mevcut.includes(b.textContent.trim())));
            });
            document.getElementById("seansGecmisGoster").addEventListener("change", () => admin.seanslariYukle());
            document.getElementById("seansModal").addEventListener("hidden.bs.modal", () => {
                if (admin._kirli) { admin._kirli = false; admin.filmleriYukle(); admin._vitriniYenile(); }
            });
            document.getElementById("adminFilmAra").addEventListener("input", () => meta && admin.filmleriCiz());
            document.getElementById("adminDestekTabBtn").addEventListener("shown.bs.tab", () => DC.adminDestek.yukle());
            document.getElementById("adminSalonTabBtn").addEventListener("shown.bs.tab", () => DC.adminSalon.yukle());
            document.getElementById("adminKullaniciTabBtn").addEventListener("shown.bs.tab", () => DC.adminKullanici.yukle());
        },
    };

    DC.admin = admin;
})(window.DC);
