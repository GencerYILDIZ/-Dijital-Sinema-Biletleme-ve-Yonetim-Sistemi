/* =====================================================================
   Giriş / Üye Ol sayfalarının arka planı: admin panelinden eklenen
   filmlerin afişleri yavaşça kayan sütunlar halinde gösterilir.
   Liste her açılışta sunucudan yeniden alınır; admin panelinden film
   eklenince, afiş değişince veya film arşive alınınca kendiliğinden
   güncellenir (Arşiv'deki filmler görünmez).
   ===================================================================== */
(function (DC) {
    "use strict";

    let sonImza = "";   // aynı liste için duvarı yeniden çizmemek

    function sutunSayisi() {
        const w = window.innerWidth;
        return w < 576 ? 3 : w < 992 ? 4 : w < 1400 ? 6 : 7;
    }

    function ciz(filmler) {
        const kutular = document.querySelectorAll(".auth-afis-duvar");
        if (!filmler.length) { kutular.forEach(k => (k.innerHTML = "")); return; }

        const n = sutunSayisi();
        // Her sütunda ekranı dolduracak kadar afiş olsun (en az 6)
        const sutunlar = [];
        for (let i = 0; i < n; i++) {
            const liste = [];
            let j = i;   // her sütun farklı filmden başlasın
            while (liste.length < Math.max(6, filmler.length)) liste.push(filmler[j++ % filmler.length]);
            sutunlar.push(liste);
        }
        const html = sutunlar.map((liste, i) => {
            const afisler = liste.map(f => DC.afisHtml(f, "auth-afis")).join("");
            const sure = 40 + (i % 3) * 8;                       // sütunlar farklı hızda (sn)
            return `<div class="auth-sutun ${i % 2 ? "ters" : ""}" style="--sure:${sure}s">
                        <div class="auth-serit">${afisler}${afisler}</div>
                    </div>`;
        }).join("");
        kutular.forEach(k => (k.innerHTML = html));
    }

    DC.afisDuvari = {
        async yukle() {
            try {
                const r = await DC.api(`/filmler/?limit=100&_=${Date.now()}`, { sessiz: true });
                const filmler = r.filmler.filter(f => f.afis);   // afişi olanlar
                const imza = sutunSayisi() + "|" + filmler.map(f => f.id + f.afis).join(",");
                if (imza === sonImza) return;
                sonImza = imza;
                ciz(filmler);
            } catch (e) { /* arka plan süs; hata olursa sadece degrade kalır */ }
        },
        /** Admin panelinde film değişince bir sonraki açılışta yeniden çizilsin */
        sifirla() { sonImza = ""; },
    };

    let zaman;
    window.addEventListener("resize", () => {
        clearTimeout(zaman);
        zaman = setTimeout(() => {
            if (DC.state.view === "login" || DC.state.view === "register") DC.afisDuvari.yukle();
        }, 300);
    });
})(window.DC);
