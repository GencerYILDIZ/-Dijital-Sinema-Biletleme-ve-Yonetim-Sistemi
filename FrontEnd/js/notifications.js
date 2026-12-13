/* =====================================================================
   Bildirimler: zil, okunmamış rozeti, panel, tekli ve toplu silme.
   Giriş yapılmışsa 30 sn'de bir yenilenir; yeni bildirim gelince zil çalar.
   ===================================================================== */
(function (DC) {
    "use strict";

    let liste = [];
    let sonOkunmamis = 0;
    let zamanlayici = null;

    const ikonlar = {
        bilet: "fa-ticket text-success",
        iptal: "fa-ban text-danger",
        destek: "fa-headset text-info",
        sistem: "fa-circle-info text-purple",
    };

    const notif = {
        rozet(n) {
            document.querySelectorAll(".js-notif-badge").forEach(b => {
                b.textContent = n > 9 ? "9+" : n;
                b.style.display = n > 0 ? "flex" : "none";
            });
            if (n > sonOkunmamis && sonOkunmamis !== null && DC.state.user) {
                document.querySelectorAll(".dc-bell").forEach(b => {
                    b.classList.remove("ring"); void b.offsetWidth; b.classList.add("ring");
                });
            }
            sonOkunmamis = n;
        },

        async yukle() {
            clearInterval(zamanlayici);
            if (!DC.state.user) {
                liste = [];
                notif.rozet(0);
                notif.ciz();
                return;
            }
            try {
                const r = await DC.api("/bildirimler/");
                liste = r.bildirimler;
                notif.rozet(r.okunmamis);
                notif.ciz();
            } catch (e) { /* sessiz */ }
            zamanlayici = setInterval(notif.yokla, 30000);
        },

        async yokla() {
            if (!DC.state.user || document.hidden) return;
            try {
                const onceki = sonOkunmamis;
                const r = await DC.api("/bildirimler/");
                liste = r.bildirimler;
                notif.rozet(r.okunmamis);
                notif.ciz();
                if (r.okunmamis > onceki) DC.sesCal();
            } catch (e) { /* sessiz */ }
        },

        ciz() {
            const kutu = document.getElementById("notifList");
            const alt = document.getElementById("notifFooter");
            if (!DC.state.user) {
                kutu.innerHTML = `<div class="text-center py-4 small">
                    <div class="text-danger mb-2">Bildirimleri görmek için giriş yapmalısınız.</div>
                    <button class="btn btn-sm btn-purple" onclick="DC.notif.close();DC.auth.girisAc()">Giriş Yap</button></div>`;
                alt.style.display = "none";
                return;
            }
            if (!liste.length) {
                kutu.innerHTML = `<div class="text-center text-secondary py-4 small"><i class="fa-regular fa-bell-slash fs-3 d-block mb-2"></i>Yeni bildirim bulunmuyor</div>`;
                alt.style.display = "none";
                return;
            }
            alt.style.display = "";
            kutu.innerHTML = liste.map(b => `
                <div class="dc-notif-item ${b.okundu ? "" : "unread"} ${b.hedef ? "tiklanir" : ""}" ${b.hedef ? `onclick="DC.notif.git('${DC.esc(b.hedef)}')" title="Görüntülemek için tıklayın"` : ""}>
                    <i class="fa-solid ${ikonlar[b.tur] || ikonlar.sistem} mt-1"></i>
                    <div class="flex-grow-1">
                        <div class="t">${DC.esc(b.baslik)}</div>
                        <div class="m">${DC.esc(b.metin)}</div>
                        <div class="d">${DC.goreceZaman(b.tarih)}${b.hedef && b.hedef.startsWith("destek:") ? ` · <span class="text-purple">Talebi aç <i class="fa-solid fa-arrow-right"></i></span>` : ""}</div>
                    </div>
                    <i class="fa-solid fa-xmark text-danger cursor-pointer" title="Bildirimi sil" onclick="DC.notif.sil(${b.id}, event)"></i>
                </div>`).join("");
        },

        /** Bildirime tıklanınca ilgili yere git: "destek:12" → talep sohbeti, "biletlerim" → Biletlerim */
        git(hedef) {
            notif.close();
            if (hedef.startsWith("destek:")) {
                const id = parseInt(hedef.split(":")[1], 10);
                DC.go("help");
                if (id) DC.help.talepAc(id);
            } else if (hedef === "biletlerim") {
                DC.go("tickets");
            }
        },

        toggle(e) {
            e && e.stopPropagation();
            const p = document.getElementById("notifPanel");
            if (p.style.display === "none") notif.ac(); else notif.close();
        },

        async ac() {
            document.getElementById("notifPanel").style.display = "";
            notif.ciz();
            if (DC.state.user && sonOkunmamis > 0) {
                try {
                    const r = await DC.api("/bildirimler/okundu/", { method: "POST", body: {} });
                    notif.rozet(r.okunmamis);
                    if (DC.state.user) DC.state.user.okunmamis_bildirim = r.okunmamis;
                } catch (e) { /* sessiz */ }
            }
        },

        close() {
            document.getElementById("notifPanel").style.display = "none";
            liste.forEach(b => (b.okundu = true));
        },

        async sil(id, e) {
            e.stopPropagation();
            try {
                await DC.api(`/bildirimler/${id}/`, { method: "DELETE" });
                liste = liste.filter(b => b.id !== id);
                notif.ciz();
            } catch (err) { DC.toast(err.message, "err"); }
        },

        async clearAll() {
            try {
                await DC.api("/bildirimler/", { method: "DELETE" });
                liste = [];
                notif.rozet(0);
                notif.ciz();
            } catch (err) { DC.toast(err.message, "err"); }
        },

        baglan() {
            document.addEventListener("click", e => {
                const p = document.getElementById("notifPanel");
                if (p.style.display !== "none" && !p.contains(e.target) && !e.target.closest(".dc-bell")) notif.close();
            });
        },
    };

    DC.notif = notif;
})(window.DC);
