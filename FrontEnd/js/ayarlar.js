/* =====================================================================
   Görünüm ayarları: açık / koyu tema ve Türkçe / İngilizce dil.
   - Tema tarayıcıda (localStorage) saklanır; <head>'deki küçük betik sayfa
     çizilmeden uygular. Varsayılan koyu temadır.
   - Dil "dc_dil" çerezinde saklanır; sunucu da bu çerezi okuyup film konusu,
     SSS ve asistan cevabını o dilde verir. Dil değişince sayfa yenilenir.
   - İngilizce seçiliyse ekrandaki Türkçe yazılar js/ceviri-en.js sözlüğüyle
     çevrilir (DC.ceviri). Sözlükte olmayan yazı Türkçe kalır.
   ===================================================================== */
(function (DC) {
    "use strict";

    const kok = document.documentElement;
    DC.dil = kok.lang === "en" ? "en" : "tr";

    // ------------------------------------------------------------- tema
    DC.tema = () => (kok.getAttribute("data-tema") === "acik" ? "acik" : "koyu");

    function temaDugmeleri() {
        const acik = DC.tema() === "acik";
        document.querySelectorAll(".js-tema-btn").forEach(b => {
            b.innerHTML = `<i class="fa-solid ${acik ? "fa-moon" : "fa-sun"}"></i>`;
            const metin = acik ? DC.t("Koyu temaya geç") : DC.t("Açık temaya geç");
            b.title = metin;
            b.setAttribute("aria-label", metin);
        });
    }

    DC.temaDegistir = function () {
        const yeni = DC.tema() === "acik" ? "koyu" : "acik";
        if (yeni === "acik") kok.setAttribute("data-tema", "acik"); else kok.removeAttribute("data-tema");
        try { localStorage.setItem("dc-tema", yeni); } catch (e) { /* gizli sekme vb. */ }
        temaDugmeleri();
    };

    // ------------------------------------------------------------- dil
    DC.dilDegistir = function () {
        const yeni = DC.dil === "en" ? "tr" : "en";
        document.cookie = `dc_dil=${yeni}; path=/; max-age=${60 * 60 * 24 * 365}; SameSite=Lax`;
        location.reload();
    };

    function dilDugmeleri() {
        document.querySelectorAll(".js-dil-btn").forEach(b => {
            // Düğme, geçilecek dili gösterir
            b.querySelector(".js-dil-etiket").textContent = DC.dil === "en" ? "TR" : "EN";
            b.title = DC.dil === "en" ? "Türkçe" : "English";
            b.setAttribute("aria-label", DC.dil === "en" ? "Türkçeye geç" : "Switch to English");
        });
    }

    document.addEventListener("DOMContentLoaded", () => { temaDugmeleri(); dilDugmeleri(); });
})(window.DC);
