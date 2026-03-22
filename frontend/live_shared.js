(function (global) {
  const { requestJSON, fetchJSON } = global.APIClient || {};

  function toNorm(v) {
    if (v == null) return 0;
    if (typeof v === "number") {
      if (v >= 0 && v <= 1) return v;
      if (v < 0) return Math.max(0, Math.min(1, (v + 60) / 60));
      return Math.min(1, v / 100);
    }
    const n = parseFloat(String(v));
    return Number.isFinite(n) ? toNorm(n) : 0;
  }

  function extractRadarVector(payload) {
    if (!payload || typeof payload !== "object") return null;
    const source = payload.metrics || payload.evaluation || payload.projection || payload;
    if (!source || typeof source !== "object") return null;

    const presence = toNorm(source.presence_delta_db || source.presence_pct || source.presence_score);
    const warmth = toNorm(source.warmth_delta_db || source.warmth_pct || source.warmth_score);
    const dynamic = toNorm(source.dynamic_span_db || source.dynamic_pct || source.dynamic_score);
    const loudness = toNorm(source.avg_rms_db || source.loudness_db || source.loudness_pct);
    return [presence, warmth, dynamic, loudness];
  }

  async function refreshLiveStatus(statusEl) {
    const el = statusEl || document.getElementById("live-status");
    if (!el) return { ok: false, running: false };
    try {
      const data = fetchJSON
        ? await fetchJSON("/api/hardware/live_control")
        : await fetch("/api/hardware/live_control").then((r) => r.json());
      if (data && data.running) {
        el.textContent = "运行中";
        el.style.background = "var(--success-bg, #ecfdf3)";
        el.style.color = "var(--success-text, #065f46)";
      } else {
        el.textContent = "未运行";
        el.style.background = "";
        el.style.color = "";
      }
      return data;
    } catch (_) {
      return { ok: false, running: false };
    }
  }

  async function startLive(styleId) {
    if (requestJSON) {
      return requestJSON("/api/hardware/live_control/start", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ style_id: styleId, interval: 2.0 }),
      });
    }
    const resp = await fetch("/api/hardware/live_control/start", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ style_id: styleId, interval: 2.0 }),
    });
    return resp.json();
  }

  async function stopLive() {
    if (requestJSON) {
      return requestJSON("/api/hardware/live_control/stop", { method: "POST" });
    }
    const resp = await fetch("/api/hardware/live_control/stop", { method: "POST" });
    return resp.json();
  }

  global.LiveShared = {
    toNorm,
    extractRadarVector,
    refreshLiveStatus,
    startLive,
    stopLive,
  };
})(window);
