// live_control.js - manage live control start/stop/status and radar mapping for events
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

  async function refreshLiveStatus(){
    try{ const r=await fetch('/api/hardware/live_control'); const j=await r.json(); const status=document.getElementById('live-status'); if(j && j.running){ status.textContent='运行中'; status.style.background='#e6f9f0'; status.style.color='#0b6f3a'; } else { status.textContent='未运行'; status.style.background=''; status.style.color=''; } }catch(e){}
  }

  const startBtn = document.getElementById('live-start');
  document.getElementById('live-start').addEventListener('click', async (ev)=>{ ev.preventDefault(); const style = document.getElementById('live-style').value; setBtnLoading(startBtn, true, '启动中'); try{ const r = await fetch('/api/hardware/live_control/start',{method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify({style_id: style, interval: 2.0})}); const j=await r.json(); await refreshLiveStatus(); if(j && !j.ok) alert('启动失败: ' + (j.error || JSON.stringify(j))); }catch(e){ alert(String(e)); } finally { setBtnLoading(startBtn, false); } });

  const stopBtn = document.getElementById('live-stop');
  document.getElementById('live-stop').addEventListener('click', async (ev)=>{ ev.preventDefault(); setBtnLoading(stopBtn, true, '停止中'); try{ const r = await fetch('/api/hardware/live_control/stop',{method:'POST'}); const j=await r.json(); await refreshLiveStatus(); if(j && !j.ok) alert('停止失败: ' + (j.error || JSON.stringify(j))); }catch(e){ alert(String(e)); } finally { setBtnLoading(stopBtn, false); } });

  // handle incoming evaluation websocket messages to update radar
  addAgentWSHandler((data)=>{
    try{
      const payload = data.metrics || data.evaluation || data.projection || data;
      if (payload && typeof payload === 'object'){
        const toNorm = (v)=>{ if (v==null) return 0; if (typeof v==='number'){ if(v>=0&&v<=1) return v; if(v<0) return Math.max(0,Math.min(1,(v+60)/60)); return Math.min(1,v/100); } const n=parseFloat(String(v)); return isFinite(n)?toNorm(n):0 };
        const presence = toNorm(payload.presence_delta_db || payload.presence_pct || payload.presence_score);
        const warmth = toNorm(payload.warmth_delta_db || payload.warmth_pct || payload.warmth_score);
        const dynamic = toNorm(payload.dynamic_span_db || payload.dynamic_pct || payload.dynamic_score);
        const loudness = toNorm(payload.avg_rms_db || payload.loudness_db || payload.loudness_pct);
        if (window.radarUpdate) window.radarUpdate([presence, warmth, dynamic, loudness]);
      }
    }catch(e){/* ignore */}
  });

  // initial status
  refreshLiveStatus();
});
