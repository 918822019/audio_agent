// ab_judge.js - 开发者面板 AB 听感评测
(function () {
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

  function setResultState(el, type) {
    if (!el) return;
    el.classList.remove('result-ok', 'result-warn', 'result-error');
    if (type) el.classList.add(type);
  }

  function fileToBase64(file) {
    return new Promise((resolve, reject) => {
      const reader = new FileReader();
      reader.onload = () => {
        const raw = String(reader.result || '');
        const idx = raw.indexOf(',');
        resolve(idx >= 0 ? raw.slice(idx + 1) : raw);
      };
      reader.onerror = reject;
      reader.readAsDataURL(file);
    });
  }

  const form = document.getElementById('ab-judge-form');
  if (!form) return;

  const promptEl = document.getElementById('ab-prompt');
  const beforeEl = document.getElementById('ab-before-file');
  const afterEl = document.getElementById('ab-after-file');
  const mimeEl = document.getElementById('ab-mime-type');
  const keyEl = document.getElementById('ab-llm-api-key');
  const submitBtn = document.getElementById('ab-judge-submit');
  const progressEl = document.getElementById('ab-judge-progress');
  const resultEl = document.getElementById('ab-judge-result');

  form.addEventListener('submit', async (e) => {
    e.preventDefault();

    const prompt = (promptEl && promptEl.value ? promptEl.value : '').trim();
    const beforeFile = beforeEl && beforeEl.files ? beforeEl.files[0] : null;
    const afterFile = afterEl && afterEl.files ? afterEl.files[0] : null;
    const mimeType = (mimeEl && mimeEl.value ? mimeEl.value : 'audio/wav').trim();
    const llmApiKey = (keyEl && keyEl.value ? keyEl.value : '').trim();

    if (!prompt) {
      resultEl.textContent = '请先输入 Prompt。';
      setResultState(resultEl, 'result-warn');
      return;
    }
    if (!beforeFile || !afterFile) {
      resultEl.textContent = '请同时选择“调整前”和“调整后”音频文件。';
      setResultState(resultEl, 'result-warn');
      return;
    }

    progressEl.style.display = 'block';
    resultEl.textContent = '';
    setResultState(resultEl, '');
    setBtnLoading(submitBtn, true, '评测中');

    if (window.devLog) {
      window.devLog(`ab_judge_request_start prompt_len=${prompt.length} before=${beforeFile.name} after=${afterFile.name} key_provided=${llmApiKey.length > 0}`);
    }

    try {
      const beforeB64 = await fileToBase64(beforeFile);
      const afterB64 = await fileToBase64(afterFile);

      const payload = {
        prompt,
        before_audio_base64: beforeB64,
        after_audio_base64: afterB64,
        mime_type: mimeType || 'audio/wav',
        llm_api_key: llmApiKey || '',
      };

      const resp = await fetch('/api/audio/ab_judge', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      });

      const data = await resp.json();

      if (!resp.ok || !data || data.ok !== true) {
        const err = data && data.error ? `${data.error.code || 'ab_judge_failed'}: ${data.error.message || ''}` : `HTTP ${resp.status}`;
        resultEl.textContent = `评测失败：${err}`;
        setResultState(resultEl, 'result-error');
        if (window.devLog) window.devLog(`ab_judge_failed ${err}`);
        return;
      }

      const winner = data.winner || 'tie';
      const confidence = (typeof data.confidence === 'number') ? data.confidence : 0;
      const reason = data.reason || '';
      const scores = data.scores || {};
      const elapsedMs = data.elapsed_ms != null ? data.elapsed_ms : 'n/a';

      const winnerText =
        winner === 'after' ? '✅ 调整后更好'
        : winner === 'before' ? '⚠️ 调整前更好'
        : '➖ 两者相当';

      resultEl.innerHTML = [
        `<div><strong>结论：</strong>${winnerText}</div>`,
        `<div><strong>置信度：</strong>${(confidence * 100).toFixed(1)}%</div>`,
        `<div><strong>评分：</strong>before=${scores.before != null ? scores.before : 'n/a'}，after=${scores.after != null ? scores.after : 'n/a'}</div>`,
        `<div><strong>说明：</strong>${reason}</div>`,
        `<div class="small"><strong>耗时：</strong>${elapsedMs} ms</div>`,
      ].join('');

      if (winner === 'after') setResultState(resultEl, 'result-ok');
      else if (winner === 'before') setResultState(resultEl, 'result-warn');
      else setResultState(resultEl, 'result-warn');

      if (window.devLog) {
        window.devLog(`ab_judge_ok winner=${winner} confidence=${confidence} elapsed_ms=${elapsedMs}`);
      }
    } catch (err) {
      resultEl.textContent = `网络或解析异常：${String(err)}`;
      setResultState(resultEl, 'result-error');
      if (window.devLog) window.devLog(`ab_judge_exception ${String(err)}`);
    } finally {
      progressEl.style.display = 'none';
      setBtnLoading(submitBtn, false);
    }
  });
})();
