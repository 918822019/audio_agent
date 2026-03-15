(function (global) {
  function setBtnLoading(btn, loading, loadingText) {
    if (!btn) return;
    if (loading) {
      if (!btn.dataset.rawText) btn.dataset.rawText = btn.textContent || '';
      btn.classList.add('btn-loading');
      btn.disabled = true;
      if (loadingText) btn.textContent = loadingText;
    } else {
      btn.classList.remove('btn-loading');
      btn.disabled = false;
      btn.textContent = btn.dataset.rawText || btn.textContent;
    }
  }

  function setResultState(elOrId, type) {
    const el = typeof elOrId === 'string' ? document.getElementById(elOrId) : elOrId;
    if (!el) return;
    el.classList.remove('result-ok', 'result-warn', 'result-error');
    if (type) el.classList.add(type);
  }

  function parseMaybeJSONResponse(resp) {
    return resp.text().then((t) => {
      try {
        return JSON.parse(t);
      } catch (_) {
        return { ok: false, raw: t };
      }
    });
  }

  function toInt(v, dflt) {
    const n = parseInt(v, 10);
    return Number.isFinite(n) ? n : dflt;
  }

  function setText(id, text) {
    const el = document.getElementById(id);
    if (!el) return;
    el.textContent = text;
  }

  function escapeHtml(s) {
    return String(s == null ? '' : s)
      .replaceAll('&', '&amp;')
      .replaceAll('<', '&lt;')
      .replaceAll('>', '&gt;')
      .replaceAll('"', '&quot;')
      .replaceAll("'", '&#39;');
  }

  global.UIHelpers = {
    setBtnLoading,
    setResultState,
    parseMaybeJSONResponse,
    toInt,
    setText,
    escapeHtml,
  };
})(window);
