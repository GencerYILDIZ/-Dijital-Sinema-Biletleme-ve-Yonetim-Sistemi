/* =====================================================================
   Başlangıç ve bölüm geçişleri (örnekteki switchView). Sayfa hiç yenilenmez;
   adres çubuğunda #biletlerim gibi bir iz tutulur ki geri tuşu çalışsın.
   ===================================================================== */
(function (DC) {
    "use strict";

    const BOLUMLER = ["home", "tickets", "recommend", "help", "admin", "dogrulama", "account", "login", "register"];
    const HASH = { home: "", tickets: "biletlerim", recommend: "film-oner", help: "yardim", admin: "admin", dogrulama: "bilet-dogrulama", account: "hesap", login: "giris", register: "kayit" };
    const TERS = Object.fromEntries(Object.entries(HASH).map(([k, v]) => [v, k]));

    DC.go = function (bolum, gecmiseEkle = true, girisSonrasi = false) {
        if (!BOLUMLER.includes(bolum)) bolum = "home";
        const authSayfasi = bolum === "login" || bolum === "register";
        // Zaten giriş yapmış kullanıcı giriş/kayıt sayfasını görmez
        if (authSayfasi && DC.state.user) bolum = "home";
        // Giriş yapmadan başka bölüme geçilirse bekleyen "girişten sonra" işlemi unutulur
        if (!authSayfasi && !girisSonrasi && DC.auth) DC.auth._bekleyeniUnut();
        // Giriş gerektiren bölümler
        if ((bolum === "account" || bolum === "admin" || bolum === "dogrulama" || bolum === "help") && !DC.state.user) {
            DC.auth.girisAc(() => DC.go(bolum), bolum === "help"
                ? "Yapay zekâ asistanını kullanmak için giriş yapmalısınız."
                : "Bu sayfayı görmek için giriş yapmalısınız.");
            return;
        }
        if ((bolum === "admin" || bolum === "dogrulama") && !DC.state.user.admin) bolum = "home";

        BOLUMLER.forEach(b => (document.getElementById(b + "-view").style.display = b === bolum ? "" : "none"));
        document.body.classList.toggle("auth-modu", bolum === "login" || bolum === "register");
        document.querySelectorAll(".dc-nav-links .nav-link").forEach(l => l.classList.remove("active-nav"));
        const link = document.getElementById(bolum === "admin" || bolum === "dogrulama" ? "nav-yonetim" : "nav-" + bolum);
        if (link) link.classList.add("active-nav");
        DC.state.view = bolum;

        // Mobil menüyü kapat
        const menu = document.getElementById("dcNav");
        if (menu.classList.contains("show")) bootstrap.Collapse.getOrCreateInstance(menu).hide();
        DC.notif.close();

        if (DC.heroSahne) try { DC.heroSahne.durumGuncelle(); } catch (e) { /* yok say */ }
        if (bolum === "tickets") DC.tickets.yukle();
        if (bolum === "recommend") DC.rec.start();
        if (bolum === "help") DC.help.ac();
        if (bolum === "admin") DC.admin.yukle();
        if (bolum === "dogrulama") DC.dogrulama.ac(); else DC.dogrulama.kapatTumu();
        if (bolum === "account") DC.account.ac();
        if (bolum === "login" || bolum === "register") DC.auth.sayfaAcildi(bolum);

        if (gecmiseEkle) {
            const h = HASH[bolum];
            history.pushState({ bolum }, "", h ? "#" + h : location.pathname + location.search);
        }
        window.scrollTo(0, 0);
    };

    /**
     * Navbar her genişlikte tek satıra sığsın: yazı boyutu CSS'te ekrana göre küçülür.
     * Yine de taşarsa (uzun ad, İngilizce, büyük yazı tipi) adım adım sıkıştırılır:
     * 1) menü ikonları gizlenir, 2) kullanıcı adı gizlenir (sadece avatar), 3) yazılar biraz daha küçülür.
     * 1200 px altında zaten hamburger menü kullanılır.
     */
    const SIKIS = ["nav-sikis-1", "nav-sikis-2", "nav-sikis-3"];
    DC.navSigdir = function () {
        const nav = document.querySelector(".dc-navbar");
        const ic = document.querySelector(".dc-nav-inner");
        if (!nav || !ic) return;
        nav.classList.remove(...SIKIS);
        if (window.innerWidth < 1200) return;
        const tasiyor = () => ic.scrollWidth > ic.clientWidth + 1;
        for (const s of SIKIS) {
            if (!tasiyor()) break;
            nav.classList.add(s);
        }
    };
    let sigdirZaman = null;
    window.addEventListener("resize", () => { clearTimeout(sigdirZaman); sigdirZaman = setTimeout(DC.navSigdir, 120); });
    if (document.fonts && document.fonts.ready) document.fonts.ready.then(() => DC.navSigdir());

    window.addEventListener("popstate", () => {
        if (DC.kiosk && DC.kiosk.acik) return;     // kiosk ekranında geri tuşu çalışmaz
        DC.go(TERS[location.hash.slice(1)] || "home", false);
    });

    document.addEventListener("DOMContentLoaded", async () => {
        document.getElementById("yil").textContent = new Date().getFullYear();
        // Kiosk olarak açılmış cihaz: sitenin geri kalanı hiç yüklenmez, sadece doğrulama ekranı çalışır
        const kurulum = location.hash.match(/^#kiosk-kur=([\w-]{20,100})$/);
        if (kurulum) { DC.kiosk.kurulumdanBaslat(kurulum[1]); return; }
        if (DC.kiosk.aktifMi()) { DC.kiosk.baslat(); return; }
        DC.auth.baglan();
        DC.notif.baglan();
        DC.movies.baglan();
        DC.booking.baglan();
        DC.account.baglan();
        DC.help.baglan();
        DC.admin.baglan();
        DC.adminSalon.baglan();
        DC.adminSeans.baglan();
        DC.adminIstatistik.baglan();
        DC.adminKullanici.baglan();
        DC.adminDestek.baglan();
        DC.dogrulama.baglan();

        // Tarayıcılar, kullanıcı sayfaya dokunmadan ses çalmaya izin vermez. İlk tıklamada
        // bildirim sesinin kilidini SESSİZCE açarız (muted) ki sonra gelen bildirimde çalabilsin.
        // (Eskiden burada ses kısılmadan çalınıp durduruluyordu; ilk tıklamada duyuluyordu.)
        document.body.addEventListener("click", () => {
            const a = document.getElementById("notifSound");
            if (!a) return;
            a.muted = true;
            a.play()
                .then(() => { a.pause(); a.currentTime = 0; })
                .catch(() => {})
                .finally(() => { a.muted = false; });
        }, { once: true });

        try { DC.heroSahne.kur(); } catch (e) { /* süs; hata olursa sabit arka plan kalır */ }
        DC.movies.yukle();
        DC.movies.turleriYukle();
        await DC.auth.yenile();
        DC.notif.yukle();
        DC.auth.sifirlamaKontrol();
        const ilk = TERS[location.hash.slice(1)];
        DC.go(ilk || "home", false);
        DC.navSigdir();
    });
})(window.DC);
