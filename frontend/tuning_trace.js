(function (global) {
  function ensureTracePre() {
    const resultEl = document.getElementById("tune-result");
    if (!resultEl) return null;

    let box = document.getElementById("llm-realtime-trace-box");
    if (!box) {
      box = document.createElement("div");
      box.id = "llm-realtime-trace-box";
      box.style.border = "1px solid var(--line, #ddd)";
      box.style.padding = "8px";
      box.style.marginTop = "8px";
      box.style.borderRadius = "10px";
      box.style.background = "var(--surface-subtle, #f5f8fd)";

      const title = document.createElement("div");
      title.textContent = "大模型调度日志（实时）";
      title.style.fontWeight = "600";
      box.appendChild(title);

      const pre = document.createElement("pre");
      pre.id = "llm-realtime-trace";
      pre.style.maxHeight = "180px";
      pre.style.overflow = "auto";
      pre.style.margin = "6px 0 0";
      pre.style.background = "var(--code-bg, #f4f6fa)";
      pre.style.color = "var(--code-text, #24364e)";
      pre.style.padding = "10px";
      pre.style.borderRadius = "8px";
      pre.style.fontSize = "12px";
      pre.style.lineHeight = "1.5";
      box.appendChild(pre);

      resultEl.appendChild(box);
    }
    return box.querySelector("#llm-realtime-trace");
  }

  function appendTrace(line) {
    const pre = ensureTracePre();
    if (!pre) return;
    const now = new Date().toLocaleTimeString();
    const old = pre.textContent ? `${pre.textContent}\n` : "";
    pre.textContent = `${old}[${now}] ${line}`;
    pre.scrollTop = pre.scrollHeight;
  }

  function clearTrace() {
    const pre = ensureTracePre();
    if (!pre) return;
    pre.textContent = "";
  }

  function getTraceText() {
    const pre = document.getElementById("llm-realtime-trace");
    return pre ? pre.textContent : "";
  }

  function setTraceText(text) {
    if (!text) return;
    const pre = ensureTracePre();
    if (!pre) return;
    pre.textContent = text;
  }

  global.TuningTrace = {
    ensureTracePre,
    appendTrace,
    clearTrace,
    getTraceText,
    setTraceText,
  };
})(window);
