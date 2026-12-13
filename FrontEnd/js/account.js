/* =====================================================================
   Hesap Ayarları: profil (4 kedi avatar), şifre değiştirme, 2FA,
   kayıtlı kartlar (listeleme, silme, ödeme yapmadan yeni kart ekleme).
   ===================================================================== */
(function (DC) {
    "use strict";

    const account = {
        ac() {
            const u = DC.state.user;
            if (!u) return;
            const f = document.getElementById("updateProfileForm");
            DC.formHataTemizle(f);
            f.ad_soyad.value = u.ad_soyad || "";
            f.kullanici_adi.value = u.kullanici_adi || "";
            f.email.value = u.email || "";
            f.telefon.value = u.telefon || "";
            document.getElementById("avatarOptions").innerHTML = Object.entries(window.DC_CONFIG.avatarlar).map(([kod, src]) => `
                <label class="avatar-option cursor-pointer m-0 text-center">
                    <input type="radio" name="avatar" value="${kod}" class="d-none" ${u.avatar === kod ? "checked" : ""}>
                    <img src="${src}" width="64" height="64" class="rounded-circle border border-2 border-secondary" style="object-fit:cover" alt="${window.DC_CONFIG.avatarAdlari[kod]} kedi">
                    <div class="small mt-1">${window.DC_CONFIG.avatarAdlari[kod]}</div>
                </label>`).join("");
            account.ikiFaCiz();
            account.kartlariYukle();
            account.profilKarti();
        },

        /** Sol taraftaki profil kartı: avatar, ad, e-posta ve durum rozetleri */
        profilKarti() {
            const u = DC.state.user;
            if (!u || !document.getElementById("hesapKartAd")) return;
            document.getElementById("hesapKartAvatar").src = DC.avatar(u.avatar);
            document.getElementById("hesapKartAd").textContent = u.ad_soyad || u.kullanici_adi || "";
            document.getElementById("hesapKartKim").textContent = (u.kullanici_adi ? "@" + u.kullanici_adi + " · " : "") + (u.email || "");
            const r = [];
            if (u.admin) r.push(`<span class="mor"><i class="fa-solid fa-crown me-1"></i>${DC.t("Yönetici")}</span>`);
            r.push(u.iki_fa_aktif ? `<span class="iyi"><i class="fa-solid fa-shield-halved me-1"></i>${DC.t("2FA açık")}</span>` : `<span class="uyari"><i class="fa-solid fa-shield-halved me-1"></i>${DC.t("2FA kapalı")}</span>`);
            if (u.email_dogrulandi) r.push(`<span class="iyi"><i class="fa-solid fa-envelope-circle-check me-1"></i>${DC.t("E-posta doğrulandı")}</span>`);
            if (u.aktif_bilet_sayisi) r.push(`<span><i class="fa-solid fa-ticket me-1"></i>${u.aktif_bilet_sayisi} ${DC.t("aktif bilet")}</span>`);
            document.getElementById("hesapKartRozet").innerHTML = r.join("");
        },

        async kartlariYukle() {
            const kutu = document.getElementById("saved-cards-list");
            try {
                const { kartlar } = await DC.api("/kartlar/");
                if (!kartlar.length) {
                    kutu.innerHTML = `<div class="text-secondary small mt-2">Kayıtlı kart bulunmuyor. Ödeme sırasında "Bu kartı kaydet" kutusunu işaretleyerek veya buradan kart ekleyebilirsiniz.</div>`;
                    return;
                }
                const ikon = m => ({ Visa: "fa-cc-visa text-info", Mastercard: "fa-cc-mastercard text-warning", Amex: "fa-cc-amex text-primary" }[m] || "fa-credit-card text-secondary");
                kutu.innerHTML = kartlar.map(k => `
                    <div class="card bg-black border-secondary mb-2">
                        <div class="card-body d-flex justify-content-between align-items-center p-3">
                            <div class="d-flex align-items-center">
                                <i class="${ikon(k.marka).startsWith("fa-credit") ? "fa-solid" : "fa-brands"} ${ikon(k.marka)} fs-2 me-3"></i>
                                <div>
                                    <div class="text-white fw-bold">${DC.esc(k.kart_adi || k.marka)} ${k.maskeli}</div>
                                    <div class="text-secondary small">Son Kullanma: ${k.son_kullanma}</div>
                                </div>
                            </div>
                            <button type="button" class="btn btn-sm btn-outline-danger" onclick="DC.account.kartSil(${k.id})" aria-label="Kartı sil"><i class="fa-solid fa-trash"></i></button>
                        </div>
                    </div>`).join("");
            } catch (e) {
                kutu.innerHTML = `<div class="text-danger small">${DC.esc(e.message)}</div>`;
            }
        },

        async kartSil(id) {
            if (!(await DC.onayla("Bu kartı silmek istediğinize emin misiniz?", "Sil"))) return;
            try {
                await DC.api(`/kartlar/${id}/`, { method: "DELETE" });
                DC.toast("Kart silindi.");
                account.kartlariYukle();
            } catch (e) { DC.toast(e.message, "err"); }
        },

        toggleCardForm() {
            const f = document.getElementById("add-card-form-container");
            f.style.display = f.style.display === "none" ? "" : "none";
        },

        async saveNewCard() {
            const kutu = document.getElementById("add-card-form-container");
            const hata = document.getElementById("addCardError");
            DC.formHataTemizle(kutu);
            hata.textContent = "";
            const btn = kutu.querySelector(".btn-success");
            DC.butonYukleniyor(btn, true, "Kaydediliyor...");
            try {
                const tok = await DC.kartTokenAl("add");
                await DC.api("/kartlar/", { method: "POST", body: { kart_token: tok.kart_token, kart_adi: document.getElementById("addName").value } });
                kutu.querySelectorAll("input").forEach(i => (i.value = ""));
                account.toggleCardForm();
                DC.toast("Yeni kart başarıyla eklendi!");
                account.kartlariYukle();
            } catch (e) {
                DC.formHataGoster(kutu, e);
                hata.textContent = e.message;
            } finally {
                DC.butonYukleniyor(btn, false);
            }
        },

        baglan() {
            const kartKutu = document.querySelector("#add-card-form-container .dc-card-fields");
            kartKutu.innerHTML = DC.kartAlanlari("add").replace("Kart Üzerindeki Ad Soyad", "Kart Adı (örn: Maaş Kartım)");
            DC.kartBicimle("add");

            document.getElementById("updateProfileForm").addEventListener("submit", async e => {
                e.preventDefault();
                const f = e.target, btn = f.querySelector("[type=submit]");
                const veri = DC.formVeri(f);
                delete veri.email;
                const secili = f.querySelector('input[name="avatar"]:checked');
                if (secili) veri.avatar = secili.value;
                DC.butonYukleniyor(btn, true);
                try {
                    const r = await DC.api("/auth/profil/", { method: "PATCH", body: veri });
                    DC.state.user = r.kullanici;
                    account.profilKarti();
                    DC.auth.renderNavbar();
                    DC.formHataTemizle(f);
                    DC.toast("Profil bilgileri güncellendi!");
                } catch (err) { DC.formHataGoster(f, err); }
                finally { DC.butonYukleniyor(btn, false); }
            });

            document.getElementById("passwordForm").addEventListener("submit", async e => {
                e.preventDefault();
                const f = e.target, btn = f.querySelector("[type=submit]");
                DC.butonYukleniyor(btn, true);
                try {
                    const r = await DC.api("/auth/sifre-degistir/", { method: "POST", body: DC.formVeri(f) });
                    f.reset();
                    DC.formHataTemizle(f);
                    DC.toast(r.mesaj);
                    DC.notif.yukle();
                } catch (err) { DC.formHataGoster(f, err); }
                finally { DC.butonYukleniyor(btn, false); }
            });

            // ---- İki adımlı doğrulama: kapalıyken "Aç" (şifre → e-posta kodu), açıkken "Kapat" (şifre)
            const faForm = document.getElementById("twoFaForm");
            const kodForm = document.getElementById("twoFaKodForm");
            faForm.addEventListener("submit", async e => {
                e.preventDefault();
                const btn = document.getElementById("twoFaBtn");
                const ac = !DC.state.user.iki_fa_aktif;
                DC.formHataTemizle(faForm);
                if (!faForm.sifre.value) { DC.formHataGoster(faForm, { message: "Onay için şifrenizi girin.", alanlar: { sifre: "Şifrenizi girin." } }); return; }
                DC.butonYukleniyor(btn, true, ac ? "Kod gönderiliyor..." : "Kapatılıyor...");
                try {
                    const r = await DC.api("/auth/2fa-ayar/", { method: "POST", body: { aktif: ac, sifre: faForm.sifre.value } });
                    if (r.kod_gonderildi) {
                        bekleyenSifre = faForm.sifre.value;
                        faForm.style.display = "none";
                        kodForm.style.display = "";
                        kodForm.reset();
                        DC.formHataTemizle(kodForm);
                        document.getElementById("twoFaKodBilgi").innerHTML = `<i class="fa-solid fa-envelope me-1"></i>${DC.esc(r.mesaj)} Kod birkaç dakika geçerlidir.`;
                        setTimeout(() => kodForm.kod.focus(), 50);
                    } else {
                        account._ikiFaTamam(r);
                    }
                } catch (err) { DC.formHataGoster(faForm, err); }
                finally { DC.butonYukleniyor(btn, false); }
            });
            kodForm.kod.addEventListener("input", () => {
                kodForm.kod.value = kodForm.kod.value.replace(/\D/g, "").slice(0, 6);
                if (kodForm.kod.value.length === 6) kodForm.requestSubmit();
            });
            kodForm.addEventListener("submit", async e => {
                e.preventDefault();
                const btn = kodForm.querySelector("[type=submit]");
                DC.formHataTemizle(kodForm);
                if (kodForm.kod.value.length !== 6) { DC.formHataGoster(kodForm, { message: "6 haneli kodu girin." }); return; }
                DC.butonYukleniyor(btn, true, "Doğrulanıyor...");
                try {
                    const r = await DC.api("/auth/2fa-ayar/", { method: "POST", body: { aktif: true, kod: kodForm.kod.value } });
                    account._ikiFaTamam(r);
                } catch (err) { DC.formHataGoster(kodForm, err); kodForm.kod.select(); }
                finally { DC.butonYukleniyor(btn, false); }
            });
            document.getElementById("twoFaVazgec").addEventListener("click", () => { bekleyenSifre = ""; account.ikiFaCiz(); });
            document.getElementById("twoFaTekrar").addEventListener("click", async () => {
                if (!bekleyenSifre) { account.ikiFaCiz(); return; }
                try {
                    const r = await DC.api("/auth/2fa-ayar/", { method: "POST", body: { aktif: true, sifre: bekleyenSifre } });
                    DC.toast(r.mesaj || "Yeni kod gönderildi.", "info");
                } catch (err) { DC.formHataGoster(kodForm, err); }
            });
        },
    };

    let bekleyenSifre = "";   // kod adımında "tekrar gönder" için (sadece bellekte, sayfada saklanmaz)

    /** 2FA kutusunu kullanıcının güncel durumuna göre çizer */
    account.ikiFaCiz = function () {
        account.profilKarti();
        const acik = !!(DC.state.user && DC.state.user.iki_fa_aktif);
        const faForm = document.getElementById("twoFaForm");
        const kodForm = document.getElementById("twoFaKodForm");
        faForm.style.display = "";
        kodForm.style.display = "none";
        faForm.reset();
        DC.formHataTemizle(faForm);
        const rozet = document.getElementById("twoFaDurum");
        rozet.className = `badge ${acik ? "bg-success" : "bg-secondary"}`;
        rozet.textContent = acik ? "Açık" : "Kapalı";
        document.getElementById("twoFaIkon").className = `iki-fa-ikon ${acik ? "acik" : ""}`;
        document.getElementById("twoFaAciklama").textContent = acik
            ? `Her girişte ${DC.state.user.email} adresine 6 haneli bir kod gönderiyoruz. Hesabınız şifreniz çalınsa bile korunur.`
            : "Açarsanız giriş yaparken şifrenize ek olarak e-postanıza gelen kodu da girersiniz. Hesabınızı çok daha güvenli yapar.";
        const btn = document.getElementById("twoFaBtn");
        btn.className = `btn ${acik ? "btn-outline-danger" : "btn-purple"}`;
        btn.innerHTML = acik ? `<i class="fa-solid fa-lock-open me-1"></i>2FA'yı Kapat` : `<i class="fa-solid fa-shield-halved me-1"></i>2FA'yı Aç`;
        btn.dataset.eski = btn.innerHTML;
    };

    account._ikiFaTamam = function (r) {
        bekleyenSifre = "";
        DC.state.user.iki_fa_aktif = r.iki_fa_aktif;
        account.ikiFaCiz();
        DC.toast(r.mesaj || (r.iki_fa_aktif ? "İki adımlı doğrulama açıldı." : "İki adımlı doğrulama kapatıldı."));
        DC.notif.yukle();
    };

    DC.account = account;
})(window.DC);
