/* Toast via event HTMX `toast` (HX-Trigger). Menggunakan textContent: pesan tidak pernah dianggap HTML. */
document.body.addEventListener('toast', function (e) {
  var d = e.detail || {};
  var el = document.createElement('div');
  el.className = 'card';
  el.setAttribute('role', d.level === 'error' ? 'alert' : 'status');
  el.textContent = String(d.message || '');
  document.getElementById('toast-root').appendChild(el);
  setTimeout(function () { el.remove(); }, [[ duration_ms ]]);
});
