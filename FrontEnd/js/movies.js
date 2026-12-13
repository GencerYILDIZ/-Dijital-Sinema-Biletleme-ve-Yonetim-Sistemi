/* =====================================================================
   Filmler: Vizyondakiler / Yakında sekmeleri, tür filtresi,
   canlı arama (ok tuşları + Enter), film kartları, film detay penceresi.
   ===================================================================== */
(function (DC) {
    "use strict";

    let kategori = "vizyon";
    let tur = "";
    let filmler = [];
    let aramaSonuc = [];
    let aramaIndex = -1;
    let aramaZaman = null;
    let istekNo = 0;

    const movies = {
        get kategori() { return kategori; },

        /** Listede yüklü bir filmin adı (kayıt uyarısında kullanılır). */
        ad(id) {
            const f = filmler.find(x => x.id === id) || aramaSonuc.find(x => x.id === id);
            return f ? f.ad : "";
        },

        async yukle() {
            const kutu = document.getElementById("movie-list-container");
            const no = ++istekNo;
            const q = document.getElementById("searchInput").value.trim();
            const params = new URLSearchParams({ kategori });
            if (tur) params.set("tur", tur);
            if (q) params.set("q", q);
            try {
                const r = await DC.api("/filmler/?" + params);
                if (no !== istekNo) return;   // daha yeni bir istek var
                filmler = r.filmler;
                movies.ciz(filmler);
            } catch (e) {
                kutu.innerHTML = `<div class="col-12 text-center text-danger py-5">${DC.esc(e.message)}</div>`;
            }
        },

        async turleriYukle() {
            try {
                const { turler } = await DC.api("/turler/");
                const kutu = document.getElementById("genreChips");
                kutu.innerHTML = `<button class="btn btn-sm dc-chip btn-purple" data-tur="">Tümü</button>` +
                    turler.map(t => `<button class="btn btn-sm dc-chip btn-outline-secondary text-white" data-tur="${DC.esc(t.slug)}">${DC.esc(t.ad)}</button>`).join("");
                kutu.querySelectorAll("button").forEach(b => b.addEventListener("click", () => {
                    tur = b.dataset.tur;
                    kutu.querySelectorAll("button").forEach(x => x.className = "btn btn-sm dc-chip " + (x === b ? "btn-purple" : "btn-outline-secondary text-white"));
                    movies.yukle();
                }));
            } catch (e) { /* sessiz */ }
        },

        setCategory(k) {
            kategori = k;
            document.getElementById("btnVizyon").className = "btn px-4 " + (k === "vizyon" ? "btn-purple" : "btn-outline-light");
            document.getElementById("btnYakinda").className = "btn px-4 " + (k === "yakinda" ? "btn-purple" : "btn-outline-light");
            movies.yukle();
        },

        ciz(liste) {
            const kutu = document.getElementById("movie-list-container");
            if (!liste.length) {
                kutu.innerHTML = `<div class="col-12 text-center text-secondary py-5">Arama kriterlerine uygun film bulunamadı.</div>`;
                return;
            }
            kutu.innerHTML = liste.map(f => {
                const vizyonda = f.vizyon_durumu === "vizyon";
                const buton = vizyonda
                    ? (f.seans_var
                        ? `<button class="btn btn-purple btn-lg mt-auto w-100 fw-bold py-2" onclick="DC.booking.open(${f.id})"><i class="fa-solid fa-ticket me-2"></i>Seç &amp; Koltuk Al</button>`
                        : `<button class="btn btn-outline-secondary btn-lg mt-auto w-100 py-2" disabled>Seans yok</button>`)
                    : `<button class="btn btn-outline-secondary btn-lg mt-auto w-100 py-2" disabled>Çok Yakında${f.vizyon_tarihi ? " · " + new Date(f.vizyon_tarihi).toLocaleDateString("tr-TR", { day: "numeric", month: "long" }) : ""}</button>`;
                const puan = vizyonda && f.puan ? f.puan.toFixed(1) : "Yakında";
                const dil = movies.dilRozetleri(f);
                return `
                <div class="col-xl-3 col-lg-4 col-md-6 col-6">
                    <div class="movie-card h-100 d-flex flex-column">
                        <div class="poster-sarmal">
                            ${DC.afisHtml(f, "poster-kart", `onclick="DC.movies.detay(${f.id})" role="button" tabindex="0"`)}
                            ${f.fragman_url ? `<a class="fragman-rozet" href="${DC.esc(f.fragman_url)}" target="_blank" rel="noopener" title="Fragmanı YouTube'da izle" aria-label="${DC.esc(f.ad)} fragmanını YouTube'da izle"><i class="fa-brands fa-youtube"></i><span>Fragman</span></a>` : ""}
                        </div>
                        <div class="card-body d-flex flex-column p-3">
                            <div class="d-flex justify-content-between align-items-center mb-2">
                                <span class="badge bg-purple"><i class="fa-solid fa-star me-1"></i>${puan}</span>
                                <span class="d-flex gap-2 align-items-center"><span class="yas-badge">${DC.esc(f.yas_siniri_metin)}</span><span class="small text-secondary">${f.sure_dk} dk</span></span>
                            </div>
                            <h5 class="card-title text-white fs-6 fw-bold mb-1 cursor-pointer" onclick="DC.movies.detay(${f.id})">${DC.esc(f.ad)}</h5>
                            <p class="card-text text-secondary small mb-2"><strong>Tür:</strong> ${DC.esc(f.turler.join(", "))}</p>
                            ${dil}
                            ${buton}
                        </div>
                    </div>
                </div>`;
            }).join("");
        },

        /** Filmin desteklediği diller (yöneticinin film ayarı): "TR Dublaj" / "Altyazılı" rozetleri ve dublaj yoksa uyarı. */
        dilRozetleri(f, buyuk) {
            if (f.vizyon_durumu === "arsiv" || !(f.dublaj || f.altyazi)) return `<div class="dil-satiri mb-3"></div>`;
            const r = [];
            if (f.dublaj) r.push(`<span class="dil-rozet dublaj"><i class="fa-solid fa-microphone me-1"></i>TR Dublaj</span>`);
            if (f.altyazi) r.push(`<span class="dil-rozet altyazi"><i class="fa-solid fa-closed-captioning me-1"></i>Altyazılı</span>`);
            const not = !f.dublaj
                ? `<div class="dil-not"><i class="fa-solid fa-circle-info me-1"></i>Bu filmde Türkçe dublaj yoktur${buyuk ? "; tüm seanslar orijinal dilde, Türkçe altyazılıdır" : ""}.</div>`
                : (!f.altyazi && buyuk ? `<div class="dil-not"><i class="fa-solid fa-circle-info me-1"></i>Bu film yalnızca Türkçe dublajlı gösteriliyor.</div>` : "");
            return `<div class="dil-satiri mb-3">${r.join("")}${not}</div>`;
        },

        // ------------------------------------------------ canlı arama
        focusSearch() {
            DC.go("home");
            setTimeout(() => {
                document.getElementById("movies").scrollIntoView({ behavior: "smooth" });
                document.getElementById("searchInput").focus();
            }, 50);
        },

        clearSearch() {
            const input = document.getElementById("searchInput");
            input.value = "";
            document.getElementById("clearSearchBtn").style.display = "none";
            document.getElementById("searchResultsDropdown").style.display = "none";
            aramaIndex = -1;
            movies.yukle();
        },

        async _dropdown(q) {
            const dd = document.getElementById("searchResultsDropdown");
            try {
                const r = await DC.api(`/filmler/?kategori=${kategori}&q=${encodeURIComponent(q)}&limit=8`);
                if (document.getElementById("searchInput").value.trim() !== q) return;
                aramaSonuc = r.filmler;
                aramaIndex = -1;
                dd.innerHTML = aramaSonuc.length
                    ? aramaSonuc.map((f, i) => `
                        <a class="dropdown-item text-white cursor-pointer py-2 border-bottom border-secondary d-flex align-items-center" data-i="${i}">
                            ${f.afis ? `<img src="${DC.esc(f.afis)}" width="30" height="42" class="me-2 rounded" style="object-fit:cover" alt="">` : `<span class="me-2 rounded bg-secondary d-inline-flex align-items-center justify-content-center" style="width:30px;height:42px"><i class="fa-solid fa-film"></i></span>`}
                            <span><span class="fw-bold d-block">${DC.esc(f.ad)}</span><span class="small text-secondary">${DC.esc(f.turler.join(", "))}</span></span>
                        </a>`).join("")
                    : `<span class="dropdown-item text-secondary">Sonuç bulunamadı</span>`;
                dd.querySelectorAll("[data-i]").forEach(a => a.addEventListener("click", () => movies._sec(+a.dataset.i)));
                dd.style.display = "block";
            } catch (e) { dd.style.display = "none"; }
        },

        _sec(i) {
            const f = aramaSonuc[i];
            if (!f) return;
            document.getElementById("searchInput").value = f.ad;
            document.getElementById("searchResultsDropdown").style.display = "none";
            movies.ciz([f]);
        },

        _vurgula() {
            document.querySelectorAll("#searchResultsDropdown [data-i]").forEach((el, i) => el.classList.toggle("active-item", i === aramaIndex));
        },

        async detay(id) {
            if (!DC.state.user) {
                DC.auth.uyelikGerekli(() => movies.detay(id), movies.ad(id));
                return;
            }
            const govde = document.getElementById("filmModalBody");
            govde.innerHTML = `<div class="text-center py-5"><div class="spinner-border text-purple"></div></div>`;
            DC.modal("filmModal").show();
            try {
                const [{ film }, seans] = await Promise.all([
                    DC.api(`/filmler/${id}/`),
                    DC.api(`/filmler/${id}/seanslar/`),
                ]);
                document.getElementById("filmModalTitle").textContent = film.ad;
                const gunler = seans.gunler.filter(g => g.seanslar.length);
                const seansHtml = film.vizyon_durumu !== "vizyon"
                    ? `<p class="text-warning">Bu film yakında vizyona girecek.</p>`
                    : gunler.length
                        ? gunler.slice(0, 3).map(g => `
                            <div class="mb-2"><span class="small fw-bold me-2">${DC.esc(g.gun)} (${g.gosterim}):</span>
                            ${g.seanslar.map(s => `<span class="badge seans-rozet me-1 mb-1">${s.saat} · ${DC.esc(s.salon)} · <span class="dil-yazi ${s.dil}">${DC.esc(s.dil_kisa)}</span></span>`).join("")}</div>`).join("")
                        : `<p class="text-secondary">Önümüzdeki günlerde seans bulunmuyor.</p>`;
                govde.innerHTML = `
                    <div class="row g-4">
                        <div class="col-md-4 col-sm-5 mx-auto" style="max-width:280px">${DC.afisHtml(film, "rounded-3")}</div>
                        <div class="col-md-8">
                            <div class="d-flex gap-2 flex-wrap mb-3">
                                ${film.turler.map(t => `<span class="badge bg-purple">${DC.esc(t)}</span>`).join("")}
                                <span class="yas-badge">${DC.esc(film.yas_siniri_metin)}</span>
                                <span class="badge bg-dark border border-secondary"><i class="fa-regular fa-clock me-1"></i>${film.sure_dk} dk</span>
                                ${film.puan ? `<span class="badge bg-dark border border-secondary"><i class="fa-solid fa-star text-warning me-1"></i>${film.puan.toFixed(1)}</span>` : ""}
                            </div>
                            <p>${DC.esc(film.konu || "Konu bilgisi eklenmemiş.")}</p>
                            ${film.yonetmen ? `<p class="small mb-1"><strong>Yönetmen:</strong> ${DC.esc(film.yonetmen)}</p>` : ""}
                            ${film.oyuncular.length ? `<p class="small"><strong>Oyuncular:</strong> ${DC.esc(film.oyuncular.join(", "))}</p>` : ""}
                            ${film.fragman_url ? `<a href="${DC.esc(film.fragman_url)}" target="_blank" rel="noopener" class="btn btn-sm btn-outline-light mb-3"><i class="fa-brands fa-youtube me-1 text-danger"></i>Fragmanı YouTube'da izle</a>` : ""}
                            <h6 class="mt-3">Seanslar</h6>
                            ${movies.dilRozetleri(film, true)}
                            ${seansHtml}
                            ${film.vizyon_durumu === "vizyon" && gunler.length ? `<button class="btn btn-purple mt-3 px-4" onclick="DC.modal('filmModal').hide(); DC.booking.open(${film.id})"><i class="fa-solid fa-ticket me-2"></i>Bilet Al</button>` : ""}
                        </div>
                    </div>`;
            } catch (e) {
                govde.innerHTML = `<div class="text-danger">${DC.esc(e.message)}</div>`;
            }
        },

        baglan() {
            const input = document.getElementById("searchInput");
            const dd = document.getElementById("searchResultsDropdown");
            const temizle = document.getElementById("clearSearchBtn");

            input.addEventListener("input", () => {
                const q = input.value.trim();
                temizle.style.display = q ? "block" : "none";
                clearTimeout(aramaZaman);
                if (!q) { dd.style.display = "none"; movies.yukle(); return; }
                aramaZaman = setTimeout(() => movies._dropdown(q), 200);
            });
            input.addEventListener("keydown", e => {
                const n = aramaSonuc.length;
                if (e.key === "ArrowDown" && n) { e.preventDefault(); aramaIndex = (aramaIndex + 1) % n; movies._vurgula(); }
                else if (e.key === "ArrowUp" && n) { e.preventDefault(); aramaIndex = (aramaIndex - 1 + n) % n; movies._vurgula(); }
                else if (e.key === "Enter") {
                    e.preventDefault();
                    if (dd.style.display === "block" && aramaIndex >= 0) movies._sec(aramaIndex);
                    else { dd.style.display = "none"; movies.yukle(); }
                } else if (e.key === "Escape") { dd.style.display = "none"; }
            });
            document.getElementById("searchBtn").addEventListener("click", () => { dd.style.display = "none"; movies.yukle(); });
            document.addEventListener("click", e => {
                if (!input.contains(e.target) && !dd.contains(e.target) && !temizle.contains(e.target)) dd.style.display = "none";
            });
        },
    };

    DC.movies = movies;
})(window.DC);
