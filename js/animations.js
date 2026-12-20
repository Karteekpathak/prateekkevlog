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


// Background ke sunehre kan — halke, smooth, phone par kam
(function () {
  if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
  var box = document.createElement("div");
  box.className = "bg-stars";
  box.setAttribute("aria-hidden", "true");
  var count = window.innerWidth < 700 ? 26 : 46;
  for (var i = 0; i < count; i++) {
    var st = document.createElement("span");
    var size = 4 + Math.random() * 9;
    st.style.width = size + "px";
    st.style.height = size + "px";
    st.style.left = Math.random() * 100 + "vw";
    st.style.animationDuration = 11 + Math.random() * 14 + "s";
    st.style.animationDelay = -Math.random() * 20 + "s";
    box.appendChild(st);
  }
  document.body.appendChild(box);
})();


// Aurora patti background me
(function () {
  var a = document.createElement("div");
  a.className = "aurora";
  a.setAttribute("aria-hidden", "true");
  document.body.appendChild(a);
})();
