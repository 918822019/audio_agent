(function () {
  var storageKey = 'audio-agent-theme';
  var root = document.documentElement;

  function getPreferredTheme() {
    try {
      var saved = window.localStorage.getItem(storageKey);
      if (saved === 'light' || saved === 'dark') {
        return saved;
      }
    } catch (_e) {
    }
    return 'light';
  }

  function setTheme(theme) {
    root.setAttribute('data-theme', theme);
    try {
      window.localStorage.setItem(storageKey, theme);
    } catch (_e) {
    }
    updateToggleText(theme);
  }

  function updateToggleText(theme) {
    var buttons = document.querySelectorAll('[data-theme-toggle]');
    var next = theme === 'dark' ? '切换浅色' : '切换深色';
    for (var i = 0; i < buttons.length; i += 1) {
      buttons[i].textContent = next;
      buttons[i].setAttribute('aria-label', next);
      buttons[i].setAttribute('title', next);
    }
  }

  function toggleTheme() {
    var current = root.getAttribute('data-theme') || 'light';
    setTheme(current === 'dark' ? 'light' : 'dark');
  }

  function bindEvents() {
    var buttons = document.querySelectorAll('[data-theme-toggle]');
    for (var i = 0; i < buttons.length; i += 1) {
      buttons[i].addEventListener('click', toggleTheme);
    }
  }

  function init() {
    var theme = getPreferredTheme();
    setTheme(theme);
    bindEvents();
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init);
  } else {
    init();
  }
})();