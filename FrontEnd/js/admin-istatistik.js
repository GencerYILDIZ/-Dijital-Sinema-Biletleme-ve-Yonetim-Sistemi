/* =====================================================================
   Admin Paneli › İstatistik
   Geçmiş seanslardan: saate / güne / filme / salona / dile göre doluluk,
   gün × saat ısı haritası, film × saat tablosu ve saat planlaması önerileri.
   Grafikler sade HTML çubuklarıdır: çubuk uzunluğu = doluluk, rakamlar yanında
   yazılı (renk tek başına anlam taşımaz). Isı haritası tek renk tonu kullanır:
   doluluk arttıkça mor koyulaşır/parlaklaşır.
   ===================================================================== */
(function (DC) {
    "use strict";

    let gun = 30;
    const $ = id => document.getElementById(id);
    const yuzde = n => `%${Number(n || 0).toLocaleString("tr-TR", { maximumFractionDigits: 1 })}`;
    const sayi = n => Number(n || 0).toLocaleString("tr-TR", { maximumFractionDigits: 1 });

    // Isı haritası için tek tonlu (mor) sıralı renk basamakları — koyu zeminde azdan çoğa
    const BASAMAK = [
        { sinir: 0, zemin: "#241d2e", yazi: "#b9b2c4" },
        { sinir: 20, zemin: "#3b2560", yazi: "#e9e3f2" },
        { sinir: 40, zemin: "#582f91", yazi: "#ffffff" },
        { sinir: 60, zemin: "#7a3fc4", yazi: "#ffffff" },
        { sinir: 80, zemin: "#a46ef0", yazi: "#160b26" },
    ];
    const renk = oran => [...BASAMAK].reverse().find(b => oran >= b.sinir) || BASAMAK[0];

    /** Yatay çubuklu liste: etiket | çubuk | doluluk · kişi/seans · seans sayısı */
    function cubukListe(satirlar, etiket) {
        if (!satirlar.length) return `<div class="text-secondary small py-3">Veri yok.</div>`;
        // Çubuk uzunluğu gerçek doluluk yüzdesidir (0–100), en büyük değere göre büyütülmez
        return `<div class="ist-liste">` + satirlar.map(r => `
            <div class="ist-liste-satir" title="${DC.esc(etiket(r))}: ${r.seans} seans, ${r.bilet} bilet, seans başına ${sayi(r.ort_izleyici)} kişi, ${yuzde(r.doluluk)} doluluk">
                <div class="ist-liste-etiket">${DC.esc(etiket(r))}</div>
                <div class="ist-liste-ray"><div class="ist-liste-dolu" style="width:${Math.min(100, r.doluluk)}%"></div></div>
                <div class="ist-liste-deger"><strong>${yuzde(r.doluluk)}</strong> <span class="text-secondary">· ${sayi(r.ort_izleyici)} kişi/seans · ${r.seans} seans</span></div>
            </div>`).join("") + `</div>`;
    }

    function kart(baslik, ikon, icerik, aciklama) {
        return `<div class="admin-panel-kutu h-100">
                    <div class="fw-bold mb-1"><i class="${ikon} me-2 text-purple"></i>${baslik}</div>
                    ${aciklama ? `<div class="small text-secondary mb-3">${aciklama}</div>` : ""}
                    ${icerik}
                </div>`;
    }

    const ist = {
        async yukle() {
            const kutu = $("istIcerik");
            kutu.innerHTML = `<div class="text-center py-5"><div class="spinner-border text-purple"></div></div>`;
            try {
                await DC.adminSeans.secenekleriYukle();
                const p = new URLSearchParams({ gun });
                [["film", "isFilm"], ["salon", "isSalon"], ["dil", "isDil"]].forEach(([k, id]) => $(id).value && p.set(k, $(id).value));
                const r = await DC.api("/admin/istatistik/?" + p);
                ist._ciz(r);
            } catch (e) { kutu.innerHTML = `<div class="text-danger text-center py-4">${DC.esc(e.message)}</div>`; }
        },

        _ciz(r) {
            const o = r.ozet;
            if (!o.seans) {
                $("istIcerik").innerHTML = `<div class="text-secondary text-center py-5 border border-secondary rounded-3"><i class="fa-solid fa-chart-column fa-2x mb-2 d-block"></i>Bu aralıkta geçmiş seans yok. Seanslar gerçekleştikçe istatistikler burada oluşur.</div>`;
                return;
            }
            const kpi = (baslik, deger, alt) => `<div class="col-6 col-lg"><div class="ist-kpi"><div class="ist-kpi-baslik">${baslik}</div><div class="ist-kpi-deger">${deger}</div>${alt ? `<div class="ist-kpi-alt">${alt}</div>` : ""}</div></div>`;
            const ed = o.en_dolu_seans;
            const ikon = { iyi: "fa-arrow-trend-up text-success", uyari: "fa-triangle-exclamation text-warning", bilgi: "fa-lightbulb text-info" };

            const html = [];
            html.push(`<div class="row g-2 mb-3">
                ${kpi("Seans", o.seans.toLocaleString("tr-TR"), `${o.film_sayisi} film`)}
                ${kpi("İzleyici (bilet)", o.bilet.toLocaleString("tr-TR"), `seans başına ${sayi(o.ort_izleyici)} kişi`)}
                ${kpi("Ortalama doluluk", yuzde(o.doluluk))}
                ${kpi("Hasılat", DC.tl(o.hasilat))}
                ${kpi("En dolu seans", ed ? yuzde(ed.doluluk) : "-", ed ? `${DC.esc(ed.film)} · ${DC.esc(ed.tarih)} ${DC.esc(ed.saat)} · ${DC.esc(ed.salon)}` : "")}
            </div>`);

            if (r.oneriler.length) {
                html.push(`<div class="admin-panel-kutu mb-3"><div class="fw-bold mb-2"><i class="fa-solid fa-wand-magic-sparkles me-2 text-purple"></i>Saat planlaması için öneriler</div>
                    ${r.oneriler.map(x => `<div class="ist-oneri"><i class="fa-solid ${ikon[x.tur] || ikon.bilgi} me-2"></i>${DC.esc(x.metin)}</div>`).join("")}
                    <div class="small text-secondary mt-2">Öneriler, en az 3 seansı olan saat ve günlere göre hesaplanır.</div></div>`);
            }

            html.push(`<div class="row g-3 mb-3">
                <div class="col-lg-6">${kart("Seans saatine göre doluluk", "fa-regular fa-clock", cubukListe(r.saatler, x => x.saat), "Hangi saatte başlayan seanslar daha çok dolu?")}</div>
                <div class="col-lg-6">${kart("Haftanın gününe göre doluluk", "fa-regular fa-calendar", cubukListe(r.gunler, x => x.gun), "Hangi günler daha yoğun?")}</div>
            </div>`);

            html.push(`<div class="mb-3">${kart("Gün × saat doluluk haritası", "fa-solid fa-table-cells", ist._isiHaritasi(r.isi_haritasi),
                "Her kare o gün ve saatte başlayan seansların ortalama doluluğu. Renk koyulaştıkça/parlaklaştıkça doluluk artar; boş kare o dilimde seans olmadığını gösterir.")}</div>`);

            html.push(`<div class="mb-3">${kart("Film × saat: seans başına ortalama izleyici", "fa-solid fa-film", ist._filmSaat(r),
                "Hangi film hangi saatte kaç kişi tarafından izlendi? Hücrede seans başına ortalama kişi ve doluluk yazar; en sağda filmin en çok tercih edilen saati var.")}</div>`);

            html.push(`<div class="row g-3">
                <div class="col-lg-6">${kart("Salonlara göre", "fa-solid fa-couch", cubukListe(r.salonlar, x => x.ad))}</div>
                <div class="col-lg-6">${kart("Dile göre", "fa-solid fa-language", cubukListe(r.diller, x => x.ad))}</div>
            </div>`);
            html.push(`<div class="small text-secondary mt-3">Doluluk = satılan bilet ÷ salonun bugünkü koltuk sayısı. İptal edilen biletler ve satışa kapatılıp hiç bilet satılmamış seanslar hesaba katılmaz.</div>`);
            $("istIcerik").innerHTML = html.join("");
        },

        _isiHaritasi(h) {
            if (!h.saatler.length) return `<div class="text-secondary small">Veri yok.</div>`;
            const bas = `<tr><th></th>${h.saatler.map(s => `<th class="text-center">${DC.esc(s)}</th>`).join("")}</tr>`;
            const govde = h.satirlar.map(r => `<tr><th class="text-nowrap pe-2">${DC.esc(r.gun)}</th>${r.hucreler.map((c, i) => {
                if (!c) return `<td><div class="ist-isi bos" title="${DC.esc(r.gun)} ${DC.esc(h.saatler[i])}: seans yok"></div></td>`;
                const b = renk(c.doluluk);
                return `<td><div class="ist-isi" style="background:${b.zemin};color:${b.yazi}"
                            title="${DC.esc(r.gun)} ${DC.esc(h.saatler[i])}: ${c.seans} seans, ${c.bilet} bilet, seans başına ${sayi(c.ort_izleyici)} kişi">${yuzde(c.doluluk)}</div></td>`;
            }).join("")}</tr>`).join("");
            const lejant = `<div class="ist-lejant small text-secondary mt-2">Az dolu ${BASAMAK.map(b => `<span style="background:${b.zemin}" title="%${b.sinir} ve üzeri"></span>`).join("")} Çok dolu</div>`;
            return `<div class="table-responsive"><table class="ist-isi-tablo">${bas}${govde}</table></div>${lejant}`;
        },

        _filmSaat(r) {
            const saatler = r.saatler.map(x => x.saat);
            if (!r.filmler.length) return `<div class="text-secondary small">Veri yok.</div>`;
            const bas = `<tr><th>Film</th>${saatler.map(s => `<th class="text-center">${DC.esc(s)}</th>`).join("")}<th class="text-end">Seans</th><th class="text-end">İzleyici</th><th class="text-end">Doluluk</th><th class="text-end d-none d-md-table-cell">Hasılat</th><th class="text-center">En iyi saat</th></tr>`;
            const govde = r.filmler.map(f => `<tr>
                <td class="text-truncate fw-semibold" style="max-width:200px" title="${DC.esc(f.ad)}">${DC.esc(f.ad)}</td>
                ${saatler.map(s => {
                    const c = f.saatler[s];
                    if (!c) return `<td class="text-center text-secondary">–</td>`;
                    const b = renk(c.doluluk);
                    return `<td class="text-center"><div class="ist-hucre" style="background:${b.zemin};color:${b.yazi}"
                                title="${DC.esc(f.ad)} · ${DC.esc(s)}: ${c.seans} seans, ${c.bilet} bilet">${sayi(c.ort_izleyici)} <small>kişi</small><div class="ist-hucre-alt">${yuzde(c.doluluk)}</div></div></td>`;
                }).join("")}
                <td class="text-end">${f.seans}</td>
                <td class="text-end">${f.bilet.toLocaleString("tr-TR")}</td>
                <td class="text-end">${yuzde(f.doluluk)}</td>
                <td class="text-end d-none d-md-table-cell text-nowrap">${DC.tl(f.hasilat)}</td>
                <td class="text-center">${f.en_iyi_saat ? `<span class="badge bg-purple">${DC.esc(f.en_iyi_saat)}</span>` : "–"}</td>
            </tr>`).join("");
            return `<div class="table-responsive"><table class="table table-dark table-sm align-middle mb-0 admin-tablo ist-film-tablo">${bas}${govde}</table></div>`;
        },

        baglan() {
            $("adminIstatistikTabBtn").addEventListener("shown.bs.tab", () => ist.yukle());
            ["isFilm", "isSalon", "isDil"].forEach(id => $(id).addEventListener("change", () => ist.yukle()));
            $("isAralik").addEventListener("click", e => {
                const b = e.target.closest("button[data-gun]");
                if (!b) return;
                gun = +b.dataset.gun;
                $("isAralik").querySelectorAll("button").forEach(x => x.classList.toggle("active", x === b));
                ist.yukle();
            });
        },
    };

    DC.adminIstatistik = ist;
})(window.DC);
