/* =====================================================================
   Admin Paneli › Kullanıcılar: liste, arama, detay, düzenleme, yetki,
   hesabı dondurma, şifre sıfırlama e-postası ve silme.
   ===================================================================== */
(function (DC) {
    "use strict";

    let filtre = "";              // "", "admin", "uye", "pasif", "cevrimici", "cevrimdisi"
    let yenileZaman = null;       // sekme açıkken çevrimiçi sayısı 30 sn'de bir tazelenir
    let acik = null;              // detayı açık kullanıcı
    let araZaman = null;

    /** "3 dk önce", "2 saat önce", "05.11.2026" */
    function once(iso) {
        if (!iso) return "hiç görülmedi";
        const sn = (Date.now() - new Date(iso).getTime()) / 1000;
        if (sn < 60) return "az önce";
        if (sn < 3600) return `${Math.floor(sn / 60)} dk önce`;
        if (sn < 86400) return `${Math.floor(sn / 3600)} saat önce`;
        if (sn < 7 * 86400) return `${Math.floor(sn / 86400)} gün önce`;
        return new Date(iso).toLocaleDateString("tr-TR");
    }

    const tarih = iso => iso ? new Date(iso).toLocaleDateString("tr-TR", { day: "2-digit", month: "2-digit", year: "numeric" }) : "—";

    const ku = {
        async yukle(arkaPlan) {
            const tbody = document.getElementById("kullaniciListe");
            if (arkaPlan !== true) tbody.innerHTML = `<tr><td colspan="7" class="text-center py-4"><div class="spinner-border spinner-border-sm text-purple"></div></td></tr>`;
            const p = new URLSearchParams();
            const q = document.getElementById("kullaniciAra").value.trim();
            if (q) p.set("q", q);
            if (filtre === "admin" || filtre === "uye") p.set("rol", filtre);
            if (filtre === "pasif" || filtre === "cevrimici" || filtre === "cevrimdisi") p.set("durum", filtre);
            try {
                const r = await DC.api("/admin/kullanicilar/?" + p.toString(), { sessiz: true });
                ku._zamanlayici();
                const sy = r.sayilar;
                const btn = (k, etiket, n) => `<button class="btn btn-sm ${filtre === k ? "btn-light" : "btn-outline-light"}" onclick="DC.adminKullanici.filtrele('${k}')">${etiket}${n != null ? ` (${n})` : ""}</button>`;
                document.getElementById("kullaniciFiltre").innerHTML =
                    btn("", "Tümü", sy.toplam) + btn("uye", "Üyeler", sy.toplam - sy.admin) + btn("admin", "Yöneticiler", sy.admin) + btn("pasif", "Dondurulmuş", sy.pasif);
                const hap = (k, nokta, etiket, n) => `<button type="button" class="cevrim-hap ${filtre === k ? "secili" : ""}" onclick="DC.adminKullanici.filtrele('${filtre === k ? "" : k}')"
                        title="Son ${sy.cevrimici_dk} dakikada sitede işlem yapan üyeler çevrimiçi sayılır. Tıklayınca liste filtrelenir.">
                        <span class="cevrim-nokta ${nokta ? "acik" : ""}"></span>${etiket} <strong>${n}</strong></button>`;
                document.getElementById("kullaniciCevrimici").innerHTML =
                    hap("cevrimici", true, "Çevrimiçi", sy.cevrimici) + hap("cevrimdisi", false, "Çevrimdışı", sy.cevrimdisi);
                if (!r.kullanicilar.length) {
                    tbody.innerHTML = `<tr><td colspan="7" class="text-center text-secondary py-4">Sonuç yok.</td></tr>`;
                    return;
                }
                tbody.innerHTML = r.kullanicilar.map(u => `
                    <tr class="cursor-pointer" onclick="DC.adminKullanici.ac(${u.id})">
                        <td>
                            <div class="d-flex align-items-center gap-2 min-w-0">
                                <span class="avatar-kutu" title="${u.cevrimici ? "Çevrimiçi" : "Çevrimdışı · son görülme " + once(u.son_gorulme)}">
                                    <img src="${DC.avatar(u.avatar)}" class="rounded-circle" width="34" height="34" alt="">
                                    <span class="cevrim-nokta ${u.cevrimici ? "acik" : ""}"></span>
                                </span>
                                <div class="min-w-0">
                                    <div class="fw-semibold text-truncate">${DC.esc(u.ad_soyad || u.kullanici_adi)}</div>
                                    <div class="small text-secondary text-truncate">${DC.esc(u.email)}</div>
                                </div>
                            </div>
                        </td>
                        <td class="d-none d-md-table-cell">${u.admin ? `<span class="badge bg-warning text-dark">Yönetici</span>` : `<span class="badge bg-secondary">Üye</span>`}</td>
                        <td class="d-none d-lg-table-cell">${u.bilet_sayisi}</td>
                        <td class="d-none d-lg-table-cell">${DC.tl(u.harcama)}</td>
                        <td class="d-none d-md-table-cell small text-secondary">${tarih(u.kayit_tarihi)}</td>
                        <td>${!u.aktif ? `<span class="badge bg-danger bg-opacity-25 text-danger border border-danger">Dondurulmuş</span>`
                                : u.cevrimici ? `<span class="badge bg-success bg-opacity-25 text-success border border-success">Çevrimiçi</span>`
                                : `<span class="badge bg-secondary bg-opacity-25 text-secondary border border-secondary">Çevrimdışı</span>`}
                            ${u.email_dogrulandi ? "" : `<i class="fa-solid fa-envelope-circle-check text-warning ms-1" title="E-postası doğrulanmamış"></i>`}
                            ${u.cevrimici ? "" : `<div class="small mt-1 text-secondary">Son görülme: ${once(u.son_gorulme)}</div>`}</td>
                        <td class="text-end"><i class="fa-solid fa-chevron-right text-secondary"></i></td>
                    </tr>`).join("");
            } catch (e) {
                tbody.innerHTML = `<tr><td colspan="7" class="text-danger text-center py-4">${DC.esc(e.message)}</td></tr>`;
            }
        },

        filtrele(k) { filtre = k; ku.yukle(); },

        /** Kullanıcılar sekmesi açık ve görünürken listeyi 30 sn'de bir sessizce tazeler. */
        _zamanlayici() {
            if (yenileZaman) return;
            yenileZaman = setInterval(() => {
                const sekme = document.getElementById("adminKullaniciTab");
                const acikMi = DC.state.view === "admin" && sekme && sekme.classList.contains("active") && !document.hidden;
                const modalAcik = document.querySelector("#kullaniciModal.show");
                if (!acikMi) { clearInterval(yenileZaman); yenileZaman = null; return; }
                if (!modalAcik && !document.getElementById("kullaniciAra").matches(":focus")) ku.yukle(true);
            }, 30000);
        },

        async ac(id) {
            acik = id;
            const govde = document.getElementById("kullaniciModalGovde");
            govde.innerHTML = `<div class="text-center py-5"><div class="spinner-border text-purple"></div></div>`;
            DC.modal("kullaniciModal").show();
            try {
                const u = (await DC.api(`/admin/kullanicilar/${id}/`)).kullanici;
                const ben = DC.state.user && DC.state.user.id === u.id;
                document.getElementById("kullaniciModalBaslik").innerHTML =
                    `<img src="${DC.avatar(u.avatar)}" class="rounded-circle me-2" width="32" height="32" alt="">${DC.esc(u.ad_soyad || u.kullanici_adi)}`;
                const anahtar = (ad, etiket, deger, aciklama, kilit) => `
                    <div class="form-check form-switch mb-2">
                        <input class="form-check-input" type="checkbox" name="${ad}" id="ku-${ad}" ${deger ? "checked" : ""} ${kilit ? "disabled" : ""}>
                        <label class="form-check-label" for="ku-${ad}">${etiket}<div class="small text-secondary">${aciklama}</div></label>
                    </div>`;
                govde.innerHTML = `
                    <div class="row g-3 mb-3 text-center">
                        <div class="col-4"><div class="ku-stat"><div class="n">${u.bilet_sayisi}</div><div class="e">Bilet</div></div></div>
                        <div class="col-4"><div class="ku-stat"><div class="n">${DC.tl(u.harcama)}</div><div class="e">Harcama</div></div></div>
                        <div class="col-4"><div class="ku-stat"><div class="n">${u.talep_sayisi}</div><div class="e">Destek talebi</div></div></div>
                    </div>
                    <form id="kullaniciForm" novalidate>
                        <div class="row g-3">
                            <div class="col-md-6"><label class="form-label small mb-1">Ad Soyad</label><input name="ad_soyad" class="form-control dc-input" value="${DC.esc(u.ad_soyad)}"></div>
                            <div class="col-md-6"><label class="form-label small mb-1">E-posta</label><input name="email" type="email" class="form-control dc-input" value="${DC.esc(u.email)}"></div>
                            <div class="col-md-6"><label class="form-label small mb-1">Telefon</label><input name="telefon" class="form-control dc-input" value="${DC.esc(u.telefon)}"></div>
                            <div class="col-md-6"><label class="form-label small mb-1">Kullanıcı adı</label><input class="form-control dc-input" value="${DC.esc(u.kullanici_adi)}" disabled></div>
                        </div>
                        <div class="row mt-3">
                            <div class="col-md-6">
                                ${anahtar("aktif", "Hesap aktif", u.aktif, "Kapalıysa kullanıcı giriş yapamaz (dondurulur).", ben)}
                                ${anahtar("admin", "Yönetici yetkisi", u.admin, "Admin Paneli'ne erişebilir.", ben)}
                            </div>
                            <div class="col-md-6">
                                ${anahtar("email_dogrulandi", "E-posta doğrulandı", u.email_dogrulandi, "Doğrulama kodu beklemeden giriş yapabilir.")}
                                ${anahtar("iki_fa_aktif", "İki adımlı doğrulama", u.iki_fa_aktif, "Her girişte e-postaya kod gider.")}
                            </div>
                        </div>
                        <div class="dc-form-error small"></div>
                    </form>
                    <div class="small text-secondary mt-2">Kayıt: ${tarih(u.kayit_tarihi)} · Son giriş: ${u.son_giris ? DC.tarihSaat(u.son_giris) : "hiç"}${u.super ? " · <span class='text-warning'>Süper yönetici</span>" : ""}</div>
                    <hr class="border-secondary">
                    <h6 class="fw-bold"><i class="fa-solid fa-ticket me-2 text-purple"></i>Son siparişler</h6>
                    ${u.siparisler.length ? `<div class="table-responsive"><table class="table table-dark table-sm small align-middle mb-3">
                        <thead><tr><th>Sipariş</th><th>Film</th><th>Seans</th><th>Tutar</th><th>Durum</th></tr></thead>
                        <tbody>${u.siparisler.map(s => `<tr><td>${DC.esc(s.siparis_no)}</td><td>${DC.esc(s.film)}</td><td>${DC.tarihSaat(s.seans)}<br><span class="text-secondary">${DC.esc(s.salon)}</span></td><td>${DC.tl(s.tutar)}</td><td>${DC.esc(s.durum_metin)}</td></tr>`).join("")}</tbody>
                    </table></div>` : `<div class="small text-secondary mb-3">Sipariş yok.</div>`}
                    <h6 class="fw-bold"><i class="fa-solid fa-headset me-2 text-purple"></i>Destek talepleri</h6>
                    ${u.talepler.length ? u.talepler.map(t => `<div class="d-flex justify-content-between small py-1 border-bottom border-secondary">
                        <a class="dc-link cursor-pointer" onclick="DC.adminKullanici.talebeGit(${t.id})">${t.talep_no} · ${DC.esc(t.konu)}</a>
                        <span class="text-secondary">${DC.esc(t.durum_metin)} · ${tarih(t.tarih)}</span></div>`).join("") : `<div class="small text-secondary">Talep yok.</div>`}`;
                document.getElementById("kullaniciSilBtn").style.display = ben || u.super ? "none" : "";
                document.getElementById("kullaniciSifreBtn").disabled = !u.aktif;
            } catch (e) {
                govde.innerHTML = `<div class="text-danger">${DC.esc(e.message)}</div>`;
            }
        },

        async kaydet(btn) {
            const f = document.getElementById("kullaniciForm");
            if (!f) return;
            DC.formHataTemizle(f);
            const veri = {
                ad_soyad: f.ad_soyad.value.trim(), email: f.email.value.trim(), telefon: f.telefon.value.trim(),
                aktif: f.aktif.checked, admin: f.admin.checked, email_dogrulandi: f.email_dogrulandi.checked, iki_fa_aktif: f.iki_fa_aktif.checked,
            };
            DC.butonYukleniyor(btn, true, "Kaydediliyor...");
            try {
                const r = await DC.api(`/admin/kullanicilar/${acik}/`, { method: "PATCH", body: veri });
                DC.toast(r.mesaj);
                DC.modal("kullaniciModal").hide();
                ku.yukle();
            } catch (e) { DC.formHataGoster(f, e); }
            finally { DC.butonYukleniyor(btn, false); }
        },

        async sil() {
            const ad = document.getElementById("kullaniciModalBaslik").textContent.trim();
            if (!(await DC.onayla(`“${ad}” hesabı; biletleri, siparişleri, faturaları, kayıtlı kartları ve bildirimleriyle birlikte KALICI olarak silinecek. Bu işlem geri alınamaz. Emin misiniz?`, "Kalıcı olarak sil"))) return;
            try {
                const r = await DC.api(`/admin/kullanicilar/${acik}/`, { method: "DELETE" });
                DC.toast(r.mesaj);
                DC.modal("kullaniciModal").hide();
                ku.yukle();
            } catch (e) { DC.toast(e.message, "err"); }
        },

        async sifreSifirla(btn) {
            DC.butonYukleniyor(btn, true, "Gönderiliyor...");
            try {
                const r = await DC.api(`/admin/kullanicilar/${acik}/sifre-sifirla/`, { method: "POST" });
                DC.toast(r.mesaj);
            } catch (e) { DC.toast(e.message, "err"); }
            finally { DC.butonYukleniyor(btn, false); }
        },

        /** Kullanıcı detayından destek talebine geç */
        talebeGit(id) {
            DC.modal("kullaniciModal").hide();
            bootstrap.Tab.getOrCreateInstance(document.getElementById("adminDestekTabBtn")).show();
            setTimeout(() => DC.adminDestek.ac(id), 200);
        },

        baglan() {
            document.getElementById("kullaniciAra").addEventListener("input", () => {
                clearTimeout(araZaman);
                araZaman = setTimeout(ku.yukle, 300);
            });
            document.getElementById("kullaniciKaydetBtn").addEventListener("click", e => ku.kaydet(e.currentTarget));
            document.getElementById("kullaniciSilBtn").addEventListener("click", ku.sil);
            document.getElementById("kullaniciSifreBtn").addEventListener("click", e => ku.sifreSifirla(e.currentTarget));
        },
    };

    DC.adminKullanici = ku;
})(window.DC);
