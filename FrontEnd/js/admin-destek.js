/* =====================================================================
   Admin Paneli › Destek Talepleri: talep listesi (solda) + sohbet (sağda).
   Yanıt yazılınca kullanıcıya bildirim ve e-posta gider.
   ===================================================================== */
(function (DC) {
    "use strict";

    let filtre = "";
    let acik = null;          // açık talep id
    let liste = [];
    let yoklama = null;
    let araZaman = null;

    const DURUMLAR = { yeni: ["Yeni", "danger"], inceleniyor: ["Yanıtlandı", "info"], cozuldu: ["Çözüldü", "success"] };

    function rozet(n) {
        const r = document.getElementById("adminDestekRozet");
        r.textContent = n;
        r.style.display = n ? "" : "none";
    }

    const ad = {
        /** Sekmedeki kırmızı rozet: yeni talepler + okunmamış kullanıcı mesajları */
        async rozetYenile() {
            try {
                const r = await DC.api("/admin/destek/", { sessiz: true });
                rozet((r.sayilar.yeni || 0) + (r.okunmamis || 0));
            } catch (e) { /* sessiz */ }
        },

        async yukle(sessiz) {
            const kutu = document.getElementById("admin-messages-list");
            if (!sessiz) kutu.innerHTML = `<div class="text-center py-4"><div class="spinner-border text-warning"></div></div>`;
            const q = document.getElementById("adminDestekAra").value.trim();
            const p = new URLSearchParams();
            if (filtre) p.set("durum", filtre);
            if (q) p.set("q", q);
            try {
                const r = await DC.api("/admin/destek/?" + p.toString(), { sessiz: true });
                liste = r.mesajlar;
                const toplam = Object.values(r.sayilar).reduce((a, b) => a + b, 0);
                rozet((r.sayilar.yeni || 0) + (r.okunmamis || 0));
                document.getElementById("adminFilters").innerHTML =
                    `<button class="btn btn-sm ${filtre === "" ? "btn-light" : "btn-outline-light"}" onclick="DC.adminDestek.filtrele('')">Tümü (${toplam})</button>` +
                    Object.entries(DURUMLAR).map(([k, [etiket, renk]]) =>
                        `<button class="btn btn-sm ${filtre === k ? "btn-" + renk : "btn-outline-" + renk}" onclick="DC.adminDestek.filtrele('${k}')">${etiket} (${r.sayilar[k] || 0})</button>`).join("");
                if (!liste.length) {
                    kutu.innerHTML = `<div class="text-secondary text-center py-4 small">Bu filtrede destek talebi yok.</div>`;
                    return;
                }
                kutu.innerHTML = liste.map(t => {
                    const [etiket, renk] = DURUMLAR[t.durum] || [t.durum_metin, "secondary"];
                    return `<button type="button" class="talep-satir ${t.id === acik ? "aktif" : ""} ${t.okunmamis || t.durum === "yeni" ? "okunmamis" : ""}" onclick="DC.adminDestek.ac(${t.id})">
                        <div class="d-flex justify-content-between gap-2">
                            <div class="fw-semibold text-white text-truncate">${DC.esc(t.konu)}</div>
                            <span class="badge bg-${renk} flex-shrink-0">${etiket}</span>
                        </div>
                        <div class="small text-secondary text-truncate"><i class="fa-solid fa-user me-1"></i>${DC.esc(t.ad || "Misafir")}${t.kullanici_id ? "" : " (misafir)"} · ${DC.esc(t.email)}</div>
                        <div class="small text-secondary text-truncate">${t.son_yazan === "destek" ? "Siz: " : t.son_yazan === "sistem" ? "Otomatik: " : ""}${DC.esc(t.son_mesaj)}</div>
                        <div class="d-flex justify-content-between small mt-1">
                            <span class="text-secondary">${t.talep_no} · ${DC.goreceZaman(t.son_hareket)}</span>
                            ${t.okunmamis ? `<span class="badge rounded-pill bg-danger">${t.okunmamis} yeni mesaj</span>` : ""}
                        </div>
                    </button>`;
                }).join("");
            } catch (e) {
                kutu.innerHTML = `<div class="text-danger text-center py-4">${DC.esc(e.message)}</div>`;
            }
        },

        filtrele(d) { filtre = d; ad.yukle(); },

        async ac(id) {
            acik = id;
            document.querySelectorAll("#admin-messages-list .talep-satir").forEach(b => b.classList.toggle("aktif", b.getAttribute("onclick").includes(`(${id})`)));
            const kutu = document.getElementById("adminSohbet");
            kutu.innerHTML = `<div class="text-center py-5"><div class="spinner-border text-purple"></div></div>`;
            await ad._ciz(true);
            if (window.innerWidth < 992) kutu.scrollIntoView({ behavior: "smooth", block: "start" });
            ad.yukle(true);
            clearInterval(yoklama);
            yoklama = setInterval(() => {
                const sekme = document.getElementById("adminDestekTab");
                if (DC.state.view === "admin" && sekme.classList.contains("active") && !document.hidden) { ad._ciz(false); ad.yukle(true); }
            }, 20000);
        },

        async _ciz(zorla) {
            if (!acik) return;
            const kutu = document.getElementById("adminSohbet");
            let r;
            try { r = await DC.api(`/admin/destek/${acik}/`, { sessiz: true }); }
            catch (e) { if (zorla) kutu.innerHTML = `<div class="text-danger p-4">${DC.esc(e.message)}</div>`; return; }
            const t = r.talep;
            const imza = r.mesajlar.length + t.durum;
            if (!zorla && kutu.dataset.imza === imza) return;
            const taslak = kutu.querySelector("#adminYanitMetin") ? kutu.querySelector("#adminYanitMetin").value : "";
            kutu.dataset.imza = imza;
            kutu.innerHTML = `
                <div class="d-flex justify-content-between align-items-start gap-2 flex-wrap mb-2">
                    <div class="min-w-0">
                        <h5 class="mb-1 text-white">${DC.esc(t.konu)}</h5>
                        <div class="small text-secondary">${t.talep_no} · ${DC.esc(t.ad || "Misafir")} · <a class="dc-link" href="mailto:${DC.esc(t.email)}">${DC.esc(t.email)}</a>
                            ${t.kullanici_id ? ` · <a class="dc-link cursor-pointer" onclick="DC.adminKullanici.ac(${t.kullanici_id})"><i class="fa-solid fa-user"></i> Üyeyi aç</a>` : ` · <span class="text-warning">misafir – yanıt e-postayla gider</span>`}</div>
                    </div>
                    <div class="d-flex gap-2 align-items-center">
                        <select class="form-select form-select-sm dc-input" style="width:auto" onchange="DC.adminDestek.durum(this.value)">
                            ${Object.entries(DURUMLAR).map(([k, [e]]) => `<option value="${k}" ${t.durum === k ? "selected" : ""}>${e}</option>`).join("")}
                        </select>
                        <button class="btn btn-sm btn-outline-danger" onclick="DC.adminDestek.sil()" title="Talebi sil"><i class="fa-solid fa-trash"></i></button>
                    </div>
                </div>
                <div class="destek-mesajlar admin" id="adminMesajlar">${DC.destekMesajlariHtml(r.mesajlar, "destek")}</div>
                <form class="mt-3" id="adminYanitForm" novalidate>
                    <textarea id="adminYanitMetin" class="form-control dc-input mb-2" rows="3" maxlength="3000" placeholder="Yanıtınızı yazın... (kullanıcıya bildirim ${t.email ? "ve e-posta " : ""}gider)"></textarea>
                    <div class="d-flex gap-2 flex-wrap justify-content-end">
                        <button type="button" class="btn btn-outline-success btn-sm" onclick="DC.adminDestek.yanitla(true, this)"><i class="fa-solid fa-check-double me-1"></i>Yanıtla ve çözüldü yap</button>
                        <button type="submit" class="btn btn-purple btn-sm"><i class="fa-solid fa-paper-plane me-1"></i>Yanıtla</button>
                    </div>
                    <div class="dc-form-error small mt-1"></div>
                </form>
                <div class="mt-3">
                    <label class="form-label small text-secondary mb-1"><i class="fa-solid fa-lock me-1"></i>İç not (sadece yöneticiler görür)</label>
                    <input class="form-control form-control-sm dc-input" value="${DC.esc(t.admin_notu)}" onchange="DC.adminDestek.not(this.value)" placeholder="Ör. faturayı yeniden gönderdim">
                </div>`;
            const yt = document.getElementById("adminYanitMetin");
            yt.value = taslak;
            document.getElementById("adminYanitForm").addEventListener("submit", e => { e.preventDefault(); ad.yanitla(false, e.submitter); });
            yt.addEventListener("keydown", e => { if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) ad.yanitla(false); });
            const m = document.getElementById("adminMesajlar");
            m.scrollTop = m.scrollHeight;
        },

        async yanitla(cozuldu, btn) {
            const metin = document.getElementById("adminYanitMetin").value.trim();
            const hataKutu = document.querySelector("#adminYanitForm .dc-form-error");
            hataKutu.textContent = "";
            if (!metin) { hataKutu.textContent = "Yanıt boş olamaz."; return; }
            DC.butonYukleniyor(btn, true, "Gönderiliyor...");
            try {
                const r = await DC.api(`/admin/destek/${acik}/yanit/`, { method: "POST", body: { metin, cozuldu } });
                DC.toast(r.talep.kullanici_id
                    ? `Yanıt gönderildi; kullanıcıya bildirim${r.eposta_gonderildi ? " ve e-posta" : ""} gitti.`
                    : (r.eposta_gonderildi ? "Yanıt misafirin e-postasına gönderildi." : "Yanıt kaydedildi ama e-posta gönderilemedi."));
                document.getElementById("adminYanitMetin").value = "";
                await ad._ciz(true);
                ad.yukle(true);
            } catch (e) { hataKutu.textContent = e.message; DC.butonYukleniyor(btn, false); }
        },

        async durum(d) {
            try {
                await DC.api(`/admin/destek/${acik}/`, { method: "PATCH", body: { durum: d } });
                DC.toast(d === "cozuldu" ? "Çözüldü olarak işaretlendi; kullanıcıya bildirim gitti." : "Durum güncellendi.");
                ad._ciz(true); ad.yukle(true);
            } catch (e) { DC.toast(e.message, "err"); }
        },

        async not(metin) {
            try { await DC.api(`/admin/destek/${acik}/`, { method: "PATCH", body: { admin_notu: metin } }); DC.toast("Not kaydedildi."); }
            catch (e) { DC.toast(e.message, "err"); }
        },

        async sil() {
            if (!(await DC.onayla("Bu destek talebi ve tüm mesajları silinecek. Emin misiniz?", "Sil"))) return;
            try {
                await DC.api(`/admin/destek/${acik}/`, { method: "DELETE" });
                acik = null;
                clearInterval(yoklama);
                document.getElementById("adminSohbet").innerHTML = `<div class="text-secondary text-center py-5">Talep silindi.</div>`;
                ad.yukle();
            } catch (e) { DC.toast(e.message, "err"); }
        },

        baglan() {
            document.getElementById("adminDestekAra").addEventListener("input", () => {
                clearTimeout(araZaman);
                araZaman = setTimeout(() => ad.yukle(true), 300);
            });
        },
    };

    DC.adminDestek = ad;
})(window.DC);
