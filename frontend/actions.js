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

  document.getElementById('refresh-actions')?.addEventListener('click', (e)=>{
    e.preventDefault();
    loadActions();
    loadCircuit();
  });

  document.getElementById('refresh-audit')?.addEventListener('click', (e)=>{
    e.preventDefault();
    loadAudit();
  });

  document.getElementById('refresh-circuit')?.addEventListener('click', (e)=>{
    e.preventDefault();
    loadCircuit();
  });

  document.getElementById('execute-form')?.addEventListener('submit', async (ev)=>{
    ev.preventDefault();

    const name = document.getElementById('action-name')?.value?.trim() || '';
    const paramsText = document.getElementById('action-params')?.value?.trim() || '';
    const requestId = document.getElementById('action-request-id')?.value?.trim() || '';
    const idemKey = document.getElementById('action-idempotency-key')?.value?.trim() || '';
    const timeoutMs = toInt(document.getElementById('action-timeout-ms')?.value, 1500);
    const maxRetries = toInt(document.getElementById('action-max-retries')?.value, 1);

    let params = {};
    if (paramsText) {
      try { params = JSON.parse(paramsText); }
      catch (e) {
        setText('exec-result', '参数 JSON 解析失败: ' + e);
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

    try{
      const r = await fetch('/api/decision/execute', {
        method:'POST',
        headers:{'Content-Type':'application/json'},
        body: JSON.stringify(payload),
      });
      const j = await parseMaybeJSONResponse(r);
      setText('exec-result', JSON.stringify(j, null, 2));
      loadActions();
      loadAudit();
      loadCircuit();
    }catch(e){
      setText('exec-result', String(e));
    }
  });

  document.getElementById('execute-batch-form')?.addEventListener('submit', async (ev)=>{
    ev.preventDefault();

    const batchText = document.getElementById('batch-actions-json')?.value?.trim() || '[]';
    const requestId = document.getElementById('batch-request-id')?.value?.trim() || '';
    const timeoutMs = toInt(document.getElementById('batch-timeout-ms')?.value, 1500);
    const maxRetries = toInt(document.getElementById('batch-max-retries')?.value, 1);

    let actions = [];
    try{
      const parsed = JSON.parse(batchText);
      if (!Array.isArray(parsed)) throw new Error('必须是 JSON 数组');
      actions = parsed;
    }catch(e){
      setText('batch-exec-result', '批量 JSON 解析失败: ' + e);
      return;
    }

    const payload = {
      actions,
      request_id: requestId || undefined,
      timeout_ms: timeoutMs,
      max_retries: maxRetries,
    };

    try{
      const r = await fetch('/api/decision/execute', {
        method:'POST',
        headers:{'Content-Type':'application/json'},
        body: JSON.stringify(payload),
      });
      const j = await parseMaybeJSONResponse(r);
      setText('batch-exec-result', JSON.stringify(j, null, 2));
      loadActions();
      loadAudit();
      loadCircuit();
    }catch(e){
      setText('batch-exec-result', String(e));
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
