document.addEventListener('DOMContentLoaded', ()=>{
  const { setBtnLoading, setResultState } = window.UIHelpers || {};
  const TuningShared = window.TuningShared || {};

  function setTuneResultState(type) {
    setResultState('tune-result', type);
  }

  function ensureRealtimeTraceEl() {
    const resultEl = document.getElementById('tune-result');
    let box = document.getElementById('llm-realtime-trace-box');
    if (!box) {
      box = document.createElement('div');
      box.id = 'llm-realtime-trace-box';
      box.style.border = '1px solid #ddd';
      box.style.padding = '8px';
      box.style.marginTop = '8px';
      const title = document.createElement('div');
      title.textContent = '大模型调度日志（实时）';
      title.style.fontWeight = '600';
      box.appendChild(title);
      const pre = document.createElement('pre');
      pre.id = 'llm-realtime-trace';
      pre.style.maxHeight = '180px';
      pre.style.overflow = 'auto';
      pre.style.margin = '6px 0 0';
      box.appendChild(pre);
      resultEl.appendChild(box);
    }
    return box.querySelector('#llm-realtime-trace');
  }

  function clearRealtimeTrace() {
    const pre = ensureRealtimeTraceEl();
    pre.textContent = '';
  }

  function appendRealtimeTrace(line) {
    const pre = ensureRealtimeTraceEl();
    const now = new Date().toLocaleTimeString();
    const old = pre.textContent ? (pre.textContent + '\n') : '';
    pre.textContent = `${old}[${now}] ${line}`;
    pre.scrollTop = pre.scrollHeight;
  }

  async function showResultAndSuggested(j){
    const resultEl = document.getElementById('tune-result');
    const oldTrace = document.getElementById('llm-realtime-trace');
    const oldTraceText = oldTrace ? oldTrace.textContent : '';
    resultEl.textContent='';
    if (oldTraceText) {
      const restored = ensureRealtimeTraceEl();
      restored.textContent = oldTraceText;
    }
    const pre=document.createElement('pre'); pre.textContent = JSON.stringify(j, null, 2); resultEl.appendChild(pre);
    const llmTrace = (j && j.prompt && Array.isArray(j.prompt.llm_trace)) ? j.prompt.llm_trace : [];
    if (llmTrace.length > 0) {
      const traceBox = document.createElement('div');
      traceBox.style.border = '1px solid #ddd';
      traceBox.style.padding = '8px';
      traceBox.style.marginTop = '8px';

      const traceTitle = document.createElement('div');
      traceTitle.textContent = '大模型调度日志';
      traceTitle.style.fontWeight = '600';
      traceBox.appendChild(traceTitle);

      const lines = llmTrace.map((item, index) => {
        const source = item && item.source ? item.source : 'unknown';
        const reason = item && item.reason ? item.reason : 'unknown';
        const elapsed = (item && item.elapsed_ms != null) ? item.elapsed_ms : 'n/a';
        const attempted = !!(item && item.attempted);
        return `#${index + 1} attempted=${attempted} source=${source} reason=${reason} elapsed_ms=${elapsed}`;
      });

      const tracePre = document.createElement('pre');
      tracePre.textContent = lines.join('\n');
      traceBox.appendChild(tracePre);
      resultEl.appendChild(traceBox);
    }
    const suggested = (j && j.prompt && j.prompt.suggested_tuning) || j.suggested_tuning || null;
    if (suggested && typeof suggested === 'object'){
      const box=document.createElement('div'); box.style.border='1px solid #ddd'; box.style.padding='8px'; box.style.marginTop='8px'; const title=document.createElement('div'); title.textContent='检测到 LLM 建议的调优参数：'; title.style.fontWeight='600'; box.appendChild(title);
      const sPre=document.createElement('pre'); sPre.textContent = JSON.stringify(suggested, null, 2); box.appendChild(sPre);
      const editBtn = document.createElement('button'); editBtn.textContent='编辑并应用建议';
      editBtn.addEventListener('click', ()=>{
        if (TuningShared.openSuggestionEditor) TuningShared.openSuggestionEditor(suggested);
      });
      box.appendChild(editBtn); resultEl.appendChild(box);
    }
  }

  if (typeof window.addAgentWSHandler === 'function') {
    addAgentWSHandler((data)=>{
      if (!data || data.type !== 'llm_schedule') return;
      const route = data.route || 'unknown_route';
      const stage = data.stage || 'unknown_stage';
      const styleId = data.parsed_style_id ? ` style=${data.parsed_style_id}` : '';
      const fit = data.fit ? ` fit=${data.fit}` : '';
      const reason = data.reason ? ` reason=${data.reason}` : '';
      const error = data.error ? ` error=${data.error}` : '';
      appendRealtimeTrace(`route=${route} stage=${stage}${styleId}${fit}${reason}${error}`);

      if (stage === 'parsed' && Array.isArray(data.llm_trace)) {
        data.llm_trace.forEach((item, index)=>{
          const attempted = !!(item && item.attempted);
          const source = item && item.source ? item.source : 'unknown';
          const itemReason = item && item.reason ? item.reason : 'unknown';
          const elapsed = item && item.elapsed_ms != null ? item.elapsed_ms : 'n/a';
          appendRealtimeTrace(`trace#${index + 1} attempted=${attempted} source=${source} reason=${itemReason} elapsed_ms=${elapsed}`);
        });
      }
    });
  } else {
    appendRealtimeTrace('ws_handler_unavailable: fallback_to_request_logs');
  }

  const tuneVirtualBtn = document.getElementById('tune-virtual');
  document.getElementById('tune-virtual').addEventListener('click', async (ev)=>{
    clearRealtimeTrace();
    ev.preventDefault();
    setBtnLoading(tuneVirtualBtn, true, '虚拟预览中');
    setTuneResultState('');
    const prompt = document.getElementById('tune-prompt').value.trim();
    const llmApiKey = (document.getElementById('llm-api-key') && document.getElementById('llm-api-key').value ? document.getElementById('llm-api-key').value.trim() : '');
    const el=document.getElementById('tune-result');
    el.textContent='运行中...';
    appendRealtimeTrace('request_start route=styles/auto_tune_by_prompt');
    if (window.devLog) window.devLog(`request_start styles/auto_tune_by_prompt key_provided=${llmApiKey.length>0}`);
    try {
      const j = await TuningShared.runPromptTune({
        endpoint: '/api/styles/auto_tune_by_prompt',
        prompt,
        llmApiKey,
        bodyExtra: { max_steps:6, min_step_ms:220 },
        buttonEl: null,
        onSuccess: async (payload, resp)=>{
          appendRealtimeTrace(`response_received status=${resp.status}`);
          if (window.devLog) window.devLog(`response styles/auto_tune_by_prompt status=${resp.status}`);
          if (payload && payload.agent_debug) {
            appendRealtimeTrace(`agent_debug pipeline=${payload.agent_debug.pipeline} steps=${payload.agent_debug.actual_steps}/${payload.agent_debug.max_steps} stop=${payload.agent_debug.stop_reason} total_ms=${payload.agent_debug.total_elapsed_ms}`);
          }
          if (payload && payload.prompt && Array.isArray(payload.prompt.llm_trace)) {
            payload.prompt.llm_trace.forEach((item, idx)=>{
              appendRealtimeTrace(`response_trace#${idx+1} source=${item&&item.source?item.source:'unknown'} reason=${item&&item.reason?item.reason:'unknown'} elapsed_ms=${item&&item.elapsed_ms!=null?item.elapsed_ms:'n/a'}`);
            });
          }
        }
      });
      await showResultAndSuggested(j);
      TuningShared.maybeUpdateRadarByResult && TuningShared.maybeUpdateRadarByResult(j);
      setTuneResultState(
        TuningShared.normalizeTuneResultState ? TuningShared.normalizeTuneResultState(j) : (j?.ok ? 'result-ok' : 'result-error')
      );
    } catch(e){
      if (window.devLog) window.devLog(`error styles/auto_tune_by_prompt ${String(e)}`);
      document.getElementById('tune-result').textContent = String(e);
      setTuneResultState('result-error');
    } finally {
      setBtnLoading(tuneVirtualBtn, false);
    }
  });

  const tuneRealBtn = document.getElementById('tune-real');
  document.getElementById('tune-real').addEventListener('click', async (ev)=>{
    clearRealtimeTrace();
    ev.preventDefault();
    setBtnLoading(tuneRealBtn, true, '真实调优中');
    setTuneResultState('');
    const prompt = document.getElementById('tune-prompt').value.trim();
    const llmApiKey = (document.getElementById('llm-api-key') && document.getElementById('llm-api-key').value ? document.getElementById('llm-api-key').value.trim() : '');
    const el=document.getElementById('tune-result');
    el.textContent='正在对真实麦克风进行调优（可能需要数十秒）...';
    appendRealtimeTrace('request_start route=hardware/mic_auto_tune_by_prompt');
    if (window.devLog) window.devLog(`request_start hardware/mic_auto_tune_by_prompt key_provided=${llmApiKey.length>0}`);
    try {
      const j = await TuningShared.runPromptTune({
        endpoint: '/api/hardware/mic_auto_tune_by_prompt',
        prompt,
        llmApiKey,
        bodyExtra: { loops:3, frames_per_block:2048, max_steps:6, min_step_ms:220 },
        buttonEl: null,
        onSuccess: async (payload, resp)=>{
          appendRealtimeTrace(`response_received status=${resp.status}`);
          if (window.devLog) window.devLog(`response hardware/mic_auto_tune_by_prompt status=${resp.status}`);
          if (payload && payload.agent_debug) {
            appendRealtimeTrace(`agent_debug pipeline=${payload.agent_debug.pipeline} steps=${payload.agent_debug.actual_steps}/${payload.agent_debug.max_steps} stop=${payload.agent_debug.stop_reason} total_ms=${payload.agent_debug.total_elapsed_ms}`);
          }
          if (payload && payload.prompt && Array.isArray(payload.prompt.llm_trace)) {
            payload.prompt.llm_trace.forEach((item, idx)=>{
              appendRealtimeTrace(`response_trace#${idx+1} source=${item&&item.source?item.source:'unknown'} reason=${item&&item.reason?item.reason:'unknown'} elapsed_ms=${item&&item.elapsed_ms!=null?item.elapsed_ms:'n/a'}`);
            });
          }
        }
      });
      await showResultAndSuggested(j);
      TuningShared.maybeUpdateRadarByResult && TuningShared.maybeUpdateRadarByResult(j);
      setTuneResultState(
        TuningShared.normalizeTuneResultState ? TuningShared.normalizeTuneResultState(j) : (j?.ok ? 'result-ok' : 'result-error')
      );
    } catch(e){
      if (window.devLog) window.devLog(`error hardware/mic_auto_tune_by_prompt ${String(e)}`);
      document.getElementById('tune-result').textContent = String(e);
      setTuneResultState('result-error');
    } finally {
      setBtnLoading(tuneRealBtn, false);
    }
  });
});
