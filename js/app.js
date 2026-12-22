/* ============================================================
   Prateekkevlog (@prateekkevlog) — Full-Stack Public App
   Loads live data from Python + SQLite backend (/api/site),
   gracefully falls back to js/data.js if opened via file://
   ============================================================ */

(() => {
  "use strict";

  const FALLBACK = window.SITE_DATA;
  const API = window.PKV_API;
  const $ = (s, c = document) => c.querySelector(s);
  const $$ = (s, c = document) => Array.from(c.querySelectorAll(s));

  const METRIC_COLOR = {
    followers: "#facc15",
    views: "#38bdf8",
    reach: "#22c55e",
    likes: "#fb7185"
  };

  function esc(v) {
    return String(v ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function fmt(n) {
    const num = Number(n) || 0;
    if (num >= 1000000) return (num / 1000000).toFixed(1) + "M";
    if (num >= 1000) return (num / 1000).toFixed(1) + "K";
    return String(num);
  }

  function toast(msg) {
    const w = $("#toastWrap");
    if (!w) return;
    const el = document.createElement("div");
    el.className = "toast";
    el.textContent = msg;
    w.appendChild(el);
    setTimeout(() => el.remove(), 2600);
  }

  async function copy(text, ok = "Copied!") {
    try {
      await navigator.clipboard.writeText(text);
    } catch {
      const ta = document.createElement("textarea");
      ta.value = text;
      document.body.appendChild(ta);
      ta.select();
      document.execCommand("copy");
      ta.remove();
    }
    toast(ok);
  }

  let state = {
    theme: localStorage.getItem("pkv_theme") || "dark",
    backendLive: false,
    mode: "real",
    metric: "followers",
    profile: { ...FALLBACK.profile, ...FALLBACK.realBaseline },
    videos: (FALLBACK.realBaseline.videos || []).map((v, i) => ({
      ...v,
      id: i + 1,
      web_hearts: 0,
      liked_by_me: false,
      comments: []
    })),
    history: [...FALLBACK.realBaseline.history],
    sync: null,
    activeCommentVideoId: null
  };

  function applyTheme(t) {
    const theme = t === "light" ? "light" : "dark";
    document.documentElement.setAttribute("data-theme", theme);
    $("#iconSun").style.display = theme === "dark" ? "block" : "none";
    $("#iconMoon").style.display = theme === "light" ? "block" : "none";
  }

  function activeData() {
    if (state.mode === "demo") {
      return {
        followers: FALLBACK.demoPreview.followers,
        posts: FALLBACK.demoPreview.posts,
        following: FALLBACK.demoPreview.following,
        videos: FALLBACK.demoPreview.videos,
        history: FALLBACK.demoPreview.history
      };
    }
    return {
      followers: state.profile.followers,
      posts: state.profile.posts,
      following: state.profile.following,
      videos: state.videos,
      history: state.history
    };
  }

  function renderProfile() {
    const p = state.profile;
    document.title = `${p.name} (${p.handle}) — Official Vlog & Analytics`;
    $("#heroBadgeText").textContent = `${p.handle} · Official Channel`;
    $("#heroName").textContent = p.name;
    $("#heroBrand").textContent = `${p.brand_name || p.brandName || "Prateekkevlog"}.`;
    $("#heroBio").textContent = p.bio;
    $("#heroPillHandle").textContent = p.handle;
    $("#heroStampMeta").textContent = `${p.city} · ${String(p.college).split(",")[0]}`;
    $("#aboutHeading").textContent = `Meet ${p.name}`;
    $("#aboutChannel").textContent = `${p.brand_name || p.brandName || "Prateekkevlog"} (${p.handle})`;
    $("#aboutCity").textContent = p.city;
    $("#aboutCollege").textContent = p.college;
    $("#yearSpan").textContent = new Date().getFullYear();

    $$("[data-ig-link]").forEach((a) => a.setAttribute("href", p.instagram_url || p.instagramUrl || "#"));
    $$("[data-email-link]").forEach((a) => a.setAttribute("href", `mailto:${p.email}`));
    $$("[data-email-text]").forEach((a) => (a.textContent = p.email));

    const cats = p.categories || ["Vlogs", "Travel", "Lifestyle", "Tech"];
    $("#heroTags").innerHTML = [
      ...cats.map((c) => `<span class="chip gold">${esc(c)}</span>`),
      `<span class="chip">${esc(p.city)}</span>`,
      `<span class="chip">${esc(String(p.college).split(",")[0])}</span>`
    ].join("");

    $("#heroStatsRow").innerHTML = `
      <span><strong>${esc(p.posts)}</strong> posts</span>
      <span><strong>${esc(p.followers)}</strong> followers</span>
      <span><strong>${esc(p.following)}</strong> following</span>`;
  }

  function renderAnalytics() {
    const d = activeData();
    const isDemo = state.mode === "demo";

    $$("[data-mode]").forEach((b) => b.classList.toggle("active", b.dataset.mode === state.mode));
    $$("[data-metric]").forEach((b) => b.classList.toggle("active", b.dataset.metric === state.metric));

    const totalViews = (d.videos || []).reduce((s, v) => s + (Number(v.views) || 0), 0);
    const totalReach = (d.videos || []).reduce((s, v) => s + (Number(v.reach) || 0), 0);
    const totalLikes = (d.videos || []).reduce((s, v) => s + (Number(v.likes) || 0), 0);
    const hasInsights = totalViews > 0 || totalReach > 0 || totalLikes > 0;

    $("#barModeLabel").textContent = isDemo ? "DEMO PREVIEW" : state.backendLive ? "LIVE DB" : "STATIC";

    const lastSync = state.sync && state.sync.last_sync_at
      ? new Date(state.sync.last_sync_at).toLocaleString("en-IN", { day: "numeric", month: "short", hour: "numeric", minute: "2-digit" })
      : null;
    $("#analyticsNotice").innerHTML = isDemo
      ? `<span><strong>DEMO PREVIEW:</strong> Yeh sirf graph ka sample preview hai. Real database numbers dekhne ke liye <strong>Real Stats</strong> chunein.</span>
         <button type="button" class="btn btn-soft btn-sm" id="switchRealBtn">Real Stats</button>`
      : `<span><strong>${state.backendLive ? "LIVE INSTAGRAM STATS" : "STATIC FALLBACK MODE"} (${esc(state.profile.last_verified || state.profile.lastVerified || "19 Dec 2026")}):</strong> ${esc(d.followers)} followers, ${esc(d.posts)} posts, ${esc(d.following)} following. ${
          hasInsights
            ? `Views / Reach / Likes Instagram se auto-sync hote hain${lastSync ? ` · Last sync: ${esc(lastSync)}` : ""}.`
            : state.sync && state.sync.status === "error"
              ? `Instagram sync me error hai: <strong>${esc(state.sync.error || "unknown error")}</strong>`
              : state.sync && state.sync.configured
                ? "Instagram auto-sync chalu hai — pehla sync hote hi views yahan dikhenge."
              : "Views auto-sync setup ho raha hai."
        }</span>`;

    $("#switchRealBtn")?.addEventListener("click", () => {
      state.mode = "real";
      renderAnalytics();
    });

    const kpis = [
      { label: "Followers", val: fmt(d.followers), sub: isDemo ? "Demo preview count" : "Verified from @prateekkevlog", color: METRIC_COLOR.followers },
      { label: "Total Views", val: totalViews > 0 ? fmt(totalViews) : "—", sub: isDemo ? "Sample preview total" : totalViews > 0 ? `${d.videos.length} posts combined` : "Auto-sync setup pending", color: METRIC_COLOR.views },
      { label: "Total Reach", val: totalReach > 0 ? fmt(totalReach) : "—", sub: isDemo ? "Sample preview total" : totalReach > 0 ? `${d.videos.length} posts combined` : "Auto-sync setup pending", color: METRIC_COLOR.reach },
      { label: "Total Likes", val: totalLikes > 0 ? fmt(totalLikes) : "—", sub: isDemo ? "Sample preview total" : totalLikes > 0 ? `Avg ${totalViews ? ((totalLikes / totalViews) * 100).toFixed(1) : "0"}% like rate` : "Auto-sync setup pending", color: METRIC_COLOR.likes }
    ];

    $("#kpiGrid").innerHTML = kpis
      .map(
        (k) => `
      <div class="kpi-card">
        <div class="kpi-label"><span>${esc(k.label)}</span><span class="kpi-dot" style="background:${k.color}"></span></div>
        <div class="kpi-val" style="color:${k.color}">${esc(k.val)}</div>
        <div class="kpi-sub">${esc(k.sub)}</div>
      </div>`
      )
      .join("");

    renderGrowthChart(d);
    renderVideoBarsAndTable(d, isDemo);
  }

  function renderGrowthChart(d) {
    const svg = $("#growthChart");
    const tip = $("#chartTooltip");
    const metric = state.metric;
    const color = METRIC_COLOR[metric] || "#facc15";
    const points = (d.history || []).length ? d.history : [{ label: "Today", followers: d.followers, views: 0, reach: 0, likes: 0 }];

    const W = 640, H = 250, padL = 46, padR = 20, padT = 22, padB = 34;
    const innerW = W - padL - padR, innerH = H - padT - padB;
    const vals = points.map((p) => Number(p[metric]) || 0);
    const maxVal = Math.ceil(Math.max(...vals, 1) * 1.18);

    const coords = points.map((p, i) => ({
      x: points.length === 1 ? padL + innerW / 2 : padL + (i / (points.length - 1)) * innerW,
      y: padT + innerH - ((Number(p[metric]) || 0) / maxVal) * innerH,
      label: p.label,
      val: Number(p[metric]) || 0
    }));

    let grid = "";
    for (let i = 0; i <= 4; i++) {
      const gy = padT + (i / 4) * innerH;
      const gv = Math.round(maxVal - (i / 4) * maxVal);
      grid += `<line x1="${padL}" y1="${gy}" x2="${W - padR}" y2="${gy}" stroke="rgba(160,160,175,0.18)" stroke-dasharray="4 5" />
               <text x="${padL - 8}" y="${gy + 4}" text-anchor="end" font-size="11" fill="var(--soft)" font-family="var(--mono)">${fmt(gv)}</text>`;
    }

    const lineD = coords.reduce((acc, c, i) => {
      if (i === 0) return `M ${c.x} ${c.y}`;
      const p = coords[i - 1];
      const cx = (p.x + c.x) / 2;
      return `${acc} C ${cx} ${p.y}, ${cx} ${c.y}, ${c.x} ${c.y}`;
    }, "");

    const areaD = coords.length > 1
      ? `${lineD} L ${coords[coords.length - 1].x} ${padT + innerH} L ${coords[0].x} ${padT + innerH} Z`
      : "";

    svg.innerHTML = `
      <defs>
        <linearGradient id="areaGrad" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stop-color="${color}" stop-opacity="0.34" />
          <stop offset="100%" stop-color="${color}" stop-opacity="0.01" />
        </linearGradient>
      </defs>
      ${grid}
      ${areaD ? `<path d="${areaD}" fill="url(#areaGrad)" />` : ""}
      ${coords.length > 1 ? `<path d="${lineD}" fill="none" stroke="${color}" stroke-width="3" stroke-linecap="round" />` : ""}
      ${coords.map((c) => `<text x="${c.x}" y="${H - 10}" text-anchor="middle" font-size="11" fill="var(--soft)" font-family="var(--mono)">${esc(c.label)}</text>`).join("")}
      ${coords.map((c, i) => `<circle cx="${c.x}" cy="${c.y}" r="14" fill="transparent" data-pt="${i}" style="cursor:pointer"></circle><circle cx="${c.x}" cy="${c.y}" r="5" fill="${color}" stroke="var(--card)" stroke-width="2.5"></circle>`).join("")}
      ${coords.length === 1 ? `<text x="${W / 2}" y="${padT + 14}" text-anchor="middle" font-size="11" fill="var(--muted)">Growth curve har sync ke saath banta jayega</text>` : ""}`;

    $$("[data-pt]", svg).forEach((hit) => {
      const pt = coords[Number(hit.dataset.pt)];
      const show = () => {
        tip.style.left = `${(pt.x / W) * 100}%`;
        tip.style.top = `${(pt.y / H) * 100}%`;
        tip.innerHTML = `<strong>${esc(pt.label)}</strong> · ${esc(metric)}: <strong>${fmt(pt.val)}</strong>`;
        tip.style.opacity = "1";
      };
      hit.addEventListener("mouseenter", show);
      hit.addEventListener("mouseleave", () => (tip.style.opacity = "0"));
      hit.addEventListener("click", show);
    });
  }

  function renderVideoBarsAndTable(d, isDemo) {
    const videos = d.videos || [];
    const metric = state.metric === "followers" ? "views" : state.metric;
    const color = METRIC_COLOR[metric] || "#38bdf8";
    const maxV = Math.max(...videos.map((v) => Number(v[metric]) || 0), 1);

    $("#videoBars").innerHTML = videos
      .map((v) => {
        const val = Number(v[metric]) || 0;
        const pct = val > 0 ? Math.max((val / maxV) * 100, 4) : 0;
        return `
        <div class="vring-item">
          <div class="vring" style="background:conic-gradient(${color} ${pct * 3.6}deg, rgba(148,163,184,.22) 0deg)">
            <div class="vring-hole"><strong>${val > 0 ? fmt(val) : "—"}</strong><small>${esc(metric)}</small></div>
          </div>
          <div class="vring-meta">
            <strong title="${esc(v.title)}">${esc(v.title)}</strong>
            <span>Views: ${v.views ? fmt(v.views) : "—"} · Reach: ${v.reach ? fmt(v.reach) : "—"} · Likes: ${v.likes ? fmt(v.likes) : "—"}</span>
          </div>
        </div>`;
      })
      .join("");

    $("#videoTableBody").innerHTML = videos
      .map((v) => {
        const views = Number(v.views) || 0;
        const likes = Number(v.likes) || 0;
        const rate = views > 0 ? ((likes / views) * 100).toFixed(1) + "%" : "—";
        const supportCell = isDemo || !state.backendLive
          ? `<span style="color:var(--soft);font-size:0.75rem">—</span>`
          : `<div class="support-btns">
               <button type="button" class="mini-pill ${v.liked_by_me ? "active" : ""}" data-heart="${v.id}">${v.liked_by_me ? "♥" : "♡"} ${v.web_hearts || 0}</button>
               <button type="button" class="mini-pill" data-comments="${v.id}">💬 ${(v.comments || []).length}</button>
             </div>`;
        return `
        <tr>
          <td><strong>${esc(v.title)}</strong></td>
          <td>${esc(v.type)}</td>
          <td class="num">${views ? fmt(views) : "—"}</td>
          <td class="num">${v.reach ? fmt(v.reach) : "—"}</td>
          <td class="num">${likes ? fmt(likes) : "—"}</td>
          <td class="num" style="color:var(--gold)">${rate}</td>
          <td class="num">${supportCell}</td>
        </tr>`;
      })
      .join("");

    $$("[data-heart]").forEach((btn) =>
      btn.addEventListener("click", async () => {
        try {
          const res = await API.post(`/api/videos/${btn.dataset.heart}/heart`, {});
          const v = state.videos.find((x) => String(x.id) === btn.dataset.heart);
          if (v) {
            v.liked_by_me = res.liked;
            v.web_hearts = res.web_hearts;
          }
          renderAnalytics();
        } catch (err) {
          toast(err.message);
        }
      })
    );

    $$("[data-comments]").forEach((btn) =>
      btn.addEventListener("click", () => openComments(Number(btn.dataset.comments)))
    );
  }

  function openComments(vid) {
    const v = state.videos.find((x) => x.id === vid);
    if (!v) return;
    state.activeCommentVideoId = vid;
    $("#cmTitle").textContent = v.title;
    renderCommentsList(v);
    $("#commentsModal").classList.add("open");
    $("#commentsModal").setAttribute("aria-hidden", "false");
    document.body.classList.add("no-scroll");
  }

  function renderCommentsList(v) {
    const list = v.comments || [];
    $("#cmList").innerHTML = list.length
      ? list.map((c) => `<div class="comment-item"><strong>${esc(c.author)}</strong><div>${esc(c.body)}</div></div>`).join("")
      : `<div style="font-size:0.84rem;color:var(--soft)">No comments yet — pehla comment likho!</div>`;
  }

  function closeComments() {
    $("#commentsModal").classList.remove("open");
    $("#commentsModal").setAttribute("aria-hidden", "true");
    document.body.classList.remove("no-scroll");
    state.activeCommentVideoId = null;
  }

  async function loadBackendData() {
    if (location.protocol === "file:") return;
    try {
      let data = await API.get("/api/site");
      const totalViews = (data.videos || []).reduce((s, v) => s + (Number(v.views) || 0), 0);
      if (totalViews > 0 && data.sync && data.sync.status === "ok") {
        try { localStorage.setItem("pkv_last_site", JSON.stringify(data)); } catch {}
      } else {
        // Server restart ke baad kuch der seed data (0 views) aata hai.
        // Tab purana sahi data dikhao, blank kabhi nahi.
        try {
          const cached = JSON.parse(localStorage.getItem("pkv_last_site") || "null");
          if (cached && (cached.videos || []).some((v) => Number(v.views) > 0)) data = cached;
        } catch {}
        setTimeout(() => { loadBackendData().then(() => { renderProfile(); renderAnalytics(); }); }, 10000);
      }
      state.backendLive = true;
      state.profile = data.profile;
      state.videos = data.videos || [];
      state.history = data.history || [];
      state.sync = data.sync || null;
    } catch {
      // Ek failed refresh se pehle se dikh raha live data blank/static
      // nahi hona chahiye; sirf pehli baar fail ho to static fallback.
      if (!state.videos || !state.videos.length) state.backendLive = false;
    }
  }

  function bindEvents() {
    $("#themeBtn").addEventListener("click", () => {
      const next = state.theme === "dark" ? "light" : "dark";
      const swap = () => {
        state.theme = next;
        localStorage.setItem("pkv_theme", state.theme);
        applyTheme(state.theme);
      };
      const reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
      if (document.startViewTransition && !reduceMotion) {
        // Page-curl theme change (direction depends on target theme)
        document.documentElement.dataset.curl = next;
        const vt = document.startViewTransition(swap);
        vt.finished.finally(() => delete document.documentElement.dataset.curl);
      } else {
        swap();
      }
    });

    $("#copyLinkBtn").addEventListener("click", () =>
      copy(state.profile.instagram_url || state.profile.instagramUrl, "Instagram link copied!")
    );

    $$("[data-mode]").forEach((btn) =>
      btn.addEventListener("click", () => {
        state.mode = btn.dataset.mode;
        renderAnalytics();
      })
    );

    $$("[data-metric]").forEach((btn) =>
      btn.addEventListener("click", () => {
        state.metric = btn.dataset.metric;
        renderAnalytics();
      })
    );

    $("#cmClose").addEventListener("click", closeComments);
    $("#commentsModal").addEventListener("click", (e) => {
      if (e.target.id === "commentsModal") closeComments();
    });
    document.addEventListener("keydown", (e) => {
      if (e.key === "Escape") closeComments();
    });

    $("#cmForm").addEventListener("submit", async (e) => {
      e.preventDefault();
      if (!state.activeCommentVideoId) return;
      try {
        const res = await API.post(`/api/videos/${state.activeCommentVideoId}/comment`, {
          author: $("#cmAuthor").value.trim(),
          body: $("#cmBody").value.trim()
        });
        const v = state.videos.find((x) => x.id === state.activeCommentVideoId);
        if (v) {
          v.comments = [res.comment, ...(v.comments || [])];
          renderCommentsList(v);
        }
        $("#cmBody").value = "";
        renderAnalytics();
        toast("Comment saved!");
      } catch (err) {
        toast(err.message);
      }
    });

    $("#contactForm").addEventListener("submit", async (e) => {
      e.preventDefault();
      const name = $("#msgName").value.trim();
      const email = $("#msgEmail").value.trim();
      const message = $("#msgText").value.trim();
      const btn = $("#contactSubmitBtn");
      const status = $("#contactStatus");

      if (!state.backendLive) {
        copy(`Hi Prateek (${name}): ${message}`, "Message copied — paste in IG DM!");
        window.open(state.profile.instagram_url || state.profile.instagramUrl, "_blank", "noopener,noreferrer");
        e.target.reset();
        return;
      }

      btn.disabled = true;
      btn.textContent = "Sending...";
      try {
        await API.post("/api/contact", { name, email, message });
        status.style.color = "var(--green)";
        status.textContent = "Message Prateek tak pahunch gaya!";
        e.target.reset();
        toast("Message sent!");
      } catch (err) {
        status.style.color = "var(--pink)";
        status.textContent = err.message;
      } finally {
        btn.disabled = false;
        btn.textContent = "Send Message";
      }
    });
  }

  async function init() {
    applyTheme(state.theme);
    await loadBackendData();
    renderProfile();
    renderAnalytics();
    bindEvents();

    // Keep numbers live without a manual refresh: re-check the backend
    // every 30 seconds and re-render only when something actually changed.
    let lastPayload = JSON.stringify([state.profile, state.videos, state.history, state.sync]);
    setInterval(async () => {
      if (document.hidden || location.protocol === "file:") return;
      await loadBackendData();
      const payload = JSON.stringify([state.profile, state.videos, state.history, state.sync]);
      if (payload !== lastPayload) {
        lastPayload = payload;
        renderProfile();
        renderAnalytics();
      }
    }, 30000);
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", init);
  } else {
    init();
  }
})();
