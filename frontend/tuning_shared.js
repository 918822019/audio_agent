(function (global) {
  const {
    setBtnLoading,
    setResultState,
    parseMaybeJSONResponse,
  } = global.UIHelpers || {};

  const {
    requestJSON,
  } = global.APIClient || {};

  function defaultParseJSON(text) {
    try {
      return JSON.parse(text);
    } catch (_) {
      return null;
    }
  }

  function apiRequestJSON(path, init) {
    if (requestJSON) {
      return requestJSON(path, init);
    }
    return fetch(path, init).then(async (r) => {
      const text = await r.text();
      const parsed = defaultParseJSON(text);
      if (!r.ok) {
        const msg = parsed && parsed.error ? JSON.stringify(parsed.error) : `${r.status} ${text}`;
        throw new Error(msg);
      }
      return parsed != null ? parsed : { ok: false, raw: text };
    });
  }

  function normalizeTuneResultState(j) {
    const fit = j && j.evaluation ? j.evaluation.fit : null;
    if (fit === "good") return "result-ok";
    if (fit === "warn") return "result-warn";
    if (fit === "bad") return "result-error";
    return j && j.ok ? "result-ok" : "result-error";
  }

  function maybeUpdateRadarByResult(j) {
    if (!global.radarUpdate) return;
    if (j && j.preview && j.evaluation) {
      const avg = j.preview.summary && j.preview.summary.avg_rms_db;
      const dyn =
        j.preview.summary &&
        j.preview.summary.avg_peak_db &&
        j.preview.summary.avg_rms_db
          ? j.preview.summary.avg_peak_db - j.preview.summary.avg_rms_db
          : null;
      const presence = j.evaluation && j.evaluation.adjustments ? 0.6 : 0.5;
      const warmth = 0.5;
      const loudness = avg != null ? Math.min(1, Math.max(0, (avg + 60) / 40)) : 0.5;
      global.radarUpdate([presence, warmth, dyn ? Math.min(1, dyn / 30) : 0.5, loudness]);
      return;
    }
    if (j && j.projected_features && j.evaluation) {
      const proj = j.projected_features;
      const avg = proj.avg_rms_db;
      const dyn = proj.dynamic_span_db;
      const presence =
        proj.presence_delta_db != null
          ? Math.min(1, Math.max(0, (proj.presence_delta_db + 6) / 12))
          : 0.5;
      const warmth =
        proj.warmth_delta_db != null
          ? Math.min(1, Math.max(0, (proj.warmth_delta_db + 6) / 12))
          : 0.5;
      const loudness = avg != null ? Math.min(1, Math.max(0, (avg + 60) / 40)) : 0.5;
      global.radarUpdate([presence, warmth, dyn ? Math.min(1, dyn / 30) : 0.5, loudness]);
    }
  }

  function openSuggestionEditor(initialSuggested) {
    const suggested = initialSuggested && typeof initialSuggested === "object" ? initialSuggested : null;
    if (!suggested) return;

    const modal = document.getElementById("suggestion-editor");
    const ta = document.getElementById("suggestion-json");
    const applyBtn = document.getElementById("suggestion-apply");
    const cancelBtn = document.getElementById("suggestion-cancel");
    const previewBtn = document.getElementById("suggestion-preview");
    const revertBtn = document.getElementById("suggestion-revert");

    if (!modal || !ta || !applyBtn || !cancelBtn) return;

    ta.value = JSON.stringify(suggested, null, 2);
    modal.style.display = "block";
    applyBtn.disabled = false;
    applyBtn.textContent = "应用";

    const removeOld = (btn) => {
      if (!btn) return;
      if (btn._cb) btn.removeEventListener("click", btn._cb);
    };

    const parseEditorJSON = () => {
      try {
        return JSON.parse(ta.value);
      } catch (e) {
        alert("JSON 解析错误: " + e);
        return null;
      }
    };

    const doApply = async () => {
      setBtnLoading && setBtnLoading(applyBtn, true, "应用中");
      try {
        const parsed = parseEditorJSON();
        if (!parsed) return;
        const j2 = await apiRequestJSON("/api/hardware/mic_profile", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ profile: parsed }),
        });
        if (j2 && j2.ok) {
          applyBtn.textContent = "已应用";
          setTimeout(() => {
            modal.style.display = "none";
          }, 800);
        } else {
          applyBtn.textContent = "应用失败";
          alert("应用失败: " + (j2 && j2.error ? JSON.stringify(j2.error) : "unknown"));
        }
      } catch (e) {
        applyBtn.textContent = "应用出错";
        alert(String(e));
      } finally {
        setBtnLoading && setBtnLoading(applyBtn, false);
      }
    };

    const doPreview = async () => {
      if (!previewBtn) return;
      setBtnLoading && setBtnLoading(previewBtn, true, "试听中");
      try {
        const parsed = parseEditorJSON();
        if (!parsed) return;
        const j2 = await apiRequestJSON("/api/hardware/mic_profile/preview", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ profile: parsed }),
        });
        if (j2 && j2.ok) {
          previewBtn.textContent = "已试听";
          setTimeout(() => {
            previewBtn.textContent = "试听（预览）";
          }, 900);
        } else {
          previewBtn.textContent = "试听失败";
          alert("试听失败: " + (j2 && j2.error ? JSON.stringify(j2.error) : "unknown"));
        }
      } catch (e) {
        alert(String(e));
      } finally {
        setBtnLoading && setBtnLoading(previewBtn, false);
      }
    };

    const doRevert = async () => {
      if (!revertBtn) return;
      setBtnLoading && setBtnLoading(revertBtn, true, "回退中");
      try {
        const j3 = await apiRequestJSON("/api/hardware/mic_profile/revert", { method: "POST" });
        if (j3 && j3.ok) {
          revertBtn.textContent = "已回退";
          setTimeout(() => {
            revertBtn.textContent = "回退";
            modal.style.display = "none";
          }, 900);
        } else {
          revertBtn.textContent = "回退失败";
          alert("回退失败: " + (j3 && j3.error ? JSON.stringify(j3.error) : "unknown"));
        }
      } catch (e) {
        alert(String(e));
      } finally {
        setBtnLoading && setBtnLoading(revertBtn, false);
      }
    };

    removeOld(applyBtn);
    applyBtn._cb = doApply;
    applyBtn.addEventListener("click", doApply);

    if (previewBtn) {
      removeOld(previewBtn);
      previewBtn._cb = doPreview;
      previewBtn.addEventListener("click", doPreview);
    }

    if (revertBtn) {
      removeOld(revertBtn);
      revertBtn._cb = doRevert;
      revertBtn.addEventListener("click", doRevert);
    }

    cancelBtn.onclick = () => {
      modal.style.display = "none";
    };
  }

  async function runPromptTune(opts) {
    const {
      endpoint,
      prompt,
      llmApiKey,
      bodyExtra,
      buttonEl,
      loadingText,
      onBefore,
      onSuccess,
      onError,
      onFinally,
    } = opts || {};

    if (onBefore) onBefore();
    if (buttonEl && setBtnLoading) setBtnLoading(buttonEl, true, loadingText || "运行中");

    try {
      const body = Object.assign(
        { prompt: prompt || "", use_llm: true },
        bodyExtra || {},
        llmApiKey ? { llm_api_key: llmApiKey } : {}
      );

      const resp = await fetch(endpoint, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
      });
      const parsed = parseMaybeJSONResponse ? await parseMaybeJSONResponse(resp) : await resp.json();
      if (onSuccess) await onSuccess(parsed, resp);
      return parsed;
    } catch (e) {
      if (onError) onError(e);
      throw e;
    } finally {
      if (buttonEl && setBtnLoading) setBtnLoading(buttonEl, false);
      if (onFinally) onFinally();
    }
  }

  global.TuningShared = {
    runPromptTune,
    openSuggestionEditor,
    maybeUpdateRadarByResult,
    normalizeTuneResultState,
  };
})(window);
