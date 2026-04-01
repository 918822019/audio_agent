// 兼容代理，规范实现文件： frontend/controls/control_core.js
(function () {
  const script = document.createElement('script');
  script.src = '/static/controls/control_core.js';
  script.defer = true;
  document.head.appendChild(script);
})();
