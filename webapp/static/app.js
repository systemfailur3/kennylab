/* ==========================================================
   KENNYLAB WEBAPP — Premium Liquid Glass + RED-4 Soft Glow
   Updated: Player, Cart, Favorites, CryptoBot, PayPal
   BLOCK 1/8 — CORE, INIT, LOADERS
   ========================================================== */

/* Telegram WebApp interface */
const tg = window.Telegram.WebApp;

/* LOCAL STORAGE KEYS */
const CART_KEY = "kennylab_cart_v2";
const FAV_KEY  = "kennylab_favorites_v2";

/* GLOBAL STATE */
const state = {
    beats: [],
    cart: [],
    favorites: [],
    audio: null,
    currentIndex: -1,
    dragging: false,
    isPlaying: false,
};

/* ==========================================================
   INIT
   ========================================================== */
async function init() {
    // Telegram environment ready
    tg.ready();
    tg.expand();

    // Load local storage
    loadCart();
    loadFavorites();

    // Load beat list
    await loadBeats();

    // Render beats
    renderBeats();

    // Setup player logic
    setupPlayer();

    // Setup beats horizontal nav (arrows + swipe, one card at a time) - after render
    setupBeatsNav();

    // Update UI elements
    updateCartUI();
    updateFavoritesUI();

    // Bind buttons, drawers, modals
    bindUIEvents();
}

/* Run */
document.addEventListener("DOMContentLoaded", init);


/* ==========================================================
   LOAD BEATS FROM BACKEND
   ========================================================== */
async function loadBeats() {
    try {
        const res = await fetch("/api/beats");
        const data = await res.json();
        state.beats = data || [];
    } catch (err) {
        console.error("Error loading beats:", err);
    }
}

/* ==========================================================
   LOCAL STORAGE — CART
   ========================================================== */
function loadCart() {
    try {
        const raw = localStorage.getItem(CART_KEY);
        state.cart = raw ? JSON.parse(raw) : [];
        if (!Array.isArray(state.cart)) state.cart = [];
    } catch {
        state.cart = [];
    }
}

function saveCart() {
    localStorage.setItem(CART_KEY, JSON.stringify(state.cart));
}

/* ==========================================================
   LOCAL STORAGE — FAVORITES
   ========================================================== */
function loadFavorites() {
    try {
        const raw = localStorage.getItem(FAV_KEY);
        state.favorites = raw ? JSON.parse(raw) : [];
        if (!Array.isArray(state.favorites)) state.favorites = [];
    } catch {
        state.favorites = [];
    }
}

function saveFavorites() {
    localStorage.setItem(FAV_KEY, JSON.stringify(state.favorites));
}

/* ==========================================================
   BASIC UI HELPERS
   ========================================================== */
function showToast(msg) {
    const t = document.getElementById("toast");
    if (!t) return;
    t.textContent = msg;
    t.classList.add("show");

    setTimeout(() => {
        t.classList.remove("show");
    }, 2000);
}

function makeMeta(beat) {
    const arr = [];
    if (beat.genre) arr.push(beat.genre);
    if (beat.bpm) arr.push(`${beat.bpm} BPM`);
    if (beat.key) arr.push(beat.key);
    return arr.join(" • ");
}
/* ==========================================================
   BLOCK 2/8 — RENDER BEATS + FAVORITES + SEARCH
   ========================================================== */

/* RENDER BEATS GRID */
function renderBeats() {
    const grid = document.getElementById("beats-grid");
    if (!grid) return;

    grid.innerHTML = "";

    const query = document.getElementById("search-input")?.value.toLowerCase() || "";

    state.beats
        .filter(beat =>
            !query ||
            beat.title.toLowerCase().includes(query) ||
            (beat.genre || "").toLowerCase().includes(query) ||
            (beat.mood || "").toLowerCase().includes(query)
        )
        .forEach((beat, index) => {
            const card = document.createElement("div");
            card.className = "beat-card soft-pop";

            /* FAVORITE */
            const fav = document.createElement("div");
            fav.className = "fav-btn";
            fav.dataset.beatId = beat.id;
            const isFav = state.favorites.includes(beat.id);
            fav.textContent = isFav ? "★" : "☆";
            if (isFav) fav.classList.add("active");
            fav.addEventListener("click", (e) => {
                e.stopPropagation();
                toggleFavorite(beat.id);
            });

            /* COVER */
            const cover = document.createElement("img");
            cover.src = `/media/cover/${beat.id}`;
            cover.className = "beat-cover";

            /* TITLE */
            const title = document.createElement("div");
            title.className = "beat-title";
            title.textContent = beat.title;

            /* META */
            const meta = document.createElement("div");
            meta.className = "beat-meta";
            meta.textContent = makeMeta(beat);

            /* BUILD CARD */
            const coverWrap = document.createElement("div");
            coverWrap.className = "beats-wrapper";
            coverWrap.appendChild(cover);
            
            // Click on cover to play
            coverWrap.addEventListener("click", () => {
                openPlayer(index);
            });

            card.appendChild(coverWrap);   // 1: cover
            card.appendChild(fav);         // 2: favourite button
            card.appendChild(title);       // 3: title
            card.appendChild(meta);        // 4: meta
            
            // Add Buy button only
            const actions = document.createElement("div");
            actions.className = "beat-actions";
            
            const buyBtn = document.createElement("button");
            buyBtn.textContent = "Buy";
            buyBtn.addEventListener("click", (e) => {
                e.stopPropagation();
                openLicenseModal(beat);
            });
            
            actions.appendChild(buyBtn);
            card.appendChild(actions);

            grid.appendChild(card);
        });

    // Setup navigation after rendering
    setTimeout(() => {
        if (typeof setupBeatsNav === 'function') {
            setupBeatsNav();
        } else {
            // Fallback: show first card if setupBeatsNav not ready
            const cards = grid.querySelectorAll(".beat-card");
            if (cards.length > 0) {
                cards[0].classList.add("active");
            }
        }
    }, 100);
}

/* ==========================================================
   FAVORITES SYSTEM
   ========================================================== */

function toggleFavorite(id) {
    const idx = state.favorites.indexOf(id);
    const wasAdded = idx < 0;
    
    if (idx >= 0) {
        state.favorites.splice(idx, 1);
    } else {
        state.favorites.push(id);
    }

    saveFavorites();
    
    // Update favorite button state without re-rendering all cards
    const favBtns = document.querySelectorAll(".fav-btn");
    favBtns.forEach(favBtn => {
        const beatId = favBtn.dataset.beatId;
        // Compare as strings to handle type differences
        if (String(beatId) === String(id)) {
            const isFav = state.favorites.includes(id);
            favBtn.textContent = isFav ? "★" : "☆";
            if (isFav) {
                favBtn.classList.add("active");
            } else {
                favBtn.classList.remove("active");
            }
        }
    });
    
    // Also update player fav button if currently playing this beat
    const currentBeat = state.beats[state.currentIndex];
    if (currentBeat && currentBeat.id === id) {
        updatePlayerFavButton(wasAdded);
    }
    
    updateFavoritesUI();
}

/* FAVORITES DRAWER */
function updateFavoritesUI() {
    const box = document.getElementById("favorites-items");
    if (!box) return;

    box.innerHTML = "";

    if (!state.favorites.length) {
        box.innerHTML = `<div class="empty-msg">No favorites yet</div>`;
        return;
    }

    const list = state.beats.filter(b => state.favorites.includes(b.id));

    list.forEach(beat => {
        const row = document.createElement("div");
        row.className = "drawer-item";

        row.innerHTML = `
            <div class="drawer-item-left">
                <div class="drawer-item-title">${beat.title}</div>
                <div class="drawer-item-sub">${makeMeta(beat)}</div>
            </div>
            <button class="drawer-remove">✕</button>
        `;

        row.querySelector(".drawer-remove").onclick = (e) => {
            e.stopPropagation();
            toggleFavorite(beat.id);
        };

        row.onclick = () => {
            openLicenseModal(beat);
        };

        box.appendChild(row);
    });
}

/* ==========================================================
   SEARCH BAR
   ========================================================== */

const searchInput = document.getElementById("search-input");
if (searchInput) {
    searchInput.addEventListener("input", renderBeats);
}

const resetFilters = document.getElementById("reset-filters");
if (resetFilters) {
    resetFilters.addEventListener("click", () => {
        searchInput.value = "";
        renderBeats();
    });
}
/* ==========================================================
   BLOCK 3/8 — PREMIUM PLAYER SYSTEM
   ========================================================== */

function setupPlayer() {
    state.audio = document.getElementById("audio-player");
    state.playerBar = document.getElementById("player-bar") || document.querySelector(".player");

    if (!state.audio) {
        console.error("Audio element missing");
        return;
    }

    // the player is hidden until a track starts
    if (state.playerBar) {
        state.playerBar.classList.remove("player--visible");
    }

    state.audio.addEventListener("timeupdate", updateProgress);
    state.audio.addEventListener("ended", handleTrackEnd);
    

    /* PROGRESS BAR - Click and Drag Seek */
    const bar = document.querySelector(".player-progress");
    if (bar) {
        // Click to seek
        bar.addEventListener("click", (e) => {
            if (!state.audio.duration) return;
            if (state.dragging) return; // Don't seek on drag end click
            const rect = bar.getBoundingClientRect();
            const percent = Math.max(0, Math.min(1, (e.clientX - rect.left) / rect.width));
            state.audio.currentTime = percent * state.audio.duration;
        });
        
        // Mouse drag
        bar.addEventListener("mousedown", (e) => {
            if (!state.audio.duration) return;
            e.preventDefault();
            startProgressDrag(e, bar);
        });
        
        // Touch drag
        bar.addEventListener("touchstart", (e) => {
            if (!state.audio.duration) return;
            startProgressDrag(e.touches[0], bar);
        }, { passive: true });
    }

    /* THUMB DRAG (for expanded player) */
    const thumb = document.getElementById("player-progress-thumb");
    if (thumb) {
        thumb.addEventListener("mousedown", (e) => {
            if (!state.audio.duration) return;
            e.preventDefault();
            e.stopPropagation();
            startProgressDrag(e, bar);
        });
        
        thumb.addEventListener("touchstart", (e) => {
            if (!state.audio.duration) return;
            e.stopPropagation();
            startProgressDrag(e.touches[0], bar);
        }, { passive: true });
    }

    document.getElementById("player-play")?.addEventListener("click", togglePlay);
    document.getElementById("player-next")?.addEventListener("click", () => nextTrack());
    document.getElementById("player-prev")?.addEventListener("click", () => prevTrack());

    /* MINI PLAYER CONTROLS */
    const miniPlayBtn = document.getElementById("mini-play");
    const miniTrayBtn = document.getElementById("mini-tray");
    const untrayLine = document.getElementById("player-untray");
    
    // Mini play button
    if (miniPlayBtn) {
        miniPlayBtn.addEventListener("click", (e) => {
            e.stopPropagation();
            togglePlay();
            // Sync mini play button state
            if (state.isPlaying) {
                miniPlayBtn.classList.add("playing");
            } else {
                miniPlayBtn.classList.remove("playing");
            }
        });
    }
    
    // Tray line - toggle hide/show mini player with smooth animation
    if (untrayLine) {
        untrayLine.addEventListener("click", (e) => {
            e.stopPropagation();
            if (state.playerBar) {
                if (state.playerBar.classList.contains("player--hidden")) {
                    // Untraying - show the player
                    state.playerBar.classList.add("player--untraying");
                    state.playerBar.classList.remove("player--hidden");
                    
                    // Remove animation class after it completes
                    setTimeout(() => {
                        state.playerBar.classList.remove("player--untraying");
                    }, 400);
                } else {
                    // Traying - hide the player
                    state.playerBar.classList.add("player--traying");
                    
                    // Add hidden class after animation starts
                    setTimeout(() => {
                        state.playerBar.classList.add("player--hidden");
                        state.playerBar.classList.remove("player--traying");
                    }, 400);
                }
            }
        });
    }

    /* PLAYER HIDE/SHOW - Only for expanded player */
    const hideBtn = document.getElementById("player-hide");
    const showBtn = document.getElementById("player-show");
    
    if (hideBtn) {
        hideBtn.addEventListener("click", (e) => {
            e.stopPropagation();
            if (state.playerBar && state.playerBar.classList.contains("player--expanded")) {
                // Add collapse animation
                state.playerBar.classList.add("player--collapsing");
                
                // After animation ends, remove expanded and collapsing classes
                setTimeout(() => {
                    state.playerBar.classList.remove("player--expanded");
                    state.playerBar.classList.remove("player--collapsing");
                }, 500);
            }
        });
    }

    // Show button to expand player from mini player
    if (showBtn) {
        showBtn.addEventListener("click", () => {
            if (state.playerBar) {
                state.playerBar.classList.add("player--expanded");
            }
            showBtn.classList.remove("visible");
        });
    }
    
    // Click on mini player cover to expand
    if (state.playerBar) {
        const cover = state.playerBar.querySelector(".player-cover");
        if (cover) {
            cover.addEventListener("click", (e) => {
                // Don't trigger if already expanded or if clicking on buttons
                if (state.playerBar.classList.contains("player--expanded")) return;
                if (state.playerBar.classList.contains("player--hidden")) {
                    // If hidden, show it first with animation
                    state.playerBar.classList.add("player--untraying");
                    state.playerBar.classList.remove("player--hidden");
                    setTimeout(() => {
                        state.playerBar.classList.remove("player--untraying");
                    }, 400);
                    return;
                }
                if (e.target.closest("button")) return;
                
                // Expand player
                state.playerBar.classList.add("player--expanded");
                if (showBtn) {
                    showBtn.classList.remove("visible");
                }
            });
        }
    }

    /* PLAYER ACTION BUTTONS (Buy/Fav in expanded player) */
    const playerFavBtn = document.getElementById("player-fav-btn");
    const playerBuyBtn = document.getElementById("player-buy-btn");
    
    if (playerFavBtn) {
        playerFavBtn.addEventListener("click", (e) => {
            e.stopPropagation();
            const beat = state.beats[state.currentIndex];
            if (!beat) return;
            
            const wasNotFav = !state.favorites.includes(beat.id);
            toggleFavorite(beat.id);
            
            // Animate if we just added to favorites
            if (wasNotFav) {
                playerFavBtn.classList.add("fav-animating");
                setTimeout(() => {
                    playerFavBtn.classList.remove("fav-animating");
                }, 400);
            }
        });
    }
    
    if (playerBuyBtn) {
        playerBuyBtn.addEventListener("click", (e) => {
            e.stopPropagation();
            const beat = state.beats[state.currentIndex];
            if (!beat) return;
            
            openLicenseModal(beat);
        });
    }
}

function updatePlayerFavButton(animate = false) {
    const playerFavBtn = document.getElementById("player-fav-btn");
    if (!playerFavBtn) return;
    
    const beat = state.beats[state.currentIndex];
    if (!beat) return;
    
    const isFav = state.favorites.includes(beat.id);
    const iconSpan = playerFavBtn.querySelector(".action-icon");
    const textSpan = playerFavBtn.querySelector(".action-text");
    
    if (isFav) {
        playerFavBtn.classList.add("active");
        if (iconSpan) iconSpan.textContent = "★";
        if (textSpan) textSpan.textContent = "Favorited";
        
        // Add animation when adding to favorites
        if (animate) {
            playerFavBtn.classList.add("fav-animating");
            setTimeout(() => {
                playerFavBtn.classList.remove("fav-animating");
            }, 400);
        }
    } else {
        playerFavBtn.classList.remove("active");
        if (iconSpan) iconSpan.textContent = "☆";
        if (textSpan) textSpan.textContent = "Favorite";
    }
}

function setupBeatsNav() {
    const grid = document.getElementById("beats-grid");
    const prevBtn = document.getElementById("beats-prev");
    const nextBtn = document.getElementById("beats-next");
    const dotsContainer = document.getElementById("nav-dots");
    
    if (!grid) return;

    let currentIndex = 0;
    const cards = Array.from(grid.querySelectorAll(".beat-card"));
    if (!cards.length) return;

    // Haptic feedback helper - iPhone-style tactile vibration
    function hapticFeedback(type = 'light') {
        // Try Telegram WebApp haptic first (works better on iOS)
        if (window.Telegram?.WebApp?.HapticFeedback) {
            try {
                switch(type) {
                    case 'light':
                        Telegram.WebApp.HapticFeedback.impactOccurred('light');
                        break;
                    case 'medium':
                        Telegram.WebApp.HapticFeedback.impactOccurred('medium');
                        break;
                    case 'heavy':
                        Telegram.WebApp.HapticFeedback.impactOccurred('heavy');
                        break;
                    case 'tick':
                        Telegram.WebApp.HapticFeedback.selectionChanged();
                        break;
                }
            } catch(e) {}
        }
        // Fallback to vibration API
        if (window.navigator && window.navigator.vibrate) {
            switch(type) {
                case 'light':
                    navigator.vibrate(5);
                    break;
                case 'medium':
                    navigator.vibrate(10);
                    break;
                case 'heavy':
                    navigator.vibrate([10, 30, 10]);
                    break;
                case 'tick':
                    navigator.vibrate(3);
                    break;
            }
        }
    }

    // Update dots
    function updateDots() {
        if (!dotsContainer) return;
        const dots = dotsContainer.querySelectorAll(".nav-dot");
        dots.forEach((dot, idx) => {
            dot.classList.toggle("active", idx === currentIndex);
        });
    }

    function showCard(index) {
        // First remove active from ALL cards
        cards.forEach((card) => {
            card.classList.remove("active");
        });
        // Then add active to the target card
        if (cards[index]) {
            cards[index].classList.add("active");
        }
        currentIndex = index;
        updateDots();
    }

    function nextCard() {
        const nextIndex = (currentIndex + 1) % cards.length;
        showCard(nextIndex);
        hapticFeedback('tick');
    }

    function prevCard() {
        const prevIndex = (currentIndex - 1 + cards.length) % cards.length;
        showCard(prevIndex);
        hapticFeedback('tick');
    }

    // Initialize - show first card
    showCard(0);

    // Create navigation dots
    if (dotsContainer) {
        dotsContainer.innerHTML = "";
        cards.forEach((_, idx) => {
            const dot = document.createElement("button");
            dot.className = "nav-dot" + (idx === 0 ? " active" : "");
            dot.style.userSelect = "none";
            dot.style.webkitUserSelect = "none";
            dot.addEventListener("click", (e) => {
                e.preventDefault();
                if (idx !== currentIndex) {
                    showCard(idx);
                    hapticFeedback('light');
                }
            });
            dotsContainer.appendChild(dot);
        });
        
        // Drag navigation on dots container
        let dotsDragStartX = 0;
        let dotsDragging = false;
        let dotsStartIndex = 0;
        
        dotsContainer.style.userSelect = "none";
        dotsContainer.style.webkitUserSelect = "none";
        dotsContainer.style.touchAction = "pan-y";
        
        dotsContainer.addEventListener("touchstart", (e) => {
            dotsDragStartX = e.touches[0].clientX;
            dotsDragging = false;
            dotsStartIndex = currentIndex;
        }, { passive: true });
        
        dotsContainer.addEventListener("touchmove", (e) => {
            if (!dotsDragStartX) return;
            
            const touchX = e.touches[0].clientX;
            const deltaX = touchX - dotsDragStartX;
            
            if (Math.abs(deltaX) > 20) {
                dotsDragging = true;
                
                // Calculate target index based on drag
                const threshold = 50;
                const cardShift = Math.round(-deltaX / threshold);
                const targetIndex = Math.max(0, Math.min(cards.length - 1, dotsStartIndex + cardShift));
                
                if (targetIndex !== currentIndex) {
                    showCard(targetIndex);
                    hapticFeedback('tick');
                }
            }
        }, { passive: true });
        
        dotsContainer.addEventListener("touchend", () => {
            if (dotsDragging) {
                hapticFeedback('light');
            }
            dotsDragStartX = 0;
            dotsDragging = false;
        }, { passive: true });
    }

    // Button navigation
    prevBtn?.addEventListener("click", prevCard);
    nextBtn?.addEventListener("click", nextCard);
    
    // Touch drag navigation (hold and move)
    let touchStartX = 0;
    let touchStartY = 0;
    let isDragging = false;
    let dragOffset = 0;
    let lastTriggerIndex = currentIndex;
    
    grid.addEventListener("touchstart", (e) => {
        touchStartX = e.touches[0].clientX;
        touchStartY = e.touches[0].clientY;
        isDragging = false;
        lastTriggerIndex = currentIndex;
    }, { passive: true });
    
    grid.addEventListener("touchmove", (e) => {
        if (!touchStartX) return;
        
        const touchX = e.touches[0].clientX;
        const touchY = e.touches[0].clientY;
        const deltaX = touchX - touchStartX;
        const deltaY = Math.abs(touchY - touchStartY);
        
        // Only horizontal dragging
        if (Math.abs(deltaX) > deltaY && Math.abs(deltaX) > 15) {
            isDragging = true;
            dragOffset = deltaX;
            
            // Calculate which card should be shown based on drag distance
            const threshold = 80; // pixels per card
            const cardShift = Math.round(-deltaX / threshold);
            const targetIndex = Math.max(0, Math.min(cards.length - 1, lastTriggerIndex + cardShift));
            
            if (targetIndex !== currentIndex) {
                showCard(targetIndex);
                hapticFeedback('tick');
            }
        }
    }, { passive: true });
    
    grid.addEventListener("touchend", (e) => {
        if (isDragging) {
            // Snap to current card (already shown during drag)
            hapticFeedback('light');
        }
        
        touchStartX = 0;
        touchStartY = 0;
        isDragging = false;
        dragOffset = 0;
    }, { passive: true });
}

/* ==========================================================
   OPEN PLAYER FOR SPECIFIC BEAT
   ========================================================== */
function openPlayer(index) {
    if (!state.beats.length) return;

    state.currentIndex = index;

    const beat = state.beats[index];

    // Update UI
    const coverSrc = `/media/cover/${beat.id}`;
    document.getElementById("player-cover-img").src = coverSrc;
    document.getElementById("player-title").textContent = beat.title;
    document.getElementById("player-meta").textContent = makeMeta(beat);

    // Extract ambient color from cover
    extractAmbientColor(coverSrc);

    // Set audio and play
    const src = `/media/preview/${beat.id}`;
    state.audio.src = src;
    state.audio.play().catch(err => {
        console.error("Play error:", err);
    });
    state.isPlaying = true;

    document.getElementById("player-play")?.classList.add("playing");
    document.getElementById("mini-play")?.classList.add("playing");
    
    if (state.playerBar) {
        // Mini player is always visible when playing
        state.playerBar.classList.add("player--visible");
        state.playerBar.classList.remove("player--expanded");
        // Add class to body for beats animation
        document.body.classList.add("player-active");
    }
    
    // Update player action buttons state
    updatePlayerFavButton();
}

/* ==========================================================
   AMBIENT COLOR - Extract dominant color from cover image
   ========================================================== */
function extractAmbientColor(imgSrc) {
    if (!imgSrc) return;
    
    const img = new Image();
    img.crossOrigin = "anonymous";
    
    img.onload = function() {
        try {
            // Create small canvas for sampling
            const canvas = document.createElement("canvas");
            const ctx = canvas.getContext("2d");
            
            // Use small size for performance
            const size = 50;
            canvas.width = size;
            canvas.height = size;
            
            // Draw image scaled down
            ctx.drawImage(img, 0, 0, size, size);
            
            // Get image data
            const imageData = ctx.getImageData(0, 0, size, size);
            const data = imageData.data;
            
            // Sample colors from different regions
            let r = 0, g = 0, b = 0;
            let count = 0;
            
            // Focus on center and edges for better color representation
            const regions = [
                { x: size/4, y: size/4, w: size/2, h: size/2 },  // Center
                { x: 0, y: 0, w: size/3, h: size/3 },            // Top-left
                { x: size*2/3, y: 0, w: size/3, h: size/3 },     // Top-right
            ];
            
            for (let region of regions) {
                for (let y = region.y; y < region.y + region.h; y++) {
                    for (let x = region.x; x < region.x + region.w; x++) {
                        const i = (Math.floor(y) * size + Math.floor(x)) * 4;
                        
                        // Skip very dark or very light pixels
                        const brightness = (data[i] + data[i+1] + data[i+2]) / 3;
                        if (brightness < 30 || brightness > 230) continue;
                        
                        r += data[i];
                        g += data[i + 1];
                        b += data[i + 2];
                        count++;
                    }
                }
            }
            
            if (count > 0) {
                r = Math.round(r / count);
                g = Math.round(g / count);
                b = Math.round(b / count);
                
                // Very light saturation boost - keep it subtle
                const max = Math.max(r, g, b);
                const min = Math.min(r, g, b);
                const satBoost = 1.1;
                
                if (max !== min) {
                    const mid = (max + min) / 2;
                    r = Math.min(255, Math.round(mid + (r - mid) * satBoost));
                    g = Math.min(255, Math.round(mid + (g - mid) * satBoost));
                    b = Math.min(255, Math.round(mid + (b - mid) * satBoost));
                }
                
                // Slight brightness boost if very dark
                const brightness = (r + g + b) / 3;
                if (brightness < 50) {
                    const boost = 1.15;
                    r = Math.min(255, Math.round(r * boost));
                    g = Math.min(255, Math.round(g * boost));
                    b = Math.min(255, Math.round(b * boost));
                }
                
                // Set ambient color - modest opacity for subtle effect
                const ambientColor = `rgba(${r}, ${g}, ${b}, 0.35)`;
                
                // Apply to player
                if (state.playerBar) {
                    state.playerBar.style.setProperty("--ambient-color", ambientColor);
                }
                
                console.log(`[Ambient] Color extracted: rgb(${r}, ${g}, ${b})`);
            }
        } catch (err) {
            console.log("[Ambient] Color extraction failed:", err.message);
        }
    };
    
    img.onerror = function() {
        console.log("[Ambient] Image load failed, using default color");
    };
    
    img.src = imgSrc;
}


/* ==========================================================
   PLAY / PAUSE
   ========================================================== */
function togglePlay() {
    if (!state.audio.src) return;

    const playBtn = document.getElementById("player-play");
    const miniPlayBtn = document.getElementById("mini-play");
    
    if (state.audio.paused) {
        state.audio.play().catch(err => {
            console.error("Play error:", err);
        });
        state.isPlaying = true;
        playBtn?.classList.add("playing");
        miniPlayBtn?.classList.add("playing");
    } else {
        state.audio.pause();
        state.isPlaying = false;
        playBtn?.classList.remove("playing");
        miniPlayBtn?.classList.remove("playing");
    }
}

/* ==========================================================
   NEXT / PREV - Simple and reliable
   ========================================================== */
function nextTrack() {
    if (!state.beats.length) return;
    let i = state.currentIndex + 1;
    if (i >= state.beats.length) i = 0;
    playTrack(i);
}

function prevTrack() {
    if (!state.beats.length) return;
    let i = state.currentIndex - 1;
    if (i < 0) i = state.beats.length - 1;
    playTrack(i);
}

/* Play a specific track - keeps expanded state */
function playTrack(index) {
    if (!state.beats.length) return;
    
    const wasExpanded = state.playerBar?.classList.contains("player--expanded");
    
    state.currentIndex = index;
    const beat = state.beats[index];
    
    // Update cover directly - no fancy transitions
    const coverSrc = `/media/cover/${beat.id}`;
    document.getElementById("player-cover-img").src = coverSrc;
    
    // Update text
    document.getElementById("player-title").textContent = beat.title;
    document.getElementById("player-meta").textContent = makeMeta(beat);
    
    // Update ambient color
    extractAmbientColor(coverSrc);
    
    // Play audio
    const src = `/media/preview/${beat.id}`;
    state.audio.src = src;
    state.audio.play().catch(err => {
        console.error("Play error:", err);
    });
    state.isPlaying = true;
    
    // Update button states
    document.getElementById("player-play")?.classList.add("playing");
    document.getElementById("mini-play")?.classList.add("playing");
    
    // Make sure player is visible
    if (state.playerBar) {
        state.playerBar.classList.add("player--visible");
        document.body.classList.add("player-active");
        
        // Keep expanded state if it was expanded
        if (wasExpanded) {
            state.playerBar.classList.add("player--expanded");
        }
    }
    
    // Update fav button
    updatePlayerFavButton();
}

/* ==========================================================
   TRACK END BEHAVIOR
   ========================================================== */
function handleTrackEnd() {
    nextTrack();
}

/* ==========================================================
   PROGRESS BAR UPDATE
   ========================================================== */
function updateProgress() {
    const bar = document.getElementById("player-progress-inner");
    const thumb = document.getElementById("player-progress-thumb");
    const timeBox = document.getElementById("player-time");

    if (!state.audio.duration) return;

    const percent = (state.audio.currentTime / state.audio.duration) * 100;

    bar.style.width = `${percent}%`;
    thumb.style.left = `${percent}%`;

    const cur = formatTime(state.audio.currentTime);
    const dur = state.audio.duration ? formatTime(state.audio.duration) : "--:--";
    timeBox.textContent = `${cur} / ${dur}`;
}

/* ==========================================================
   DRAG SEEK - Mouse & Touch Support
   ========================================================== */

let progressBar = null;

function startProgressDrag(e, bar) {
    state.dragging = true;
    progressBar = bar;
    
    if (bar) {
        bar.classList.add("dragging");
    }
    
    // Seek to initial position
    updateSeekPosition(e);
    
    // Mouse events
    document.addEventListener("mousemove", onProgressDrag);
    document.addEventListener("mouseup", endProgressDrag);
    
    // Touch events
    document.addEventListener("touchmove", onProgressDragTouch, { passive: false });
    document.addEventListener("touchend", endProgressDrag);
    document.addEventListener("touchcancel", endProgressDrag);
}

function onProgressDrag(e) {
    if (!state.dragging) return;
    e.preventDefault();
    updateSeekPosition(e);
}

function onProgressDragTouch(e) {
    if (!state.dragging) return;
    e.preventDefault();
    updateSeekPosition(e.touches[0]);
}

function updateSeekPosition(e) {
    if (!state.audio.duration || !progressBar) return;
    
    const rect = progressBar.getBoundingClientRect();
    let percent = (e.clientX - rect.left) / rect.width;
    percent = Math.max(0, Math.min(1, percent));
    
    state.audio.currentTime = percent * state.audio.duration;
    
    // Update progress bar immediately (no transition during drag)
    const inner = document.getElementById("player-progress-inner");
    const thumb = document.getElementById("player-progress-thumb");
    if (inner) inner.style.width = `${percent * 100}%`;
    if (thumb) thumb.style.left = `${percent * 100}%`;
}

function endProgressDrag() {
    state.dragging = false;
    
    if (progressBar) {
        progressBar.classList.remove("dragging");
    }
    progressBar = null;
    
    // Remove all listeners
    document.removeEventListener("mousemove", onProgressDrag);
    document.removeEventListener("mouseup", endProgressDrag);
    document.removeEventListener("touchmove", onProgressDragTouch);
    document.removeEventListener("touchend", endProgressDrag);
    document.removeEventListener("touchcancel", endProgressDrag);
}

// Legacy functions for compatibility
function startSeek() {
    const bar = document.querySelector(".player-progress");
    startProgressDrag({ clientX: 0 }, bar);
}

function onSeekDrag(e) {
    onProgressDrag(e);
}

function endSeek() {
    endProgressDrag();
}

/* ==========================================================
   TIME UTILITY
   ========================================================== */
function formatTime(sec) {
    if (!sec || sec < 0) return "0:00";
    const m = Math.floor(sec / 60);
    const s = Math.floor(sec % 60).toString().padStart(2, "0");
    return `${m}:${s}`;
}
/* ==========================================================
   BLOCK 4/8 — LICENSE MODAL + CART SYSTEM
   ========================================================== */

/* DOM refs — LICENSE MODAL */
const licenseModal        = document.getElementById("license-modal");
const modalBeatTitle      = document.getElementById("modal-beat-title");
const licenseOptionsBox   = document.getElementById("license-options");
const licenseLegendText   = document.getElementById("license-legend-text");
const licenseAddBtn       = document.getElementById("license-add");
const modalCloseBtn       = document.getElementById("modal-close");

/* DOM refs — CART */
const cartDrawer          = document.getElementById("cart-drawer");
const cartItemsContainer  = document.getElementById("cart-items");
const cartTotalEl         = document.getElementById("cart-total");
const cartCountEl         = document.getElementById("cart-count");
const btnCart             = document.getElementById("btn-cart");
const cartCloseBtn        = document.getElementById("cart-close");

/* EXTEND STATE */
state.selectedLicense = {
    type: "mp3",
    label: "Non-Exclusive MP3",
    price: 20,
};
state.licenseBeat = null;

/* ==========================================================
   LICENSE MODAL — CORE
   ========================================================== */

function setActiveLicenseButton(btn) {
    if (!btn) return;
    const all = licenseOptionsBox.querySelectorAll(".license-card");
    all.forEach(el => el.classList.remove("active"));
    btn.classList.add("active");

    state.selectedLicense = {
        type: btn.dataset.type,
        label: btn.dataset.label,
        price: Number(btn.dataset.price || 0),
    };

    let legend = "";
    switch (state.selectedLicense.type) {
        case "mp3":
            legend = "MP3 – basic non-exclusive license for small releases.";
            break;
        case "wav":
            legend = "WAV + Stems – HQ audio + project stems for serious releases.";
            break;
        case "exclusive":
            legend = "Exclusive – full rights transfer, beat removed from catalog.";
            break;
        default:
            legend = "";
    }
    if (licenseLegendText) {
        licenseLegendText.textContent = legend;
    }
}

function openLicenseModal(beat) {
    if (!licenseModal) return;

    state.licenseBeat = beat;
    if (modalBeatTitle) {
        modalBeatTitle.textContent = beat.title || "Beat";
    }

    // prices on the license buttons come from the beat
    const buttons = licenseOptionsBox.querySelectorAll(".license-card");
    buttons.forEach(btn => {
        const t = btn.dataset.type;
        let price = null;

        if (t === "mp3" && typeof beat.price_mp3 === "number") {
            price = beat.price_mp3;
        } else if (t === "wav" && typeof beat.price_wav === "number") {
            price = beat.price_wav;
        } else if (t === "exclusive" && typeof beat.price_exclusive === "number") {
            price = beat.price_exclusive;
        }

        if (price != null) {
            btn.dataset.price = String(price);
            const priceLabel = btn.querySelector(".license-price");
            if (priceLabel) {
                priceLabel.textContent = `$${price}`;
            }
        }
    });

    // license option clicks
    buttons.forEach(btn => {
        btn.onclick = () => setActiveLicenseButton(btn);
    });

    // default: MP3 if available, otherwise the first option
    const mp3Btn = licenseOptionsBox.querySelector('[data-type="mp3"]');
    setActiveLicenseButton(mp3Btn || buttons[0]);

    licenseModal.classList.remove("hidden");
    licenseModal.classList.add("show");
}

function closeLicenseModal() {
    if (!licenseModal) return;
    licenseModal.classList.remove("show");
    licenseModal.classList.add("hidden");
    state.licenseBeat = null;
}

/* Add to cart from modal */
if (licenseAddBtn) {
    licenseAddBtn.onclick = () => {
        if (!state.licenseBeat || !state.selectedLicense) return;

        addToCart(
            state.licenseBeat,
            state.selectedLicense.type,
            state.selectedLicense.price,
            state.selectedLicense.label
        );

        closeLicenseModal();
    };
}

/* Close modal by ✕ */
if (modalCloseBtn) {
    modalCloseBtn.onclick = () => closeLicenseModal();
}


/* ==========================================================
   CART SYSTEM
   ========================================================== */

function addToCart(beat, licenseType, price, label) {
    if (!beat) return;

    state.cart.push({
        beatId: beat.id,
        beatTitle: beat.title,
        licenseType,
        licenseLabel: label,
        price: Number(price || 0),
    });

    saveCart();
    updateCartUI();
    showToast("Added to cart");
}

function removeCartIndex(idx) {
    if (idx < 0 || idx >= state.cart.length) return;
    state.cart.splice(idx, 1);
    saveCart();
    updateCartUI();
}

function clearCart() {
    state.cart = [];
    saveCart();
    updateCartUI();
}

function updateCartUI() {
    if (!cartItemsContainer || !cartTotalEl || !cartCountEl) return;

    cartItemsContainer.innerHTML = "";

    if (!state.cart.length) {
        const empty = document.createElement("div");
        empty.className = "empty-msg";
        empty.textContent = "Cart is empty.";
        cartItemsContainer.appendChild(empty);
        cartTotalEl.textContent = "$0";
        cartCountEl.textContent = "0";
        return;
    }

    state.cart.forEach((item, idx) => {
        const row = document.createElement("div");
        row.className = "drawer-item";

        const left = document.createElement("div");
        left.className = "drawer-item-left";

        const title = document.createElement("div");
        title.className = "drawer-item-title";
        title.textContent = item.beatTitle || "Beat";

        const sub = document.createElement("div");
        sub.className = "drawer-item-sub";
        sub.textContent = `${item.licenseLabel} • $${item.price}`;

        left.appendChild(title);
        left.appendChild(sub);

        const removeBtn = document.createElement("button");
        removeBtn.className = "drawer-remove";
        removeBtn.type = "button";
        removeBtn.textContent = "×";
        removeBtn.onclick = (e) => {
            e.stopPropagation();
            removeCartIndex(idx);
        };

        row.appendChild(left);
        row.appendChild(removeBtn);
        cartItemsContainer.appendChild(row);
    });

    const total = state.cart.reduce(
        (sum, item) => sum + (Number(item.price) || 0),
        0
    );
    cartTotalEl.textContent = `$${total.toFixed(2)}`;
    cartCountEl.textContent = String(state.cart.length);
}

/* OPEN / CLOSE CART DRAWER */

function openCart() {
    if (!cartDrawer) return;
    cartDrawer.classList.add("open");
}

function closeCart() {
    if (!cartDrawer) return;
    cartDrawer.classList.remove("open");
}

/* Cart button handlers */
if (btnCart) {
    btnCart.onclick = () => openCart();
}
if (cartCloseBtn) {
    cartCloseBtn.onclick = () => closeCart();
}
/* ==========================================================
   BLOCK 5/8 — UI BINDINGS, DRAWERS, SUCCESS MODAL
   ========================================================== */

/* FAVORITES DRAWER DOM */
const favoritesDrawer   = document.getElementById("favorites-drawer");
const favoritesCloseBtn = document.getElementById("favorites-close");
const btnFavorites      = document.getElementById("btn-favorites");

/* SUCCESS MODAL DOM */
const successModal      = document.getElementById("success-modal");
const successCloseBtn   = document.getElementById("success-close");

/* CHECKOUT BUTTONS DOM */
const checkoutCryptobotBtn = document.getElementById("checkout-cryptobot");
const checkoutNowpayBtn = document.getElementById("checkout-nowpay");
const checkoutCardBtn = document.getElementById("checkout-card");

/* ==========================================================
   BIND UI EVENTS
   ========================================================== */
function bindUIEvents() {
    // Favorites open / close
    if (btnFavorites && favoritesDrawer) {
        btnFavorites.onclick = () => {
            favoritesDrawer.classList.add("open");
        };
    }

    if (favoritesCloseBtn && favoritesDrawer) {
        favoritesCloseBtn.onclick = () => {
            favoritesDrawer.classList.remove("open");
        };
    }

    // cart buttons are bound in block 4 (btnCart / cartCloseBtn)

    // License modal backdrop click to close
    if (licenseModal) {
        const backdrop = licenseModal.querySelector(".modal-backdrop");
        if (backdrop) {
            backdrop.addEventListener("click", () => {
                closeLicenseModal();
            });
        }
    }

    // Success modal close
    if (successCloseBtn && successModal) {
        successCloseBtn.onclick = () => {
            hideSuccessModal();
        };
    }

    // FAQ modal - open on KENNYLAB title click
    const appTitle = document.querySelector(".app-title");
    const faqModal = document.getElementById("faq-modal");
    const faqCloseBtn = document.getElementById("faq-close");
    
    if (appTitle && faqModal) {
        appTitle.onclick = () => {
            faqModal.classList.remove("hidden");
            faqModal.classList.add("show");
        };
    }
    
    if (faqCloseBtn && faqModal) {
        faqCloseBtn.onclick = () => {
            faqModal.classList.remove("show");
            faqModal.classList.add("hidden");
        };
    }
    
    // FAQ modal backdrop click to close
    if (faqModal) {
        const faqBackdrop = faqModal.querySelector(".modal-backdrop");
        if (faqBackdrop) {
            faqBackdrop.addEventListener("click", () => {
                faqModal.classList.remove("show");
                faqModal.classList.add("hidden");
            });
        }
    }

    // Payment button handlers
    if (checkoutCryptobotBtn) {
        checkoutCryptobotBtn.onclick = () => {
            handleCheckoutCryptobot();
        };
    }

    if (checkoutNowpayBtn) {
        checkoutNowpayBtn.onclick = () => {
            handleCheckoutNowpay();
        };
    }

    if (checkoutCardBtn) {
        checkoutCardBtn.onclick = () => {
            // Redirect to Telegram contact for card payments
            try {
                tg.openTelegramLink("https://t.me/kenny_buy");
            } catch (err) {
                window.open("https://t.me/kenny_buy", "_blank");
            }
            showToast("Contact @kenny_buy for card payment");
        };
    }
}

/* ==========================================================
   SUCCESS MODAL HELPERS
   ========================================================== */
function showSuccessModal() {
    if (!successModal) return;
    successModal.classList.remove("hidden");
    successModal.classList.add("show");
}

function hideSuccessModal() {
    if (!successModal) return;
    successModal.classList.remove("show");
    successModal.classList.add("hidden");

    // the Mini App could also close itself here after success
    // tg.close();
}
/* ==========================================================
   BLOCK 6/8 — CHECKOUT HELPERS (CART → PAYLOAD)
   ========================================================== */

/* SIMPLE LOADING STATE FOR CHECKOUT BUTTONS */
let isCheckoutLoading = false;

function setCheckoutLoading(flag) {
    isCheckoutLoading = flag;

    if (checkoutCryptobotBtn) {
        checkoutCryptobotBtn.disabled = flag;
    }
    if (checkoutNowpayBtn) {
        checkoutNowpayBtn.disabled = flag;
    }
    if (checkoutCardBtn) {
        checkoutCardBtn.disabled = flag;
    }
}

/* CART VALIDATION BEFORE CHECKOUT */
function ensureCartNotEmpty() {
    if (!state.cart.length) {
        showToast("Cart is empty");
        return false;
    }
    return true;
}

/* GET TELEGRAM USER INFO */
function getBuyerInfo() {
    try {
        const u = tg?.initDataUnsafe?.user;
        if (!u) return null;

        return {
            id: u.id,
            username: u.username || null,
            first_name: u.first_name || null,
            last_name: u.last_name || null,
        };
    } catch (err) {
        console.error("Telegram user read error:", err);
        return null;
    }
}

/* BUILD CHECKOUT PAYLOAD FOR BACKEND */
function buildCheckoutPayload() {
    const buyer = getBuyerInfo();
    if (!buyer) {
        showToast("Telegram user not detected");
        return null;
    }

    if (!state.cart.length) {
        showToast("Cart is empty");
        return null;
    }

    const items = state.cart.map(item => ({
        beat_id: item.beatId,
        title: item.beatTitle,
        license_type: item.licenseType,
        license_label: item.licenseLabel,
        price: item.price,
    }));

    const total = items.reduce(
        (sum, it) => sum + (Number(it.price) || 0),
        0
    );

    // initData is signed by Telegram; the server uses it to know who is buying
    // and recalculates every price itself.
    return {
        buyer,
        items,
        total,
        init_data: tg?.initData || "",
    };
}
/* ==========================================================
   BLOCK 7/8 — CRYPTOBOT CHECKOUT
   ========================================================== */

async function handleCheckoutCryptobot() {
    if (!ensureCartNotEmpty()) return;

    const payload = buildCheckoutPayload();
    if (!payload) return;

    setCheckoutLoading(true);

    try {
        const res = await fetch("/api/checkout_cryptobot", {
            method: "POST",
            headers: {"Content-Type": "application/json"},
            body: JSON.stringify(payload),
        });

        if (!res.ok) {
            console.error("CryptoBot checkout HTTP error:", res.status);
            showToast("CryptoBot checkout failed");
            return;
        }

        const data = await res.json();

        if (data && data.invoice_url) {
            try {
                tg.openLink(data.invoice_url);
            } catch (err) {
                console.error("openLink error:", err);
                window.location.href = data.invoice_url;
            }
            showToast("Opening CryptoBot...");
        } else {
            console.error("CryptoBot response missing invoice_url", data);
            showToast("CryptoBot error");
        }
    } catch (err) {
        console.error("CryptoBot checkout exception:", err);
        showToast("CryptoBot checkout failed");
    } finally {
        setCheckoutLoading(false);
    }
}

/* ==========================================================
   BLOCK 8/8 — NOWPAYMENTS CHECKOUT
   ========================================================== */

async function handleCheckoutNowpay() {
    if (!ensureCartNotEmpty()) return;

    const payload = buildCheckoutPayload();
    if (!payload) return;

    setCheckoutLoading(true);

    try {
        const res = await fetch("/api/checkout_nowpay", {
            method: "POST",
            headers: {"Content-Type": "application/json"},
            body: JSON.stringify(payload),
        });

        if (!res.ok) {
            console.error("NOWPayments checkout HTTP error:", res.status);
            showToast("Crypto checkout failed");
            return;
        }

        const data = await res.json();

        if (data && data.invoice_url) {
            try {
                tg.openLink(data.invoice_url);
            } catch (err) {
                window.location.href = data.invoice_url;
            }
            showToast("Opening payment page...");
        } else {
            console.error("NOWPayments: missing invoice_url", data);
            showToast("Crypto checkout error");
        }
    } catch (err) {
        console.error("NOWPayments checkout exception:", err);
        showToast("Crypto checkout failed");
    } finally {
        setCheckoutLoading(false);
    }
}

/* ==========================================================
   SUCCESS HOOK (called after a confirmed payment)
   ========================================================== */

/**
 * Runs when the shop is reopened with ?payment=success, which is where the
 * payment page sends the buyer back. Files are delivered by the server through
 * the bot; this only resets the cart and shows the confirmation.
 */

function handlePaymentSuccessHook() {
    // the cart is cleared only after a confirmed payment, never on checkout start
    clearCart();
    updateCartUI();

    // confirmation modal
    showSuccessModal();

    // close the cart drawer if it is still open
    closeCart();
}

/** Reads ?payment=success (or ?success=1) from the URL on load. */
(function autoCheckPaymentSuccess() {
    try {
        const params = new URLSearchParams(window.location.search);
        const paymentFlag = params.get("payment") || params.get("success");

        if (paymentFlag === "success" || paymentFlag === "1" || paymentFlag === "true") {
            handlePaymentSuccessHook();
        }
    } catch (err) {
        console.error("URL success check error:", err);
    }
})();
// Enable vertical scroll for body
document.body.style.overflowX = "hidden";
document.body.style.overflowY = "auto";

