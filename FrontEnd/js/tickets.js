/* =====================================================================
   Biletlerim: aktif / geçmiş biletler (örnekteki tren bileti tasarımı),
   iptal (kural sunucuda: seanstan 2 saat öncesine kadar), PDF fatura,
   geçmişi temizleme. Aynı siparişin koltukları tek kartta gösterilir.
   ===================================================================== */
(function (DC) {
    "use strict";

    let gruplar = {};

    const tickets = {
        /** API'nin bilet listesini sipariş + durum bazında gruplar. */
        grupla(biletler) {
            const harita = new Map();
            biletler.forEach(b => {
                const anahtar = b.siparis_no + "|" + b.durum;
                if (!harita.has(anahtar)) {
                    harita.set(anahtar, {
                        anahtar, siparis_no: b.siparis_no, durum: b.durum, durum_metin: b.durum_metin,
                        film: b.film, afis: b.afis, salon: b.salon, dil: b.dil, dil_metin: b.dil_metin, tarih: b.tarih, saat: b.saat, baslangic: b.baslangic,
                        koltuklar: [], bilet_nolar: [], ids: [], biletler: [], toplam: 0, iptal_edilebilir: true, fatura_var: b.fatura_var,
                    });
                }
                const g = harita.get(anahtar);
                g.koltuklar.push(b.koltuk);
                g.bilet_nolar.push(b.bilet_no);
                g.ids.push(b.id);
                g.biletler.push({ id: b.id, no: b.bilet_no, koltuk: b.koltuk, kullanildi: !!b.kullanildi, giris_saati: b.giris_saati });
                g.toplam += b.fiyat;
                g.iptal_edilebilir = g.iptal_edilebilir && b.iptal_edilebilir;
            });
            const liste = [...harita.values()];
            liste.forEach(g => {
                g.koltuklar.sort((a, b) => a.localeCompare(b, "tr", { numeric: true }));
                g.biletler.sort((a, b) => a.koltuk.localeCompare(b.koltuk, "tr", { numeric: true }));
                g.kullanilan = g.biletler.filter(b => b.kullanildi).length;
            });
            return liste;
        },

        /** Tren bileti kartı (örnek sitedeki tasarım). onizleme=true → başarı ekranı */
        kart(g, onizleme) {
            const gecmis = new Date(g.baslangic) < new Date();
            const iptal = g.durum === "iptal";
            const hepsiKullanildi = !iptal && g.kullanilan && g.kullanilan === g.biletler.length;
            const rozet = iptal
                ? `<span class="badge bg-secondary" style="font-size:11px"><i class="fa-solid fa-ban me-1"></i>İptal Edildi</span>`
                : hepsiKullanildi
                    ? `<span class="badge rozet-kullanildi" style="font-size:11px"><i class="fa-solid fa-door-open me-1"></i>Kullanıldı</span>`
                : gecmis
                    ? `<span class="badge bg-danger" style="font-size:11px"><i class="fa-solid fa-xmark me-1"></i>Süresi Geçti</span>`
                    : `<span class="badge bg-success" style="font-size:11px"><i class="fa-solid fa-check me-1"></i>Geçerli Bilet</span>`;
            let butonlar = "";
            if (!onizleme) {
                if (!iptal && !gecmis) {
                    if (g.kullanilan < g.biletler.length) {
                        butonlar += `<div class="d-flex gap-2 mt-3">
                            <button class="btn btn-sm btn-purple flex-fill fw-bold" onclick="DC.tickets.qrAc('${g.anahtar}')"><i class="fa-solid fa-qrcode me-2"></i>Giriş QR Kodu</button>
                            <button class="btn btn-sm btn-outline-light flex-fill fw-bold" onclick="DC.tickets.ebilet(${g.ids[0]})"><i class="fa-solid fa-ticket me-2"></i>E-Bilet (PDF)</button>
                        </div>`;
                    }
                    butonlar += g.kullanilan
                        ? `<div class="small text-secondary mt-2"><i class="fa-solid fa-circle-info me-1"></i>Salona girişte kullanılan bilet iptal edilemez.</div>`
                        : g.iptal_edilebilir
                            ? `<button class="btn btn-sm btn-outline-danger mt-2 w-100 fw-bold" onclick="DC.tickets.iptal('${g.anahtar}')"><i class="fa-solid fa-ban me-2"></i>Bileti İptal Et</button>`
                            : `<div class="small text-secondary mt-2"><i class="fa-solid fa-circle-info me-1"></i>Seansa 2 saatten az kaldığı için iptal edilemez.</div>`;
                }
                butonlar += `<button class="btn btn-sm btn-outline-info mt-2 w-100 fw-bold" onclick="DC.tickets.fatura(${g.ids[0]})"><i class="fa-solid fa-file-pdf me-2"></i>E-Arşiv Fatura (PDF)</button>`;
            }
            return `
                <div class="train-ticket-card text-white p-3 shadow-lg ${gecmis || iptal ? "expired" : ""}">
                    <div class="row align-items-center g-0">
                        <div class="col-md-4 text-center p-2 train-ticket-left">
                            ${DC.afisHtml({ afis: g.afis, ad: g.film }, "tt-poster rounded-2")}
                            <div class="mt-2 d-flex flex-wrap gap-1 justify-content-center">${g.bilet_nolar.map(n => `<span class="badge bg-purple">${DC.esc(n)}</span>`).join("")}</div>
                        </div>
                        <div class="col-md-8 ps-md-3 py-2 text-start">
                            <div class="d-flex justify-content-between align-items-start mb-1">
                                <h6 class="fw-bold mb-0 text-white me-2">${DC.esc(g.film)}</h6>${rozet}
                            </div>
                            <hr class="border-secondary my-2">
                            <div class="row small text-light g-2 mb-2">
                                <div class="col-6"><i class="fa-regular fa-calendar text-info me-1"></i>Tarih: <strong>${DC.esc(g.tarih)}</strong></div>
                                <div class="col-6"><i class="fa-regular fa-clock text-info me-1"></i>Seans: <strong>${DC.esc(g.saat)}</strong></div>
                                <div class="col-6"><i class="fa-solid fa-location-dot text-purple me-1"></i>Salon: <strong>${DC.esc(g.salon)}</strong></div>
                                <div class="col-6"><i class="fa-solid fa-chair text-purple me-1"></i>Koltuk: <strong>${DC.esc(g.koltuklar.join(", "))}</strong></div>
                                ${g.dil_metin ? `<div class="col-12"><i class="fa-solid ${g.dil === "altyazi" ? "fa-closed-captioning" : "fa-microphone"} text-warning me-1"></i>Dil: <strong>${DC.esc(g.dil_metin)}</strong></div>` : ""}
                            </div>
                            <div class="d-flex justify-content-between align-items-center pt-2 border-top border-secondary mt-1">
                                <span class="small text-danger fw-bold" style="font-size:12px">Sipariş: ${DC.esc(g.siparis_no)}</span>
                                <span class="fw-bold ${iptal ? "text-secondary text-decoration-line-through" : "text-success"}">${DC.tl(g.toplam)}</span>
                            </div>
                            ${butonlar}
                        </div>
                    </div>
                </div>`;
        },

        async yukle() {
            const mesaj = document.getElementById("tickets-message");
            const icerik = document.getElementById("user-tickets-content");
            if (!DC.state.user) {
                icerik.style.display = "none";
                mesaj.style.display = "";
                mesaj.innerHTML = `<div class="text-danger mb-3">Biletlerinizi görüntülemek için lütfen giriş yapın.</div>
                    <button class="btn btn-purple px-4" onclick="DC.auth.girisAc(() => DC.tickets.yukle())">Giriş Yap</button>`;
                return;
            }
            mesaj.style.display = "";
            mesaj.innerHTML = `<div class="spinner-border text-purple"></div>`;
            try {
                const r = await DC.api("/biletler/");
                const aktif = tickets.grupla(r.aktif);
                const gecmis = tickets.grupla(r.gecmis);
                gruplar = {};
                [...aktif, ...gecmis].forEach(g => (gruplar[g.anahtar] = g));
                if (DC.state.user) { DC.state.user.aktif_bilet_sayisi = r.aktif_sayi; DC.auth.renderNavbar(); }
                if (!aktif.length && !gecmis.length) {
                    icerik.style.display = "none";
                    mesaj.innerHTML = `<div class="text-secondary mb-3">Henüz alınmış biletiniz bulunmuyor.</div>
                        <button class="btn btn-purple px-4" onclick="DC.go('home')">Filmlere Göz At</button>`;
                    return;
                }
                mesaj.style.display = "none";
                icerik.style.display = "";
                document.getElementById("active-ticket-list-container").innerHTML = aktif.length
                    ? aktif.map(g => `<div class="col-lg-6 mb-4">${tickets.kart(g)}</div>`).join("")
                    : `<div class="col-12 text-secondary py-3">Aktif biletiniz bulunmuyor.</div>`;
                document.getElementById("past-ticket-list-container").innerHTML = gecmis.length
                    ? gecmis.map(g => `<div class="col-lg-6 mb-4">${tickets.kart(g)}</div>`).join("")
                    : `<div class="col-12 text-danger py-3 fw-bold">Geçmiş biletiniz bulunmuyor.</div>`;
                document.getElementById("clearPastBtn").style.display = gecmis.length ? "" : "none";
            } catch (e) {
                mesaj.innerHTML = `<div class="text-danger">${DC.esc(e.message)}</div>`;
            }
        },

        async iptal(anahtar) {
            const g = gruplar[anahtar];
            if (!g) return;
            const ok = await DC.onayla(`${g.film} (${g.tarih} ${g.saat}) için ${g.koltuklar.length} biletinizi iptal etmek istediğinize emin misiniz? ${DC.tl(g.toplam)} site bakiyenize eklenecek ve sonraki bilet alımlarınızda kullanabileceksiniz. Bu tutar kartınıza veya banka hesabınıza iade edilmez (Kullanım Sözleşmesi md. 3).`, "İptal Et");
            if (!ok) return;
            let hata = null;
            for (const id of g.ids) {
                try { await DC.api(`/biletler/${id}/iptal/`, { method: "POST" }); }
                catch (e) { hata = e; break; }
            }
            if (hata) DC.toast(hata.message, "err");
            else DC.toast(`Biletiniz iptal edildi. ${DC.tl(g.toplam)} site bakiyenize eklendi.`);
            DC.auth.yenile();
            DC.notif.yukle();
            tickets.yukle();
        },

        /** Giriş QR kodları: her koltuğun kendi kodu var; kiosktaki okuyucuya okutulur. */
        qrAc(anahtar) {
            const g = gruplar[anahtar];
            if (!g) return;
            let el = document.getElementById("biletQrModal");
            if (!el) {
                document.body.insertAdjacentHTML("beforeend", `
                    <div class="modal fade" id="biletQrModal" tabindex="-1" aria-labelledby="biletQrBaslik" aria-hidden="true">
                        <div class="modal-dialog modal-dialog-centered"><div class="modal-content bg-dark text-white border-secondary">
                            <div class="modal-header border-secondary">
                                <h5 class="modal-title" id="biletQrBaslik"><i class="fa-solid fa-qrcode me-2 text-purple"></i>Giriş QR Kodu</h5>
                                <button type="button" class="btn-close btn-close-white" data-bs-dismiss="modal" aria-label="Kapat"></button>
                            </div>
                            <div class="modal-body" id="biletQrIcerik"></div>
                        </div></div>
                    </div>`);
                el = document.getElementById("biletQrModal");
            }
            document.getElementById("biletQrIcerik").innerHTML = `
                <div class="small text-secondary mb-3"><i class="fa-solid fa-circle-info me-1"></i>Salon önündeki kioskta QR kodu okutun. Okunmazsa bilet numarasını yazabilirsiniz. Ekran parlaklığını artırmanız okumayı kolaylaştırır.</div>
                <div class="d-flex justify-content-between align-items-center flex-wrap gap-2 mb-2">
                    <div class="fw-bold">${DC.esc(g.film)} · ${DC.esc(g.tarih)} ${DC.esc(g.saat)} · ${DC.esc(g.salon)}</div>
                    <button class="btn btn-sm btn-outline-light" onclick="DC.tickets.ebilet(${g.ids[0]})"><i class="fa-solid fa-file-pdf me-1"></i>Tümü tek sayfada (PDF)</button>
                </div>
                <div class="qr-liste">${g.biletler.map(b => `
                    <div class="qr-kart ${b.kullanildi ? "kullanildi" : ""}">
                        <div class="qr-resim">${b.kullanildi
                            ? `<i class="fa-solid fa-door-open"></i>`
                            : `<img src="/api/biletler/${b.id}/qr/" alt="${DC.esc(b.no)} giriş QR kodu" width="220" height="220">`}</div>
                        <div class="qr-no">${DC.esc(b.no)}</div>
                        <div class="small">Koltuk <strong>${DC.esc(b.koltuk)}</strong></div>
                        ${b.kullanildi ? `<span class="badge rozet-kullanildi mt-1">Kullanıldı · ${DC.esc(b.giris_saati || "")}</span>` : ""}
                    </div>`).join("")}</div>`;
            DC.modal("biletQrModal").show();
        },

        /** E-bilet: siparişin bütün koltuklarının QR kodları tek PDF'te (e-postada da ekli). */
        ebilet(biletId) {
            window.open(`/api/biletler/${biletId}/e-bilet/`, "_blank");
        },

        fatura(biletId) {
            window.open(`/api/biletler/${biletId}/fatura/`, "_blank");
        },

        async clearPast() {
            if (!(await DC.onayla("Geçmiş biletleriniz listeden kaldırılsın mı?", "Temizle"))) return;
            try {
                await DC.api("/biletler/gecmis/", { method: "DELETE" });
                tickets.yukle();
            } catch (e) { DC.toast(e.message, "err"); }
        },
    };

    DC.tickets = tickets;
})(window.DC);
