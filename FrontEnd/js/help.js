/* =====================================================================
   AI Entegreli Yardım ve Destek: hazır sorulu destek botu (yerel Gemma),
   destek talebi açma ve talep sohbeti ("Destek Taleplerim").
   Kullanıcı serbest metin YAZAMAZ; sadece soru butonlarına tıklar ve
   sunucuya sorunun kimliği (ID) gider.
   ===================================================================== */
(function (DC) {
    "use strict";

    let baslangicSorulari = [];
    let basladi = false;
    let acikTalep = null;       // açık sohbetin talep id'si
    let sohbetYoklama = null;

    function mesajEkle(html, tur) {
        const kutu = document.getElementById("chatBox");
        const el = document.createElement("div");
        el.className = `dc-msg ${tur}`;
        el.innerHTML = html;
        kutu.appendChild(el);
        kutu.scrollTop = kutu.scrollHeight;
        return el;
    }

    function botBaslik() {
        return `<div class="dc-bot-head"><img src="${window.DC_CONFIG.logo}" alt="">DuckCine Asistan</div>`;
    }

    function secenekleriCiz(liste, baslangicaDon = true) {
        const kutu = document.getElementById("chatOptions");
        kutu.innerHTML = liste.map(q => `<button class="btn btn-outline-light btn-sm" data-id="${q.id}">${DC.esc(q.soru)}</button>`).join("") +
            (baslangicaDon ? `<button class="btn btn-outline-secondary btn-sm" data-bas="1"><i class="fa-solid fa-list me-1"></i>Tüm sorular</button>` : "");
        kutu.querySelectorAll("[data-id]").forEach(b => b.addEventListener("click", () => help.sor(+b.dataset.id, b.textContent)));
        const bas = kutu.querySelector("[data-bas]");
        if (bas) bas.addEventListener("click", () => secenekleriCiz(baslangicSorulari, false));
    }

    const help = {
        async ac() {
            help.formuGuncelle();
            if (acikTalep) help._yoklamaBaslat();
            if (basladi) return;
            basladi = true;
            const u = DC.state.user;
            mesajEkle(`${botBaslik()}Merhaba${u ? " " + DC.esc(u.ad_soyad.split(" ")[0]) : ""}! 🦆 Ben DuckCine asistanı. Aşağıdan bir soru seç, hemen yardımcı olayım.`, "bot");
            try {
                baslangicSorulari = (await DC.api("/destek/sorular/")).sorular;
                secenekleriCiz(baslangicSorulari, false);
            } catch (e) {
                mesajEkle(`${botBaslik()}${DC.esc(e.message)}`, "bot");
            }
        },

        async sor(id, metin) {
            mesajEkle(DC.esc(metin), "user");
            document.getElementById("chatOptions").innerHTML = "";
            const yaziyor = mesajEkle(`${botBaslik()}<span class="typing"><span></span><span></span><span></span></span>`, "bot");
            // Yerel model ilk soruda belleğe yüklenirken biraz sürebilir
            const uzunBekleme = setTimeout(() => {
                yaziyor.insertAdjacentHTML("beforeend", `<span class="src">Asistan hazırlanıyor, ilk cevap biraz sürebilir…</span>`);
            }, 6000);
            try {
                const r = await DC.api("/destek/bot/", { method: "POST", body: { soru_id: id } });
                const kaynak = r.kaynak === "gemma" ? "Yapay zekâ asistanı (Gemma) · onaylı bilgiye dayanır" : "Hazır cevap";
                yaziyor.innerHTML = `${botBaslik()}${DC.esc(r.cevap)}<span class="src">${kaynak}</span>`;
                secenekleriCiz(r.ilgili_sorular);
            } catch (e) {
                yaziyor.innerHTML = `${botBaslik()}<span class="text-danger">${DC.esc(e.message)}</span>`;
                secenekleriCiz(baslangicSorulari, false);
            }
            clearTimeout(uzunBekleme);
            document.getElementById("chatBox").scrollTop = 1e9;
        },

        showForm() {
            const kart = document.getElementById("helpFormCard");
            kart.style.display = "";
            help.formuGuncelle();
            kart.scrollIntoView({ behavior: "smooth", block: "start" });
        },

        formuGuncelle() {
            document.querySelectorAll(".js-guest-only").forEach(el => (el.style.display = DC.state.user ? "none" : ""));
            document.getElementById("taleplerimKart").style.display = DC.state.user ? "" : "none";
            if (DC.state.user) help.talepleriYukle();
            else help.talepKapat();
        },

        // ------------------------------------------------ destek taleplerim
        async talepleriYukle() {
            const kutu = document.getElementById("taleplerimListe");
            if (!DC.state.user) return;
            try {
                const r = await DC.api("/destek/taleplerim/");
                if (!r.talepler.length) {
                    kutu.innerHTML = `<div class="text-secondary small py-2">Henüz destek talebiniz yok. Asistan sorunuzu çözemezse “Yeni Talep” ile ekibimize yazabilirsiniz.</div>`;
                    return;
                }
                kutu.innerHTML = r.talepler.map(t => {
                    const [durum, renk] = DC.destekDurum[t.durum] || [t.durum_metin, "secondary"];
                    return `<button type="button" class="talep-satir ${t.id === acikTalep ? "aktif" : ""}" onclick="DC.help.talepAc(${t.id})">
                        <div class="d-flex justify-content-between gap-2 align-items-start">
                            <div class="min-w-0">
                                <div class="fw-semibold text-white text-truncate">${DC.esc(t.konu)}</div>
                                <div class="small text-secondary text-truncate">${t.son_yazan === "kullanici" ? "Siz: " : ""}${DC.esc(t.son_mesaj)}</div>
                            </div>
                            <div class="text-end flex-shrink-0">
                                ${t.okunmamis ? `<span class="badge rounded-pill bg-danger mb-1">${t.okunmamis} yeni</span><br>` : ""}
                                <span class="badge bg-${renk} bg-opacity-25 text-${renk} border border-${renk}">${durum}</span>
                            </div>
                        </div>
                        <div class="small text-secondary mt-1">${t.talep_no} · ${DC.goreceZaman(t.son_hareket)}</div>
                    </button>`;
                }).join("");
            } catch (e) {
                kutu.innerHTML = `<div class="text-danger small">${DC.esc(e.message)}</div>`;
            }
        },

        async talepAc(id, kaydir = true) {
            if (!DC.state.user) { DC.auth.girisAc(() => { DC.go("help"); help.talepAc(id); }, "Destek talebinizi görmek için giriş yapın."); return; }
            const kart = document.getElementById("talepSohbetKart");
            const ilkAcilis = acikTalep !== id;
            acikTalep = id;
            kart.style.display = "";
            if (ilkAcilis) document.getElementById("talepMesajlar").innerHTML = `<div class="text-center py-4"><div class="spinner-border spinner-border-sm text-purple"></div></div>`;
            if (kaydir) kart.scrollIntoView({ behavior: "smooth", block: "start" });
            await help._sohbetYenile(true);
            help._yoklamaBaslat();
            help.talepleriYukle();
            DC.notif.yukle();       // bu talebin bildirimleri okundu oldu → rozet güncellensin
        },

        async _sohbetYenile(zorla) {
            if (!acikTalep) return;
            try {
                const r = await DC.api(`/destek/taleplerim/${acikTalep}/`, { sessiz: true });
                const t = r.talep;
                const [durum, renk] = DC.destekDurum[t.durum] || [t.durum_metin, "secondary"];
                document.getElementById("talepSohbetKonu").textContent = t.konu;
                document.getElementById("talepSohbetAlt").textContent = `${t.talep_no} · ${DC.tarihSaat(t.tarih)} tarihinde açıldı`;
                const rozet = document.getElementById("talepSohbetDurum");
                rozet.className = `badge bg-${renk} bg-opacity-25 text-${renk} border border-${renk}`;
                rozet.textContent = durum;
                const kutu = document.getElementById("talepMesajlar");
                const imza = r.mesajlar.length + "|" + t.durum;
                if (!zorla && kutu.dataset.imza === imza) return;
                const yeniVar = kutu.dataset.imza && kutu.dataset.imza !== imza;
                kutu.dataset.imza = imza;
                kutu.innerHTML = DC.destekMesajlariHtml(r.mesajlar, "kullanici") +
                    (t.durum === "cozuldu" ? `<div class="dm-not"><i class="fa-solid fa-circle-check text-success me-1"></i>Bu talep çözüldü olarak işaretlendi. Yazmaya devam ederseniz yeniden açılır.</div>` : "");
                kutu.scrollTop = kutu.scrollHeight;
                if (yeniVar) { help.talepleriYukle(); DC.notif.yukle(); }
            } catch (e) {
                if (zorla) document.getElementById("talepMesajlar").innerHTML = `<div class="text-danger small">${DC.esc(e.message)}</div>`;
            }
        },

        _yoklamaBaslat() {
            clearInterval(sohbetYoklama);
            sohbetYoklama = setInterval(() => {
                if (DC.state.view !== "help" || !acikTalep || document.hidden) return;
                help._sohbetYenile(false);
            }, 15000);
        },

        talepKapat() {
            acikTalep = null;
            clearInterval(sohbetYoklama);
            const kart = document.getElementById("talepSohbetKart");
            kart.style.display = "none";
            document.getElementById("talepMesajlar").dataset.imza = "";
            document.querySelectorAll(".talep-satir.aktif").forEach(b => b.classList.remove("aktif"));
        },

        baglan() {
            const yf = document.getElementById("talepYanitForm");
            yf.addEventListener("submit", async e => {
                e.preventDefault();
                const btn = yf.querySelector("[type=submit]");
                const metin = yf.metin.value.trim();
                const hataKutu = document.getElementById("talepYanitHata");
                hataKutu.textContent = "";
                if (!metin || !acikTalep) return;
                btn.disabled = true;
                try {
                    await DC.api(`/destek/taleplerim/${acikTalep}/`, { method: "POST", body: { metin } });
                    yf.reset();
                    await help._sohbetYenile(true);
                    help.talepleriYukle();
                } catch (err) { hataKutu.textContent = err.message; }
                finally { btn.disabled = false; yf.metin.focus(); }
            });
            // Ctrl+Enter ile gönder
            yf.metin.addEventListener("keydown", e => { if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) yf.requestSubmit(); });

            document.getElementById("helpTicketForm").addEventListener("submit", async e => {
                e.preventDefault();
                const f = e.target, btn = f.querySelector("[type=submit]");
                const veri = DC.formVeri(f);
                if (DC.state.user) { delete veri.ad; delete veri.email; }
                DC.butonYukleniyor(btn, true, "Gönderiliyor...");
                try {
                    const r = await DC.api("/destek/", { method: "POST", body: veri });
                    f.reset();
                    DC.formHataTemizle(f);
                    document.getElementById("helpFormCard").style.display = "none";
                    DC.toast(r.mesaj);
                    if (DC.state.user) {
                        help.talepAc(r.id);
                    } else {
                        mesajEkle(`${botBaslik()}Mesajın ekibimize iletildi. Yanıtımızı e-posta adresine göndereceğiz. 💜`, "bot");
                    }
                } catch (err) { DC.formHataGoster(f, err); }
                finally { DC.butonYukleniyor(btn, false); }
            });
        },
    };

    DC.help = help;
})(window.DC);
