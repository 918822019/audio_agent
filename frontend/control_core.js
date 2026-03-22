// Compatibility proxy. Canonical file: frontend/controls/control_core.js
(function () {
  const script = document.createElement('script');
  script.src = '/static/controls/control_core.js';
  script.defer = true;
  document.head.appendChild(script);
})();
