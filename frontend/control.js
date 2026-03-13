async function fetchJSON(path) {
  const fn = window.fetchJSON || (async (p) => {
    const r = await fetch(p);
    if (!r.ok) throw new Error(`fetch ${p} failed: ${r.status}`);
    return r.json();
  });
  return fn(path);
}

function getEl(id) {
  return document.getElementById(id);
}

function safeSetText(id, text) {
  const el = getEl(id);
  if (!el) return;
  el.textContent = text;
}

function devLogSafe(msg) {
  if (typeof window.devLog === 'function') window.devLog(msg);
}

function parseMaybeJSONResponse(resp) {
  return resp.text().then((t) => {
    try {
      return JSON.parse(t);
    } catch {
      return { ok: false, raw: t };
    }
  });
}

function toNorm(v) {
  if (v == null) return 0;
  if (typeof v === 'number') {
    if (v >= 0 && v <= 1) return v;
    if (v >= 0 && v <= 100) return Math.min(1, v / 100);
    if (v < 0) return Math.max(0, Math.min(1, (v + 60) / 60));
    return Math.min(1, v / 100);
  }
  const n = parseFloat(String(v));
  if (!isFinite(n)) return 0;
  return toNorm(n);
}

function pickFirst(obj, keys) {
  if (!obj || typeof obj !== 'object') return null;
  for (const k of keys) {
    if (k in obj) return obj[k];
  }
  return null;
}

function updateRadarFromPayload(data) {
  const payload = data?.metrics || data?.evaluation || data?.projection || data?.result || data;
  if (!payload || typeof payload !== 'object') return;
  const presence = pickFirst(payload, ['presence', 'presence_score', 'presence_pct', 'presence_confidence']);
  const warmth = pickFirst(payload, ['warmth', 'warmth_score', 'warmth_pct', 'timbre']);
  const dynamic = pickFirst(payload, ['dynamic', 'dynamic_score', 'dynamic_range', 'dynamic_pct']);
  const loudness = pickFirst(payload, ['loudness', 'loudness_score', 'loudness_db', 'loudness_pct']);
  const vals = [presence, warmth, dynamic, loudness].map(toNorm);
  if (typeof window.radarUpdate === 'function') window.radarUpdate(vals);
}

async function loadCapabilities() {
  try {
    const j = await fetchJSON('/api/decision/capabilities');
    safeSetText('capabilities-json', JSON.stringify(j, null, 2));
  } catch (e) {
    safeSetText('capabilities-json', String(e));
    devLogSafe(`loadCapabilities_error: ${String(e)}`);
  }
}

async function loadHwInfo() {
  try {
    const j = await fetchJSON('/api/decision/hw_info');
    safeSetText('hwinfo-json', JSON.stringify(j, null, 2));
  } catch (e) {
    safeSetText('hwinfo-json', String(e));
    devLogSafe(`loadHwInfo_error: ${String(e)}`);
  }
}

async function loadActions() {
  const list = getEl('actions-list');
  if (!list) return;
  try {
    const j = await fetchJSON('/api/decision/actions');
    list.innerHTML = '';
    if (j.ok && Array.isArray(j.actions)) {
      j.actions.forEach(a => {
        const li = document.createElement('li');
        li.textContent = `${a.name} ${JSON.stringify(a.params || {})}`;
        list.appendChild(li);
      });
    } else {
      list.innerHTML = `<li>${JSON.stringify(j)}</li>`;
    }
  } catch (e) {
    list.innerHTML = `<li>${String(e)}</li>`;
    devLogSafe(`loadActions_error: ${String(e)}`);
  }
}

document.addEventListener('DOMContentLoaded', () => {
  loadCapabilities();
  loadHwInfo();
  loadActions();

  // 使用 control_core.js 的统一 WebSocket 管理，避免重复连接
  if (typeof window.addAgentWSHandler === 'function') {
    window.addAgentWSHandler((data) => {
      try {
        if (data && typeof data === 'object' && data.type === 'action_executed') {
          const list = getEl('actions-list');
          if (!list) return;
          const li = document.createElement('li');
          li.textContent = `${data.action?.name || 'unknown'} ${JSON.stringify((data.action && data.action.params) || {})}`;
          list.insertBefore(li, list.firstChild);
        } else {
          updateRadarFromPayload(data);
        }
      } catch (e) {
        console.warn('ws message handling', e);
        devLogSafe(`ws_message_handle_error: ${String(e)}`);
      }
    });
  } else {
    devLogSafe('addAgentWSHandler_unavailable');
  }

  const refreshBtn = getEl('refresh-actions');
  if (refreshBtn) {
    refreshBtn.addEventListener('click', (e) => {
      e.preventDefault();
      loadActions();
    });
  }

  const executeForm = getEl('execute-form');
  if (executeForm) {
    executeForm.addEventListener('submit', async (ev) => {
      ev.preventDefault();
      const name = (getEl('action-name')?.value || '').trim();
      const paramsText = (getEl('action-params')?.value || '').trim();
      let params = {};
      if (paramsText) {
        try {
          params = JSON.parse(paramsText);
        } catch (e) {
          safeSetText('exec-result', '参数 JSON 解析失败: ' + e);
          return;
        }
      }
      try {
        const r = await fetch('/api/decision/execute', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ name, params }),
        });
        const j = await parseMaybeJSONResponse(r);
        safeSetText('exec-result', JSON.stringify(j, null, 2));
        loadActions();
      } catch (e) {
        safeSetText('exec-result', String(e));
      }
    });
  }

  // 大模型调优：虚拟预览与真实麦克风调优（调用后端 autotune by prompt）
  const tuneVirtualBtn = getEl('tune-virtual');
  if (tuneVirtualBtn) {
    tuneVirtualBtn.addEventListener('click', async (ev) => {
      ev.preventDefault();
      const prompt = (getEl('tune-prompt')?.value || '').trim();
      safeSetText('tune-result', '运行中...');
      try {
        const r = await fetch('/api/styles/auto_tune_by_prompt', {
          method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ prompt })
        });
        const j = await parseMaybeJSONResponse(r);
        const resultEl = getEl('tune-result');
        if (!resultEl) return;
        resultEl.textContent = '';
        const pre = document.createElement('pre');
        pre.textContent = JSON.stringify(j, null, 2);
        resultEl.appendChild(pre);

        const suggested = (j && j.prompt && j.prompt.suggested_tuning) || j.suggested_tuning || null;
        if (suggested && typeof suggested === 'object') {
          const box = document.createElement('div');
          box.style.border = '1px solid #ddd';
          box.style.padding = '8px';
          box.style.marginTop = '8px';
          const title = document.createElement('div');
          title.textContent = '检测到 LLM 建议的调优参数：';
          title.style.fontWeight = '600';
          box.appendChild(title);
          const sPre = document.createElement('pre');
          sPre.textContent = JSON.stringify(suggested, null, 2);
          box.appendChild(sPre);
          const applyBtn = document.createElement('button');
          applyBtn.textContent = '应用建议到当前麦克风配置';
          applyBtn.addEventListener('click', async () => {
            applyBtn.disabled = true;
            applyBtn.textContent = '应用中...';
            try {
              const r2 = await fetch('/api/hardware/mic_profile', {
                method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ profile: suggested })
              });
              const j2 = await parseMaybeJSONResponse(r2);
              if (j2 && j2.ok) {
                applyBtn.textContent = '已应用';
                setTimeout(() => { applyBtn.textContent = '已应用'; }, 1200);
              } else {
                applyBtn.textContent = '应用失败';
                alert('应用失败: ' + (j2 && j2.error));
              }
            } catch (e) {
              applyBtn.textContent = '应用出错';
              alert(String(e));
            } finally {
              applyBtn.disabled = false;
            }
          });
          box.appendChild(applyBtn);
          resultEl.appendChild(box);
        }

        if (j && j.preview && j.evaluation) {
          const avg = j.preview.summary && j.preview.summary.avg_rms_db;
          const dyn = j.preview.summary && j.preview.summary.avg_peak_db && j.preview.summary.avg_rms_db ? (j.preview.summary.avg_peak_db - j.preview.summary.avg_rms_db) : null;
          const presence = j.evaluation && j.evaluation.adjustments ? 0.6 : 0.5;
          const warmth = 0.5;
          const loudness = avg != null ? Math.min(1, Math.max(0, (avg + 60) / 40)) : 0.5;
          if (window.radarUpdate) window.radarUpdate([presence, warmth, dyn ? Math.min(1, dyn / 30) : 0.5, loudness]);
        }
      } catch (e) {
        safeSetText('tune-result', String(e));
      }
    });
  }

  const tuneRealBtn = getEl('tune-real');
  if (tuneRealBtn) {
    tuneRealBtn.addEventListener('click', async (ev) => {
      ev.preventDefault();
      const prompt = (getEl('tune-prompt')?.value || '').trim();
      safeSetText('tune-result', '正在对真实麦克风进行调优（可能需要数十秒）...');
      try {
        const r = await fetch('/api/hardware/mic_auto_tune_by_prompt', {
          method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ prompt, loops: 3, frames_per_block: 2048 })
        });
        const j = await parseMaybeJSONResponse(r);
        const resultEl = getEl('tune-result');
        if (!resultEl) return;
        resultEl.textContent = '';
        const pre = document.createElement('pre');
        pre.textContent = JSON.stringify(j, null, 2);
        resultEl.appendChild(pre);

        const suggested = (j && j.prompt && j.prompt.suggested_tuning) || j.suggested_tuning || null;
        if (suggested && typeof suggested === 'object') {
          const box = document.createElement('div');
          box.style.border = '1px solid #ddd';
          box.style.padding = '8px';
          box.style.marginTop = '8px';
          const title = document.createElement('div');
          title.textContent = '检测到 LLM 建议的调优参数：';
          title.style.fontWeight = '600';
          box.appendChild(title);
          const sPre = document.createElement('pre');
          sPre.textContent = JSON.stringify(suggested, null, 2);
          box.appendChild(sPre);
          const applyBtn = document.createElement('button');
          applyBtn.textContent = '将建议作为当前配置并应用';
          applyBtn.addEventListener('click', async () => {
            applyBtn.disabled = true;
            applyBtn.textContent = '应用中...';
            try {
              const r2 = await fetch('/api/hardware/mic_profile', {
                method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ profile: suggested })
              });
              const j2 = await parseMaybeJSONResponse(r2);
              if (j2 && j2.ok) {
                applyBtn.textContent = '已应用';
                setTimeout(() => { applyBtn.textContent = '已应用'; }, 1200);
              } else {
                applyBtn.textContent = '应用失败';
                alert('应用失败: ' + (j2 && j2.error));
              }
            } catch (e) {
              applyBtn.textContent = '应用出错';
              alert(String(e));
            } finally {
              applyBtn.disabled = false;
            }
          });
          box.appendChild(applyBtn);
          resultEl.appendChild(box);
        }

        if (j && j.projected_features && j.evaluation) {
          const proj = j.projected_features;
          const avg = proj.avg_rms_db;
          const dyn = proj.dynamic_span_db;
          const presence = proj.presence_delta_db != null ? Math.min(1, Math.max(0, (proj.presence_delta_db + 6) / 12)) : 0.5;
          const warmth = proj.warmth_delta_db != null ? Math.min(1, Math.max(0, (proj.warmth_delta_db + 6) / 12)) : 0.5;
          const loudness = avg != null ? Math.min(1, Math.max(0, (avg + 60) / 40)) : 0.5;
          if (window.radarUpdate) window.radarUpdate([presence, warmth, dyn ? Math.min(1, dyn / 30) : 0.5, loudness]);
        }
      } catch (e) {
        safeSetText('tune-result', String(e));
      }
    });
  }

  // 直播小模型控制：启动/停止
  async function refreshLiveStatus() {
    try {
      const r = await fetch('/api/hardware/live_control');
      const j = await parseMaybeJSONResponse(r);
      const status = getEl('live-status');
      if (!status) return;
      if (j && j.running) {
        status.textContent = '运行中';
        status.style.background = '#e6f9f0';
        status.style.color = '#0b6f3a';
      } else {
        status.textContent = '未运行';
        status.style.background = '';
        status.style.color = '';
      }
    } catch (e) {
      devLogSafe(`refreshLiveStatus_error: ${String(e)}`);
    }
  }

  const liveStartBtn = getEl('live-start');
  if (liveStartBtn) {
    liveStartBtn.addEventListener('click', async (ev) => {
      ev.preventDefault();
      const style = getEl('live-style')?.value;
      try {
        const r = await fetch('/api/hardware/live_control/start', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ style_id: style, interval: 2.0 })
        });
        const j = await parseMaybeJSONResponse(r);
        await refreshLiveStatus();
        if (j && !j.ok) alert('启动失败: ' + (j.error || JSON.stringify(j)));
      } catch (e) { alert(String(e)); }
    });
  }

  const liveStopBtn = getEl('live-stop');
  if (liveStopBtn) {
    liveStopBtn.addEventListener('click', async (ev) => {
      ev.preventDefault();
      try {
        const r = await fetch('/api/hardware/live_control/stop', { method: 'POST' });
        const j = await parseMaybeJSONResponse(r);
        await refreshLiveStatus();
        if (j && !j.ok) alert('停止失败: ' + (j.error || JSON.stringify(j)));
      } catch (e) { alert(String(e)); }
    });
  }

  // initial live status
  refreshLiveStatus();
});
