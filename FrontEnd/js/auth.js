/* =====================================================================
   Üyelik: navbar durumu, giriş, üye olma, 2FA / e-posta doğrulama kodu,
   şifremi unuttum, çıkış. Oturum Django session çerezindedir;
   tarayıcıda kullanıcı bilgisi SAKLANMAZ.
   ===================================================================== */
(function (DC) {
    "use strict";

    let kodModu = null;            // "kayit" (e-posta doğrulama) | "giris" (2FA)
    let giristenSonra = null;      // girişten sonra çalışacak fonksiyon (ör. bilet almaya devam)
    let sifirlamaBilgisi = null;   // {uid, token}
    let donulecek = "home";        // giriş/kayıt sayfasından sonra dönülecek bölüm
    let uyelikUyarisi = "";        // misafir bir filme tıkladıysa giriş/kayıt sayfasında gösterilen uyarı
    const UYELIK_MESAJI = "Kayıt olmadan işlem gerçekleştiremezsiniz.";

    const auth = {
        /** Sayfa açılınca ve her önemli işlemden sonra çağrılır. */
        async yenile() {
            try {
                const { kullanici } = await DC.api("/auth/ben/");
                DC.state.user = kullanici;
            } catch (e) {
                DC.state.user = null;
            }
            auth.renderNavbar();
            return DC.state.user;
        },

        renderNavbar() {
            const u = DC.state.user;
            const kutu = document.getElementById("auth-buttons-container");
            document.getElementById("nav-admin-item").style.display = u && u.admin ? "" : "none";
            if ((!u || !u.admin) && DC.state.view === "dogrulama") DC.go("home");
            // Yapay zekâ asistanı (Yardım ve Destek) sadece giriş yapmış üyelere görünür
            document.getElementById("nav-help-item").style.display = u ? "" : "none";
            if (!u && DC.state.view === "help") DC.go("home");
            document.querySelectorAll(".js-ticket-count").forEach(el => {
                const n = u ? u.aktif_bilet_sayisi : 0;
                el.textContent = n;
                el.style.display = n > 0 ? "" : "none";
            });
            DC.notif && DC.notif.rozet(u ? u.okunmamis_bildirim : 0);
            requestAnimationFrame(() => DC.navSigdir && DC.navSigdir());

            if (u) {
                const ilkAd = DC.esc((u.ad_soyad || u.kullanici_adi).split(" ")[0]);
                kutu.innerHTML = `
                    <div class="dropdown">
                        <button class="dc-pill dc-user-btn dropdown-toggle" type="button" data-bs-toggle="dropdown" aria-expanded="false">
                            <img src="${DC.avatar(u.avatar)}" alt=""><span class="dc-user-ad">${ilkAd}</span>
                        </button>
                        <ul class="dropdown-menu dropdown-menu-end dc-user-menu shadow">
                            <li><span class="dropdown-item-text small text-secondary">${DC.esc(u.email)}</span></li>
                            <li><hr class="dropdown-divider border-secondary"></li>
                            <li><a class="dropdown-item cursor-pointer" onclick="DC.go('tickets')"><i class="fa-solid fa-ticket me-2"></i>Biletlerim</a></li>
                            <li><a class="dropdown-item cursor-pointer dc-bakiye-oge" onclick="DC.bakiye.ac()"><span><i class="fa-solid fa-wallet me-2"></i>Site Bakiyem</span><strong class="dc-bakiye-tutar">${DC.tl(u.bakiye || 0)}</strong></a></li>
                            <li><a class="dropdown-item cursor-pointer" onclick="DC.go('account')"><i class="fa-solid fa-gear me-2"></i>Hesap Ayarları</a></li>
                            ${u.admin ? `<li><a class="dropdown-item cursor-pointer text-warning" onclick="DC.go('admin')"><i class="fa-solid fa-screwdriver-wrench me-2"></i>Admin Paneli</a></li>
                            <li><a class="dropdown-item cursor-pointer" onclick="DC.go('dogrulama')"><i class="fa-solid fa-qrcode me-2"></i>Bilet Doğrulama</a></li>` : ""}
                            <li><hr class="dropdown-divider border-secondary"></li>
                            <li><a class="dropdown-item text-danger cursor-pointer" onclick="DC.auth.cikis()"><i class="fa-solid fa-right-from-bracket me-2"></i>Çıkış Yap</a></li>
                        </ul>
                    </div>`;
            } else {
                kutu.innerHTML = `
                    <button class="dc-pill" onclick="DC.auth.girisAc()">Giriş Yap</button>
                    <button class="dc-pill" onclick="DC.auth.kayitAc()">Üye Ol</button>`;
            }
            document.querySelectorAll(".js-guest-only").forEach(el => el.style.display = u ? "none" : "");
        },

        /** Giriş sayfasını açar; giriş başarılı olunca `sonra` çalışır. */
        girisAc(sonra, ipucu) {
            if (typeof sonra === "function") { giristenSonra = sonra; uyelikUyarisi = ""; }
            auth._donusAyarla();
            auth._uyariGoster(".js-login-hint", ipucu || uyelikUyarisi);
            DC.go("login");
        },

        /** Üye ol sayfasını açar. */
        kayitAc() {
            auth._donusAyarla();
            auth._uyariGoster(".js-register-hint", uyelikUyarisi);
            DC.go("register");
        },

        /**
         * Misafir bir filme tıkladığında: kayıt sayfasına yönlendirir ve
         * "Kayıt olmadan işlem gerçekleştiremezsiniz." uyarısını gösterir.
         * Üye olduktan veya giriş yaptıktan sonra `sonra` çalışır (tıkladığı filme döner).
         */
        uyelikGerekli(sonra, filmAdi) {
            if (DC.state.user) { sonra(); return true; }
            giristenSonra = typeof sonra === "function" ? sonra : null;
            uyelikUyarisi = UYELIK_MESAJI + (filmAdi
                ? ` “${filmAdi}” filmini incelemek ve bilet almak için üye olun; hesabınız varsa giriş yapın.`
                : " Üye olun; hesabınız varsa giriş yapın.");
            auth.kayitAc();
            return false;
        },

        _uyariGoster(secici, metin) {
            const el = document.querySelector(secici);
            if (!el) return;
            el.style.display = metin ? "" : "none";
            el.classList.toggle("auth-uyari", !!metin && metin.startsWith(UYELIK_MESAJI));
            el.innerHTML = metin
                ? `<i class="fa-solid fa-triangle-exclamation me-2"></i><strong>${DC.esc(metin.split(". ")[0])}.</strong>${metin.includes(". ") ? " " + DC.esc(metin.split(". ").slice(1).join(". ")) : ""}`
                : "";
        },

        _donusAyarla() {
            const v = DC.state.view;
            if (v && v !== "login" && v !== "register") donulecek = v;
        },

        /** "Filmlere dön": bekleyen işlemi iptal edip geldiği sayfaya döner. */
        vazgec() {
            giristenSonra = null;
            uyelikUyarisi = "";
            DC.go(donulecek === "account" || donulecek === "admin" ? "home" : donulecek);
        },

        /** Başka bir bölüme geçilince (giriş yapılmadan) bekleyen işlem unutulur. */
        _bekleyeniUnut() { giristenSonra = null; uyelikUyarisi = ""; },

        /** Giriş gerektiren işlemler için: giriş yoksa pencere açar, sonra devam eder. */
        gerekli(sonra, ipucu) {
            if (DC.state.user) { sonra(); return true; }
            auth.girisAc(sonra, ipucu || "Bu işlem için giriş yapmalısınız.");
            return false;
        },

        /** Giriş/kayıt sayfası açılınca: arka plan afişlerini tazele, formu temizle. */
        sayfaAcildi(bolum) {
            const f = document.getElementById(bolum === "login" ? "loginForm" : "registerForm");
            DC.formHataTemizle(f);
            DC.afisDuvari.yukle();
            setTimeout(() => { const ilk = f.querySelector("input"); if (ilk && window.innerWidth > 768) ilk.focus(); }, 80);
        },

        switchModal(kapat, ac) {
            const el = document.getElementById(kapat);
            el.addEventListener("hidden.bs.modal", () => DC.modal(ac).show(), { once: true });
            DC.modal(kapat).hide();
        },

        async _girisTamam(kullanici) {
            DC.state.user = kullanici;
            auth.renderNavbar();
            DC.notif.yukle();
            DC.toast(`Hoş geldin, ${(kullanici.ad_soyad || "").split(" ")[0]}!`);
            const devam = giristenSonra;
            giristenSonra = null;
            uyelikUyarisi = "";
            // Giriş/kayıt sayfasından geldiği yere dön
            if (DC.state.view === "login" || DC.state.view === "register") DC.go(donulecek, true, true);
            else if (DC.state.view === "tickets") DC.tickets.yukle();
            if (DC.state.view === "help") DC.help.formuGuncelle();
            if (devam) setTimeout(devam, 350);
        },

        _kodAc(mod, email, mesaj, uyari) {
            kodModu = mod;
            document.getElementById("codeModalTitle").textContent = mod === "kayit" ? "E-posta Doğrulama" : "2 Aşamalı Doğrulama";
            document.getElementById("codeModalText").innerHTML =
                `${DC.esc(mesaj || "E-postanıza 6 haneli bir kod gönderdik.")}<br><strong>${DC.esc(email || "")}</strong><br><span class="small">Kod 5 dakika geçerlidir.</span>`;
            const f = document.getElementById("codeForm");
            f.reset();
            DC.formHataTemizle(f);
            // E-posta gönderilemediyse kullanıcıyı uyar (kod yine "tekrar gönder" ile istenebilir)
            if (uyari) f.querySelector(".dc-form-error").textContent = uyari;
            DC.modal("codeModal").show();
            setTimeout(() => f.kod.focus(), 400);
        },

        async resendCode() {
            const btn = document.getElementById("resendCodeBtn");
            btn.disabled = true;
            try {
                await DC.api("/auth/kod-tekrar/", { method: "POST" });
                DC.formHataTemizle(document.getElementById("codeForm"));
                DC.toast("Yeni kod e-posta adresinize gönderildi.", "info");
            } catch (e) {
                DC.formHataGoster(document.getElementById("codeForm"), e);
            }
            setTimeout(() => (btn.disabled = false), 15000);
        },

        async cikis() {
            try { await DC.api("/auth/cikis/", { method: "POST" }); } catch (e) { /* yine de çık */ }
            DC.state.user = null;
            auth.renderNavbar();
            DC.notif.yukle();
            DC.toast("Çıkış yapıldı.", "info");
            DC.go("home");
        },

        openForgot() {
            DC.modal("forgotModal").show();
        },

        /** E-postadaki sıfırlama bağlantısı: /?sifre_sifirla=<uid>&token=<token> */
        sifirlamaKontrol() {
            const p = new URLSearchParams(location.search);
            if (p.get("sifre_sifirla") && p.get("token")) {
                sifirlamaBilgisi = { uid: p.get("sifre_sifirla"), token: p.get("token") };
                history.replaceState(null, "", location.pathname);
                DC.modal("resetModal").show();
            }
        },

        baglan() {
            // ---- Giriş
            document.getElementById("loginForm").addEventListener("submit", async e => {
                e.preventDefault();
                const f = e.target, btn = f.querySelector("[type=submit]");
                DC.formHataTemizle(f);
                const veri = DC.formVeri(f);
                if (!veri.kimlik || !veri.sifre) {
                    DC.formHataGoster(f, { message: "E-posta/kullanıcı adı ve şifre zorunlu." });
                    return;
                }
                DC.butonYukleniyor(btn, true, "Giriş yapılıyor...");
                try {
                    const r = await DC.api("/auth/giris/", { method: "POST", body: veri });
                    f.reset();
                    if (r.iki_fa_gerekli) auth._kodAc("giris", r.email, r.mesaj, r.uyari);
                    else if (r.dogrulama_gerekli) auth._kodAc("kayit", r.email, r.mesaj, r.uyari);
                    else await auth._girisTamam(r.kullanici);
                } catch (err) {
                    DC.formHataGoster(f, err);
                } finally {
                    DC.butonYukleniyor(btn, false);
                }
            });

            // ---- Üye ol
            document.getElementById("registerForm").addEventListener("submit", async e => {
                e.preventDefault();
                const f = e.target, btn = f.querySelector("[type=submit]");
                const veri = DC.formVeri(f);
                DC.formHataTemizle(f);
                if (veri.sifre !== veri.sifre_tekrar) {
                    DC.formHataGoster(f, { message: "Şifreler eşleşmiyor.", alanlar: { sifre_tekrar: "Şifreler eşleşmiyor." } });
                    return;
                }
                DC.butonYukleniyor(btn, true, "Hesap oluşturuluyor...");
                try {
                    const r = await DC.api("/auth/kayit/", { method: "POST", body: veri });
                    f.reset();
                    auth._kodAc("kayit", r.email, r.mesaj, r.uyari);
                } catch (err) {
                    DC.formHataGoster(f, err);
                } finally {
                    DC.butonYukleniyor(btn, false);
                }
            });

            // ---- Kod (2FA / e-posta doğrulama)
            const kodInput = document.querySelector("#codeForm [name=kod]");
            kodInput.addEventListener("input", () => {
                kodInput.value = kodInput.value.replace(/\D/g, "").substring(0, 6);
                if (kodInput.value.length === 6) document.querySelector("#codeForm [type=submit]").click();
            });
            document.getElementById("codeForm").addEventListener("submit", async e => {
                e.preventDefault();
                const f = e.target, btn = f.querySelector("[type=submit]");
                const kod = f.kod.value;
                if (kod.length !== 6) { DC.formHataGoster(f, { message: "6 haneli kodu girin." }); return; }
                DC.butonYukleniyor(btn, true, "Doğrulanıyor...");
                try {
                    const yol = kodModu === "kayit" ? "/auth/dogrula/" : "/auth/2fa/";
                    const r = await DC.api(yol, { method: "POST", body: { kod } });
                    DC.modal("codeModal").hide();
                    await auth._girisTamam(r.kullanici);
                } catch (err) {
                    DC.formHataGoster(f, err);
                    f.kod.select();
                } finally {
                    DC.butonYukleniyor(btn, false);
                }
            });

            // ---- Şifremi unuttum
            document.getElementById("forgotForm").addEventListener("submit", async e => {
                e.preventDefault();
                const f = e.target, btn = f.querySelector("[type=submit]");
                DC.butonYukleniyor(btn, true);
                try {
                    const r = await DC.api("/auth/sifre-sifirla/", { method: "POST", body: DC.formVeri(f) });
                    DC.modal("forgotModal").hide();
                    f.reset();
                    DC.toast(r.mesaj, "info");
                } catch (err) {
                    DC.formHataGoster(f, err);
                } finally {
                    DC.butonYukleniyor(btn, false);
                }
            });

            // ---- Yeni şifre
            document.getElementById("resetForm").addEventListener("submit", async e => {
                e.preventDefault();
                const f = e.target, btn = f.querySelector("[type=submit]");
                DC.butonYukleniyor(btn, true);
                try {
                    const r = await DC.api("/auth/sifre-sifirla/onay/", { method: "POST", body: { ...DC.formVeri(f), ...sifirlamaBilgisi } });
                    DC.modal("resetModal").hide();
                    f.reset();
                    DC.toast(r.mesaj);
                    auth.girisAc();
                } catch (err) {
                    DC.formHataGoster(f, err);
                } finally {
                    DC.butonYukleniyor(btn, false);
                }
            });
        },
    };

    DC.auth = auth;
})(window.DC);
