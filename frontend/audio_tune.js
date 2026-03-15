(function(){
  const form = document.getElementById('audio-tune-form');
  const fileInput = document.getElementById('audio-file-input');
  const promptInput = document.getElementById('audio-tune-prompt');
  const useLlmInput = document.getElementById('audio-tune-use-llm');
  const llmApiKeyInput = document.getElementById('llm-api-key');
  const progress = document.getElementById('audio-tune-progress');
  const result = document.getElementById('audio-tune-result');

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
    if (!result) return;
    result.classList.remove('result-ok', 'result-warn', 'result-error');
    if (type) result.classList.add(type);
  }

  function escapeHtml(s) {
    return String(s == null ? '' : s)
      .replaceAll('&', '&amp;')
      .replaceAll('<', '&lt;')
      .replaceAll('>', '&gt;')
      .replaceAll('"', '&quot;')
      .replaceAll("'", '&#39;');
  }

  if (!form) return;
  form.addEventListener('submit', function(e) {
    e.preventDefault();
    const submitBtn = form.querySelector('button[type="submit"]');
    const file = fileInput.files[0];
    const prompt = promptInput && promptInput.value ? promptInput.value.trim() : '';
    const useLlm = useLlmInput ? !!useLlmInput.checked : true;
    const llmApiKey = llmApiKeyInput && llmApiKeyInput.value ? llmApiKeyInput.value.trim() : '';
    if (!file) return;
    progress.style.display = 'block';
    result.innerHTML = '';
    setResultState('');
    setBtnLoading(submitBtn, true, '调优中');
    const formData = new FormData();
    formData.append('file', file);
    formData.append('mode', 'agent');
    formData.append('max_steps', '6');
    formData.append('min_step_ms', '220');
    formData.append('prompt', prompt);
    formData.append('use_llm', useLlm ? 'true' : 'false');
    formData.append('llm_api_key', llmApiKey);
    if (window.devLog) window.devLog(`request_start /api/audio/tune file=${file.name} mode=agent use_llm=${useLlm} prompt_len=${prompt.length} key_provided=${llmApiKey.length>0}`);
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
        setResultState('result-ok');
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

          let fallbackHtml = '';
          let profileHtml = '';
          let iterationHtml = '';
          let detailHtml = '';
          let promptHtml = '';
          let requestHtml = '';
          let autoJudgeHtml = '';

          if (payload.fallback) {
            fallbackHtml = `<div style="margin:8px 0; padding:10px 14px; background:#fff3cd; border:1px solid #ffc107; border-radius:6px; color:#856404; font-size:13px;">⚠️ Agent 模式出错，已自动回退到 Direct 模式。原因：${escapeHtml(payload.fallback_reason || '未知')}</div>`;
          }

          const reqMeta = payload.request || {};
          requestHtml = `<div style="margin-top:6px; font-size:13px; color:#666;">请求参数：requested_mode=${escapeHtml(reqMeta.requested_mode || 'n/a')}，resolved_mode=${escapeHtml(reqMeta.resolved_mode || 'n/a')}，use_llm=${reqMeta.use_llm === true ? 'true' : 'false'}，key_provided=${reqMeta.request_api_key === true ? 'true' : 'false'}，prompt_len=${reqMeta.prompt_len != null ? escapeHtml(reqMeta.prompt_len) : 'n/a'}</div>`;

          if (payload.prompt && payload.prompt.parsed_style_id) {
            promptHtml = `<div style="margin-top:6px; font-size:13px; color:#444;">Prompt 解析风格：${escapeHtml(payload.prompt.parsed_style_id)}（reason=${escapeHtml(payload.prompt.reason || 'n/a')}）</div>`;
          }

          if (payload.tuning_profile) {
            profileHtml = `<div style="margin-top:8px; font-size:13px; color:#444;">调优参数：增益 ${escapeHtml(payload.tuning_profile.gain_db)} dB，压缩比 ${escapeHtml(payload.tuning_profile.compressor_ratio)}</div>`;
          }

          if (Array.isArray(payload.history) && payload.history.length > 0) {
            const fit = payload.evaluation && payload.evaluation.fit ? payload.evaluation.fit : 'unknown';
            const totalMs = payload.total_elapsed_ms != null ? Number(payload.total_elapsed_ms).toFixed(1) : 'unknown';
            iterationHtml = `<div style="margin-top:6px; font-size:13px; color:#444;">Agent 迭代 ${payload.history.length} 轮，最终拟合：${escapeHtml(fit)}，总耗时：${escapeHtml(totalMs)} ms</div>`;

            const actions = Array.isArray(payload.actions) ? payload.actions : [];
            const actionMap = new Map(actions.map(item => [item.step, item]));
            const detailRows = payload.history.map(item => {
              const step = item && item.step != null ? item.step : '-';
              const evalObj = item && item.evaluation ? item.evaluation : {};
              const err = evalObj && evalObj.error_db != null ? evalObj.error_db : '-';
              const fitText = evalObj && evalObj.fit ? evalObj.fit : 'unknown';
              const stepMs = item && item.step_elapsed_ms != null ? Number(item.step_elapsed_ms).toFixed(1) : '-';
              const action = actionMap.get(step);
              const actionText = action
                ? (action.tool && action.tool !== 'numeric' ? action.tool : action.action)
                : 'evaluate';
              const llmTag = item && item.llm_used ? '🤖LLM' : '📐数值';
              const thought = item && item.thought ? item.thought : '';
              let row = `#${step} [${llmTag}] action=${actionText}, fit=${fitText}, error_db=${err}, step_ms=${stepMs}`;
              if (thought) row += `\n   💭 ${thought}`;
              return row;
            });
            detailHtml = `<pre style="margin-top:8px; font-size:12px; white-space:pre-wrap; background:#f7f8fa; padding:8px; border-radius:6px; line-height:1.6;">${escapeHtml(detailRows.join('\n'))}</pre>`;
          }

          const autoJudge = payload.auto_judge || null;
          if (autoJudge) {
            if (autoJudge.ok === true) {
              const winner = autoJudge.winner || 'tie';
              const confidence = (typeof autoJudge.confidence === 'number')
                ? `${(autoJudge.confidence * 100).toFixed(1)}%`
                : 'n/a';
              const scores = autoJudge.scores || {};
              const winnerText = winner === 'after'
                ? '✅ 调优后更好'
                : (winner === 'before' ? '⚠️ 调优前更好' : '➖ 两者相当');
              autoJudgeHtml = `
<div style="margin-top:10px; padding:10px 12px; background:#ecfdf3; border:1px solid #a7f3d0; border-radius:8px; color:#065f46;">
  <div style="font-weight:600;">自动 AB 评价（Gemini 2.5 Pro）</div>
  <div style="margin-top:4px;">结论：${escapeHtml(winnerText)}</div>
  <div>置信度：${escapeHtml(confidence)}</div>
  <div>评分：before=${escapeHtml(scores.before != null ? scores.before : 'n/a')}，after=${escapeHtml(scores.after != null ? scores.after : 'n/a')}</div>
  <div>说明：${escapeHtml(autoJudge.reason || '无')}</div>
</div>`;
            } else {
              autoJudgeHtml = `
<div style="margin-top:10px; padding:10px 12px; background:#fffbeb; border:1px solid #fde68a; border-radius:8px; color:#92400e;">
  <div style="font-weight:600;">自动 AB 评价</div>
  <div style="margin-top:4px;">未完成：${escapeHtml(autoJudge.error_code || 'unknown')}</div>
  <div>${escapeHtml(autoJudge.message || '')}</div>
</div>`;
            }
          }

          result.innerHTML = `<a href="${url}" download="tuned_${file.name.replace(/\.[^.]+$/, '.wav')}">下载调优后音频</a>${fallbackHtml}${requestHtml}${promptHtml}${profileHtml}${iterationHtml}${autoJudgeHtml}${detailHtml}`;

          const fit = payload?.evaluation?.fit;
          if (fit === 'good') setResultState('result-ok');
          else if (fit === 'warn') setResultState('result-warn');
          else if (fit === 'bad') setResultState('result-error');
          else setResultState(payload.fallback ? 'result-warn' : 'result-ok');

          if (window.devLog) {
            const aj = payload.auto_judge || {};
            window.devLog(
              `audio_tune_ok resolved_mode=${reqMeta.resolved_mode || 'n/a'} prompt_reason=${payload.prompt&&payload.prompt.reason?payload.prompt.reason:'n/a'} steps=${Array.isArray(payload.history)?payload.history.length:0} fit=${payload.evaluation&&payload.evaluation.fit?payload.evaluation.fit:'unknown'} auto_judge_ok=${aj.ok===true}`
            );
          }
        } else {
          result.innerHTML = `<span style="color:red">处理失败：${escapeHtml(JSON.stringify(payload))}</span>`;
          setResultState('result-error');
          if (window.devLog) window.devLog(`audio_tune_payload_error ${JSON.stringify(payload)}`);
        }
      } else {
        const text = await resp.text();
        result.innerHTML = `<span style="color:red">处理失败：${escapeHtml(text)}</span>`;
        setResultState('result-error');
        if (window.devLog) window.devLog(`audio_tune_http_error ${text}`);
      }
    }).catch(err => {
      progress.style.display = 'none';
      result.innerHTML = `<span style="color:red">网络错误：${escapeHtml(String(err))}</span>`;
      setResultState('result-error');
      if (window.devLog) window.devLog(`audio_tune_network_error ${String(err)}`);
    }).finally(() => {
      setBtnLoading(submitBtn, false);
    });
  });
})();
