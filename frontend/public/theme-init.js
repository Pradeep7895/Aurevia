// Apply the saved theme before first paint to avoid a light/dark flash.
// Kept as a file (not inline) so the Content-Security-Policy can stay script-src 'self'.
;(function () {
  var pref = null
  try {
    pref = localStorage.getItem('hms-theme')
  } catch (e) {}
  var dark =
    pref === 'dark' ||
    (pref !== 'light' && window.matchMedia('(prefers-color-scheme: dark)').matches)
  document.documentElement.classList.toggle('dark', dark)
})()
