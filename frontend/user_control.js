// user_control.js：用户控制页逻辑

document.addEventListener('DOMContentLoaded', ()=>{
  const { setBtnLoading, setResultState } = window.UIHelpers || {};
  const LiveShared = window.LiveShared || {};
  const TuningShared = window.TuningShared || {};
  const {
    refreshLiveStatus,
    startLive,
    stopLive,
    extractRadarVector,
  } = LiveShared;

  const doRefreshLiveStatus = refreshLiveStatus || (async () => {});
  const doStartLive = startLive || (async () => ({ ok: false, error: 'live_shared_unavailable' }));
  const doStopLive = stopLive || (async () => ({ ok: false, error: 'live_shared_unavailable' }));
  const getRadarVector = extractRadarVector || (() => null);

  function setTuneResultState(type) {
    setResultState('tune-result', type);
  }

  document.getElementById('radar-random').addEventListener('click', ()=>{
    const vals = [Math.random(), Math.random(), Math.random(), Math.random()];
    if (window.radarUpdate) window.radarUpdate(vals);
  });

  if (typeof window.addAgentWSHandler === 'function') {
    addAgentWSHandler((data)=>{
      try{
        const vector = getRadarVector(data);
        if (vector && window.radarUpdate) window.radarUpdate(vector);
      }catch(e){console.warn('ws parse', e)}
    });
  }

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

  const startBtn = document.getElementById('live-start');
  document.getElementById('live-start').addEventListener('click', async ()=>{
    const style = document.getElementById('live-style').value;
    setBtnLoading(startBtn, true, '启动中');
    try{ const j=await doStartLive(style); await doRefreshLiveStatus(); if(j && !j.ok) alert('启动失败:'+ (j.error||JSON.stringify(j))); }catch(e){ alert(String(e)) }
    finally { setBtnLoading(startBtn, false); }
  });
  const stopBtn = document.getElementById('live-stop');
  document.getElementById('live-stop').addEventListener('click', async ()=>{
    setBtnLoading(stopBtn, true, '停止中');
    try{ const j=await doStopLive(); await doRefreshLiveStatus(); if(j && !j.ok) alert('停止失败:'+ (j.error||JSON.stringify(j))); }catch(e){ alert(String(e)) }
    finally { setBtnLoading(stopBtn, false); }
  });
  doRefreshLiveStatus();
});
