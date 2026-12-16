// AuraPlayer Web Companion — Real-time WebSocket Mirror & Timestamp-Synced Jam Audio
(() => {
  const hostInput = document.getElementById("hostInput");
  const pinInput = document.getElementById("pinInput");
  const connectBtn = document.getElementById("connectBtn");
  const connStatus = document.getElementById("connStatus");
  const coverArt = document.getElementById("coverArt");
  const signalBadge = document.getElementById("signalBadge");
  const trackTitle = document.getElementById("trackTitle");
  const trackArtist = document.getElementById("trackArtist");
  const jamAudioToggle = document.getElementById("jamAudioToggle");
  const jamAudio = document.getElementById("jamAudio");
  const seekBar = document.getElementById("seekBar");
  const curTime = document.getElementById("curTime");
  const totTime = document.getElementById("totTime");
  const playBtn = document.getElementById("playBtn");
  const prevBtn = document.getElementById("prevBtn");
  const nextBtn = document.getElementById("nextBtn");
  const volBar = document.getElementById("volBar");
  const queueList = document.getElementById("queueList");
  const queueCount = document.getElementById("queueCount");

  let ws = null;
  let hostBase = "";
  let sessionPin = "";
  let lastTrackId = "";
  let latestState = null;

  function fmtTime(sec) {
    sec = Math.max(0, Math.floor(sec || 0));
    const m = Math.floor(sec / 60);
    const s = String(sec % 60).padStart(2, "0");
    return `${m}:${s}`;
  }

  function sendControl(action, extra = {}) {
    if (ws && ws.readyState === WebSocket.OPEN) {
      ws.send(JSON.stringify({ type: "control", action, ...extra }));
    }
  }

  function connect(host, pin) {
    hostBase = host.replace(/\/+$/, "");
    sessionPin = pin.trim();
    if (!hostBase || !sessionPin) return;

    if (ws) ws.close();
    const wsUrl = hostBase.replace(/^http/i, "ws") + `/ws?pin=${encodeURIComponent(sessionPin)}`;
    connStatus.textContent = "Connecting...";
    ws = new WebSocket(wsUrl);

    ws.onopen = () => {
      connStatus.textContent = "Live Session Connected";
      connStatus.classList.add("online");
    };

    ws.onclose = () => {
      connStatus.textContent = "Disconnected";
      connStatus.classList.remove("online");
    };

    ws.onmessage = (evt) => {
      const msg = JSON.parse(evt.data);
      if (msg.type === "state") {
        applyState(msg.data);
      }
    };
  }

  function applyState(state) {
    latestState = state;
    const track = state.current_track;
    const sig = state.signal_path || {};

    if (track) {
      trackTitle.textContent = track.title;
      trackArtist.textContent = track.album ? `${track.artist} — ${track.album}` : track.artist;
      if (track.artwork_url) coverArt.src = track.artwork_url;
    } else {
      trackTitle.textContent = "Idle on Desktop";
      trackArtist.textContent = "Pick a track on your desktop or queue below";
    }

    const mode = sig.exclusive_mode ? "Desktop: WASAPI Exclusive" : "Desktop: Shared";
    const sr = sig.output_sample_rate_hz ? `${(sig.output_sample_rate_hz / 1000).toFixed(1)} kHz` : "";
    signalBadge.textContent = [sig.codec ? sig.codec.toUpperCase() : "", sr, mode].filter(Boolean).join(" • ");

    playBtn.textContent = state.is_playing ? "⏸ Pause" : "▶ Play";
    curTime.textContent = fmtTime(state.position_sec);
    totTime.textContent = fmtTime(state.duration_sec);
    if (state.duration_sec > 0) {
      seekBar.value = Math.floor((state.position_sec / state.duration_sec) * 1000);
    }

    renderQueue(state.queue || [], state.current_index);
    syncJamAudio(state);
  }

  function syncJamAudio(state) {
    if (!jamAudioToggle.checked || !state.current_track) {
      if (!jamAudio.paused) jamAudio.pause();
      return;
    }

    const tid = state.current_track.id;
    if (tid !== lastTrackId) {
      lastTrackId = tid;
      jamAudio.src = `${hostBase}/api/stream/${encodeURIComponent(tid)}?pin=${encodeURIComponent(sessionPin)}`;
      jamAudio.load();
    }

    const drift = Math.abs((jamAudio.currentTime || 0) - (state.position_sec || 0));
    if (Number.isFinite(state.position_sec) && drift > 0.65 && jamAudio.readyState >= 1) {
      jamAudio.currentTime = state.position_sec;
    }

    if (state.is_playing && jamAudio.paused) {
      jamAudio.play().catch(() => {
        connStatus.textContent = "Click Play once to unlock browser audio";
      });
    } else if (!state.is_playing && !jamAudio.paused) {
      jamAudio.pause();
    }
  }

  function renderQueue(queue, activeIndex) {
    queueCount.textContent = `${queue.length} tracks`;
    queueList.innerHTML = "";
    queue.forEach((t, i) => {
      const li = document.createElement("li");
      li.className = "queue-item" + (i === activeIndex ? " active" : "");
      li.innerHTML = `<span>${t.title} — <span class="muted">${t.artist}</span></span><span class="muted small">${fmtTime(t.duration_sec)}</span>`;
      li.onclick = () => sendControl("play_index", { index: i });
      queueList.appendChild(li);
    });
  }

  connectBtn.onclick = () => connect(hostInput.value, pinInput.value);
  playBtn.onclick = () => {
    sendControl("toggle");
    if (jamAudioToggle.checked && jamAudio.src && jamAudio.paused) {
      jamAudio.play().catch(() => {});
    }
  };
  prevBtn.onclick = () => sendControl("prev");
  nextBtn.onclick = () => sendControl("next");

  seekBar.onchange = () => {
    if (!latestState || !latestState.duration_sec) return;
    const pos = (Number(seekBar.value) / 1000) * latestState.duration_sec;
    sendControl("seek", { position_sec: pos });
  };

  volBar.oninput = () => {
    const v = Number(volBar.value);
    jamAudio.volume = v / 100;
    if (!jamAudioToggle.checked) {
      sendControl("volume", { volume: v });
    }
  };

  jamAudioToggle.onchange = () => {
    if (!jamAudioToggle.checked) jamAudio.pause();
    else if (latestState) syncJamAudio(latestState);
  };

  const params = new URLSearchParams(window.location.search);
  const autoHost = params.get("host") || (window.location.protocol.startsWith("http") && !window.location.hostname.endsWith("github.io") ? window.location.origin : "");
  const autoPin = params.get("pin") || "";
  if (autoHost) hostInput.value = autoHost;
  if (autoPin) pinInput.value = autoPin;
  if (autoHost && autoPin) connect(autoHost, autoPin);
})();
