(function () {
  function isEditableTarget(target) {
    if (!target) return false;
    var tag = String(target.tagName || '').toLowerCase();
    return tag === 'input' || tag === 'textarea' || tag === 'select' || target.isContentEditable;
  }

  function clickById(id) {
    var el = document.getElementById(id);
    if (!el || el.disabled) return false;
    el.click();
    return true;
  }

  function onKeydown(event) {
    if (!event.altKey || isEditableTarget(event.target)) {
      return;
    }

    var key = String(event.key || '').toLowerCase();
    var handled = false;

    if (key === '1' && !event.shiftKey) {
      handled = clickById('tune-virtual');
    } else if (key === '2' && !event.shiftKey) {
      handled = clickById('tune-real');
    } else if (key === 'l' && event.shiftKey) {
      handled = clickById('live-stop');
    } else if (key === 'l') {
      handled = clickById('live-start');
    } else if (key === 'r') {
      handled = clickById('radar-random');
    } else if (key === 'a') {
      handled = clickById('refresh-actions');
    } else if (key === 'c') {
      handled = clickById('refresh-circuit');
    } else if (key === 'd') {
      handled = clickById('refresh-audit');
    }

    if (handled) {
      event.preventDefault();
    }
  }

  document.addEventListener('keydown', onKeydown);
})();