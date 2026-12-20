/* Scroll reveal + scroll progress bar for prateekkevlog */
(function () {
  "use strict";

  // Gold progress bar at the very top
  var bar = document.createElement("div");
  bar.className = "scroll-progress";
  document.body.appendChild(bar);
  function onScroll() {
    var h = document.documentElement;
    var max = h.scrollHeight - h.clientHeight;
    bar.style.width = (max > 0 ? (h.scrollTop / max) * 100 : 0) + "%";
  }
  window.addEventListener("scroll", onScroll, { passive: true });
  onScroll();

  // Reveal sections as they enter the screen
  var targets = document.querySelectorAll(
    ".section-head, .status-banner, .charts-grid, .table-wrap, .footer-inner, .reveal"
  );
  if (!("IntersectionObserver" in window)) return;
  var io = new IntersectionObserver(
    function (entries) {
      entries.forEach(function (e) {
        if (e.isIntersecting) {
          e.target.classList.add("in-view");
          io.unobserve(e.target);
        }
      });
    },
    { threshold: 0.12 }
  );
  targets.forEach(function (el) {
    el.classList.add("reveal");
    io.observe(el);
  });
})();
