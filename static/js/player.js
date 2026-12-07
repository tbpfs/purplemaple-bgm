/* Purple Maple Game BGM — Zero-Dependency Web Audio Seamless Audition Engine
 * - Primary preview: 0-priming Ogg Vorbis (Chrome/Edge/Firefox)
 * - Safari fallback: AAC M4A with offline cross-correlation loopStart / loopEnd alignment
 * - Procedural 0 KB Game SFX pads (UI click, sword slash, dialogue blip) bypassing 800Hz pause filter
 * - Dual-track state machine with safe fallback, 10s timeout, LRU-6 AudioBuffer cache
 */

(() => {
  "use strict";

  const localeEl = document.getElementById("page-locale");
  const UI = localeEl ? JSON.parse(localeEl.textContent || "{}") : {};
  const SAVED_KEY = "pm_bgm_saved_v1";
  const LRU_MAX = 6;
  const FETCH_TIMEOUT_MS = 10000;

  const supportsOgg = (() => {
    try {
      const a = document.createElement("audio");
      const res = a.canPlayType('audio/ogg; codecs="vorbis"');
      return res === "probably" || res === "maybe";
    } catch {
      return false;
    }
  })();

  const state = {
    mode: "Idle", // Idle | Loading | PlayingWebAudio | PausedWebAudio | PlayingFallbackAudio | PausedFallback | ErrorState
    activeTrackId: null,
    activeRow: null,
    ctx: null,
    bgmGain: null,
    sfxGain: null,
    filterNode: null,
    sourceNode: null,
    fallbackAudio: null,
    pauseFilterOn: false,
    loopStartSec: 0,
    loopDurSec: 0,
    playOriginCtxTime: 0,
    offsetInLoop: 0,
    rafId: null,
    play10sTimer: null,
    play10sFired: new Set(),
    searchTimer: null,
    bufferCache: new Map(),
    peaksCache: new Map(),
    abortCtrl: null,
    savedIds: new Set(),
    filters: { query: "", license: "all", dialogueOnly: false, savedOnly: false },
  };

  function loadSaved() {
    try {
      const raw = localStorage.getItem(SAVED_KEY);
      if (raw) {
        const arr = JSON.parse(raw);
        if (Array.isArray(arr)) arr.forEach((id) => state.savedIds.add(String(id)));
      }
    } catch { /* private mode */ }
  }

  function persistSaved() {
    try {
      localStorage.setItem(SAVED_KEY, JSON.stringify([...state.savedIds]));
    } catch { /* ignore */ }
  }

  function sendGA(eventName, params) {
    if (typeof window.gtag === "function") {
      try {
        window.gtag("event", eventName, Object.assign({ transport_type: "beacon" }, params || {}));
      } catch { /* ignore */ }
    }
  }

  function clearPlay10sTimer() {
    if (state.play10sTimer) {
      clearTimeout(state.play10sTimer);
      state.play10sTimer = null;
    }
  }

  function schedulePlay10s(tid, row) {
    clearPlay10sTimer();
    if (!tid || state.play10sFired.has(tid)) return;
    state.play10sTimer = setTimeout(() => {
      state.play10sTimer = null;
      const playing = state.mode === "PlayingWebAudio" || state.mode === "PlayingFallbackAudio";
      if (playing && state.activeTrackId === tid && !state.play10sFired.has(tid)) {
        state.play10sFired.add(tid);
        sendGA("bgm_play_10s", {
          track_id: tid,
          pack_id: row ? row.dataset.pack : "",
          license: row ? row.dataset.license : "",
        });
      }
    }, 10000);
  }

  function ensureAudioGraph() {
    if (state.ctx) {
      if (state.ctx.state === "suspended") state.ctx.resume().catch(() => {});
      return state.ctx;
    }
    const AudioCtx = window.AudioContext || window.webkitAudioContext;
    if (!AudioCtx) return null;
    const ctx = new AudioCtx();
    const filter = ctx.createBiquadFilter();
    filter.type = state.pauseFilterOn ? "lowpass" : "allpass";
    filter.frequency.value = 800;
    filter.Q.value = 0.7;

    const bgmGain = ctx.createGain();
    bgmGain.gain.value = 0.92;
    filter.connect(bgmGain);
    bgmGain.connect(ctx.destination);

    // Procedural SFX bus strictly bypasses 800Hz pause-menu filter
    const sfxGain = ctx.createGain();
    sfxGain.gain.value = 0.55;
    sfxGain.connect(ctx.destination);

    state.ctx = ctx;
    state.filterNode = filter;
    state.bgmGain = bgmGain;
    state.sfxGain = sfxGain;
    return ctx;
  }

  function playSynthSfx(kind) {
    const ctx = ensureAudioGraph();
    if (!ctx || !state.sfxGain) return;
    const now = ctx.currentTime;

    if (kind === "click") {
      const osc = ctx.createOscillator();
      const g = ctx.createGain();
      osc.type = "triangle";
      osc.frequency.setValueAtTime(1200, now);
      osc.frequency.exponentialRampToValueAtTime(420, now + 0.035);
      g.gain.setValueAtTime(0.45, now);
      g.gain.exponentialRampToValueAtTime(0.001, now + 0.038);
      osc.connect(g);
      g.connect(state.sfxGain);
      osc.start(now);
      osc.stop(now + 0.04);
    } else if (kind === "slash") {
      const len = Math.floor(ctx.sampleRate * 0.14);
      const buf = ctx.createBuffer(1, len, ctx.sampleRate);
      const ch = buf.getChannelData(0);
      for (let i = 0; i < len; i++) ch[i] = (Math.random() * 2 - 1) * (1 - i / len);
      const noise = ctx.createBufferSource();
      noise.buffer = buf;
      const bp = ctx.createBiquadFilter();
      bp.type = "bandpass";
      bp.frequency.setValueAtTime(2400, now);
      bp.frequency.exponentialRampToValueAtTime(600, now + 0.13);
      bp.Q.value = 1.6;
      const g = ctx.createGain();
      g.gain.setValueAtTime(0.75, now);
      g.gain.exponentialRampToValueAtTime(0.001, now + 0.14);
      noise.connect(bp);
      bp.connect(g);
      g.connect(state.sfxGain);
      noise.start(now);
    } else if (kind === "blip") {
      for (let n = 0; n < 3; n++) {
        const t0 = now + n * 0.055;
        const osc = ctx.createOscillator();
        const g = ctx.createGain();
        osc.type = "square";
        osc.frequency.setValueAtTime(660 + n * 45, t0);
        g.gain.setValueAtTime(0.22, t0);
        g.gain.exponentialRampToValueAtTime(0.001, t0 + 0.025);
        osc.connect(g);
        g.connect(state.sfxGain);
        osc.start(t0);
        osc.stop(t0 + 0.028);
      }
    }
  }

  function stopCurrentPlayback() {
    clearPlay10sTimer();
    if (state.rafId) {
      cancelAnimationFrame(state.rafId);
      state.rafId = null;
    }
    if (state.sourceNode) {
      try { state.sourceNode.stop(); } catch { /* ignore */ }
      try { state.sourceNode.disconnect(); } catch { /* ignore */ }
      state.sourceNode = null;
    }
    if (state.fallbackAudio) {
      try { state.fallbackAudio.pause(); } catch { /* ignore */ }
      state.fallbackAudio.src = "";
      state.fallbackAudio = null;
    }
  }

  function fmtTime(sec) {
    const s = Math.max(0, Math.floor(sec));
    const m = Math.floor(s / 60);
    const r = s % 60;
    return `${m}:${String(r).padStart(2, "0")}`;
  }

  function getProgressFrac() {
    if (state.mode === "PlayingWebAudio" && state.ctx && state.loopDurSec > 0) {
      const elapsed = state.ctx.currentTime - state.playOriginCtxTime;
      const pos = ((state.offsetInLoop + elapsed) % state.loopDurSec + state.loopDurSec) % state.loopDurSec;
      return { pos, frac: pos / state.loopDurSec };
    }
    if (state.mode === "PausedWebAudio" && state.loopDurSec > 0) {
      return { pos: state.offsetInLoop, frac: state.offsetInLoop / state.loopDurSec };
    }
    if ((state.mode === "PlayingFallbackAudio" || state.mode === "PausedFallback") && state.fallbackAudio) {
      const dur = state.fallbackAudio.duration || state.loopDurSec || 1;
      const pos = state.fallbackAudio.currentTime || 0;
      return { pos, frac: Math.min(1, pos / dur) };
    }
    return { pos: 0, frac: 0 };
  }

  function drawWaveform(row, frac) {
    const canvas = row ? row.querySelector(".wave-canvas") : null;
    if (!canvas) return;
    const tid = row.dataset.trackId;
    const peaks = state.peaksCache.get(tid);
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    const w = canvas.clientWidth || 480;
    const h = canvas.clientHeight || 68;
    if (canvas.width !== Math.round(w * dpr) || canvas.height !== Math.round(h * dpr)) {
      canvas.width = Math.round(w * dpr);
      canvas.height = Math.round(h * dpr);
    }
    const ctx2d = canvas.getContext("2d");
    if (!ctx2d) return;
    ctx2d.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx2d.clearRect(0, 0, w, h);

    const bars = peaks && peaks.length ? peaks : Array.from({ length: 120 }, (_, i) => 0.25 + 0.55 * Math.abs(Math.sin(i * 0.25)));
    const n = bars.length;
    const gap = 1.5;
    const bw = Math.max(1.5, (w - gap * (n - 1)) / n);
    const splitX = frac * w;
    const midY = h / 2;

    const cs = getComputedStyle(document.documentElement);
    const colPlayed = cs.getPropertyValue("--ch-left").trim() || "#c92a49";
    const colRemain = cs.getPropertyValue("--ch-right").trim() || "#1c7ed6";

    for (let i = 0; i < n; i++) {
      const x = i * (bw + gap);
      const amp = Math.max(0.08, bars[i]);
      const bh = amp * (h - 10);
      ctx2d.fillStyle = x <= splitX ? colPlayed : colRemain;
      ctx2d.fillRect(x, midY - bh / 2, bw, bh);
    }

    // Playhead hairline
    if (frac > 0 && frac < 1) {
      ctx2d.fillStyle = "#1b1f29";
      ctx2d.fillRect(splitX, 0, 1.5, h);
    }
  }

  async function ensurePeaks(row) {
    const tid = row.dataset.trackId;
    if (state.peaksCache.has(tid)) {
      drawWaveform(row, state.activeTrackId === tid ? getProgressFrac().frac : 0);
      return;
    }
    const url = row.dataset.peaks;
    if (!url) return;
    try {
      const res = await fetch(url);
      if (res.ok) {
        const data = await res.json();
        if (Array.isArray(data.peaks)) state.peaksCache.set(tid, data.peaks);
      }
    } catch { /* fallback bars */ }
    drawWaveform(row, state.activeTrackId === tid ? getProgressFrac().frac : 0);
  }

  function updateUI() {
    const dockTitle = document.getElementById("dock-title");
    const dockTime = document.getElementById("dock-time");
    const dockPlay = document.getElementById("dock-play-btn");
    const dockFilter = document.getElementById("btn-pause-filter");
    const dockSeam = document.getElementById("btn-seam-test");

    const isPlaying = state.mode === "PlayingWebAudio" || state.mode === "PlayingFallbackAudio";
    const isFallback = state.mode === "PlayingFallbackAudio" || state.mode === "PausedFallback";

    document.querySelectorAll(".track-row").forEach((row) => {
      const active = row.dataset.trackId === state.activeTrackId;
      row.classList.toggle("is-playing", active && isPlaying);
      const pbtn = row.querySelector(".play-btn");
      if (pbtn) {
        pbtn.classList.toggle("is-active", active && isPlaying);
        pbtn.setAttribute("aria-label", active && isPlaying ? (UI.pause || "Pause") : (UI.play || "Play"));
        pbtn.innerHTML = active && isPlaying
          ? '<svg viewBox="0 0 16 16" aria-hidden="true"><rect x="3" y="2" width="3.5" height="12"/><rect x="9.5" y="2" width="3.5" height="12"/></svg>'
          : '<svg viewBox="0 0 16 16" aria-hidden="true"><polygon points="4,2 14,8 4,14"/></svg>';
      }
    });

    if (dockTitle) {
      if (state.activeRow) {
        const tEl = state.activeRow.querySelector(".track-title");
        dockTitle.textContent = state.mode === "Loading"
          ? `${tEl ? tEl.textContent : state.activeTrackId} — ${UI.loading || "Loading..."}`
          : (tEl ? tEl.textContent : state.activeTrackId);
      } else {
        dockTitle.textContent = UI.dock_idle || "";
      }
    }
    if (dockPlay) {
      dockPlay.textContent = isPlaying ? (UI.pause || "Pause") : (UI.play || "Play");
      dockPlay.disabled = !state.activeRow && !document.querySelector(".track-row");
    }
    if (dockFilter) {
      dockFilter.disabled = isFallback;
      dockFilter.setAttribute("aria-pressed", String(state.pauseFilterOn && !isFallback));
    }
    if (dockSeam) {
      dockSeam.disabled = !state.activeRow;
    }
    if (dockTime) {
      const { pos } = getProgressFrac();
      dockTime.textContent = state.activeRow ? `${fmtTime(pos)} / ${fmtTime(state.loopDurSec)}` : "0:00 / 0:00";
    }
  }

  function tickLoop() {
    if (state.mode !== "PlayingWebAudio" && state.mode !== "PlayingFallbackAudio") return;
    const { pos, frac } = getProgressFrac();
    if (state.activeRow) drawWaveform(state.activeRow, frac);
    const dockTime = document.getElementById("dock-time");
    if (dockTime) dockTime.textContent = `${fmtTime(pos)} / ${fmtTime(state.loopDurSec)}`;
    state.rafId = requestAnimationFrame(tickLoop);
  }

  function startWebAudioFrom(buffer, offsetSec) {
    const ctx = ensureAudioGraph();
    if (!ctx) return;
    stopCurrentPlayback();
    const src = ctx.createBufferSource();
    src.buffer = buffer;
    src.loop = true;
    src.loopStart = state.loopStartSec;
    src.loopEnd = Math.min(buffer.duration, state.loopStartSec + state.loopDurSec);
    src.connect(state.filterNode);

    const safeOffset = ((offsetSec % state.loopDurSec) + state.loopDurSec) % state.loopDurSec;
    state.offsetInLoop = safeOffset;
    state.playOriginCtxTime = ctx.currentTime;
    src.start(0, state.loopStartSec + safeOffset);
    state.sourceNode = src;
    state.mode = "PlayingWebAudio";
    updateUI();
    tickLoop();
  }

  function showRowNotice(row, msg) {
    const note = row ? row.querySelector(".status-note") : null;
    if (!note) return;
    if (!msg) {
      note.hidden = true;
      note.textContent = "";
    } else {
      note.hidden = false;
      note.textContent = msg;
    }
  }

  function putBufferLRU(key, buffer) {
    if (state.bufferCache.has(key)) state.bufferCache.delete(key);
    state.bufferCache.set(key, buffer);
    if (state.bufferCache.size > LRU_MAX) {
      const oldest = state.bufferCache.keys().next().value;
      state.bufferCache.delete(oldest);
    }
  }

  async function loadAndPlayRow(row, startOffsetSec = 0) {
    if (!row) return;
    if (state.abortCtrl) state.abortCtrl.abort();
    stopCurrentPlayback();

    const tid = row.dataset.trackId;
    state.activeTrackId = tid;
    state.activeRow = row;
    state.mode = "Loading";
    showRowNotice(row, "");
    ensurePeaks(row);

    const useOgg = supportsOgg && Boolean(row.dataset.previewOgg);
    const previewUrl = useOgg ? row.dataset.previewOgg : row.dataset.previewM4a;
    const trimStart = useOgg ? 0 : parseFloat(row.dataset.m4aTrim || "0") || 0;
    const exactLoopDur = parseFloat(row.dataset.m4aDur || row.dataset.loopDur || "30") || 30;
    state.loopStartSec = trimStart;
    state.loopDurSec = exactLoopDur;
    updateUI();

    const ctx = ensureAudioGraph();
    const cacheKey = `${tid}:${useOgg ? "ogg" : "m4a"}`;

    if (ctx && state.bufferCache.has(cacheKey)) {
      const buf = state.bufferCache.get(cacheKey);
      if (useOgg) state.loopDurSec = buf.duration;
      startWebAudioFrom(buf, startOffsetSec);
      sendGA("bgm_play_start", { track_id: tid, pack_id: row.dataset.pack, license: row.dataset.license, engine_mode: "webaudio" });
      schedulePlay10s(tid, row);
      return;
    }

    const ctrl = new AbortController();
    state.abortCtrl = ctrl;
    const timer = setTimeout(() => ctrl.abort(), FETCH_TIMEOUT_MS);

    try {
      const resp = await fetch(previewUrl, { signal: ctrl.signal });
      clearTimeout(timer);
      if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
      const ctype = (resp.headers.get("content-type") || "").toLowerCase();
      if (ctype.includes("text/html")) throw new Error("Unexpected HTML response");

      const ab = await resp.arrayBuffer();
      if (state.activeTrackId !== tid) return;

      if (ctx) {
        try {
          const decoded = await ctx.decodeAudioData(ab.slice(0));
          if (state.activeTrackId !== tid) return;
          if (useOgg) state.loopDurSec = decoded.duration;
          putBufferLRU(cacheKey, decoded);
          startWebAudioFrom(decoded, startOffsetSec);
          sendGA("bgm_play_start", { track_id: tid, pack_id: row.dataset.pack, license: row.dataset.license, engine_mode: "webaudio" });
          schedulePlay10s(tid, row);
          return;
        } catch {
          // Graceful fallback to native HTMLAudioElement
          const audio = new Audio(previewUrl);
          audio.loop = true;
          audio.addEventListener("error", () => {
            state.mode = "ErrorState";
            showRowNotice(row, UI.error_notice || "Preview failed.");
            updateUI();
          });
          await audio.play();
          state.fallbackAudio = audio;
          state.mode = "PlayingFallbackAudio";
          showRowNotice(row, UI.fallback_notice || "Native audio fallback.");
          updateUI();
          tickLoop();
          sendGA("bgm_play_start", { track_id: tid, pack_id: row.dataset.pack, license: row.dataset.license, engine_mode: "fallback" });
          schedulePlay10s(tid, row);
          return;
        }
      }
    } catch (err) {
      clearTimeout(timer);
      if (err && err.name === "AbortError" && state.activeTrackId !== tid) return;
      state.mode = "ErrorState";
      showRowNotice(row, UI.error_notice || "Preview failed. Try again or download directly.");
      updateUI();
    }
  }

  function togglePlayRow(row) {
    if (!row) return;
    if (state.activeTrackId === row.dataset.trackId) {
      if (state.mode === "PlayingWebAudio") {
        const { pos } = getProgressFrac();
        stopCurrentPlayback();
        state.offsetInLoop = pos;
        state.mode = "PausedWebAudio";
        updateUI();
        return;
      }
      if (state.mode === "PausedWebAudio") {
        const useOgg = supportsOgg && Boolean(row.dataset.previewOgg);
        const buf = state.bufferCache.get(`${row.dataset.trackId}:${useOgg ? "ogg" : "m4a"}`);
        if (buf) {
          startWebAudioFrom(buf, state.offsetInLoop);
          return;
        }
      }
      if (state.mode === "PlayingFallbackAudio" && state.fallbackAudio) {
        state.fallbackAudio.pause();
        if (state.rafId) cancelAnimationFrame(state.rafId);
        state.mode = "PausedFallback";
        updateUI();
        return;
      }
      if (state.mode === "PausedFallback" && state.fallbackAudio) {
        state.fallbackAudio.play().then(() => {
          state.mode = "PlayingFallbackAudio";
          updateUI();
          tickLoop();
        }).catch(() => {});
        return;
      }
    }
    loadAndPlayRow(row, 0);
  }

  function jumpToSeamTest(targetRow) {
    const row = targetRow || state.activeRow || document.querySelector(".track-row:not([hidden])");
    if (!row) return;
    sendGA("bgm_seam_test", { track_id: row.dataset.trackId, pack_id: row.dataset.pack });

    if (state.activeTrackId === row.dataset.trackId && (state.mode === "PlayingWebAudio" || state.mode === "PausedWebAudio")) {
      const useOgg = supportsOgg && Boolean(row.dataset.previewOgg);
      const buf = state.bufferCache.get(`${row.dataset.trackId}:${useOgg ? "ogg" : "m4a"}`);
      if (buf) {
        const targetOffset = Math.max(0, state.loopDurSec - 4.0);
        startWebAudioFrom(buf, targetOffset);
        return;
      }
    }
    if (state.activeTrackId === row.dataset.trackId && state.fallbackAudio) {
      const dur = state.fallbackAudio.duration || state.loopDurSec;
      state.fallbackAudio.currentTime = Math.max(0, dur - 4.0);
      if (state.mode === "PausedFallback") {
        state.fallbackAudio.play().catch(() => {});
        state.mode = "PlayingFallbackAudio";
        updateUI();
        tickLoop();
      }
      return;
    }
    const estDur = parseFloat(row.dataset.m4aDur || "30") || 30;
    loadAndPlayRow(row, Math.max(0, estDur - 4.0));
  }

  function togglePauseFilter() {
    if (state.mode === "PlayingFallbackAudio" || state.mode === "PausedFallback") return;
    state.pauseFilterOn = !state.pauseFilterOn;
    if (state.filterNode && state.ctx) {
      state.filterNode.type = state.pauseFilterOn ? "lowpass" : "allpass";
      state.filterNode.frequency.setValueAtTime(800, state.ctx.currentTime);
    }
    document.querySelectorAll('[data-action="pause-filter"], #btn-pause-filter').forEach((btn) => {
      btn.setAttribute("aria-pressed", String(state.pauseFilterOn));
    });
  }

  function toggleDrawer(row, forceOpen) {
    const drawer = row.querySelector(".track-drawer");
    const btn = row.querySelector('[data-action="toggle-drawer"]');
    if (!drawer) return;
    const nextOpen = typeof forceOpen === "boolean" ? forceOpen : drawer.hidden;
    drawer.hidden = !nextOpen;
    if (btn) {
      btn.setAttribute("aria-expanded", String(nextOpen));
      btn.textContent = nextOpen ? (UI.collapse_specs || "Hide") : (UI.expand_specs || "Inspect");
    }
    if (nextOpen) ensurePeaks(row);
  }

  function applyFilters() {
    const rows = document.querySelectorAll(".track-row");
    if (!rows.length) return;
    const q = state.filters.query.trim().toLowerCase();
    let visible = 0;

    rows.forEach((row) => {
      const licOk = state.filters.license === "all" || row.dataset.license === state.filters.license;
      const dlgOk = !state.filters.dialogueOnly || row.dataset.dialogue === "true";
      const savOk = !state.filters.savedOnly || state.savedIds.has(row.dataset.trackId);
      const text = (row.dataset.searchText || "").toLowerCase();
      const qOk = !q || text.includes(q);
      const show = licOk && dlgOk && savOk && qOk;
      row.hidden = !show;
      if (show) visible++;
    });

    const countEl = document.getElementById("track-count");
    if (countEl) {
      const tpl = UI.tracks_shown || "{count}";
      countEl.textContent = tpl.replace("{count}", String(visible));
    }
    const emptyEl = document.getElementById("empty-state");
    if (emptyEl) emptyEl.hidden = visible > 0;
  }

  async function copyText(text, btn, copyType, tid) {
    try {
      await navigator.clipboard.writeText(text);
    } catch {
      const ta = document.createElement("textarea");
      ta.value = text;
      ta.style.position = "fixed";
      ta.style.opacity = "0";
      document.body.appendChild(ta);
      ta.select();
      document.execCommand("copy");
      ta.remove();
    }
    const orig = btn.textContent;
    btn.textContent = UI.copied || "Copied";
    setTimeout(() => { btn.textContent = orig; }, 1400);
    sendGA("bgm_credit_copy", { copy_type: copyType, track_id: tid || "global" });
  }

  function init() {
    loadSaved();

    // Sync saved bookmark state on render
    document.querySelectorAll(".track-row").forEach((row) => {
      const sb = row.querySelector('[data-action="save-track"]');
      if (sb) sb.setAttribute("aria-pressed", String(state.savedIds.has(row.dataset.trackId)));
    });

    document.addEventListener("click", (e) => {
      const target = e.target.closest("button, a, canvas");
      if (!target) return;

      if (target.matches(".play-btn")) {
        togglePlayRow(target.closest(".track-row"));
        return;
      }
      if (target.matches('[data-action="toggle-drawer"]')) {
        toggleDrawer(target.closest(".track-row"));
        return;
      }
      if (target.matches('[data-action="save-track"]')) {
        const row = target.closest(".track-row");
        const tid = row.dataset.trackId;
        if (state.savedIds.has(tid)) state.savedIds.delete(tid);
        else state.savedIds.add(tid);
        persistSaved();
        target.setAttribute("aria-pressed", String(state.savedIds.has(tid)));
        if (state.filters.savedOnly) applyFilters();
        return;
      }
      if (target.matches('[data-action="seam-test"], #btn-seam-test')) {
        jumpToSeamTest(target.closest(".track-row"));
        return;
      }
      if (target.matches('[data-action="pause-filter"], #btn-pause-filter')) {
        togglePauseFilter();
        return;
      }
      if (target.matches("[data-sfx]")) {
        playSynthSfx(target.dataset.sfx);
        return;
      }
      if (target.matches('[data-action="copy-credit"]')) {
        const row = target.closest(".track-row");
        copyText(row ? row.dataset.credit : target.dataset.copyText || "", target, "credit", row ? row.dataset.trackId : "global");
        return;
      }
      if (target.matches('[data-action="copy-steam"]')) {
        const row = target.closest(".track-row");
        copyText(row ? row.dataset.steam : target.dataset.copyText || "", target, "steam", row ? row.dataset.trackId : "global");
        return;
      }
      if (target.matches("#dock-play-btn")) {
        const row = state.activeRow || document.querySelector(".track-row:not([hidden])");
        if (row) togglePlayRow(row);
        return;
      }
      if (target.matches("[data-filter-license]")) {
        state.filters.license = target.dataset.filterLicense;
        document.querySelectorAll("[data-filter-license]").forEach((b) => {
          b.setAttribute("aria-pressed", String(b.dataset.filterLicense === state.filters.license));
        });
        sendGA("bgm_filter_select", { filter_type: "license", filter_value: state.filters.license });
        applyFilters();
        return;
      }
      if (target.matches("#filter-dialogue")) {
        state.filters.dialogueOnly = !state.filters.dialogueOnly;
        target.setAttribute("aria-pressed", String(state.filters.dialogueOnly));
        sendGA("bgm_filter_select", { filter_type: "dialogue_only", filter_value: String(state.filters.dialogueOnly) });
        applyFilters();
        return;
      }
      if (target.matches("#filter-saved")) {
        state.filters.savedOnly = !state.filters.savedOnly;
        target.setAttribute("aria-pressed", String(state.filters.savedOnly));
        sendGA("bgm_filter_select", { filter_type: "saved_only", filter_value: String(state.filters.savedOnly) });
        applyFilters();
        return;
      }
      if (target.matches("#btn-reset-filters")) {
        state.filters = { query: "", license: "all", dialogueOnly: false, savedOnly: false };
        const inp = document.getElementById("filter-search");
        if (inp) inp.value = "";
        document.querySelectorAll("[data-filter-license]").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.filterLicense === "all")));
        ["#filter-dialogue", "#filter-saved"].forEach((sel) => {
          const el = document.querySelector(sel);
          if (el) el.setAttribute("aria-pressed", "false");
        });
        applyFilters();
        return;
      }
      if (target.matches(".wave-canvas")) {
        const row = target.closest(".track-row");
        const rect = target.getBoundingClientRect();
        const frac = Math.max(0, Math.min(0.99, (e.clientX - rect.left) / Math.max(1, rect.width)));
        const estDur = parseFloat(row.dataset.m4aDur || "30") || 30;
        if (state.activeTrackId === row.dataset.trackId && (state.mode === "PlayingWebAudio" || state.mode === "PausedWebAudio")) {
          const useOgg = supportsOgg && Boolean(row.dataset.previewOgg);
          const buf = state.bufferCache.get(`${row.dataset.trackId}:${useOgg ? "ogg" : "m4a"}`);
          if (buf) {
            startWebAudioFrom(buf, frac * state.loopDurSec);
            return;
          }
        }
        loadAndPlayRow(row, frac * estDur);
        return;
      }
      const dlLink = target.closest("[data-dl-type]");
      if (dlLink) {
        sendGA("bgm_download_click", {
          asset_type: dlLink.dataset.dlType,
          track_id: dlLink.dataset.trackId || "",
          pack_id: dlLink.dataset.packId || "",
        });
      }
    });

    const searchInput = document.getElementById("filter-search");
    if (searchInput) {
      searchInput.addEventListener("input", () => {
        state.filters.query = searchInput.value;
        applyFilters();
        if (state.searchTimer) clearTimeout(state.searchTimer);
        const q = searchInput.value.trim();
        if (q.length >= 2) {
          state.searchTimer = setTimeout(() => {
            sendGA("bgm_search_used", { query_len: q.length });
          }, 600);
        }
      });
    }

    // Focus-guarded keyboard shortcuts (never hijack inputs, buttons, or links)
    document.addEventListener("keydown", (e) => {
      const el = document.activeElement;
      if (el && (["INPUT", "TEXTAREA", "SELECT", "BUTTON", "A"].includes(el.tagName) || el.isContentEditable)) {
        return;
      }
      if (e.code === "Space" && state.activeRow) {
        e.preventDefault();
        togglePlayRow(state.activeRow);
      } else if ((e.key === "l" || e.key === "L") && state.activeRow) {
        e.preventDefault();
        jumpToSeamTest(state.activeRow);
      }
    });

    // Deep-link hash auto-expand (#track-pm-01-crimson-blade)
    if (window.location.hash && window.location.hash.startsWith("#track-")) {
      const targetRow = document.querySelector(window.location.hash);
      if (targetRow && targetRow.classList.contains("track-row")) {
        toggleDrawer(targetRow, true);
        targetRow.scrollIntoView({ behavior: "auto", block: "center" });
      }
    }

    applyFilters();
    updateUI();
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", init);
  } else {
    init();
  }
})();
