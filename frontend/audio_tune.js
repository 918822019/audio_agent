// 音频调优上传与下载逻辑
(function(){
  const form = document.getElementById('audio-tune-form');
  const fileInput = document.getElementById('audio-file-input');
  const progress = document.getElementById('audio-tune-progress');
  const result = document.getElementById('audio-tune-result');

  form.addEventListener('submit', function(e) {
    e.preventDefault();
    const file = fileInput.files[0];
    if (!file) return;
    progress.style.display = 'block';
    result.innerHTML = '';
    const formData = new FormData();
    formData.append('file', file);
    formData.append('mode', 'agent');
    formData.append('max_steps', '6');
    formData.append('min_step_ms', '220');
    if (window.devLog) window.devLog(`request_start /api/audio/tune file=${file.name}`);
    fetch('/api/audio/tune', {
      method: 'POST',
      body: formData
    }).then(async resp => {
      progress.style.display = 'none';
      const contentType = (resp.headers.get('content-type') || '').toLowerCase();
      if (window.devLog) window.devLog(`response /api/audio/tune status=${resp.status} content_type=${contentType}`);
      if (resp.ok && contentType.includes('audio/wav')) {
        const blob = await resp.blob();
        const url = URL.createObjectURL(blob);
        result.innerHTML = `<a href="${url}" download="tuned_${file.name.replace(/\.[^.]+$/, '.wav')}">下载调优后音频</a>`;
      } else if (resp.ok && contentType.includes('application/json')) {
        const payload = await resp.json();
        if (payload && payload.ok && payload.audio_base64) {
          const binary = atob(payload.audio_base64);
          const bytes = new Uint8Array(binary.length);
          for (let i = 0; i < binary.length; i += 1) {
            bytes[i] = binary.charCodeAt(i);
          }
          const blob = new Blob([bytes], { type: 'audio/wav' });
          const url = URL.createObjectURL(blob);

          let profileHtml = '';
          let iterationHtml = '';
          let detailHtml = '';
          if (payload.tuning_profile) {
            profileHtml = `<div style="margin-top:8px; font-size:13px; color:#444;">调优参数：增益 ${payload.tuning_profile.gain_db} dB，压缩比 ${payload.tuning_profile.compressor_ratio}</div>`;
          }
          if (Array.isArray(payload.history) && payload.history.length > 0) {
            const fit = payload.evaluation && payload.evaluation.fit ? payload.evaluation.fit : 'unknown';
            const totalMs = payload.total_elapsed_ms != null ? Number(payload.total_elapsed_ms).toFixed(1) : 'unknown';
            iterationHtml = `<div style="margin-top:6px; font-size:13px; color:#444;">Agent 迭代 ${payload.history.length} 轮，最终拟合：${fit}，总耗时：${totalMs} ms</div>`;

            const actions = Array.isArray(payload.actions) ? payload.actions : [];
            const actionMap = new Map(actions.map(item => [item.step, item]));
            const detailRows = payload.history.map(item => {
              const step = item && item.step != null ? item.step : '-';
              const evalObj = item && item.evaluation ? item.evaluation : {};
              const err = evalObj && evalObj.error_db != null ? evalObj.error_db : '-';
              const fitText = evalObj && evalObj.fit ? evalObj.fit : 'unknown';
              const stepMs = item && item.step_elapsed_ms != null ? Number(item.step_elapsed_ms).toFixed(1) : '-';
              const action = actionMap.get(step);
              const actionText = action && action.action ? action.action : 'evaluate';
              return `#${step} action=${actionText}, fit=${fitText}, error_db=${err}, step_ms=${stepMs}`;
            });
            detailHtml = `<pre style="margin-top:8px; font-size:12px; white-space:pre-wrap; background:#f7f8fa; padding:8px; border-radius:6px;">${detailRows.join('\n')}</pre>`;
          }
          result.innerHTML = `<a href="${url}" download="tuned_${file.name.replace(/\.[^.]+$/, '.wav')}">下载调优后音频</a>${profileHtml}${iterationHtml}${detailHtml}`;
          if (window.devLog) window.devLog(`audio_tune_ok steps=${Array.isArray(payload.history)?payload.history.length:0} fit=${payload.evaluation&&payload.evaluation.fit?payload.evaluation.fit:'unknown'}`);
        } else {
          result.innerHTML = `<span style="color:red">处理失败：${JSON.stringify(payload)}</span>`;
          if (window.devLog) window.devLog(`audio_tune_payload_error ${JSON.stringify(payload)}`);
        }
      } else {
        const text = await resp.text();
        result.innerHTML = `<span style="color:red">处理失败：${text}</span>`;
        if (window.devLog) window.devLog(`audio_tune_http_error ${text}`);
      }
    }).catch(err => {
      progress.style.display = 'none';
      result.innerHTML = `<span style="color:red">网络错误：${err}</span>`;
      if (window.devLog) window.devLog(`audio_tune_network_error ${String(err)}`);
    });
  });
})();
