/* Goal bar, best reel, reels grid, collab stats, share, PWA */
(function () {
  "use strict";
  var esc = function (t) {
    return String(t || "").replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  };
  var fmt = function (n) { return Number(n || 0).toLocaleString("en-IN"); };

  // Share button
  var shareBtn = document.getElementById("shareBtn");
  if (shareBtn) {
    shareBtn.addEventListener("click", function () {
      var data = {
        title: "Prateekkevlog — Prateek Pathak",
        text: "Jaunpur se real vlogs aur dil ki baat — Prateekkevlog ki journey dekho!",
        url: location.origin + "/"
      };
      if (navigator.share) { navigator.share(data).catch(function () {}); }
      else if (navigator.clipboard) {
        navigator.clipboard.writeText(data.url).then(function () {
          shareBtn.textContent = "Link copied!";
          setTimeout(function () { shareBtn.textContent = "Share ↗"; }, 2000);
        });
      }
    });
  }

  // Installable app (PWA)
  if ("serviceWorker" in navigator) {
    navigator.serviceWorker.register("/sw.js").catch(function () {});
  }

  fetch("/api/site")
    .then(function (r) { return r.json(); })
    .then(function (d) {
      var videos = (d.videos || []).filter(function (v) { return v.instagram_url; });
      var followers = (d.profile && d.profile.followers) || 0;
      // profile followers may live in history snapshot
      if (!followers && d.history && d.history.length) {
        followers = d.history[d.history.length - 1].followers || 0;
      }
      var totals = videos.reduce(function (a, v) {
        a.views += v.views || 0; a.reach += v.reach || 0; a.likes += v.likes || 0; return a;
      }, { views: 0, reach: 0, likes: 0 });

      // Goal bar
      var goal = 1000;
      var pct = Math.min(100, Math.max(1.5, (followers / goal) * 100));
      var fill = document.getElementById("goalFill");
      var text = document.getElementById("goalText");
      if (fill) requestAnimationFrame(function () { fill.style.width = pct + "%"; });
      if (text) text.textContent = fmt(followers) + " / " + fmt(goal) + " followers";

      // Collab live stats
      var live = { followers: followers, views: totals.views, reach: totals.reach, likes: totals.likes };
      document.querySelectorAll("[data-live]").forEach(function (el) {
        var k = el.getAttribute("data-live");
        if (live[k]) el.textContent = fmt(live[k]);
      });

      // Gallery: Prateek ki apni posted PHOTOS (video thumbnails nahi).
      // Jab tak Instagram par photo posts nahi hain, site ki apni 3 alag
      // photos dikhti hain; photo post aate hi khud unse badal jayengi.
      var galImgs = document.querySelectorAll(".gallery img");
      var galPicks = videos.slice()
        .filter(function (v) { return v.type === "Post" && v.thumbnail_url; })
        .sort(function (a, b) { return (b.likes || 0) - (a.likes || 0); })
        .slice(0, galImgs.length);
      galPicks.forEach(function (v, i) {
        galImgs[i].src = "/thumb/" + v.id;
        galImgs[i].alt = v.title || "Prateekkevlog reel";
      });

      if (!videos.length) return;
      var sorted = videos.slice().sort(function (a, b) { return (b.views || 0) - (a.views || 0); });
      var best = sorted[0];

      // Best reel spotlight
      var bestEl = document.getElementById("bestReel");
      if (bestEl) {
        bestEl.innerHTML =
          '<a class="best-reel" href="' + esc(best.instagram_url) + '" target="_blank" rel="noopener noreferrer">' +
          (best.thumbnail_url ? '<img src="' + "/thumb/" + best.id + '" alt="" loading="lazy" referrerpolicy="no-referrer" onerror="this.remove()" />' : "") +
          '<span class="best-badge">Sabse zyada dekhi gayi reel</span>' +
          '<span class="best-meta"><strong>' + esc(best.title) + "</strong>" +
          "<small>" + fmt(best.views) + " views · " + fmt(best.reach) + " reach · " + fmt(best.likes) + " likes</small></span></a>";
      }

      // Reels grid
      var grid = document.getElementById("reelsGrid");
      if (grid) {
        grid.innerHTML = videos.map(function (v) {
          return '<a class="reel-card" href="' + esc(v.instagram_url) + '" target="_blank" rel="noopener noreferrer">' +
            (v.thumbnail_url
              ? '<img src="' + "/thumb/" + v.id + '" alt="" loading="lazy" referrerpolicy="no-referrer" onerror="this.outerHTML=\'<span class=&quot;reel-noimg&quot;>Prateekkevlog</span>\'" />'
              : '<span class="reel-noimg">Prateekkevlog</span>') +
            '<span class="reel-meta"><strong>' + esc(v.title) + "</strong>" +
            "<small>▶ " + fmt(v.views) + " · ♥ " + fmt(v.likes) + "</small></span></a>";
        }).join("");
      }
    })
    .catch(function () {});
})();
