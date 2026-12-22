/* Goal bar, best reel, reels grid, collab stats, share, PWA */
(function () {
  "use strict";
  var esc = function (t) {
    return String(t || "").replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  };
  var thumbUrl = function (v) { var m = /instagram\.com\/(?:p|reel|tv)\/([A-Za-z0-9_-]+)/.exec(v.instagram_url || ""); return "/thumb/" + (m ? m[1] : v.id); };
  // Fallback if our /thumb proxy fails: Instagram's public media endpoint
  // redirects the browser straight to the real photo (no login needed).
  var mediaUrl = function (v) { var m = /instagram\.com\/(?:p|reel|tv)\/([A-Za-z0-9_-]+)/.exec(v.instagram_url || ""); return m ? "https://www.instagram.com/p/" + m[1] + "/media/?size=l" : ""; };
  var fmt = function (n) { return Number(n || 0).toLocaleString("en-IN"); };

  // Thumbnail chain: /thumb proxy -> Instagram media endpoint -> original
  // site photo (gallery) / gradient placeholder (reels). Never a broken img.
  document.addEventListener("error", function (e) {
    var img = e.target;
    if (!img || img.tagName !== "IMG") return;
    var fb = img.getAttribute("data-fallback");
    if (fb && img.src !== fb) { img.removeAttribute("data-fallback"); img.src = fb; return; }
    var orig = img.getAttribute("data-original");
    if (orig && img.src.indexOf(orig) === -1) { img.removeAttribute("data-original"); img.src = orig; return; }
    if (img.classList.contains("reel-thumb")) img.outerHTML = '<span class="reel-noimg">Prateekkevlog</span>';
    else if (img.classList.contains("best-thumb")) img.remove();
  }, true);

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

  var lastPayload = "";
  function loadFeatures(attempt) {
    attempt = attempt || 0;
    fetch("/api/site", { cache: "no-store", headers: { "Accept": "application/json" } })
      .then(function (r) { if (!r.ok) throw new Error("site " + r.status); return r.json(); })
      .then(function (d) {
        var tv = (d.videos || []).reduce(function (s, v) { return s + (Number(v.views) || 0); }, 0);
        if (tv > 0 && d.sync && d.sync.status === "ok") {
          try { localStorage.setItem("pkv_last_site", JSON.stringify(d)); } catch (e) {}
        } else {
          try {
            var cached = JSON.parse(localStorage.getItem("pkv_last_site") || "null");
            if (cached && (cached.videos || []).some(function (v) { return Number(v.views) > 0; })) d = cached;
          } catch (e) {}
          setTimeout(function () { loadFeatures(0); }, 10000);
        }
        var payload = JSON.stringify([d.profile, d.videos, d.history, d.sync]);
        if (payload === lastPayload) return;
        lastPayload = payload;
        renderFeatures(d);
      })
      .catch(function () {
        // Render cold-start / network hiccup: khud dobara try karo,
        // visitor ko blank reels/thumbnails nahi dikhne chahiye.
        if (attempt < 5) setTimeout(function () { loadFeatures(attempt + 1); }, 2000 * (attempt + 1));
      });
  }
  loadFeatures(0);
  setInterval(function () { if (!document.hidden) loadFeatures(0); }, 120000);
  function renderFeatures(d) {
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
        galImgs[i].setAttribute("data-original", galImgs[i].getAttribute("src") || "");
        if (mediaUrl(v)) galImgs[i].setAttribute("data-fallback", mediaUrl(v));
        galImgs[i].referrerPolicy = "no-referrer";
        galImgs[i].src = thumbUrl(v);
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
          (best.thumbnail_url ? '<img class="best-thumb" src="' + thumbUrl(best) + '" data-fallback="' + esc(mediaUrl(best)) + '" alt="" loading="lazy" referrerpolicy="no-referrer" />' : "") +
          '<span class="best-badge">Sabse zyada dekhi gayi reel</span>' +
          '<span class="best-meta"><strong>' + esc(best.title) + "</strong>" +
          "<small>" + fmt(best.views) + " views · " + fmt(best.reach) + " reach · " + fmt(best.likes) + " likes</small></span></a>";
      }

      // Reels grid
      var grid = document.getElementById("reelsGrid");
      if (grid) {
        grid.innerHTML = videos.map(function (v) {
          return '<a class="reel-card" data-title="' + esc((v.title || "").toLowerCase()) + '" data-views="' + (v.views || 0) + '" href="' + esc(v.instagram_url) + '" target="_blank" rel="noopener noreferrer">' +
            (v.thumbnail_url
              ? '<img class="reel-thumb" src="' + thumbUrl(v) + '" data-fallback="' + esc(mediaUrl(v)) + '" alt="" loading="lazy" referrerpolicy="no-referrer" />'
              : '<span class="reel-noimg">Prateekkevlog</span>') +
            '<span class="reel-meta"><strong>' + esc(v.title) + "</strong>" +
            "<small>▶ " + fmt(v.views) + " · ♥ " + fmt(v.likes) + "</small></span>" +
            '<span class="reel-share" data-share="' + esc(v.instagram_url) + '" title="WhatsApp par bhejo">↗</span></a>';
        }).join("");
      }
      // ---- Extra bundle: daily sher, pyaar counter, milestone, search/sort,
      // WhatsApp share, FAQ, comments wall (sab khud update hota hai) ----
      var QUOTES = [
        "Kaun kehta hai aasmaan me suraakh nahi ho sakta, ek patthar to tabiyat se uchhalo yaaro. — Dushyant Kumar",
        "Dil ki baat kehne se hi safar shuru hota hai.",
        "Chhoti shuruaat, bade sapne — rukna mana hai.",
        "Log kya kahenge, ye soch kar kitne sapne ruk gaye.",
        "Har din ek naya mauka hai, bas camera on karo aur bol do.",
        "Confidence bolne se aata hai, chup rehne se nahi.",
        "Jaunpur se shuruaat hai, manzil abhi baaki hai."
      ];
      var goal = document.querySelector(".goal-card") ? document.querySelector(".goal-card").closest("section") : null;
      if (goal && !document.getElementById("dailyQuote")) {
        var day = Math.floor(Date.now() / 86400000);
        var q = document.createElement("div");
        q.id = "dailyQuote"; q.className = "daily-quote";
        q.innerHTML = "<small>AAJ KI DIL KI BAAT</small><p>“" + QUOTES[day % QUOTES.length] + "”</p>";
        goal.parentNode.insertBefore(q, goal.nextSibling);
      }

      var hearts = videos.reduce(function (n, v) { return n + (v.web_hearts || 0); }, 0);
      var visits = 1;
      try {
        visits = (parseInt(localStorage.getItem("pkv_visits") || "0", 10) || 0) + 1;
        localStorage.setItem("pkv_visits", String(visits));
      } catch (e) {}
      if (goal && !document.getElementById("loveBar")) {
        var lb = document.createElement("div");
        lb.id = "loveBar"; lb.className = "love-bar";
        lb.innerHTML = "<span>👀 Tumhari ye visit number <strong>" + visits + "</strong></span>" +
          "<span>❤️ Site par mile dil: <strong>" + hearts + "</strong></span>" +
          "<span>🎬 Total posts: <strong>" + videos.length + "</strong></span>";
        var dq = document.getElementById("dailyQuote");
        (dq || goal).parentNode.insertBefore(lb, (dq || goal).nextSibling);
      }

      // followers upar se aata hai
      var milestones = [1000, 500, 100, 50];
      for (var mi = 0; mi < milestones.length; mi++) {
        if (followers >= milestones[mi]) {
          if (!document.getElementById("milestoneBanner")) {
            var mb = document.createElement("div");
            mb.id = "milestoneBanner"; mb.className = "milestone-banner";
            mb.textContent = "🎉 " + milestones[mi] + " followers pure! Aap sab ka dil se shukriya! 🎉";
            document.body.insertBefore(mb, document.body.firstChild);
            for (var ci = 0; ci < 60; ci++) {
              var c = document.createElement("span");
              c.className = "confetti";
              c.style.left = Math.random() * 100 + "vw";
              c.style.animationDelay = (Math.random() * 1.5) + "s";
              c.style.background = ["#f6c453", "#e89b1c", "#7dd3fc", "#f9a8d4"][ci % 4];
              document.body.appendChild(c);
            }
          }
          break;
        }
      }

      var gridEl = document.getElementById("reelsGrid");
      if (gridEl && !document.getElementById("reelTools")) {
        var tools = document.createElement("div");
        tools.id = "reelTools"; tools.className = "reel-tools";
        tools.innerHTML = '<input id="reelSearch" type="search" placeholder="Reel dhundho…" />' +
          '<select id="reelSort"><option value="new">Nayi pehle</option>' +
          '<option value="views">Sabse zyada views</option></select>';
        gridEl.parentNode.insertBefore(tools, gridEl);
        var applyTools = function () {
          var term = document.getElementById("reelSearch").value.toLowerCase();
          var cards = Array.prototype.slice.call(gridEl.children);
          cards.forEach(function (card) {
            card.style.display = (card.getAttribute("data-title") || "").indexOf(term) > -1 ? "" : "none";
          });
          if (document.getElementById("reelSort").value === "views") {
            cards.sort(function (a, b) {
              return (+b.getAttribute("data-views")) - (+a.getAttribute("data-views"));
            }).forEach(function (card) { gridEl.appendChild(card); });
          }
        };
        tools.addEventListener("input", applyTools);
        tools.addEventListener("change", applyTools);
      }
      document.querySelectorAll(".reel-share").forEach(function (btn) {
        btn.addEventListener("click", function (e) {
          e.preventDefault(); e.stopPropagation();
          var url = btn.getAttribute("data-share");
          window.open("https://wa.me/?text=" + encodeURIComponent("Prateek ki ye reel dekho: " + url), "_blank");
        });
      });

      var contact = document.getElementById("contact");
      if (contact && !document.getElementById("faqSection")) {
        var faq = document.createElement("section");
        faq.id = "faqSection"; faq.className = "section";
        faq.innerHTML = '<div class="container"><h2>Aksar puche jaane wale sawal</h2>' +
          [["Prateek kaun hai?", "Jaunpur se dil ki baat aur motivational videos banane wala creator. Instagram: @prateekkevlog"],
           ["Nayi reel kab aati hai?", "Jab dil ki baat kehni hoti hai! Site par nayi reel khud aa jati hai, aur Instagram par follow karne se turant pata chalega."],
           ["Brand collab kaise karu?", "Upar Brand Collab & Media Kit section me live stats hain. Instagram DM ya contact form se baat karo."],
           ["Site ke numbers live hain?", "Haan, followers, views, reach aur likes Instagram se khud update hote hain."]]
          .map(function (f) {
            return '<details class="faq-item"><summary>' + f[0] + "</summary><p>" + f[1] + "</p></details>";
          }).join("") + "</div>";
        contact.parentNode.insertBefore(faq, contact);
      }

      var allComments = [];
      videos.forEach(function (v) {
        (v.comments || []).forEach(function (c) { allComments.push(c); });
      });
      if (contact && allComments.length && !document.getElementById("commentsWall")) {
        var wall = document.createElement("section");
        wall.id = "commentsWall"; wall.className = "section";
        wall.innerHTML = '<div class="container"><h2>Aapki pyaar bhari baatein ❤️</h2><div class="comments-wall">' +
          allComments.slice(0, 9).map(function (c) {
            return '<div class="comment-card"><strong>' + esc(c.author || "Dost") + "</strong><p>" + esc(c.body) + "</p></div>";
          }).join("") + "</div></div>";
        contact.parentNode.insertBefore(wall, contact);
      }

      // ---- Earning sections: collab price, services, affiliate, digital, shoutout ----
      var contactEl = document.getElementById("contact");
      if (contactEl && !document.getElementById("earnSection")) {
        var dm = "https://www.instagram.com/prateekkevlog/";
        function card(emoji, title, price, desc, btn) {
          return '<div class="earn-card"><div class="earn-emoji">' + emoji + "</div><h3>" + title +
            '</h3><div class="earn-price">' + price + "</div><p>" + desc + "</p>" +
            '<a class="earn-btn" href="' + dm + '" target="_blank" rel="noopener noreferrer">' + btn + "</a></div>";
        }
        var earn = document.createElement("section");
        earn.id = "earnSection"; earn.className = "section";
        earn.innerHTML = '<div class="container"><h2>Kaam Karna Hai? 💼</h2>' +
          '<p class="earn-sub">Brand collab, video editing ya promotion — sab ke liye Instagram par DM karo, jawab jaldi milega.</p>' +
          '<h3 class="earn-head">🤝 Brand Collab Price</h3><div class="earn-grid">' +
          card("📱", "1 Story Promotion", "₹199", "Aapke brand ki story meri Instagram story me, 24 ghante ke liye.", "DM karo") +
          card("🎬", "1 Reel Promotion", "₹499", "Aapki dukaan/product par ek poori reel, meri awaaz aur style me.", "DM karo") +
          card("👑", "Combo Pack", "₹999", "1 reel + 3 story + site par brand ka naam. Sabse best deal!", "DM karo") +
          '</div><h3 class="earn-head">✂️ Meri Services</h3><div class="earn-grid">' +
          card("🎞️", "Reel Editing", "₹299 se", "Aapki video ko professional reel bana dunga — captions, music, effects ke saath.", "Order karo") +
          card("🏪", "Shop Promo Video", "₹999 se", "Dukaan, cafe ya coaching ke liye mast promo video jo customers laye.", "Order karo") +
          card("🎂", "Birthday / Status Video", "₹199 se", "Birthday, anniversary ya WhatsApp status ke liye khaas video.", "Order karo") +
          '</div><h3 class="earn-head">📣 Shoutout & Seekho</h3><div class="earn-grid">' +
          card("📣", "Shoutout", "₹99 se", "Apna page meri story/reel me promote karwao, naye followers pao.", "Book karo") +
          card("📚", "Mobile Se Reel Seekho", "₹149", "Meri khaas guide — mobile se professional reel banana, step by step. Jald aa rahi hai!", "Interest batao") +
          card("🛒", "Meri Pasand Ka Samaan", "Creator gear", "Ring light, mic, tripod — jo samaan main khud use karta hu, uski list jald yahan aayegi.", "DM me pucho") +
          "</div></div>";
        contactEl.parentNode.insertBefore(earn, contactEl);
      }

  }
})();
