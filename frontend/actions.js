// actions.js - load and show actions, capabilities and execute form
document.addEventListener('DOMContentLoaded', ()=>{
  function parseMaybeJSONResponse(resp){
    return resp.text().then((t)=>{
      try{ return JSON.parse(t); }catch(_){ return { ok:false, raw:t }; }
    });
  }

  function toInt(v, dflt){
    const n = parseInt(v, 10);
    return Number.isFinite(n) ? n : dflt;
  }

  function setText(id, text){
    const el = document.getElementById(id);
    if (!el) return;
    el.textContent = text;
  }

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

  function setResultState(el, type){
    if (!el) return;
    el.classList.remove('result-ok', 'result-warn', 'result-error');
    if (type) el.classList.add(type);
  }

  async function loadCapabilities(){
    try{
      const j = await fetchJSON('/api/decision/capabilities');
      setText('capabilities-json', JSON.stringify(j, null, 2));
    }catch(e){
      setText('capabilities-json', String(e));
    }
  }

  async function loadHwInfo(){
    try{
      const j = await fetchJSON('/api/decision/hw_info');
      setText('hwinfo-json', JSON.stringify(j, null, 2));
    }catch(e){
      setText('hwinfo-json', String(e));
    }
  }

  async function loadActions(){
    const list = document.getElementById('actions-list');
    if (!list) return;
    try{
      const j = await fetchJSON('/api/decision/actions');
      list.innerHTML='';
      if (j.ok && Array.isArray(j.actions)) {
        j.actions.forEach(a=>{
          const li=document.createElement('li');
          li.textContent = `${a.name} ${JSON.stringify(a.params||{})}`;
          list.appendChild(li);
        });
      } else {
        list.innerHTML = `<li>${JSON.stringify(j)}</li>`;
      }
    }catch(e){
      list.innerHTML = `<li>${String(e)}</li>`;
    }
  }

  async function loadCircuit(){
    const el = document.getElementById('decision-circuit-json');
    if (!el) return;
    try{
      const j = await fetchJSON('/api/decision/circuit');
      el.textContent = JSON.stringify(j, null, 2);
    }catch(e){
      el.textContent = String(e);
    }
  }

  async function loadAudit(){
    const out = document.getElementById('decision-audit-json');
    if (!out) return;
    const limit = toInt(document.getElementById('audit-limit')?.value, 100);
    const status = (document.getElementById('audit-status')?.value || '').trim();
    const actionName = (document.getElementById('audit-action-name')?.value || '').trim();
    const requestId = (document.getElementById('audit-request-id')?.value || '').trim();

    const q = new URLSearchParams();
    q.set('limit', String(limit));
    if (status) q.set('status', status);
    if (actionName) q.set('action_name', actionName);
    if (requestId) q.set('request_id', requestId);

    try{
      const j = await fetchJSON(`/api/decision/audit?${q.toString()}`);
      out.textContent = JSON.stringify(j, null, 2);
    }catch(e){
      out.textContent = String(e);
    }
  }

  loadCapabilities();
  loadHwInfo();
  loadActions();
  loadCircuit();
  loadAudit();

  const refreshActionsBtn = document.getElementById('refresh-actions');
  document.getElementById('refresh-actions')?.addEventListener('click', async (e)=>{
    e.preventDefault();
    setBtnLoading(refreshActionsBtn, true, '刷新中');
    try {
      await Promise.all([loadActions(), loadCircuit()]);
    } finally {
      setBtnLoading(refreshActionsBtn, false);
    }
  });

  const refreshAuditBtn = document.getElementById('refresh-audit');
  document.getElementById('refresh-audit')?.addEventListener('click', async (e)=>{
    e.preventDefault();
    setBtnLoading(refreshAuditBtn, true, '刷新中');
    try { await loadAudit(); } finally { setBtnLoading(refreshAuditBtn, false); }
  });

  const refreshCircuitBtn = document.getElementById('refresh-circuit');
  document.getElementById('refresh-circuit')?.addEventListener('click', async (e)=>{
    e.preventDefault();
    setBtnLoading(refreshCircuitBtn, true, '刷新中');
    try { await loadCircuit(); } finally { setBtnLoading(refreshCircuitBtn, false); }
  });

  document.getElementById('execute-form')?.addEventListener('submit', async (ev)=>{
    ev.preventDefault();

    const name = document.getElementById('action-name')?.value?.trim() || '';
    const paramsText = document.getElementById('action-params')?.value?.trim() || '';
    const requestId = document.getElementById('action-request-id')?.value?.trim() || '';
    const idemKey = document.getElementById('action-idempotency-key')?.value?.trim() || '';
    const timeoutMs = toInt(document.getElementById('action-timeout-ms')?.value, 1500);
    const maxRetries = toInt(document.getElementById('action-max-retries')?.value, 1);
    const submitBtn = ev.target.querySelector('button[type="submit"]');
    const out = document.getElementById('exec-result');

    let params = {};
    if (paramsText) {
      try { params = JSON.parse(paramsText); }
      catch (e) {
        setText('exec-result', '参数 JSON 解析失败: ' + e);
        setResultState(out, 'result-error');
        return;
      }
    }

    const payload = {
      name,
      params,
      request_id: requestId || undefined,
      idempotency_key: idemKey || undefined,
      timeout_ms: timeoutMs,
      max_retries: maxRetries,
    };

    setBtnLoading(submitBtn, true, '执行中');
    setResultState(out, '');
    try{
      const r = await fetch('/api/decision/execute', {
        method:'POST',
        headers:{'Content-Type':'application/json'},
        body: JSON.stringify(payload),
      });
      const j = await parseMaybeJSONResponse(r);
      setText('exec-result', JSON.stringify(j, null, 2));
      if (j?.ok) setResultState(out, 'result-ok');
      else setResultState(out, 'result-error');
      loadActions();
      loadAudit();
      loadCircuit();
    }catch(e){
      setText('exec-result', String(e));
      setResultState(out, 'result-error');
    } finally {
      setBtnLoading(submitBtn, false);
    }
  });

  document.getElementById('execute-batch-form')?.addEventListener('submit', async (ev)=>{
    ev.preventDefault();

    const batchText = document.getElementById('batch-actions-json')?.value?.trim() || '[]';
    const requestId = document.getElementById('batch-request-id')?.value?.trim() || '';
    const timeoutMs = toInt(document.getElementById('batch-timeout-ms')?.value, 1500);
    const maxRetries = toInt(document.getElementById('batch-max-retries')?.value, 1);
    const submitBtn = ev.target.querySelector('button[type="submit"]');
    const out = document.getElementById('batch-exec-result');

    let actions = [];
    try{
      const parsed = JSON.parse(batchText);
      if (!Array.isArray(parsed)) throw new Error('必须是 JSON 数组');
      actions = parsed;
    }catch(e){
      setText('batch-exec-result', '批量 JSON 解析失败: ' + e);
      setResultState(out, 'result-error');
      return;
    }

    const payload = {
      actions,
      request_id: requestId || undefined,
      timeout_ms: timeoutMs,
      max_retries: maxRetries,
    };

    setBtnLoading(submitBtn, true, '批量执行中');
    setResultState(out, '');
    try{
      const r = await fetch('/api/decision/execute', {
        method:'POST',
        headers:{'Content-Type':'application/json'},
        body: JSON.stringify(payload),
      });
      const j = await parseMaybeJSONResponse(r);
      setText('batch-exec-result', JSON.stringify(j, null, 2));
      if (j?.ok === true) setResultState(out, 'result-ok');
      else if (j?.partial) setResultState(out, 'result-warn');
      else setResultState(out, 'result-error');
      loadActions();
      loadAudit();
      loadCircuit();
    }catch(e){
      setText('batch-exec-result', String(e));
      setResultState(out, 'result-error');
    } finally {
      setBtnLoading(submitBtn, false);
    }
  });

  addAgentWSHandler((data)=>{
    if (!data || typeof data !== 'object') return;
    try{
      if (data.type === 'action_executed' && data.action) {
        const list = document.getElementById('actions-list');
        if (list) {
          const li = document.createElement('li');
          li.textContent = `${data.action.name} ${JSON.stringify(data.action.params||{})}`;
          list.insertBefore(li, list.firstChild);
        }
      }
      if (data.type === 'action_retrying' || data.type === 'decision_circuit_open' || data.type === 'action_failed') {
        loadCircuit();
        loadAudit();
      }
    }catch(_){
      // ignore
    }
  });
});
