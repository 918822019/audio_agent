(function (global) {
  function devLogSafe(msg) {
    if (typeof global.devLog === "function") global.devLog(msg);
  }

  function buildQuery(params) {
    const q = new URLSearchParams();
    if (!params || typeof params !== "object") return q.toString();
    Object.entries(params).forEach(([k, v]) => {
      if (v === undefined || v === null) return;
      const s = String(v).trim();
      if (!s) return;
      q.set(k, s);
    });
    return q.toString();
  }

  async function parseJSONOrText(resp) {
    const text = await resp.text();
    try {
      return JSON.parse(text);
    } catch (_) {
      return { ok: false, raw: text };
    }
  }

  async function requestJSON(path, init) {
    const resp = await fetch(path, init);
    const data = await parseJSONOrText(resp);
    if (!resp.ok) {
      const msg =
        (data && data.error && (data.error.message || data.error.code)) ||
        `${resp.status} ${resp.statusText}`;
      throw new Error(String(msg));
    }
    return data;
  }

  async function fetchJSON(path) {
    return requestJSON(path, { method: "GET" });
  }

  global.APIClient = {
    devLogSafe,
    buildQuery,
    parseJSONOrText,
    requestJSON,
    fetchJSON,
  };
})(window);
