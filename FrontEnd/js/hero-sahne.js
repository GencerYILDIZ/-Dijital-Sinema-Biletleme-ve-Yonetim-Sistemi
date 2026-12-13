/* =====================================================================
   Ana sayfa arka planı: ördekli sinema salonu videosu (sessiz, döngülü).
     - Ekran genişliğine göre masaüstü (1920×1080) veya mobil (960×540) sürüm
     - WebM (VP9) + MP4 (H.264): her tarayıcı desteklediğini seçer
     - Video yüklenene kadar kapak resmi görünür; video oynatılamazsa
       (veri tasarrufu, eski tarayıcı) kapak resmi kalır
     - Ana sayfadan çıkınca veya sekme arka plandayken durur
   ===================================================================== */
(function (DC) {
    "use strict";

    let kutu, video, gorunur = true;

    function kur() {
        const hero = document.querySelector(".hero-section");
        if (!hero || hero.querySelector(".hero-sahne")) return;
        const d = hero.dataset;
        const mobil = window.innerWidth < 768;
        kutu = document.createElement("div");
        kutu.className = "hero-sahne";
        kutu.setAttribute("aria-hidden", "true");
        kutu.innerHTML = `
            <video class="hero-video" muted loop playsinline autoplay preload="auto" poster="${d.kapak}"
                   disablepictureinpicture disableremoteplayback tabindex="-1">
                <source src="${mobil ? d.videoMobilWebm : d.videoWebm}" type="video/webm">
                <source src="${mobil ? d.videoMobilMp4 : d.videoMp4}" type="video/mp4">
            </video>`;
        hero.prepend(kutu);
        video = kutu.querySelector("video");
        video.muted = true;                     // bazı tarayıcılar otomatik oynatma için şart koşar
        const hazir = () => kutu.classList.add("hazir");
        video.addEventListener("loadeddata", hazir, { once: true });
        video.addEventListener("error", hazir, { once: true });   // hata olsa da kapak görünsün
        setTimeout(hazir, 1500);

        new IntersectionObserver(g => { gorunur = g[0].isIntersecting; durumGuncelle(); }, { threshold: 0.01 }).observe(hero);
        document.addEventListener("visibilitychange", durumGuncelle);
        durumGuncelle();
    }

    function durumGuncelle() {
        if (!video) return;
        const calismali = gorunur && !document.hidden && (!DC.state || !DC.state.view || DC.state.view === "home");
        if (calismali) {
            const p = video.play();
            if (p && p.catch) p.catch(() => { /* otomatik oynatma engellendi: kapak resmi kalır */ });
        } else if (!video.paused) {
            video.pause();
        }
    }

    DC.heroSahne = { kur, durumGuncelle };
})(window.DC);
