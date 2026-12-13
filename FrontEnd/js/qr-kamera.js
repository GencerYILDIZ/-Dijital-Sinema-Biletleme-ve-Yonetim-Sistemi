/* =====================================================================
   Kamerayla QR okuma (kiosk ve görevli ekranı ortak kullanır).
   Tarayıcıda yerleşik BarcodeDetector varsa o kullanılır; yoksa (ör. Windows
   Chrome) jsQR kütüphanesi kamera ilk açıldığında CDN'den bir kez yüklenir.
   Okunan QR içeriği sadece metin olarak sunucuya gönderilir; asla bağlantı
   olarak açılmaz. Görüntü bilgisayarda işlenir, hiçbir yere kaydedilmez.

   const okuyucu = DC.qrKamera.olustur(videoEl, kod => { ... });
   await okuyucu.baslat();  okuyucu.beklet(true/false);  okuyucu.durdur();
   ===================================================================== */
(function (DC) {
    "use strict";

    const JSQR_URL = "https://cdn.jsdelivr.net/npm/jsqr@1.4.0/dist/jsQR.js";
    const TARAMA_MS = 150;           // saniyede ~6 kare yeter, işlemciyi yormaz
    const AYNI_KOD_BEKLE_MS = 15000; // aynı QR kamerada kalırsa tekrar gönderme
    let jsqrYukleme = null;

    function jsqrYukle() {
        if (window.jsQR) return Promise.resolve();
        if (jsqrYukleme) return jsqrYukleme;
        jsqrYukleme = new Promise((tamam, hata) => {
            const s = document.createElement("script");
            s.src = JSQR_URL;
            s.async = true;
            s.onload = () => (window.jsQR ? tamam() : hata(new Error("QR okuyucu yüklenemedi. İnternet bağlantısını kontrol edin.")));
            s.onerror = () => {
                jsqrYukleme = null;
                s.remove();
                hata(new Error("QR okuyucu yüklenemedi. İnternet bağlantısını kontrol edin."));
            };
            document.head.appendChild(s);
        });
        return jsqrYukleme;
    }

    async function yerlesikDedektor() {
        if (!("BarcodeDetector" in window)) return null;
        try {
            const bicimler = await window.BarcodeDetector.getSupportedFormats();
            return bicimler.includes("qr_code") ? new window.BarcodeDetector({ formats: ["qr_code"] }) : null;
        } catch (e) { return null; }
    }

    function kameraHatasi(e) {
        const ad = e && e.name;
        if (ad === "NotAllowedError" || ad === "SecurityError") return "Kamera izni verilmedi. Adres çubuğundaki kamera simgesinden izin verin.";
        if (ad === "NotFoundError" || ad === "OverconstrainedError") return "Kamera bulunamadı.";
        if (ad === "NotReadableError") return "Kamera başka bir uygulama tarafından kullanılıyor.";
        return (e && e.message) || "Kamera açılamadı.";
    }

    function olustur(video, kodBulundu) {
        let akis = null, dedektor = null, zaman = null, calisiyor = false, bekle = false;
        let sonKod = "", sonZaman = 0, mesgul = false;
        const tuval = document.createElement("canvas");
        const ctx = tuval.getContext("2d", { willReadFrequently: true });

        async function kareTara() {
            if (!calisiyor || bekle || mesgul || video.readyState < 2 || !video.videoWidth) return;
            mesgul = true;
            try {
                let metin = null;
                if (dedektor) {
                    const sonuc = await dedektor.detect(video);
                    metin = sonuc.length ? sonuc[0].rawValue : null;
                } else {
                    const olcek = Math.min(1, 640 / video.videoWidth);
                    tuval.width = Math.round(video.videoWidth * olcek);
                    tuval.height = Math.round(video.videoHeight * olcek);
                    ctx.drawImage(video, 0, 0, tuval.width, tuval.height);
                    const kare = ctx.getImageData(0, 0, tuval.width, tuval.height);
                    const sonuc = window.jsQR(kare.data, kare.width, kare.height, { inversionAttempts: "attemptBoth" });
                    metin = sonuc ? sonuc.data : null;
                }
                if (metin) {
                    const simdi = Date.now();
                    if (metin !== sonKod || simdi - sonZaman > AYNI_KOD_BEKLE_MS) {
                        sonKod = metin;
                        sonZaman = simdi;
                        if (navigator.vibrate) navigator.vibrate(80);
                        kodBulundu(metin);
                    }
                }
            } catch (e) { /* tek bir kare okunamadı; sonraki kareyle devam */ }
            mesgul = false;
        }

        return {
            get acik() { return calisiyor; },

            async baslat() {
                if (calisiyor) return;
                if (!window.isSecureContext) throw new Error("Kamera sadece https veya localhost (127.0.0.1) adresinde çalışır.");
                if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) throw new Error("Bu tarayıcı kamerayı desteklemiyor.");
                dedektor = await yerlesikDedektor();
                if (!dedektor) await jsqrYukle();
                try {
                    akis = await navigator.mediaDevices.getUserMedia({
                        audio: false,
                        video: { facingMode: { ideal: "environment" }, width: { ideal: 1280 }, height: { ideal: 720 } },
                    });
                } catch (e) {
                    throw new Error(kameraHatasi(e));
                }
                video.setAttribute("playsinline", "");
                video.muted = true;
                video.srcObject = akis;
                try { await video.play(); } catch (e) { /* otomatik oynatma; görüntü yine gelir */ }
                calisiyor = true;
                bekle = false;
                zaman = setInterval(kareTara, TARAMA_MS);
            },

            /** Sonuç ekranı açıkken taramayı durdurur; görüntü açık kalır. */
            beklet(durum) { bekle = !!durum; },

            durdur() {
                calisiyor = false;
                clearInterval(zaman);
                zaman = null;
                if (akis) akis.getTracks().forEach(t => t.stop());
                akis = null;
                video.srcObject = null;
            },
        };
    }

    DC.qrKamera = { olustur };
})(window.DC);
