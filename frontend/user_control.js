// user_control.js
function fetchJSON(path){
  return fetch(path).then(r=>{ if(!r.ok) throw new Error(r.status); return r.json(); });
}

document.addEventListener('DOMContentLoaded', ()=>{
  const { setBtnLoading, setResultState } = window.UIHelpers || {};
  const TuningShared = window.TuningShared || {};

  function setTuneResultState(type) {
    setResultState('tune-result', type);
  }

  document.getElementById('radar-random').addEventListener('click', ()=>{
    const vals = [Math.random(), Math.random(), Math.random(), Math.random()];
    if (window.radarUpdate) window.radarUpdate(vals);
  });

  try{
    const proto = (location.protocol === 'https:') ? 'wss' : 'ws';
    const ws = new WebSocket(proto + '://' + location.host + '/ws/agent');
    ws.onmessage = (ev)=>{
      try{
        const data = JSON.parse(ev.data);
        const payload = data.metrics || data.evaluation || data.projection || data;
        if (payload && typeof payload === 'object'){
          const toNorm = (v)=>{ if (v==null) return 0; if (typeof v==='number') { if(v>=0&&v<=1) return v; if(v<0) return Math.max(0,Math.min(1,(v+60)/60)); return Math.min(1,v/100);} const n=parseFloat(String(v)); return isFinite(n)?toNorm(n):0 };
          const presence = toNorm(payload.presence_delta_db || payload.presence_pct || payload.presence_score);
          const warmth = toNorm(payload.warmth_delta_db || payload.warmth_pct || payload.warmth_score);
          const dynamic = toNorm(payload.dynamic_span_db || payload.dynamic_pct || payload.dynamic_score);
          const loudness = toNorm(payload.avg_rms_db || payload.loudness_db || payload.loudness_pct);
          if (window.radarUpdate) window.radarUpdate([presence, warmth, dynamic, loudness]);
        }
      }catch(e){console.warn('ws parse', e)}
    };
    ws.onopen = ()=>console.debug('ws connected'); ws.onclose = ()=>console.debug('ws closed');
  }catch(e){console.debug('ws not available', e)}

  const tuneVirtualBtn = document.getElementById('tune-virtual');
  document.getElementById('tune-virtual').addEventListener('click', async ()=>{
    const prompt = document.getElementById('tune-prompt').value.trim();
    const llmApiKey = (document.getElementById('llm-api-key') && document.getElementById('llm-api-key').value ? document.getElementById('llm-api-key').value.trim() : '');
    const el = document.getElementById('tune-result');
    el.textContent = '运行中...';
    setBtnLoading(tuneVirtualBtn, true, '预览中');
    setTuneResultState('');
    try{
      const j = await TuningShared.runPromptTune({
        endpoint: '/api/styles/auto_tune_by_prompt',
        prompt,
        llmApiKey,
        bodyExtra: {}
      });
      el.textContent = JSON.stringify(j, null, 2);
      setTuneResultState(
        TuningShared.normalizeTuneResultState ? TuningShared.normalizeTuneResultState(j) : (j?.ok ? 'result-ok' : 'result-error')
      );
      const suggested = (j && j.prompt && j.prompt.suggested_tuning) || j.suggested_tuning || null;
      if (suggested && TuningShared.openSuggestionEditor) TuningShared.openSuggestionEditor(suggested);
      TuningShared.maybeUpdateRadarByResult && TuningShared.maybeUpdateRadarByResult(j);
    }catch(e){
      el.textContent = String(e);
      setTuneResultState('result-error');
    } finally {
      setBtnLoading(tuneVirtualBtn, false);
    }
  });

  const tuneRealBtn = document.getElementById('tune-real');
  document.getElementById('tune-real').addEventListener('click', async ()=>{
    const prompt = document.getElementById('tune-prompt').value.trim();
    const llmApiKey = (document.getElementById('llm-api-key') && document.getElementById('llm-api-key').value ? document.getElementById('llm-api-key').value.trim() : '');
    const el = document.getElementById('tune-result');
    el.textContent = '运行中...';
    setBtnLoading(tuneRealBtn, true, '调优中');
    setTuneResultState('');
    try{
      const j = await TuningShared.runPromptTune({
        endpoint: '/api/hardware/mic_auto_tune_by_prompt',
        prompt,
        llmApiKey,
        bodyExtra: { loops:3, frames_per_block:2048 }
      });
      el.textContent = JSON.stringify(j, null, 2);
      setTuneResultState(
        TuningShared.normalizeTuneResultState ? TuningShared.normalizeTuneResultState(j) : (j?.ok ? 'result-ok' : 'result-error')
      );
      const suggested = (j && j.prompt && j.prompt.suggested_tuning) || j.suggested_tuning || null;
      if (suggested && TuningShared.openSuggestionEditor) TuningShared.openSuggestionEditor(suggested);
      TuningShared.maybeUpdateRadarByResult && TuningShared.maybeUpdateRadarByResult(j);
    }catch(e){
      el.textContent = String(e);
      setTuneResultState('result-error');
    } finally {
      setBtnLoading(tuneRealBtn, false);
    }
  });

  async function refreshLive(){ try{ const j = await fetchJSON('/api/hardware/live_control'); const status = document.getElementById('live-status'); if(j && j.running){ status.textContent='运行中'; status.style.background='#e6f9f0'; status.style.color='#0b6f3a'; } else { status.textContent='未运行'; status.style.background=''; status.style.color=''; } }catch(e){}
  }
  const startBtn = document.getElementById('live-start');
  document.getElementById('live-start').addEventListener('click', async ()=>{
    const style = document.getElementById('live-style').value;
    setBtnLoading(startBtn, true, '启动中');
    try{ const r = await fetch('/api/hardware/live_control/start',{method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify({style_id: style, interval:2.0})}); const j=await r.json(); await refreshLive(); if(j && !j.ok) alert('启动失败:'+ (j.error||JSON.stringify(j))); }catch(e){ alert(String(e)) }
    finally { setBtnLoading(startBtn, false); }
  });
  const stopBtn = document.getElementById('live-stop');
  document.getElementById('live-stop').addEventListener('click', async ()=>{
    setBtnLoading(stopBtn, true, '停止中');
    try{ const r = await fetch('/api/hardware/live_control/stop',{method:'POST'}); const j=await r.json(); await refreshLive(); if(j && !j.ok) alert('停止失败:'+ (j.error||JSON.stringify(j))); }catch(e){ alert(String(e)) }
    finally { setBtnLoading(stopBtn, false); }
  });
  refreshLive();
});
