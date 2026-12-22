// The print and full screen links of the Zope layout (no javascript: URLs,
// the Content-Security-Policy blocks them). toggleFullScreenMode() comes from
// the Eionet pageops.js.
document.addEventListener('DOMContentLoaded', function () {
  var print = document.getElementById('printlink');
  if (print) {
    print.addEventListener('click', function (event) {
      event.preventDefault();
      window.print();
    });
  }
  var fullscreen = document.getElementById('fullscreenlink');
  if (fullscreen) {
    fullscreen.addEventListener('click', function (event) {
      event.preventDefault();
      if (typeof window.toggleFullScreenMode === 'function') {
        window.toggleFullScreenMode();
      }
    });
  }
});
