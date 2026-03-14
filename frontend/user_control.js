// user_control.js
function fetchJSON(path){
  return fetch(path).then(r=>{ if(!r.ok) throw new Error(r.status); return r.json(); });
}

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
    const el = document.getElementById('tune-result');
    if (!el) return;
    el.classList.remove('result-ok', 'result-warn', 'result-error');
    if (type) el.classList.add(type);
  }

  // radar random
  document.getElementById('radar-random').addEventListener('click', ()=>{
    const vals = [Math.random(), Math.random(), Math.random(), Math.random()];
    if (window.radarUpdate) window.radarUpdate(vals);
  });

  // websocket for evaluation metrics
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

  // tuning buttons
  const tuneVirtualBtn = document.getElementById('tune-virtual');
  document.getElementById('tune-virtual').addEventListener('click', async ()=>{
    const prompt = document.getElementById('tune-prompt').value.trim();
    const el = document.getElementById('tune-result'); el.textContent = '运行中...';
    setBtnLoading(tuneVirtualBtn, true, '预览中');
    setResultState('');
    try{
      const r = await fetch('/api/styles/auto_tune_by_prompt', {method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify({prompt, use_llm:true})});
      const j = await r.json(); el.textContent = JSON.stringify(j, null, 2);
      const fit = j?.evaluation?.fit;
      if (fit === 'good') setResultState('result-ok');
      else if (fit === 'warn') setResultState('result-warn');
      else if (fit === 'bad') setResultState('result-error');
      else setResultState(j?.ok ? 'result-ok' : 'result-error');

      const suggested2 = (j && j.prompt && j.prompt.suggested_tuning) || j.suggested_tuning || null;
      if (suggested2 && typeof suggested2 === 'object'){
        const modal = document.getElementById('suggestion-editor'); const ta = document.getElementById('suggestion-json'); const apply = document.getElementById('suggestion-apply'); const cancel = document.getElementById('suggestion-cancel');
        ta.value = JSON.stringify(suggested2, null, 2);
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
      }
      const suggested = (j && j.prompt && j.prompt.suggested_tuning) || j.suggested_tuning || null;
      if (suggested && typeof suggested === 'object'){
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
        apply.removeEventListener('click', apply._cb||(()=>{})); apply._cb = doApply; apply.addEventListener('click', doApply);
        cancel.onclick = ()=>{ modal.style.display='none'; };
      }
    }catch(e){ el.textContent = String(e); setResultState('result-error'); }
    finally { setBtnLoading(tuneVirtualBtn, false); }
  });

  const tuneRealBtn = document.getElementById('tune-real');
  document.getElementById('tune-real').addEventListener('click', async ()=>{
    const prompt = document.getElementById('tune-prompt').value.trim();
    const el = document.getElementById('tune-result'); el.textContent = '运行中...';
    setBtnLoading(tuneRealBtn, true, '调优中');
    setResultState('');
    try{
      const r = await fetch('/api/hardware/mic_auto_tune_by_prompt', {method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify({prompt, use_llm:true, loops:3, frames_per_block:2048})});
      const j = await r.json(); el.textContent = JSON.stringify(j, null, 2);
      const fit = j?.evaluation?.fit;
      if (fit === 'good') setResultState('result-ok');
      else if (fit === 'warn') setResultState('result-warn');
      else if (fit === 'bad') setResultState('result-error');
      else setResultState(j?.ok ? 'result-ok' : 'result-error');
    }catch(e){ el.textContent = String(e); setResultState('result-error'); }
    finally { setBtnLoading(tuneRealBtn, false); }
  });

  // live control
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
