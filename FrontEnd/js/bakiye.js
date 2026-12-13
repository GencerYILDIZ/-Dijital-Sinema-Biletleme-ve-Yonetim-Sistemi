/* =====================================================================
   Site bakiyesi: iptal edilen biletlerin ücreti karta değil buraya eklenir;
   bilet alırken ödeme ekranında kullanılır. Sağ üstte adınıza tıklayınca
   "Site Bakiyem" ile açılır: güncel bakiye ve hareket geçmişi.
   ===================================================================== */
(function (DC) {
    "use strict";

    function pencere() {
        let el = document.getElementById("bakiyeModal");
        if (el) return el;
        document.body.insertAdjacentHTML("beforeend", `
            <div class="modal fade" id="bakiyeModal" tabindex="-1" aria-labelledby="bakiyeBaslik" aria-hidden="true">
                <div class="modal-dialog modal-dialog-centered modal-dialog-scrollable"><div class="modal-content bg-dark text-white border-secondary">
                    <div class="modal-header border-secondary">
                        <h5 class="modal-title" id="bakiyeBaslik"><i class="fa-solid fa-wallet me-2 text-success"></i>Site Bakiyem</h5>
                        <button type="button" class="btn-close btn-close-white" data-bs-dismiss="modal" aria-label="Kapat"></button>
                    </div>
                    <div class="modal-body" id="bakiyeIcerik"></div>
                    <div class="modal-footer border-secondary">
                        <button type="button" class="btn btn-purple fw-bold" data-bs-dismiss="modal" onclick="DC.go('home')"><i class="fa-solid fa-film me-2"></i>Bilet Al</button>
                    </div>
                </div></div>
            </div>`);
        return document.getElementById("bakiyeModal");
    }

    DC.bakiye = {
        async ac() {
            pencere();
            const kutu = document.getElementById("bakiyeIcerik");
            kutu.innerHTML = `<div class="text-center py-4"><div class="spinner-border text-purple"></div></div>`;
            DC.modal("bakiyeModal").show();
            try {
                const r = await DC.api("/bakiye/");
                if (DC.state.user) DC.state.user.bakiye = r.bakiye;
                const satirlar = r.hareketler.length
                    ? r.hareketler.map(h => `
                        <div class="bakiye-satir">
                            <div class="bakiye-ikon ${h.tutar >= 0 ? "arti" : "eksi"}"><i class="fa-solid ${h.tutar >= 0 ? "fa-rotate-left" : "fa-ticket"}"></i></div>
                            <div class="flex-grow-1 min-w-0">
                                <div class="fw-bold small">${DC.esc(h.tur_metin)}</div>
                                <div class="small text-secondary text-truncate">${DC.esc(h.aciklama)}</div>
                                <div class="small text-secondary">${DC.tarihSaat(h.tarih)}</div>
                            </div>
                            <div class="fw-bold ${h.tutar >= 0 ? "text-success" : "text-danger"}">${h.tutar >= 0 ? "+" : "−"}${DC.tl(Math.abs(h.tutar))}</div>
                        </div>`).join("")
                    : `<div class="text-secondary small text-center py-3">Henüz bakiye hareketiniz yok.</div>`;
                kutu.innerHTML = `
                    <div class="bakiye-kart mb-3">
                        <div class="small text-secondary">Kullanılabilir bakiye</div>
                        <div class="bakiye-tutar">${DC.tl(r.bakiye)}</div>
                        <div class="small text-secondary">İptal ettiğiniz biletlerin ücreti bakiyenize eklenir. Bilet alırken ödeme ekranında "Site bakiyemi kullan" ile harcayabilirsiniz.</div>
                        <div class="small text-warning mt-2"><i class="fa-solid fa-circle-info me-1"></i>Site bakiyesi nakde çevrilemez, karta veya banka hesabına aktarılamaz (Kullanım Sözleşmesi md. 3).</div>
                    </div>
                    <div class="fw-bold mb-2">Hareketler</div>
                    <div class="d-grid gap-2">${satirlar}</div>`;
                DC.auth.renderNavbar();
            } catch (e) {
                kutu.innerHTML = `<div class="text-danger">${DC.esc(e.message)}</div>`;
            }
        },
    };
})(window.DC);
