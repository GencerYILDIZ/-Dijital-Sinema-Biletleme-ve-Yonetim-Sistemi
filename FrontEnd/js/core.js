/* =====================================================================
   DuckCine – çekirdek: API çağrıları, ortak yardımcılar, toast, onay penceresi
   Örnek sitedeki localStorage okuma/yazmaları bu api() çağrılarıyla değişti.
   ===================================================================== */
window.DC = window.DC || {};

(function (DC) {
    "use strict";

    DC.state = {
        user: null,          // /api/auth/ben/ cevabı
        view: "home",
    };

    // ---------------------------------------------------------------- API
    function cerez(ad) {
        const satir = document.cookie.split("; ").find(c => c.startsWith(ad + "="));
        return satir ? decodeURIComponent(satir.split("=")[1]) : "";
    }

    class ApiError extends Error {
        constructor(veri, durum) {
            super((veri && veri.hata) || "Beklenmeyen bir hata oluştu.");
            this.kod = (veri && veri.kod) || "hata";
            this.alanlar = (veri && veri.alanlar) || {};
            this.veri = veri || {};
            this.durum = durum;
        }
    }
    DC.ApiError = ApiError;

    /**
     * Tüm sunucu çağrıları buradan geçer.
     *   const { filmler } = await DC.api('/filmler/?kategori=vizyon');
     *   await DC.api('/auth/giris/', { method: 'POST', body: {...} });
     * Hata durumunda ApiError fırlatır: e.message (okunabilir), e.kod, e.alanlar
     */
    DC.api = async function (yol, { method = "GET", body, sessiz = false } = {}) {
        let res;
        try {
            res = await fetch("/api" + yol, {
                method,
                credentials: "same-origin",
                headers: {
                    "Content-Type": "application/json",
                    "X-CSRFToken": cerez("csrftoken"),
                    "Accept": "application/json",
                },
                body: body !== undefined ? JSON.stringify(body) : undefined,
            });
        } catch (e) {
            throw new ApiError({ hata: "Sunucuya ulaşılamadı. İnternet bağlantınızı kontrol edin.", kod: "ag_hatasi" }, 0);
        }
        let veri = {};
        if ((res.headers.get("content-type") || "").includes("json")) {
            veri = await res.json();
        }
        if (!res.ok || veri.ok === false) {
            const hata = new ApiError(veri, res.status);
            // Oturum düştüyse navbar'ı güncelle
            if (res.status === 401 && hata.kod === "giris_gerekli" && DC.state.user) {
                DC.state.user = null;
                DC.auth && DC.auth.renderNavbar();
            }
            throw hata;
        }
        return veri;
    };

    /** Dosya yüklemeli formlar için: DC.apiForm('/admin/filmler/', formData) */
    DC.apiForm = async function (yol, formData, method = "POST") {
        let res;
        try {
            res = await fetch("/api" + yol, {
                method, body: formData, credentials: "same-origin",
                headers: { "X-CSRFToken": cerez("csrftoken"), "Accept": "application/json" },
            });
        } catch (e) {
            throw new ApiError({ hata: "Sunucuya ulaşılamadı.", kod: "ag_hatasi" }, 0);
        }
        const veri = (res.headers.get("content-type") || "").includes("json") ? await res.json() : {};
        if (!res.ok || veri.ok === false) {
            if (res.status === 413) throw new ApiError({ hata: "Dosya çok büyük.", kod: "buyuk_dosya" }, 413);
            throw new ApiError(veri, res.status);
        }
        return veri;
    };

    // ------------------------------------------------------------ yardımcılar
    DC.esc = function (s) {
        return String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
    };
    DC.tl = function (n) {
        return Number(n || 0).toLocaleString("tr-TR", { minimumFractionDigits: 0, maximumFractionDigits: 2 }) + " ₺";
    };
    DC.tarihSaat = function (iso) {
        const d = new Date(iso);
        return d.toLocaleString("tr-TR", { day: "2-digit", month: "2-digit", year: "numeric", hour: "2-digit", minute: "2-digit" });
    };
    DC.goreceZaman = function (iso) {
        const fark = (Date.now() - new Date(iso).getTime()) / 1000;
        if (fark < 60) return "az önce";
        if (fark < 3600) return Math.floor(fark / 60) + " dk önce";
        if (fark < 86400) return Math.floor(fark / 3600) + " sa önce";
        return new Date(iso).toLocaleDateString("tr-TR");
    };
    DC.avatar = function (kod) {
        return (window.DC_CONFIG.avatarlar[kod]) || window.DC_CONFIG.avatarlar.kedi2;
    };
    DC.modal = function (id) {
        return bootstrap.Modal.getOrCreateInstance(document.getElementById(id));
    };
    DC.sesCal = function () {
        const a = document.getElementById("notifSound");
        if (a) { a.muted = false; a.currentTime = 0; a.volume = 0.8; a.play().catch(() => {}); }
    };

    /**
     * Afiş kutusu: her zaman 2:3 oranında; resim KIRPILMADAN tamamı görünür.
     * Oranı farklı afişlerde boşluklar aynı resmin bulanık haliyle doldurulur.
     * Afiş yoksa tasarıma uygun bir yedek afiş çizilir.
     */
    DC.afisHtml = function (film, sinif = "", ekler = "") {
        const ad = DC.esc(film.ad || film.film || "");
        if (film.afis) {
            const url = DC.esc(film.afis);
            return `<div class="poster ${sinif}" style="--afis:url('${url}')" ${ekler}>
                        <img src="${url}" alt="${ad} afişi" loading="lazy">
                    </div>`;
        }
        return `<div class="poster poster-bos ${sinif}" ${ekler}>
                    <i class="fa-solid fa-film pf-icon"></i><div class="pf-title">${ad}</div>
                </div>`;
    };

    // ------------------------------------------------------------ destek sohbeti
    /**
     * Destek talebi mesajlarını balon olarak çizer.
     * bakis: "kullanici" (Yardım sayfası) veya "destek" (Admin paneli) – kendi mesajların sağda görünür.
     */
    DC.destekMesajlariHtml = function (mesajlar, bakis = "kullanici") {
        const logo = (window.DC_CONFIG && DC_CONFIG.logo) || "";
        return mesajlar.map(m => {
            const benim = (bakis === "kullanici" && m.yazan === "kullanici") || (bakis === "destek" && m.yazan === "destek");
            let etiket = m.yazan === "sistem" ? `${DC.esc(m.ad)} <span class="dm-oto">Otomatik yanıt</span>` : DC.esc(m.ad);
            if (bakis === "destek" && m.yazar_adi) etiket += ` <span class="dm-yazar">· ${DC.esc(m.yazar_adi)}</span>`;
            const ikon = m.yazan === "kullanici"
                ? `<span class="dm-av"><i class="fa-solid fa-user"></i></span>`
                : `<img class="dm-av" src="${logo}" alt="">`;
            return `<div class="dm ${benim ? "benim" : ""} dm-${m.yazan}">
                        ${benim ? "" : ikon}
                        <div class="dm-balon">
                            <div class="dm-ust">${etiket}</div>
                            <div class="dm-metin">${DC.esc(m.metin)}</div>
                            <div class="dm-zaman">${DC.tarihSaat(m.tarih)}</div>
                        </div>
                    </div>`;
        }).join("");
    };
    DC.destekDurum = {
        yeni: ["Yanıt bekleniyor", "warning"],
        inceleniyor: ["Yanıtlandı", "info"],
        cozuldu: ["Çözüldü", "success"],
    };

    // ------------------------------------------------------------ formlar
    DC.formVeri = function (form) {
        const veri = {};
        form.querySelectorAll("input[name], select[name], textarea[name]").forEach(el => {
            if (el.type === "checkbox") veri[el.name] = el.checked;
            else veri[el.name] = el.value.trim();
        });
        return veri;
    };
    DC.formHataTemizle = function (form) {
        form.querySelectorAll(".is-invalid").forEach(el => el.classList.remove("is-invalid"));
        form.querySelectorAll(".invalid-msg").forEach(el => el.remove());
        const kutu = form.querySelector(".dc-form-error");
        if (kutu) kutu.textContent = "";
    };
    /** Sunucu hatasını alert yerine formun altında kırmızı yazı olarak gösterir. */
    DC.formHataGoster = function (form, hata) {
        DC.formHataTemizle(form);
        const kutu = form.querySelector(".dc-form-error");
        let satirIci = 0, tekrar = false;
        Object.entries(hata.alanlar || {}).forEach(([alan, mesaj]) => {
            const el = form.querySelector(`[name="${alan}"]`);
            if (!el) return;
            el.classList.add("is-invalid");
            if (el.type !== "checkbox") {
                const m = document.createElement("div");
                m.className = "invalid-msg";
                m.textContent = Array.isArray(mesaj) ? mesaj.join(" ") : mesaj;
                // input-group içindeki alanlarda mesaj grubun altına yazılır (buton sıkışmasın)
                const yer = el.parentElement && el.parentElement.classList.contains("input-group") ? el.parentElement : el;
                yer.insertAdjacentElement("afterend", m);
                satirIci++;
                if (m.textContent.length > 25 && (hata.message || "").includes(m.textContent)) tekrar = true;
            }
        });
        // Alan altında zaten yazıyorsa aynı uzun metni tekrar etme
        if (kutu) kutu.textContent = satirIci && tekrar ? "Lütfen kırmızı ile işaretli alanları kontrol edin." : (hata.message || String(hata));
    };
    DC.butonYukleniyor = function (btn, yukleniyor, metin) {
        if (!btn) return;
        if (yukleniyor) {
            btn.dataset.eski = btn.innerHTML;
            btn.disabled = true;
            btn.innerHTML = `<span class="spinner-border spinner-border-sm me-2"></span>${metin || "Lütfen bekleyin..."}`;
        } else {
            btn.disabled = false;
            if (btn.dataset.eski) btn.innerHTML = btn.dataset.eski;
        }
    };

    // ------------------------------------------------------------ toast & onay
    DC.toast = function (mesaj, tur = "ok") {
        const ikon = { ok: "fa-circle-check text-success", err: "fa-circle-xmark text-danger", info: "fa-circle-info text-purple" }[tur];
        const el = document.createElement("div");
        el.className = `toast align-items-center ${tur}`;
        el.setAttribute("role", "status");
        el.innerHTML = `<div class="d-flex"><div class="toast-body"><i class="fa-solid ${ikon} me-2"></i>${DC.esc(mesaj)}</div>
            <button type="button" class="btn-close btn-close-white me-2 m-auto" data-bs-dismiss="toast" aria-label="Kapat"></button></div>`;
        document.getElementById("toastArea").appendChild(el);
        const t = new bootstrap.Toast(el, { delay: 4500 });
        el.addEventListener("hidden.bs.toast", () => el.remove());
        t.show();
    };

    /** confirm() yerine: await DC.onayla("Emin misiniz?") → true/false */
    DC.onayla = function (metin, evetMetni = "Evet") {
        return new Promise(resolve => {
            const modalEl = document.getElementById("confirmModal");
            document.getElementById("confirmText").textContent = metin;
            const ok = document.getElementById("confirmOk");
            ok.textContent = evetMetni;
            let sonuc = false;
            const tikla = () => { sonuc = true; DC.modal("confirmModal").hide(); };
            ok.addEventListener("click", tikla, { once: true });
            // Başka bir pencere açıkken (ör. kullanıcı detayı) onay kutusu onun ALTINDA kalmasın: üste taşı
            const acik = document.querySelectorAll(".modal.show").length;
            modalEl.style.zIndex = acik ? 1055 + acik * 20 : "";
            if (acik) {
                modalEl.addEventListener("shown.bs.modal", () => {
                    const bd = document.querySelectorAll(".modal-backdrop");
                    if (bd.length) bd[bd.length - 1].style.zIndex = 1050 + acik * 20;
                }, { once: true });
                setTimeout(() => {
                    const bd = document.querySelectorAll(".modal-backdrop");
                    if (bd.length > 1) bd[bd.length - 1].style.zIndex = 1050 + acik * 20;
                }, 10);
            }
            modalEl.addEventListener("hidden.bs.modal", () => { ok.removeEventListener("click", tikla); modalEl.style.zIndex = ""; resolve(sonuc); }, { once: true });
            DC.modal("confirmModal").show();
        });
    };

    // ------------------------------------------------------------ yasal metinler
    // Üst üste açılan pencerelerden üstteki kapanınca alttaki için sayfa kaydırma kilidini koru
    document.addEventListener("hidden.bs.modal", () => {
        if (document.querySelector(".modal.show")) document.body.classList.add("modal-open");
    });

    DC.legal = {
        basliklar: {
            "kvkk": "KVKK Aydınlatma Metni",
            "kullanim": "Kullanım Sözleşmesi",
            "on-bilgilendirme": "Ön Bilgilendirme Formu",
            "mesafeli-satis": "Mesafeli Satış Sözleşmesi",
        },
        async open(tip, siparisNo) {
            document.getElementById("legalTitle").textContent = this.basliklar[tip] || "Yasal Metin";
            const govde = document.getElementById("legalBody");
            govde.textContent = "Yükleniyor...";
            // Üstte başka modal açıksa onu kapatmadan üstüne açılır
            const el = document.getElementById("legalModal");
            el.style.zIndex = 1065;
            DC.modal("legalModal").show();
            setTimeout(() => {
                const bd = document.querySelectorAll(".modal-backdrop");
                if (bd.length > 1) bd[bd.length - 1].style.zIndex = 1060;
            }, 10);
            try {
                const q = siparisNo ? `?siparis_no=${encodeURIComponent(siparisNo)}` : "";
                const { metin } = await DC.api(`/yasal/${tip}/${q}`);
                govde.textContent = metin;
            } catch (e) {
                govde.textContent = e.message;
            }
        },
    };

    // Kart bilgisi alanları (ödeme ve "Yeni Kart Ekle" formunda ortak)
    DC.kartAlanlari = function (prefix) {
        return `
            <div class="mb-2"><label class="form-label mb-1">Kart Üzerindeki Ad Soyad</label>
                <input type="text" id="${prefix}Name" name="kart_ad" class="form-control dc-input" autocomplete="cc-name"></div>
            <div class="mb-2"><label class="form-label mb-1">Kart Numarası</label>
                <input type="text" id="${prefix}CardNumber" name="kart_no" class="form-control dc-input" inputmode="numeric" autocomplete="cc-number" maxlength="19" placeholder="4242 4242 4242 4242"></div>
            <div class="row g-2 mb-3">
                <div class="col-6"><label class="form-label mb-1">Son Kullanma (AA/YY)</label>
                    <input type="text" id="${prefix}Exp" name="son_kullanma" class="form-control dc-input" inputmode="numeric" autocomplete="cc-exp" maxlength="5" placeholder="AA/YY"></div>
                <div class="col-6"><label class="form-label mb-1">CVV</label>
                    <input type="password" id="${prefix}Cvv" name="cvv" class="form-control dc-input" inputmode="numeric" autocomplete="cc-csc" maxlength="4" placeholder="123"></div>
            </div>
            <div class="small text-secondary mb-2"><i class="fa-solid fa-flask me-1"></i>Simülasyon: 16 haneli herhangi bir numara, ileri tarihli son kullanma ve 3 haneli CVV yeterli.
            Reddedilen kart denemesi: <code>4000 0000 0000 0002</code></div>`;
    };
    // Örnek siteden: kart no ve son kullanma biçimlendirme
    DC.kartBicimle = function (prefix) {
        const no = document.getElementById(prefix + "CardNumber");
        const exp = document.getElementById(prefix + "Exp");
        const cvv = document.getElementById(prefix + "Cvv");
        no.addEventListener("input", e => {
            const v = e.target.value.replace(/\D/g, "").substring(0, 16);
            e.target.value = (v.match(/.{1,4}/g) || []).join(" ");
        });
        exp.addEventListener("input", e => {
            let v = e.target.value.replace(/\D/g, "").substring(0, 4);
            e.target.value = v.length > 2 ? v.substring(0, 2) + "/" + v.substring(2) : v;
        });
        cvv.addEventListener("input", e => { e.target.value = e.target.value.replace(/\D/g, "").substring(0, 4); });
    };
    /**
     * Kart bilgilerini ödeme sağlayıcısına (sandbox) gönderip tek kullanımlık token alır.
     * Gerçek sağlayıcıda (iyzico/Stripe) bu adımı onların JS kütüphanesi yapar.
     */
    DC.kartTokenAl = async function (prefix) {
        const no = document.getElementById(prefix + "CardNumber").value;
        const exp = document.getElementById(prefix + "Exp").value.split("/");
        const cvv = document.getElementById(prefix + "Cvv").value;
        const ad = document.getElementById(prefix + "Name").value;
        return DC.api("/odeme/sandbox/kart-token/", {
            method: "POST",
            body: { kart_no: no, ay: exp[0], yil: exp[1], cvv, ad_soyad: ad },
        });
    };
})(window.DC);
