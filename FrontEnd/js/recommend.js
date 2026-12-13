/* =====================================================================
   Bana Film Öner: sorular sunucudan gelir, cevaplar kural tabanlı öneri
   motoruna gönderilir. Her sonuçta "Neden önerdik?" ve "Bilet Al" vardır.
   ===================================================================== */
(function (DC) {
    "use strict";

    const IKONLAR = {
        gulmek: "fa-face-laugh-squint", heyecan: "fa-bolt", duygulanmak: "fa-heart", korku: "fa-ghost", dusunmek: "fa-brain",
        yalniz: "fa-user", arkadas: "fa-user-group", sevgili: "fa-heart-circle-check", aile: "fa-children",
        kisa: "fa-hourglass-half", farketmez: "fa-infinity",
        bugun: "fa-calendar-day", haftasonu: "fa-calendar-week", hafta: "fa-calendar",
    };

    let sorular = [];
    let adim = 0;
    let cevaplar = {};

    const rec = {
        async start() {
            adim = 0;
            cevaplar = {};
            document.getElementById("recResults").innerHTML = "";
            document.getElementById("recRestart").style.display = "none";
            if (!sorular.length) {
                try { sorular = (await DC.api("/oneri/")).sorular; }
                catch (e) { document.getElementById("recQuestion").innerHTML = `<div class="text-danger">${DC.esc(e.message)}</div>`; return; }
            }
            rec.ciz();
        },

        ciz() {
            document.getElementById("recSteps").innerHTML = sorular.map((q, i) =>
                `<div class="dc-step ${i === adim ? "active" : i < adim ? "done" : ""}"><span>${i + 1}</span><span class="d-none d-md-inline bg-transparent" style="width:auto;height:auto">${["Mod", "Kiminle", "Süre", "Zaman"][i] || ""}</span></div>`).join("");
            document.getElementById("recBack").style.visibility = adim > 0 ? "visible" : "hidden";
            const q = sorular[adim];
            document.getElementById("recQuestion").innerHTML = `
                <h4 class="text-white mb-4">${DC.esc(q.soru)}</h4>
                <div class="row g-3">
                    ${q.secenekler.map(o => `
                        <div class="col-6 col-md">
                            <button class="rec-option ${cevaplar[q.id] === o.deger ? "selected" : ""}" onclick="DC.rec.sec('${q.id}','${o.deger}')">
                                <i class="fa-solid ${IKONLAR[o.deger] || "fa-circle"}"></i>${DC.esc(o.metin)}
                            </button>
                        </div>`).join("")}
                </div>`;
        },

        sec(soru, deger) {
            cevaplar[soru] = deger;
            if (adim < sorular.length - 1) { adim++; rec.ciz(); }
            else rec.gonder();
        },

        back() { if (adim > 0) { adim--; rec.ciz(); } },

        async gonder() {
            document.getElementById("recSteps").querySelectorAll(".dc-step").forEach(el => { el.classList.remove("active"); el.classList.add("done"); });
            document.getElementById("recQuestion").innerHTML = `<div class="text-center py-3"><div class="spinner-border text-purple"></div><div class="mt-2 text-secondary">Sana uygun filmler aranıyor...</div></div>`;
            document.getElementById("recBack").style.visibility = "hidden";
            try {
                const r = await DC.api("/oneri/", { method: "POST", body: cevaplar });
                const ozet = sorular.map(q => (q.secenekler.find(o => o.deger === cevaplar[q.id]) || {}).metin).filter(Boolean).map(m => DC.t(m)).join(" · ");
                document.getElementById("recQuestion").innerHTML = `<div class="text-secondary"><i class="fa-solid fa-check text-success me-2"></i>Seçimlerin: <strong class="text-white">${DC.esc(ozet)}</strong></div>`;
                document.getElementById("recRestart").style.display = "";
                const kutu = document.getElementById("recResults");
                if (!r.oneriler.length) {
                    kutu.innerHTML = `<div class="text-center text-secondary py-4"><i class="fa-regular fa-face-frown fs-1 d-block mb-2"></i>${DC.esc(r.mesaj)}</div>`;
                    return;
                }
                kutu.innerHTML = `<h5 class="text-white mb-3">Senin için seçtiklerimiz</h5>` + r.oneriler.map((o, i) => `
                    <div class="rec-card d-flex mb-3">
                        ${DC.afisHtml(o.film, "rec-poster", `onclick="DC.movies.detay(${o.film.id})" role="button"`)}
                        <div class="p-3 d-flex flex-column flex-grow-1">
                            <div class="d-flex justify-content-between align-items-start gap-2">
                                <h5 class="fw-bold mb-1">${i === 0 ? '<i class="fa-solid fa-crown text-warning me-1"></i>' : ""}${DC.esc(o.film.ad)}</h5>
                                <span class="badge bg-purple"><i class="fa-solid fa-star me-1"></i>${o.film.puan.toFixed(1)}</span>
                            </div>
                            <div class="small text-secondary mb-2">${DC.esc(o.film.turler.join(", "))} · ${o.film.sure_dk} dk · ${DC.esc(o.film.yas_siniri_metin)}</div>
                            <div class="rec-why mb-2">${DC.esc(o.neden)}</div>
                            <div class="small mb-3"><i class="fa-regular fa-clock me-1 text-info"></i>İlk uygun seans: <strong>${o.ilk_seans.tarih} ${o.ilk_seans.saat}</strong> · ${DC.esc(o.ilk_seans.salon)} <span class="text-secondary">(${o.seans_sayisi} seans)</span></div>
                            <div class="mt-auto"><button class="btn btn-purple" onclick="DC.booking.open(${o.film.id}, ${o.ilk_seans.id})"><i class="fa-solid fa-ticket me-2"></i>Bilet Al</button></div>
                        </div>
                    </div>`).join("");
            } catch (e) {
                document.getElementById("recQuestion").innerHTML = `<div class="text-danger">${DC.esc(e.message)}</div>`;
                document.getElementById("recRestart").style.display = "";
            }
        },
    };

    DC.rec = rec;
})(window.DC);
