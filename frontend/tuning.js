// tuning.js - handlers for virtual and real autotune by prompt and suggested-tuning UI
document.addEventListener('DOMContentLoaded', ()=>{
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

  function setResultState(type) {
    const resultEl = document.getElementById('tune-result');
    if (!resultEl) return;
    resultEl.classList.remove('result-ok', 'result-warn', 'result-error');
    if (type) resultEl.classList.add(type);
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
        const modal = document.getElementById('suggestion-editor'); const ta = document.getElementById('suggestion-json'); const apply = document.getElementById('suggestion-apply'); const cancel = document.getElementById('suggestion-cancel');
        ta.value = JSON.stringify(suggested, null, 2);
        modal.style.display = 'block';
        apply.disabled = false; apply.textContent = '应用';
        const doApply = async ()=>{
          setBtnLoading(apply, true, '应用中');
          try{
            let parsed=null; try{ parsed = JSON.parse(ta.value); }catch(e){ alert('JSON 解析错误: '+e); return; }
            const r2 = await fetch('/api/hardware/mic_profile', {method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify({profile: parsed})}); const j2=await r2.json(); if(j2 && j2.ok){ apply.textContent='已应用'; setTimeout(()=>{ modal.style.display='none'; },800); } else { apply.textContent='应用失败'; alert('应用失败: '+(j2&&j2.error)); }
          }catch(e){ apply.textContent='应用出错'; alert(String(e)); } finally { setBtnLoading(apply, false); }
        };
        const doPreview = async ()=>{
          const previewBtn = document.getElementById('suggestion-preview');
          setBtnLoading(previewBtn, true, '试听中');
          try{
            let parsed=null; try{ parsed = JSON.parse(ta.value); }catch(e){ alert('JSON 解析错误: '+e); return; }
            const r2 = await fetch('/api/hardware/mic_profile/preview', {method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify({profile: parsed})}); const j2=await r2.json(); if(j2 && j2.ok){ previewBtn.textContent='已试听'; setTimeout(()=>{ previewBtn.textContent='试听（预览）'; },900); } else { previewBtn.textContent='试听失败'; alert('试听失败: '+(j2&&j2.error)); }
          }catch(e){ alert(String(e)); } finally { setBtnLoading(previewBtn, false); }
        };
        const doRevert = async ()=>{
          const revertBtn = document.getElementById('suggestion-revert');
          setBtnLoading(revertBtn, true, '回退中');
          try{
            const r3 = await fetch('/api/hardware/mic_profile/revert', {method:'POST'}); const j3 = await r3.json(); if(j3 && j3.ok){ revertBtn.textContent='已回退'; setTimeout(()=>{ revertBtn.textContent='回退'; modal.style.display='none'; },900);} else { revertBtn.textContent='回退失败'; alert('回退失败:'+(j3&&j3.error)); }
          }catch(e){ alert(String(e)); } finally { setBtnLoading(revertBtn, false); }
        };
        apply.removeEventListener('click', apply._cb||(()=>{})); apply._cb = doApply; apply.addEventListener('click', doApply);
        const previewBtn = document.getElementById('suggestion-preview'); previewBtn.removeEventListener('click', previewBtn._cb||(()=>{})); previewBtn._cb = doPreview; previewBtn.addEventListener('click', doPreview);
        const revertBtn = document.getElementById('suggestion-revert'); revertBtn.removeEventListener('click', revertBtn._cb||(()=>{})); revertBtn._cb = doRevert; revertBtn.addEventListener('click', doRevert);
        cancel.onclick = ()=>{ modal.style.display='none'; };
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
    setResultState('');
    const prompt = document.getElementById('tune-prompt').value.trim(); const llmApiKey = (document.getElementById('llm-api-key') && document.getElementById('llm-api-key').value ? document.getElementById('llm-api-key').value.trim() : ''); const el=document.getElementById('tune-result'); el.textContent='运行中...'; appendRealtimeTrace('request_start route=styles/auto_tune_by_prompt'); if (window.devLog) window.devLog(`request_start styles/auto_tune_by_prompt key_provided=${llmApiKey.length>0}`); try{ const r = await fetch('/api/styles/auto_tune_by_prompt', {method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify({prompt, use_llm:true, llm_api_key: llmApiKey, max_steps:6, min_step_ms:220})}); appendRealtimeTrace(`response_received status=${r.status}`); if (window.devLog) window.devLog(`response styles/auto_tune_by_prompt status=${r.status}`); const j = await r.json(); if (j && j.agent_debug) { appendRealtimeTrace(`agent_debug pipeline=${j.agent_debug.pipeline} steps=${j.agent_debug.actual_steps}/${j.agent_debug.max_steps} stop=${j.agent_debug.stop_reason} total_ms=${j.agent_debug.total_elapsed_ms}`); } if (j && j.prompt && Array.isArray(j.prompt.llm_trace)) { j.prompt.llm_trace.forEach((item, idx)=>{ appendRealtimeTrace(`response_trace#${idx+1} source=${item&&item.source?item.source:'unknown'} reason=${item&&item.reason?item.reason:'unknown'} elapsed_ms=${item&&item.elapsed_ms!=null?item.elapsed_ms:'n/a'}`); }); } await showResultAndSuggested(j); if (j && j.preview && j.evaluation){ const avg = j.preview.summary && j.preview.summary.avg_rms_db; const dyn = j.preview.summary && j.preview.summary.avg_peak_db && j.preview.summary.avg_rms_db ? (j.preview.summary.avg_peak_db - j.preview.summary.avg_rms_db) : null; const presence = j.evaluation && j.evaluation.adjustments ? 0.6 : 0.5; const warmth=0.5; const loudness = avg!=null?Math.min(1,Math.max(0,(avg+60)/40)):0.5; if(window.radarUpdate) window.radarUpdate([presence,warmth,dyn?Math.min(1,dyn/30):0.5,loudness]); }
      const fit = j?.evaluation?.fit;
      if (fit === 'good') setResultState('result-ok');
      else if (fit === 'warn') setResultState('result-warn');
      else if (fit === 'bad') setResultState('result-error');
      else setResultState(j?.ok ? 'result-ok' : 'result-error');
    }catch(e){ if (window.devLog) window.devLog(`error styles/auto_tune_by_prompt ${String(e)}`); document.getElementById('tune-result').textContent = String(e); setResultState('result-error'); }
    finally { setBtnLoading(tuneVirtualBtn, false); }
  });

  const tuneRealBtn = document.getElementById('tune-real');
  document.getElementById('tune-real').addEventListener('click', async (ev)=>{
    clearRealtimeTrace();
    ev.preventDefault();
    setBtnLoading(tuneRealBtn, true, '真实调优中');
    setResultState('');
    const prompt = document.getElementById('tune-prompt').value.trim(); const llmApiKey = (document.getElementById('llm-api-key') && document.getElementById('llm-api-key').value ? document.getElementById('llm-api-key').value.trim() : ''); const el=document.getElementById('tune-result'); el.textContent='正在对真实麦克风进行调优（可能需要数十秒）...'; appendRealtimeTrace('request_start route=hardware/mic_auto_tune_by_prompt'); if (window.devLog) window.devLog(`request_start hardware/mic_auto_tune_by_prompt key_provided=${llmApiKey.length>0}`); try{ const r = await fetch('/api/hardware/mic_auto_tune_by_prompt', {method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify({prompt, use_llm:true, llm_api_key: llmApiKey, loops:3, frames_per_block:2048, max_steps:6, min_step_ms:220})}); appendRealtimeTrace(`response_received status=${r.status}`); if (window.devLog) window.devLog(`response hardware/mic_auto_tune_by_prompt status=${r.status}`); const j = await r.json(); if (j && j.agent_debug) { appendRealtimeTrace(`agent_debug pipeline=${j.agent_debug.pipeline} steps=${j.agent_debug.actual_steps}/${j.agent_debug.max_steps} stop=${j.agent_debug.stop_reason} total_ms=${j.agent_debug.total_elapsed_ms}`); } if (j && j.prompt && Array.isArray(j.prompt.llm_trace)) { j.prompt.llm_trace.forEach((item, idx)=>{ appendRealtimeTrace(`response_trace#${idx+1} source=${item&&item.source?item.source:'unknown'} reason=${item&&item.reason?item.reason:'unknown'} elapsed_ms=${item&&item.elapsed_ms!=null?item.elapsed_ms:'n/a'}`); }); } await showResultAndSuggested(j); if (j && j.projected_features && j.evaluation){ const proj=j.projected_features; const avg=proj.avg_rms_db; const dyn=proj.dynamic_span_db; const presence=proj.presence_delta_db!=null?Math.min(1,Math.max(0,(proj.presence_delta_db+6)/12)):0.5; const warmth=proj.warmth_delta_db!=null?Math.min(1,Math.max(0,(proj.warmth_delta_db+6)/12)):0.5; const loudness=avg!=null?Math.min(1,Math.max(0,(avg+60)/40)):0.5; if(window.radarUpdate) window.radarUpdate([presence,warmth,dyn?Math.min(1,dyn/30):0.5,loudness]); }
      const fit = j?.evaluation?.fit;
      if (fit === 'good') setResultState('result-ok');
      else if (fit === 'warn') setResultState('result-warn');
      else if (fit === 'bad') setResultState('result-error');
      else setResultState(j?.ok ? 'result-ok' : 'result-error');
    }catch(e){ if (window.devLog) window.devLog(`error hardware/mic_auto_tune_by_prompt ${String(e)}`); document.getElementById('tune-result').textContent = String(e); setResultState('result-error'); }
    finally { setBtnLoading(tuneRealBtn, false); }
  });
});
