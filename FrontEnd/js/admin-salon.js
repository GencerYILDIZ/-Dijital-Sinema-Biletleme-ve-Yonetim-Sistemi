/* =====================================================================
   Admin Paneli › Salonlar & Koltuklar
   Salon ekle / adını değiştir / boyutlandır / pasif yap / sil ve koltuk
   haritasında koltuk aç-kapat (bozuk koltuk, koridor, engelli alanı vb.),
   koltuk sil; sıra/koltuk ekle-kaldır penceresi.
   ===================================================================== */
(function (DC) {
    "use strict";

    let salonlar = [];
    let acik = null;              // açık salon id
    let secili = new Set();       // haritada seçilen koltukların kodları ("A4")
    let harita = [];

    const sa = {
        async yukle(secilecek) {
            const kutu = document.getElementById("salonListe");
            kutu.innerHTML = `<div class="text-center py-3"><div class="spinner-border spinner-border-sm text-purple"></div></div>`;
            try {
                salonlar = (await DC.api("/admin/salonlar/")).salonlar;
                sa._listeCiz();
                const hedef = secilecek || acik || (salonlar[0] && salonlar[0].id);
                if (hedef) sa.ac(hedef, false);
            } catch (e) { kutu.innerHTML = `<div class="text-danger small">${DC.esc(e.message)}</div>`; }
        },

        _listeCiz() {
            document.getElementById("salonListe").innerHTML = salonlar.length ? salonlar.map(s => `
                <button type="button" class="talep-satir ${s.id === acik ? "aktif" : ""} ${s.aktif ? "" : "pasif-salon"}" onclick="DC.adminSalon.ac(${s.id})">
                    <div class="d-flex justify-content-between align-items-center gap-2">
                        <div class="fw-semibold text-white text-truncate">${DC.esc(s.ad)}</div>
                        ${s.aktif ? "" : `<span class="badge bg-secondary">Pasif</span>`}
                    </div>
                    <div class="small text-secondary">${s.sira_sayisi} sıra × ${s.sira_basi_koltuk} koltuk · <strong class="text-white">${s.kapasite}</strong> aktif koltuk</div>
                    <div class="small ${s.gelecek_seans ? "text-success" : "text-secondary"}"><i class="fa-regular fa-clock me-1"></i>${s.gelecek_seans} gelecek seans</div>
                </button>`).join("") : `<div class="text-secondary small">Henüz salon yok.</div>`;
        },

        async ac(id, kaydir = true) {
            acik = id;
            secili.clear();
            sa._listeCiz();
            const kutu = document.getElementById("salonDuzen");
            kutu.innerHTML = `<div class="text-center py-5"><div class="spinner-border text-purple"></div></div>`;
            try {
                const r = await DC.api(`/admin/salonlar/${id}/`);
                sa._duzenCiz(r.salon, r.siralar);
                if (kaydir && window.innerWidth < 992) kutu.scrollIntoView({ behavior: "smooth", block: "start" });
            } catch (e) { kutu.innerHTML = `<div class="text-danger p-4">${DC.esc(e.message)}</div>`; }
        },

        _duzenCiz(s, siralar) {
            harita = siralar;
            const kutu = document.getElementById("salonDuzen");
            kutu.innerHTML = `
                <form id="salonForm" class="row g-2 align-items-end mb-3" novalidate>
                    <div class="col-md-5"><label class="form-label small mb-1">Salon adı</label><input name="ad" class="form-control dc-input" maxlength="50" value="${DC.esc(s.ad)}"></div>
                    <div class="col-md-2 col-4"><label class="form-label small mb-1">Sıra</label><input name="sira_sayisi" type="number" min="1" max="26" class="form-control dc-input" value="${s.sira_sayisi}"></div>
                    <div class="col-md-2 col-4"><label class="form-label small mb-1">Koltuk/sıra</label><input name="sira_basi_koltuk" type="number" min="1" max="40" class="form-control dc-input" value="${s.sira_basi_koltuk}"></div>
                    <div class="col-md-3 col-4"><button type="submit" class="btn btn-purple w-100"><i class="fa-solid fa-floppy-disk me-1"></i>Kaydet</button></div>
                    <div class="col-12 dc-form-error small"></div>
                </form>
                <div class="d-flex flex-wrap gap-3 align-items-center justify-content-between mb-2">
                    <div class="d-flex gap-3 align-items-center flex-wrap">
                        <div class="form-check form-switch m-0">
                            <input class="form-check-input" type="checkbox" id="salonAktif" ${s.aktif ? "checked" : ""} onchange="DC.adminSalon.aktiflik(this)">
                            <label class="form-check-label small" for="salonAktif">Salon kullanımda</label>
                        </div>
                        <span class="small text-secondary"><strong class="text-white">${s.kapasite}</strong> aktif koltuk · ${s.gelecek_seans} gelecek seans</span>
                    </div>
                    <div class="d-flex gap-2 flex-wrap">
                        <button class="btn btn-sm btn-purple" onclick="DC.adminSalon.duzenAc()"><i class="fa-solid fa-table-cells me-1"></i>Sıra / Koltuk Ekle-Kaldır</button>
                        <button class="btn btn-sm btn-outline-danger" onclick="DC.adminSalon.sil()"><i class="fa-solid fa-trash me-1"></i>Salonu sil</button>
                    </div>
                </div>
                <div class="salon-harita-kutu">
                    <div class="screen mb-3">PERDE</div>
                    <div class="seat-scroll"><div class="salon-harita mx-auto" id="salonHarita"></div></div>
                </div>
                <div class="d-flex flex-wrap gap-2 align-items-center justify-content-between mt-3">
                    <div class="d-flex gap-3 small flex-wrap">
                        <span><span class="seat-sample available"></span> Açık</span>
                        <span><span class="seat-sample sh-pasif-ornek"></span> Kapalı</span>
                        <span><span class="seat-sample selected"></span> Seçili</span>
                        <span><i class="fa-solid fa-lock text-warning"></i> İleri tarihli bileti var</span>
                    </div>
                    <div class="d-flex gap-2 flex-wrap">
                        <span class="small text-secondary align-self-center" id="salonSeciliSayi">Koltuklara tıklayarak seçin</span>
                        <button class="btn btn-sm btn-outline-secondary text-white" onclick="DC.adminSalon.secimTemizle()">Seçimi temizle</button>
                        <button class="btn btn-sm btn-outline-danger" onclick="DC.adminSalon.koltukDurum(false)"><i class="fa-solid fa-ban me-1"></i>Seçilenleri kapat</button>
                        <button class="btn btn-sm btn-outline-success" onclick="DC.adminSalon.koltukDurum(true)"><i class="fa-solid fa-check me-1"></i>Seçilenleri aç</button>
                        <button class="btn btn-sm btn-danger" onclick="DC.adminSalon.koltukSil()"><i class="fa-solid fa-trash me-1"></i>Seçilenleri sil</button>
                    </div>
                </div>
                <div class="form-text text-secondary mt-2">İpucu: Sıra harfine tıklayınca o sıranın tamamı seçilir. <strong>Kapat</strong>: koltuk yerinde durur ama satılamaz (bozuk koltuk gibi), istenince tekrar açılır. <strong>Sil</strong>: koltuk salondan tamamen kaldırılır, yeri boşluk olarak kalır; sonda boşalan sıra salondan çıkar. Koltuk veya sıra eklemek için <strong>Sıra / Koltuk Ekle-Kaldır</strong>'ı kullanın. Geçmişte bileti satılmış koltuk silinemez (eski bilet kayıtları ona bağlı), kapatılır. İleri tarihli bileti olan koltuğa dokunulmaz.</div>`;
            sa._haritaCiz();
            document.getElementById("salonForm").addEventListener("submit", e => { e.preventDefault(); sa.kaydet(); });
        },

        _haritaCiz() {
            const maks = Math.max(1, ...harita.map(r => r.koltuklar.length));
            const kutu = document.getElementById("salonHarita");
            kutu.style.gridTemplateColumns = `24px repeat(${maks}, var(--sh-kol))`;
            kutu.innerHTML = harita.map(r => `
                <button type="button" class="sh-sira" onclick="DC.adminSalon.siraSec('${r.sira}')" title="${r.sira} sırasını seç">${r.sira}</button>
                ${r.koltuklar.map(k => k.yok
                    ? `<span aria-hidden="true"></span>`
                    : `<button type="button" class="sh-koltuk ${k.aktif ? "acik" : "kapali"} ${secili.has(k.kod) ? "secili" : ""}"
                        onclick="DC.adminSalon.koltukSec('${k.kod}')" title="${k.kod}${k.gelecek_bilet ? " – ileri tarihli bileti var" : ""}">
                        ${k.gelecek_bilet ? `<i class="fa-solid fa-lock"></i>` : k.kod}</button>`).join("")}
                ${"<span></span>".repeat(maks - r.koltuklar.length)}`).join("");
            const { koltuk } = sa._secim();
            const etiket = document.getElementById("salonSeciliSayi");
            if (etiket) etiket.textContent = koltuk.length ? `${koltuk.length} koltuk seçili` : "Koltuklara tıklayarak seçin";
        },

        // Seçili koltukların id'leri
        _secim() {
            const koltuk = [];
            harita.forEach(r => r.koltuklar.forEach(k => { if (!k.yok && secili.has(k.kod)) koltuk.push(k.id); }));
            return { koltuk };
        },

        koltukSec(kod) { secili.has(kod) ? secili.delete(kod) : secili.add(kod); sa._haritaCiz(); },
        siraSec(harf) {
            const sira = harita.find(r => r.sira === harf);
            if (!sira) return;
            const gercek = sira.koltuklar.filter(k => !k.yok);
            const hepsi = gercek.every(k => secili.has(k.kod));
            gercek.forEach(k => (hepsi ? secili.delete(k.kod) : secili.add(k.kod)));
            sa._haritaCiz();
        },
        secimTemizle() { secili.clear(); sa._haritaCiz(); },

        async koltukDurum(aktif) {
            const { koltuk } = sa._secim();
            if (!koltuk.length) { DC.toast("Önce haritadan koltuk seçin.", "info"); return; }
            try {
                const r = await DC.api(`/admin/salonlar/${acik}/koltuklar/`, { method: "POST", body: { koltuklar: koltuk, aktif } });
                secili.clear();
                DC.toast(r.mesaj, r.atlanan.length ? "info" : "ok");
                sa._guncelle(r.salon, r.siralar);
            } catch (e) { DC.toast(e.message, "err"); }
        },

        async koltukSil() {
            const { koltuk } = sa._secim();
            if (!koltuk.length) { DC.toast("Silmek için haritadan koltuk seçin.", "info"); return; }
            if (!(await DC.onayla(`${koltuk.length} koltuk salondan silinecek. Sonda tamamen boşalan sıra salondan çıkar. Geçmişte bileti satılmış olanlar silinmez, kapatılır. Devam edilsin mi?`, "Sil"))) return;
            try {
                const r = await DC.api(`/admin/salonlar/${acik}/koltuklar/`, { method: "POST", body: { islem: "sil", koltuklar: koltuk } });
                secili.clear();
                DC.toast(r.mesaj, r.atlanan.length || r.mesaj.includes("kapatıldı") ? "info" : "ok");
                sa._guncelle(r.salon, r.siralar);
            } catch (e) { DC.toast(e.message, "err"); }
        },

        _guncelle(s, siralar) {
            const i = salonlar.findIndex(x => x.id === s.id);
            if (i >= 0) salonlar[i] = s; else salonlar.push(s);
            sa._listeCiz();
            sa._duzenCiz(s, siralar);
        },

        async kaydet() {
            const f = document.getElementById("salonForm");
            const btn = f.querySelector("[type=submit]");
            DC.formHataTemizle(f);
            const s = salonlar.find(x => x.id === acik);
            const veri = { ad: f.ad.value.trim(), sira_sayisi: +f.sira_sayisi.value, sira_basi_koltuk: +f.sira_basi_koltuk.value };
            if (s && (veri.sira_sayisi < s.sira_sayisi || veri.sira_basi_koltuk < s.sira_basi_koltuk)) {
                if (!(await DC.onayla("Salonu küçültüyorsunuz. Dışarıda kalan koltuklar kaldırılacak (geçmiş satışı olanlar kapatılır). Devam edilsin mi?", "Küçült"))) return;
            }
            DC.butonYukleniyor(btn, true, "Kaydediliyor...");
            try {
                const r = await DC.api(`/admin/salonlar/${acik}/`, { method: "PATCH", body: veri });
                DC.toast(r.mesaj);
                sa._guncelle(r.salon, r.siralar);
                DC.admin.metaYukle && DC.admin.metaYukle(true);     // seans formundaki salon listesi güncellensin
            } catch (e) { DC.formHataGoster(f, e); DC.butonYukleniyor(btn, false); }
        },

        async aktiflik(el) {
            try {
                const r = await DC.api(`/admin/salonlar/${acik}/`, { method: "PATCH", body: { aktif: el.checked } });
                DC.toast(el.checked ? "Salon kullanıma açıldı." : "Salon pasif yapıldı; yeni seans açılamaz.");
                sa._guncelle(r.salon, r.siralar);
                DC.admin.metaYukle && DC.admin.metaYukle(true);
            } catch (e) { el.checked = !el.checked; DC.toast(e.message, "err"); }
        },

        async sil() {
            const s = salonlar.find(x => x.id === acik);
            if (!s || !(await DC.onayla(`“${s.ad}” silinecek. Geçmiş seans kaydı varsa silinmez, pasif yapılır. Emin misiniz?`, "Sil"))) return;
            try {
                const r = await DC.api(`/admin/salonlar/${acik}/`, { method: "DELETE" });
                DC.toast(r.mesaj, r.pasif ? "info" : "ok");
                if (!r.pasif) acik = null;
                sa.yukle();
                DC.admin.metaYukle && DC.admin.metaYukle(true);
            } catch (e) { DC.toast(e.message, "err"); }
        },

        // ------------------------------------------- sayıyla sıra / koltuk ekle-kaldır penceresi
        duzenAc() {
            const s = salonlar.find(x => x.id === acik);
            if (!s) return;
            const f = document.getElementById("salonDuzenForm");
            DC.formHataTemizle(f);
            f.sira_koltuk.value = s.sira_basi_koltuk;
            f.sira_adet.value = 1;
            f.adet.value = 1;
            document.getElementById("sdSiralar").innerHTML = harita.map(r => {
                const n = r.koltuklar.filter(k => !k.yok).length;
                return `<input type="checkbox" class="btn-check" id="sd-${r.sira}" value="${r.sira}" autocomplete="off">
                        <label class="btn btn-sm btn-outline-light sd-sira" for="sd-${r.sira}">${r.sira}<small>(${n})</small></label>`;
            }).join("");
            sa._duzenOzet();
            DC.modal("salonDuzenModal").show();
        },

        _duzenVeri() {
            const f = document.getElementById("salonDuzenForm");
            const islem = f.islem.value;
            const siralar = [...document.querySelectorAll("#sdSiralar input:checked")].map(c => c.value);
            if (islem === "sira_ekle") return { islem, adet: +f.sira_adet.value, koltuk: +f.sira_koltuk.value };
            if (islem === "sira_kaldir") return { islem, siralar };
            return { islem, siralar, adet: +f.adet.value };
        },

        _duzenOzet() {
            const f = document.getElementById("salonDuzenForm");
            const s = salonlar.find(x => x.id === acik);
            if (!f || !s) return;
            const v = sa._duzenVeri();
            const goster = (alan, acik_) => f.querySelectorAll(`[data-alan="${alan}"]`).forEach(e => (e.style.display = acik_ ? "" : "none"));
            goster("sira_ekle", v.islem === "sira_ekle");
            goster("siralar", v.islem !== "sira_ekle");
            goster("adet", v.islem === "koltuk_ekle" || v.islem === "koltuk_kaldir");
            document.getElementById("sdAdetEtiket").textContent =
                v.islem === "koltuk_ekle" ? "Her seçili sıranın sonuna kaç koltuk eklensin?" : "Her seçili sıranın sonundan kaç koltuk kaldırılsın?";
            const HARF = "ABCDEFGHIJKLMNOPQRSTUVWXYZ";
            const sec = v.siralar && v.siralar.length ? v.siralar.join(", ") : "";
            let metin;
            if (v.islem === "sira_ekle") {
                const yeni = HARF.slice(s.sira_sayisi, s.sira_sayisi + (v.adet || 0)).split("");
                metin = s.sira_sayisi >= 26 ? "Salonda zaten 26 sıra (A–Z) var; yeni sıra eklenemez."
                    : `Salonun arkasına <strong>${yeni.join(", ") || "-"}</strong> sıra${yeni.length > 1 ? "ları" : "sı"} eklenecek, her birinde <strong>${v.koltuk || 0}</strong> koltuk olacak.`;
            } else if (!sec) {
                metin = "Yukarıdan bir veya daha fazla sıra seçin.";
            } else if (v.islem === "sira_kaldir") {
                metin = `<strong>${sec}</strong> sıra${v.siralar.length > 1 ? "larındaki" : "sındaki"} bütün koltuklar kaldırılacak.`;
            } else if (v.islem === "koltuk_ekle") {
                metin = `<strong>${sec}</strong> sıra${v.siralar.length > 1 ? "larının" : "sının"} sonuna <strong>${v.adet || 0}</strong>'er koltuk eklenecek.`;
            } else {
                metin = `<strong>${sec}</strong> sıra${v.siralar.length > 1 ? "larının" : "sının"} sonundan <strong>${v.adet || 0}</strong>'er koltuk kaldırılacak.`;
            }
            if (v.islem.endsWith("kaldir") && sec) metin += `<div class="text-secondary mt-1">Geçmişte bileti satılmış koltuklar silinmez, kapatılır. İleri tarihli bileti olan koltuk varsa işlem yapılmaz.</div>`;
            document.getElementById("sdOzet").innerHTML = metin;
        },

        async duzenUygula(btn) {
            const f = document.getElementById("salonDuzenForm");
            DC.formHataTemizle(f);
            const v = sa._duzenVeri();
            if (v.islem !== "sira_ekle" && !v.siralar.length) { DC.formHataGoster(f, { message: "En az bir sıra seçin." }); return; }
            if (v.islem.endsWith("kaldir") && !(await DC.onayla("Seçilen koltuklar salondan kaldırılacak. Devam edilsin mi?", "Kaldır"))) return;
            DC.butonYukleniyor(btn, true, "Uygulanıyor...");
            try {
                const r = await DC.api(`/admin/salonlar/${acik}/duzen/`, { method: "POST", body: v });
                DC.modal("salonDuzenModal").hide();
                DC.toast(r.mesaj, r.mesaj.includes("kapatıldı") ? "info" : "ok");
                secili.clear();
                sa._guncelle(r.salon, r.siralar);
                DC.admin.metaYukle && DC.admin.metaYukle(true);
            } catch (e) { DC.formHataGoster(f, e); }
            finally { DC.butonYukleniyor(btn, false); }
        },

        yeniAc() {
            const f = document.getElementById("salonYeniForm");
            f.reset();
            DC.formHataTemizle(f);
            DC.modal("salonYeniModal").show();
            setTimeout(() => f.ad.focus(), 400);
        },

        async yeniKaydet(btn) {
            const f = document.getElementById("salonYeniForm");
            DC.formHataTemizle(f);
            DC.butonYukleniyor(btn, true, "Oluşturuluyor...");
            try {
                const r = await DC.api("/admin/salonlar/", { method: "POST", body: { ad: f.ad.value.trim(), sira_sayisi: +f.sira_sayisi.value, sira_basi_koltuk: +f.sira_basi_koltuk.value } });
                DC.modal("salonYeniModal").hide();
                DC.toast(r.mesaj);
                await sa.yukle(r.salon.id);
                DC.admin.metaYukle && DC.admin.metaYukle(true);
            } catch (e) { DC.formHataGoster(f, e); }
            finally { DC.butonYukleniyor(btn, false); }
        },

        baglan() {
            const df = document.getElementById("salonDuzenForm");
            df.addEventListener("input", () => sa._duzenOzet());
            df.addEventListener("change", () => sa._duzenOzet());
            df.addEventListener("submit", e => { e.preventDefault(); document.getElementById("sdUygula").click(); });
            document.getElementById("sdTumu").addEventListener("click", () => {
                const kutular = [...document.querySelectorAll("#sdSiralar input")];
                const hepsi = kutular.every(c => c.checked);
                kutular.forEach(c => (c.checked = !hepsi));
                sa._duzenOzet();
            });
            document.getElementById("salonYeniForm").addEventListener("submit", e => {
                e.preventDefault();
                document.querySelector("#salonYeniModal .btn-purple").click();
            });
        },
    };

    DC.adminSalon = sa;
})(window.DC);
