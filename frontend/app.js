const statusEl = document.getElementById('status');
const logEl = document.getElementById('log');
const startBtn = document.getElementById('startBtn');
const stopBtn = document.getElementById('stopBtn');

// draggable log panel elements (may not exist in older builds)
const dragContainer = document.getElementById('draggableLogs');
const dragHandle = document.getElementById('logHandle');

function log(msg) {
  const ts = new Date().toLocaleTimeString();
  logEl.textContent = `[${ts}] ${msg}\n` + logEl.textContent;
}

// Use relative base so UI works regardless of host/port and avoids hard-coded origins
const BASE = '';

async function doFetch(path, method = 'POST') {
  const url = `${BASE}${path}`;
  try {
    const res = await fetch(url, { method });
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    const data = await res.json().catch(() => null);
    return { ok: true, data };
  } catch (err) {
    return { ok: false, err };
  }
}

async function startAgent() {
  log('尝试启动 agent...');
  const r = await doFetch('/api/start', 'POST');
  if (r.ok) {
    statusEl.textContent = '运行中';
    log('启动成功');
  } else {
    statusEl.textContent = '本地/脱离后端';
    log('启动请求失败：' + r.err);
  }
}

async function stopAgent() {
  log('尝试停止 agent...');
  const r = await doFetch('/api/stop', 'POST');
  if (r.ok) {
    statusEl.textContent = '已停止';
    log('停止成功');
  } else {
    statusEl.textContent = '本地/脱离后端';
    log('停止请求失败：' + r.err);
  }
}

async function pollStatus() {
  const r = await doFetch('/api/status', 'GET');
  if (r.ok && r.data && r.data.status) {
    statusEl.textContent = r.data.status;
  }
}

startBtn.addEventListener('click', startAgent);
stopBtn.addEventListener('click', stopAgent);

// 轮询（若后端不存在则不会改变状态）
setInterval(pollStatus, 3000);
log('UI 已就绪');

// 硬件信息相关
const hwInfoEl = document.getElementById('hwInfo');
const refreshHwBtn = document.getElementById('refreshHwBtn');
const autoRefresh = document.getElementById('autoRefresh');
const hwSummary = document.getElementById('hwSummary');
const hwTable = document.getElementById('hwTable');
const cardModelsEl = document.getElementById('cardModels');
const vtWaveform = document.getElementById('vtWaveform');
const vtAmplitude = document.getElementById('vtAmplitude');
const vtFreq = document.getElementById('vtFreq');
const vtSweepEnd = document.getElementById('vtSweepEnd');
const vtSamplerate = document.getElementById('vtSamplerate');
const vtChannels = document.getElementById('vtChannels');
const vtFrames = document.getElementById('vtFrames');
const vtLoops = document.getElementById('vtLoops');
const runVirtualTestBtn = document.getElementById('runVirtualTestBtn');
const virtualTestResult = document.getElementById('virtualTestResult');
const stylePresetSelect = document.getElementById('stylePresetSelect');
const stylePromptInput = document.getElementById('stylePromptInput');
const stylePromptHint = document.getElementById('stylePromptHint');
const quickPrompts = document.getElementById('quickPrompts');
const styleSamplerate = document.getElementById('styleSamplerate');
const styleChannels = document.getElementById('styleChannels');
const styleFrames = document.getElementById('styleFrames');
const styleLoops = document.getElementById('styleLoops');
const styleMaxSteps = document.getElementById('styleMaxSteps');
const styleApplyBackend = document.getElementById('styleApplyBackend');
const runStylePreviewBtn = document.getElementById('runStylePreviewBtn');
const runStyleAutoTuneBtn = document.getElementById('runStyleAutoTuneBtn');
const runStylePromptTuneBtn = document.getElementById('runStylePromptTuneBtn');
const stylePreviewResult = document.getElementById('stylePreviewResult');
const styleAutoTuneResult = document.getElementById('styleAutoTuneResult');
const stylePromptTuneResult = document.getElementById('stylePromptTuneResult');
const micSamplerate = document.getElementById('micSamplerate');
const micChannels = document.getElementById('micChannels');
const micFrames = document.getElementById('micFrames');
const micLoops = document.getElementById('micLoops');
const micDevice = document.getElementById('micDevice');
const micPromptInput = document.getElementById('micPromptInput');
const micWavPath = document.getElementById('micWavPath');
const micStylePreset = document.getElementById('micStylePreset');
const micMaxSteps = document.getElementById('micMaxSteps');
const micApplyProfile = document.getElementById('micApplyProfile');
const runMicTestBtn = document.getElementById('runMicTestBtn');
const runMicAutoTuneBtn = document.getElementById('runMicAutoTuneBtn');
const runMicPromptTuneBtn = document.getElementById('runMicPromptTuneBtn');
const runMicWavTuneBtn = document.getElementById('runMicWavTuneBtn');
const runMicWavPromptTuneBtn = document.getElementById('runMicWavPromptTuneBtn');
const micTestResult = document.getElementById('micTestResult');
const micAutoTuneResult = document.getElementById('micAutoTuneResult');
const micPromptTuneResult = document.getElementById('micPromptTuneResult');
const micWavTuneResult = document.getElementById('micWavTuneResult');
const runPreflightBtn = document.getElementById('runPreflightBtn');
const preflightResult = document.getElementById('preflightResult');
const clearLogsBtn = document.getElementById('clearLogsBtn');
const autoLog = document.getElementById('autoLog');

const UI_STATE_KEY = 'audio_agent_ui_state_v1';

function setButtonBusy(button, busy, busyText, idleText) {
  if (!button) return;
  if (busy) {
    button.dataset.idleText = idleText || button.textContent;
    button.textContent = busyText || '执行中...';
    button.disabled = true;
  } else {
    button.textContent = button.dataset.idleText || idleText || button.textContent;
    button.disabled = false;
  }
}

function scrollResultIntoView(element) {
  if (!element) return;
  element.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
}

function collectUIState() {
  return {
    vtWaveform: vtWaveform?.value,
    vtAmplitude: vtAmplitude?.value,
    vtFreq: vtFreq?.value,
    vtSweepEnd: vtSweepEnd?.value,
    vtSamplerate: vtSamplerate?.value,
    vtChannels: vtChannels?.value,
    vtFrames: vtFrames?.value,
    vtLoops: vtLoops?.value,
    stylePresetSelect: stylePresetSelect?.value,
    stylePromptInput: stylePromptInput?.value,
    styleSamplerate: styleSamplerate?.value,
    styleChannels: styleChannels?.value,
    styleFrames: styleFrames?.value,
    styleLoops: styleLoops?.value,
    styleMaxSteps: styleMaxSteps?.value,
    styleApplyBackend: Boolean(styleApplyBackend?.checked),
    micSamplerate: micSamplerate?.value,
    micChannels: micChannels?.value,
    micFrames: micFrames?.value,
    micLoops: micLoops?.value,
    micDevice: micDevice?.value,
    micPromptInput: micPromptInput?.value,
    micWavPath: micWavPath?.value,
    micStylePreset: micStylePreset?.value,
    micMaxSteps: micMaxSteps?.value,
    micApplyProfile: Boolean(micApplyProfile?.checked),
    autoRefresh: Boolean(autoRefresh?.checked),
    autoLog: Boolean(autoLog?.checked),
  };
}

function saveUIState() {
  try {
    localStorage.setItem(UI_STATE_KEY, JSON.stringify(collectUIState()));
  } catch (e) {
    log(`保存页面状态失败：${String(e)}`);
  }
}

function restoreUIState() {
  try {
    const raw = localStorage.getItem(UI_STATE_KEY);
    if (!raw) return;
    const state = JSON.parse(raw);
    if (vtWaveform && state.vtWaveform) vtWaveform.value = state.vtWaveform;
    if (vtAmplitude && state.vtAmplitude) vtAmplitude.value = state.vtAmplitude;
    if (vtFreq && state.vtFreq) vtFreq.value = state.vtFreq;
    if (vtSweepEnd && state.vtSweepEnd) vtSweepEnd.value = state.vtSweepEnd;
    if (vtSamplerate && state.vtSamplerate) vtSamplerate.value = state.vtSamplerate;
    if (vtChannels && state.vtChannels) vtChannels.value = state.vtChannels;
    if (vtFrames && state.vtFrames) vtFrames.value = state.vtFrames;
    if (vtLoops && state.vtLoops) vtLoops.value = state.vtLoops;

    if (stylePromptInput && state.stylePromptInput) {
      stylePromptInput.value = state.stylePromptInput;
    }
    if (styleSamplerate && state.styleSamplerate) {
      styleSamplerate.value = state.styleSamplerate;
    }
    if (styleChannels && state.styleChannels) styleChannels.value = state.styleChannels;
    if (styleFrames && state.styleFrames) styleFrames.value = state.styleFrames;
    if (styleLoops && state.styleLoops) styleLoops.value = state.styleLoops;
    if (styleMaxSteps && state.styleMaxSteps) styleMaxSteps.value = state.styleMaxSteps;
    if (styleApplyBackend) styleApplyBackend.checked = Boolean(state.styleApplyBackend);

    if (micSamplerate && state.micSamplerate) micSamplerate.value = state.micSamplerate;
    if (micChannels && state.micChannels) micChannels.value = state.micChannels;
    if (micFrames && state.micFrames) micFrames.value = state.micFrames;
    if (micLoops && state.micLoops) micLoops.value = state.micLoops;
    if (micPromptInput && state.micPromptInput) {
      micPromptInput.value = state.micPromptInput;
    }
    if (micWavPath && state.micWavPath) micWavPath.value = state.micWavPath;
    if (micMaxSteps && state.micMaxSteps) micMaxSteps.value = state.micMaxSteps;
    if (micApplyProfile) micApplyProfile.checked = Boolean(state.micApplyProfile);

    if (autoRefresh) autoRefresh.checked = Boolean(state.autoRefresh);
    if (autoLog) autoLog.checked = Boolean(state.autoLog);
  } catch (e) {
    log(`恢复页面状态失败：${String(e)}`);
  }
}

function bindPersistOnChange() {
  const elements = [
    vtWaveform, vtAmplitude, vtFreq, vtSweepEnd, vtSamplerate, vtChannels,
    vtFrames, vtLoops, stylePresetSelect, stylePromptInput, styleSamplerate,
    styleChannels, styleFrames, styleLoops, styleMaxSteps, styleApplyBackend,
    micSamplerate, micChannels, micFrames, micLoops, micDevice, micPromptInput,
    micWavPath, micStylePreset, micMaxSteps, micApplyProfile, autoRefresh,
    autoLog,
  ].filter(Boolean);

  elements.forEach(el => {
    const evt = el.tagName === 'INPUT' ? 'input' : 'change';
    el.addEventListener(evt, saveUIState);
  });
}

function renderDevices(devices) {
  hwSummary.textContent = `设备数量: ${devices.length}`;
  // table header
  hwTable.innerHTML = '';
  const header = document.createElement('tr');
  ['id', 'name', 'in', 'out', 'default_sr'].forEach(h => {
    const th = document.createElement('th');
    th.textContent = h;
    th.style.textAlign = 'left';
    th.style.padding = '6px';
    header.appendChild(th);
  });
  hwTable.appendChild(header);

  devices.forEach(d => {
    const tr = document.createElement('tr');
    tr.style.borderTop = '1px solid #eef2f7';
    const vals = [d.id ?? '-', d.name ?? '-', d.max_input_channels ?? 0, d.max_output_channels ?? 0, d.default_samplerate ?? '-'];
    vals.forEach(v => {
      const td = document.createElement('td');
      td.textContent = String(v);
      td.style.padding = '6px';
      tr.appendChild(td);
    });
    hwTable.appendChild(tr);
  });
}

function updateMicDeviceOptions(devices) {
  if (!micDevice) return;
  const previous = micDevice.value || 'default';
  micDevice.innerHTML = '';

  const defaultOpt = document.createElement('option');
  defaultOpt.value = 'default';
  defaultOpt.textContent = '系统默认输入设备';
  micDevice.appendChild(defaultOpt);

  devices.forEach((d, rawIndex) => {
    if (Number(d.max_input_channels || 0) <= 0) return;
    const opt = document.createElement('option');
    const devId = (d.id ?? d.index ?? rawIndex);
    opt.value = String(devId);
    opt.textContent = `${d.name ?? 'unknown'} (id:${devId})`;
    micDevice.appendChild(opt);
  });

  const canRestore = Array.from(micDevice.options).some(o => o.value === previous);
  micDevice.value = canRestore ? previous : 'default';
}

async function fetchHardware() {
  const r = await doFetch('/api/hardware', 'GET');
  if (r.ok && r.data && r.data.ok) {
    const hw = r.data.hardware || {};
    const devices = hw.devices || [];
    renderDevices(devices);
    updateMicDeviceOptions(devices);
    cardModelsEl.textContent = JSON.stringify(hw.card_models || [], null, 2);
    log('已更新硬件信息');
  } else {
    hwSummary.textContent = '无法获取硬件信息';
    hwTable.innerHTML = '';
    updateMicDeviceOptions([]);
    cardModelsEl.textContent = '无法获取';
    log('获取硬件信息失败');
  }
}

async function loadStylePresets() {
  if (!stylePresetSelect) return;
  try {
    const res = await fetch('/api/styles');
    const data = await res.json();
    if (!res.ok || !data.ok) {
      throw new Error(data.error || `HTTP ${res.status}`);
    }

    stylePresetSelect.innerHTML = '';
    data.styles.forEach(style => {
      const opt = document.createElement('option');
      opt.value = style.id;
      opt.textContent = `${style.name} - ${style.description}`;
      stylePresetSelect.appendChild(opt);
    });

    const raw = localStorage.getItem(UI_STATE_KEY);
    if (raw) {
      const state = JSON.parse(raw);
      const desired = state.stylePresetSelect;
      if (desired && Array.from(stylePresetSelect.options).some(o => o.value === desired)) {
        stylePresetSelect.value = desired;
      }

      if (micStylePreset) {
        micStylePreset.innerHTML = '';
        data.styles.forEach(style => {
          const opt = document.createElement('option');
          opt.value = style.id;
          opt.textContent = style.name;
          micStylePreset.appendChild(opt);
        });
        const micDesired = state.micStylePreset;
        if (micDesired && Array.from(micStylePreset.options).some(o => o.value === micDesired)) {
          micStylePreset.value = micDesired;
        }
      }
    } else if (micStylePreset) {
      micStylePreset.innerHTML = '';
      data.styles.forEach(style => {
        const opt = document.createElement('option');
        opt.value = style.id;
        opt.textContent = style.name;
        micStylePreset.appendChild(opt);
      });
    }
  } catch (e) {
    stylePresetSelect.innerHTML = '<option value="">加载失败</option>';
    log(`加载风格预设失败：${String(e)}`);
  }
}

refreshHwBtn.addEventListener('click', fetchHardware);
let autoInterval = null;
autoRefresh.addEventListener('change', () => {
  if (autoRefresh.checked) {
    autoInterval = setInterval(fetchHardware, 5000);
  } else {
    clearInterval(autoInterval);
    autoInterval = null;
  }
});

// 尝试在 UI 加载后获取一次
restoreUIState();
bindPersistOnChange();
fetchHardware();
loadStylePresets();

async function runVirtualTest() {
  const payload = {
    waveform: (vtWaveform?.value || 'sine').trim(),
    amplitude: Number(vtAmplitude?.value || 0.1),
    freq: Number(vtFreq?.value || 1000),
    sweep_end: Number(vtSweepEnd?.value || 8000),
    samplerate: Number(vtSamplerate?.value || 48000),
    channels: Number(vtChannels?.value || 1),
    frames_per_block: Number(vtFrames?.value || 4800),
    loops: Number(vtLoops?.value || 5),
  };

  virtualTestResult.textContent = '执行中...';
  setButtonBusy(runVirtualTestBtn, true, '测试中...', '执行虚拟测试');
  try {
    const res = await fetch('/api/hardware/virtual_test', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    const data = await res.json();
    if (!res.ok) {
      throw new Error(`HTTP ${res.status}`);
    }
    virtualTestResult.textContent = JSON.stringify(data, null, 2);
    if (data.ok) {
      log(`虚拟声卡测试完成，avg_rms=${data.summary?.avg_rms_db?.toFixed?.(2) ?? '-'} dB`);
    } else {
      log(`虚拟声卡测试失败：${data.error || 'unknown error'}`);
    }
  } catch (e) {
    virtualTestResult.textContent = `调用失败: ${String(e)}`;
    log(`虚拟声卡测试调用失败：${String(e)}`);
  } finally {
    setButtonBusy(runVirtualTestBtn, false, '测试中...', '执行虚拟测试');
    saveUIState();
    scrollResultIntoView(virtualTestResult);
  }
}

if (runVirtualTestBtn) {
  runVirtualTestBtn.addEventListener('click', runVirtualTest);
}

async function runStylePreview() {
  const styleId = (stylePresetSelect?.value || '').trim();
  if (!styleId) {
    stylePreviewResult.textContent = '请先选择风格';
    return;
  }

  const payload = {
    style_id: styleId,
    samplerate: Number(styleSamplerate?.value || 48000),
    channels: Number(styleChannels?.value || 1),
    frames_per_block: Number(styleFrames?.value || 4800),
    loops: Number(styleLoops?.value || 5),
    apply_backend: Boolean(styleApplyBackend?.checked),
  };

  stylePreviewResult.textContent = '执行中...';
  setButtonBusy(runStylePreviewBtn, true, '调试中...', '执行风格调试');
  try {
    const res = await fetch('/api/styles/virtual_preview', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    const data = await res.json();
    if (!res.ok) {
      throw new Error(`HTTP ${res.status}`);
    }
    stylePreviewResult.textContent = JSON.stringify(data, null, 2);
    if (data.ok) {
      log(`风格调试完成，style=${data.style?.name || styleId} fit=${data.evaluation?.fit || '-'}`);
    } else {
      log(`风格调试失败：${data.error || 'unknown error'}`);
    }
  } catch (e) {
    stylePreviewResult.textContent = `调用失败: ${String(e)}`;
    log(`风格调试调用失败：${String(e)}`);
  } finally {
    setButtonBusy(runStylePreviewBtn, false, '调试中...', '执行风格调试');
    saveUIState();
    scrollResultIntoView(stylePreviewResult);
  }
}

if (runStylePreviewBtn) {
  runStylePreviewBtn.addEventListener('click', runStylePreview);
}

async function runStyleAutoTune() {
  const styleId = (stylePresetSelect?.value || '').trim();
  if (!styleId) {
    styleAutoTuneResult.textContent = '请先选择风格';
    return;
  }

  const payload = {
    style_id: styleId,
    samplerate: Number(styleSamplerate?.value || 48000),
    channels: Number(styleChannels?.value || 1),
    frames_per_block: Number(styleFrames?.value || 4800),
    loops: Number(styleLoops?.value || 5),
    max_steps: Number(styleMaxSteps?.value || 6),
    apply_backend: Boolean(styleApplyBackend?.checked),
  };

  styleAutoTuneResult.textContent = '执行中...';
  setButtonBusy(runStyleAutoTuneBtn, true, '调声中...', '自动调声');
  try {
    const res = await fetch('/api/styles/auto_tune', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    const data = await res.json();
    if (!res.ok) {
      throw new Error(`HTTP ${res.status}`);
    }
    styleAutoTuneResult.textContent = JSON.stringify(data, null, 2);
    if (data.ok) {
      log(`自动调声完成，style=${data.style?.name || styleId} fit=${data.evaluation?.fit || '-'} steps=${data.history?.length || 0}`);
    } else {
      log(`自动调声失败：${data.error || 'unknown error'}`);
    }
  } catch (e) {
    styleAutoTuneResult.textContent = `调用失败: ${String(e)}`;
    log(`自动调声调用失败：${String(e)}`);
  } finally {
    setButtonBusy(runStyleAutoTuneBtn, false, '调声中...', '自动调声');
    saveUIState();
    scrollResultIntoView(styleAutoTuneResult);
  }
}

if (runStyleAutoTuneBtn) {
  runStyleAutoTuneBtn.addEventListener('click', runStyleAutoTune);
}

async function runStylePromptTune() {
  const promptText = (stylePromptInput?.value || '').trim();
  if (!promptText) {
    stylePromptTuneResult.textContent = '请先输入用户需求 Prompt';
    return;
  }

  const payload = {
    prompt: promptText,
    samplerate: Number(styleSamplerate?.value || 48000),
    channels: Number(styleChannels?.value || 1),
    frames_per_block: Number(styleFrames?.value || 4800),
    loops: Number(styleLoops?.value || 5),
    max_steps: Number(styleMaxSteps?.value || 6),
    apply_backend: Boolean(styleApplyBackend?.checked),
  };

  stylePromptTuneResult.textContent = '执行中...';
  setButtonBusy(runStylePromptTuneBtn, true, '解析并调声中...', '按 Prompt 自动调声');
  try {
    const res = await fetch('/api/styles/auto_tune_by_prompt', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    const data = await res.json();
    if (!res.ok) {
      throw new Error(`HTTP ${res.status}`);
    }
    stylePromptTuneResult.textContent = JSON.stringify(data, null, 2);
    if (data.ok) {
      const parsedStyle = data.prompt?.parsed_style_id || '-';
      const confidence = data.prompt?.confidence ?? '-';
      const fit = data.evaluation?.fit || '-';
      if (stylePresetSelect && parsedStyle && Array.from(stylePresetSelect.options).some(o => o.value === parsedStyle)) {
        stylePresetSelect.value = parsedStyle;
      }
      if (stylePromptHint) {
        stylePromptHint.textContent = `已解析为：${parsedStyle}（置信度 ${confidence}），本次调试结果 ${fit}`;
      }
      log(`Prompt调声完成，style=${parsedStyle} conf=${confidence} fit=${fit}`);
    } else {
      log(`Prompt调声失败：${data.error || 'unknown error'}`);
    }
  } catch (e) {
    stylePromptTuneResult.textContent = `调用失败: ${String(e)}`;
    log(`Prompt调声调用失败：${String(e)}`);
  } finally {
    setButtonBusy(runStylePromptTuneBtn, false, '解析并调声中...', '按 Prompt 自动调声');
    saveUIState();
    scrollResultIntoView(stylePromptTuneResult);
  }
}

if (runStylePromptTuneBtn) {
  runStylePromptTuneBtn.addEventListener('click', runStylePromptTune);
}

if (stylePromptInput) {
  stylePromptInput.addEventListener('keydown', (event) => {
    if (event.key === 'Enter' && !event.shiftKey) {
      event.preventDefault();
      runStylePromptTune();
    }
  });
}

if (quickPrompts) {
  quickPrompts.addEventListener('click', (event) => {
    const target = event.target;
    if (!(target instanceof HTMLElement)) return;
    const prompt = target.dataset?.prompt;
    if (!prompt || !stylePromptInput) return;
    stylePromptInput.value = prompt;
    stylePromptInput.focus();
    saveUIState();
  });
}

async function runMicTest() {
  const selectedDevice = (micDevice?.value || 'default').trim();
  const payload = {
    samplerate: Number(micSamplerate?.value || 48000),
    channels: Number(micChannels?.value || 1),
    frames_per_block: Number(micFrames?.value || 4800),
    loops: Number(micLoops?.value || 5),
    device_id: selectedDevice,
  };

  micTestResult.textContent = '执行中...';
  setButtonBusy(runMicTestBtn, true, '测试中...', '执行麦克风测试');
  try {
    const res = await fetch('/api/hardware/mic_test', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    const data = await res.json();
    if (!res.ok) {
      throw new Error(`HTTP ${res.status}`);
    }
    micTestResult.textContent = JSON.stringify(data, null, 2);
    if (data.ok) {
      log(`麦克风测试完成，device=${data.device?.name || '-'} avg_rms=${data.summary?.avg_rms_db?.toFixed?.(2) ?? '-'} dB`);
    } else {
      log(`麦克风测试失败：${data.error || 'unknown error'}`);
    }
  } catch (e) {
    micTestResult.textContent = `调用失败: ${String(e)}`;
    log(`麦克风测试调用失败：${String(e)}`);
  } finally {
    setButtonBusy(runMicTestBtn, false, '测试中...', '执行麦克风测试');
    saveUIState();
    scrollResultIntoView(micTestResult);
  }
}

if (runMicTestBtn) {
  runMicTestBtn.addEventListener('click', runMicTest);
}

async function runMicAutoTune() {
  const payload = {
    style_id: (micStylePreset?.value || 'natural_chat').trim(),
    samplerate: Number(micSamplerate?.value || 48000),
    channels: Number(micChannels?.value || 1),
    frames_per_block: Number(micFrames?.value || 4800),
    loops: Number(micLoops?.value || 5),
    max_steps: Number(micMaxSteps?.value || 4),
    device_id: (micDevice?.value || 'default').trim(),
    apply_profile: Boolean(micApplyProfile?.checked),
  };

  micAutoTuneResult.textContent = '执行中...';
  setButtonBusy(runMicAutoTuneBtn, true, '自动调音中...', '真实麦克风自动调音');
  try {
    const res = await fetch('/api/hardware/mic_auto_tune', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    micAutoTuneResult.textContent = JSON.stringify(data, null, 2);
    if (data.ok) {
      log(`真实麦克风自动调音完成，fit=${data.evaluation?.fit || '-'} score=${data.evaluation?.score ?? '-'} steps=${data.history?.length || 0}`);
    } else {
      log(`真实麦克风自动调音失败：${data.error || 'unknown error'}`);
    }
  } catch (e) {
    micAutoTuneResult.textContent = `调用失败: ${String(e)}`;
    log(`真实麦克风自动调音调用失败：${String(e)}`);
  } finally {
    setButtonBusy(
      runMicAutoTuneBtn,
      false,
      '自动调音中...',
      '真实麦克风自动调音',
    );
    saveUIState();
    scrollResultIntoView(micAutoTuneResult);
  }
}

if (runMicAutoTuneBtn) {
  runMicAutoTuneBtn.addEventListener('click', runMicAutoTune);
}

async function runMicPromptTune() {
  const prompt = (micPromptInput?.value || '').trim();
  if (!prompt) {
    micPromptTuneResult.textContent = '请先输入真实麦克风 Prompt';
    return;
  }

  const payload = {
    prompt,
    samplerate: Number(micSamplerate?.value || 48000),
    channels: Number(micChannels?.value || 1),
    frames_per_block: Number(micFrames?.value || 4800),
    loops: Number(micLoops?.value || 5),
    max_steps: Number(micMaxSteps?.value || 4),
    device_id: (micDevice?.value || 'default').trim(),
    apply_profile: Boolean(micApplyProfile?.checked),
  };

  micPromptTuneResult.textContent = '执行中...';
  setButtonBusy(runMicPromptTuneBtn, true, '解析并调音中...', '按 Prompt 自动调音');
  try {
    const res = await fetch('/api/hardware/mic_auto_tune_by_prompt', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    micPromptTuneResult.textContent = JSON.stringify(data, null, 2);
    if (data.ok) {
      const styleId = data.prompt?.parsed_style_id || 'natural_chat';
      if (
        micStylePreset
        && Array.from(micStylePreset.options).some(o => o.value === styleId)
      ) {
        micStylePreset.value = styleId;
      }
      log(`麦克风 Prompt 调音完成，style=${styleId} fit=${data.evaluation?.fit || '-'} score=${data.evaluation?.score ?? '-'}`);
    } else {
      log(`麦克风 Prompt 调音失败：${data.error || 'unknown error'}`);
    }
  } catch (e) {
    micPromptTuneResult.textContent = `调用失败: ${String(e)}`;
    log(`麦克风 Prompt 调音调用失败：${String(e)}`);
  } finally {
    setButtonBusy(
      runMicPromptTuneBtn,
      false,
      '解析并调音中...',
      '按 Prompt 自动调音',
    );
    saveUIState();
    scrollResultIntoView(micPromptTuneResult);
  }
}

if (runMicPromptTuneBtn) {
  runMicPromptTuneBtn.addEventListener('click', runMicPromptTune);
}

if (micPromptInput) {
  micPromptInput.addEventListener('keydown', (event) => {
    if (event.key === 'Enter' && !event.shiftKey) {
      event.preventDefault();
      runMicPromptTune();
    }
  });
}

async function runMicWavTune() {
  const wavPath = (micWavPath?.value || '').trim();
  if (!wavPath) {
    micWavTuneResult.textContent = '请先输入 WAV 文件路径';
    return;
  }

  const payload = {
    wav_path: wavPath,
    style_id: (micStylePreset?.value || 'natural_chat').trim(),
    max_steps: Number(micMaxSteps?.value || 4),
    loops: Number(micLoops?.value || 5),
    frames_per_block: Number(micFrames?.value || 4800),
    apply_profile: Boolean(micApplyProfile?.checked),
  };

  micWavTuneResult.textContent = '执行中...';
  setButtonBusy(
    runMicWavTuneBtn,
    true,
    '导入调音中...',
    '导入 WAV 自动调音',
  );
  try {
    const res = await fetch('/api/hardware/mic_auto_tune_from_wav', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    micWavTuneResult.textContent = JSON.stringify(data, null, 2);
    if (data.ok) {
      log(`WAV 导入调音完成，fit=${data.evaluation?.fit || '-'} score=${data.evaluation?.score ?? '-'} steps=${data.history?.length || 0}`);
    } else {
      log(`WAV 导入调音失败：${data.error || 'unknown error'}`);
    }
  } catch (e) {
    micWavTuneResult.textContent = `调用失败: ${String(e)}`;
    log(`WAV 导入调音调用失败：${String(e)}`);
  } finally {
    setButtonBusy(
      runMicWavTuneBtn,
      false,
      '导入调音中...',
      '导入 WAV 自动调音',
    );
    saveUIState();
    scrollResultIntoView(micWavTuneResult);
  }
}

if (runMicWavTuneBtn) {
  runMicWavTuneBtn.addEventListener('click', runMicWavTune);
}

async function runMicWavPromptTune() {
  const wavPath = (micWavPath?.value || '').trim();
  const prompt = (micPromptInput?.value || '').trim();
  if (!wavPath) {
    micWavTuneResult.textContent = '请先输入 WAV 文件路径';
    return;
  }
  if (!prompt) {
    micWavTuneResult.textContent = '请先输入真实麦克风 Prompt';
    return;
  }

  const payload = {
    wav_path: wavPath,
    prompt,
    max_steps: Number(micMaxSteps?.value || 4),
    loops: Number(micLoops?.value || 5),
    frames_per_block: Number(micFrames?.value || 4800),
    apply_profile: Boolean(micApplyProfile?.checked),
  };

  micWavTuneResult.textContent = '执行中...';
  setButtonBusy(
    runMicWavPromptTuneBtn,
    true,
    '解析并导入调音中...',
    '导入 WAV + Prompt 调音',
  );
  try {
    const res = await fetch('/api/hardware/mic_auto_tune_from_wav_by_prompt', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    micWavTuneResult.textContent = JSON.stringify(data, null, 2);
    if (data.ok) {
      const styleId = data.prompt?.parsed_style_id || 'natural_chat';
      if (
        micStylePreset
        && Array.from(micStylePreset.options).some(o => o.value === styleId)
      ) {
        micStylePreset.value = styleId;
      }
      log(`WAV+Prompt 调音完成，style=${styleId} fit=${data.evaluation?.fit || '-'} score=${data.evaluation?.score ?? '-'}`);
    } else {
      log(`WAV+Prompt 调音失败：${data.error || 'unknown error'}`);
    }
  } catch (e) {
    micWavTuneResult.textContent = `调用失败: ${String(e)}`;
    log(`WAV+Prompt 调音调用失败：${String(e)}`);
  } finally {
    setButtonBusy(
      runMicWavPromptTuneBtn,
      false,
      '解析并导入调音中...',
      '导入 WAV + Prompt 调音',
    );
    saveUIState();
    scrollResultIntoView(micWavTuneResult);
  }
}

if (runMicWavPromptTuneBtn) {
  runMicWavPromptTuneBtn.addEventListener('click', runMicWavPromptTune);
}

async function runPreflight() {
  const selectedDevice = (micDevice?.value || 'default').trim();
  const payload = {
    samplerate: Number(micSamplerate?.value || 48000),
    channels: Number(micChannels?.value || 1),
    frames_per_block: Number(micFrames?.value || 4800),
    loops: Number(micLoops?.value || 5),
    device_id: selectedDevice,
  };

  preflightResult.textContent = '执行中...';
  setButtonBusy(runPreflightBtn, true, '预检中...', '一键预检');
  try {
    const res = await fetch('/api/hardware/preflight', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    const data = await res.json();
    if (!res.ok) {
      throw new Error(`HTTP ${res.status}`);
    }
    preflightResult.textContent = JSON.stringify(data, null, 2);
    if (data.ok) {
      log(`开播前预检完成，ready=${data.ready ? 'YES' : 'NO'}`);
    } else {
      log(`开播前预检失败：${data.error || 'unknown error'}`);
    }
  } catch (e) {
    preflightResult.textContent = `调用失败: ${String(e)}`;
    log(`开播前预检调用失败：${String(e)}`);
  } finally {
    setButtonBusy(runPreflightBtn, false, '预检中...', '一键预检');
    saveUIState();
    scrollResultIntoView(preflightResult);
  }
}

if (runPreflightBtn) {
  runPreflightBtn.addEventListener('click', runPreflight);
}

async function fetchLogs() {
  const r = await doFetch('/api/logs?limit=500', 'GET');
  if (r.ok && r.data && r.data.ok) {
    const items = r.data.logs || [];
    // 按时间降序显示 newest first at top; we want newest at bottom for scroll, so reverse
    const lines = items.slice().reverse().map(i => `[${new Date(i.ts*1000).toLocaleTimeString()}] ${i.level} ${i.msg}`);
    logEl.textContent = lines.join('\n');
    if (autoLog && autoLog.checked) {
      logEl.scrollTop = logEl.scrollHeight;
    }
  } else {
    logEl.textContent = '无法获取日志';
  }
}

clearLogsBtn.addEventListener('click', async () => {
  const r = await doFetch('/api/logs/clear', 'POST');
  if (r.ok && r.data && r.data.ok) {
    logEl.textContent = '';
    log('已清空日志');
  } else {
    log('清空日志失败');
  }
});

// 自动轮询日志
setInterval(fetchLogs, 3000);
fetchLogs();

// --- 拖拽逻辑 ---
if (dragContainer && dragHandle) {
  let isDragging = false;
  let offsetX = 0;
  let offsetY = 0;

  function makeAbsoluteIfNeeded(rect) {
    // when first dragging, convert from right/bottom to explicit left/top
    if (getComputedStyle(dragContainer).right !== 'auto' || getComputedStyle(dragContainer).bottom !== 'auto') {
      dragContainer.style.left = rect.left + 'px';
      dragContainer.style.top = rect.top + 'px';
      dragContainer.style.right = 'auto';
      dragContainer.style.bottom = 'auto';
    }
  }

  function onDown(e) {
    const rect = dragContainer.getBoundingClientRect();
    makeAbsoluteIfNeeded(rect);
    const clientX = e.touches ? e.touches[0].clientX : e.clientX;
    const clientY = e.touches ? e.touches[0].clientY : e.clientY;
    offsetX = clientX - rect.left;
    offsetY = clientY - rect.top;
    isDragging = true;
    document.addEventListener('mousemove', onMove);
    document.addEventListener('mouseup', onUp);
    document.addEventListener('touchmove', onMove, { passive: false });
    document.addEventListener('touchend', onUp);
  }

  function onMove(e) {
    if (!isDragging) return;
    e.preventDefault();
    const clientX = e.touches ? e.touches[0].clientX : e.clientX;
    const clientY = e.touches ? e.touches[0].clientY : e.clientY;
    dragContainer.style.left = (clientX - offsetX) + 'px';
    dragContainer.style.top = (clientY - offsetY) + 'px';
  }

  function onUp() {
    isDragging = false;
    document.removeEventListener('mousemove', onMove);
    document.removeEventListener('mouseup', onUp);
    document.removeEventListener('touchmove', onMove);
    document.removeEventListener('touchend', onUp);
  }

  // 双击把面板停靠到右下角
  function onDblClick() {
    dragContainer.style.left = 'auto';
    dragContainer.style.top = 'auto';
    dragContainer.style.right = '20px';
    dragContainer.style.bottom = '20px';
  }

  dragHandle.addEventListener('mousedown', onDown);
  dragHandle.addEventListener('touchstart', onDown, { passive: false });
  dragHandle.addEventListener('dblclick', onDblClick);
}
