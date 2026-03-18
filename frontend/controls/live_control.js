// live_control.js - manage live control start/stop/status and radar mapping for events
document.addEventListener('DOMContentLoaded', ()=>{
  const { setBtnLoading } = window.UIHelpers || {};
  const LiveShared = window.LiveShared || {};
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

  const startBtn = document.getElementById('live-start');
  document.getElementById('live-start').addEventListener('click', async (ev)=>{ ev.preventDefault(); const style = document.getElementById('live-style').value; setBtnLoading(startBtn, true, '启动中'); try{ const j = await doStartLive(style); await doRefreshLiveStatus(); if(j && !j.ok) alert('启动失败: ' + (j.error || JSON.stringify(j))); }catch(e){ alert(String(e)); } finally { setBtnLoading(startBtn, false); } });

  const stopBtn = document.getElementById('live-stop');
  document.getElementById('live-stop').addEventListener('click', async (ev)=>{ ev.preventDefault(); setBtnLoading(stopBtn, true, '停止中'); try{ const j = await doStopLive(); await doRefreshLiveStatus(); if(j && !j.ok) alert('停止失败: ' + (j.error || JSON.stringify(j))); }catch(e){ alert(String(e)); } finally { setBtnLoading(stopBtn, false); } });

  // handle incoming evaluation websocket messages to update radar
  addAgentWSHandler((data)=>{
    try{
      const vector = getRadarVector(data);
      if (vector && window.radarUpdate) window.radarUpdate(vector);
    }catch(e){/* ignore */}
  });

  // initial status
  doRefreshLiveStatus();
});
