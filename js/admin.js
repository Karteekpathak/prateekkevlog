/* Creator Admin Dashboard Logic */
(() => {
  "use strict";

  const API = window.PKV_API;
  const $ = (s, c = document) => c.querySelector(s);
  const $$ = (s, c = document) => Array.from(c.querySelectorAll(s));

  function esc(v) {
    return String(v ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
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

  let siteData = null;

  async function checkAuth() {
    try {
      const me = await API.get("/api/auth/me");
      if (me.authenticated) {
        $("#adminEmailLabel").textContent = me.email;
        const syncEl = $("#apiSyncStatus");
        if (syncEl && me.ig_sync) {
          syncEl.textContent = me.ig_sync.configured
            ? `Auto-sync ON hai (har 10 minute). Last sync: ${me.ig_sync.last_sync_at ? new Date(me.ig_sync.last_sync_at).toLocaleString("en-IN") : "abhi tak nahi"}${me.ig_sync.error ? " · Error: " + me.ig_sync.error : ""}`
            : "Auto-sync abhi OFF hai — neeche Instagram User ID + Long-Lived Token daal kar ek baar sync karein, ya Render Environment me IG_USER_ID / IG_ACCESS_TOKEN set karein.";
        }
        $("#loginView").style.display = "none";
        $("#dashView").style.display = "block";
        $("#logoutBtn").style.display = "inline-flex";
        await loadAll();
      } else {
        $("#loginView").style.display = "grid";
        $("#dashView").style.display = "none";
        $("#logoutBtn").style.display = "none";
      }
    } catch {
      $("#loginView").style.display = "grid";
      $("#dashView").style.display = "none";
    }
  }

  async function loadAll() {
    siteData = await API.get("/api/site");
    renderStatsForm();
    renderVideosList();
    renderProfileForm();
    await loadMessages();
    await loadComments();
  }

  function renderStatsForm() {
    const p = siteData.profile;
    $("#snapDate").value = new Date().toISOString().slice(0, 10);
    $("#snapFollowers").value = p.followers;
    $("#snapPosts").value = p.posts;
    $("#snapFollowing").value = p.following;

    $("#snapVideosList").innerHTML = (siteData.videos || [])
      .map(
        (v) => `
      <div class="video-edit-row">
        <strong style="font-size:0.8rem;white-space:nowrap;overflow:hidden;text-overflow:ellipsis">${esc(v.title)}</strong>
        <input class="input" type="number" min="0" placeholder="Views" data-vid="${v.id}" data-f="views" value="${v.views}" />
        <input class="input" type="number" min="0" placeholder="Reach" data-vid="${v.id}" data-f="reach" value="${v.reach}" />
        <input class="input" type="number" min="0" placeholder="Likes" data-vid="${v.id}" data-f="likes" value="${v.likes}" />
      </div>`
      )
      .join("");
  }

  function renderVideosList() {
    $("#adminVideosList").innerHTML = (siteData.videos || [])
      .map(
        (v) => `
      <div class="msg-item" style="grid-template-columns:1fr auto;align-items:center">
        <div>
          <strong>${esc(v.title)}</strong> <span class="badge-status">${esc(v.type)}</span>
          <div style="font-size:0.76rem;color:var(--muted);font-family:var(--mono);margin-top:0.2rem">
            Views: ${v.views} · Reach: ${v.reach} · Likes: ${v.likes} · Hearts: ${v.web_hearts}
          </div>
        </div>
        <button type="button" class="btn btn-soft btn-sm" data-del-video="${v.id}">Delete</button>
      </div>`
      )
      .join("");

    $$("[data-del-video]").forEach((btn) =>
      btn.addEventListener("click", async () => {
        try {
          await API.del(`/api/admin/videos/${btn.dataset.delVideo}`);
          toast("Video deleted");
          await loadAll();
        } catch (err) {
          toast(err.message);
        }
      })
    );
  }

  function renderProfileForm() {
    const p = siteData.profile;
    $("#pfName").value = p.name;
    $("#pfBrand").value = p.brand_name;
    $("#pfHandle").value = p.handle;
    $("#pfEmail").value = p.email;
    $("#pfCity").value = p.city;
    $("#pfCollege").value = p.college;
    $("#pfIgUrl").value = p.instagram_url;
    $("#pfCats").value = (p.categories || []).join(", ");
    $("#pfBio").value = p.bio;
  }

  async function loadMessages() {
    const res = await API.get("/api/admin/messages");
    const list = res.messages || [];
    $("#msgCountBadge").textContent = String(list.filter((m) => m.status === "new").length);
    $("#messagesList").innerHTML = list.length
      ? list
          .map(
            (m) => `
        <div class="msg-item">
          <div class="msg-top">
            <div><strong>${esc(m.sender_name)}</strong> ${m.sender_email ? `(${esc(m.sender_email)})` : ""}</div>
            <div style="display:flex;align-items:center;gap:0.45rem">
              <span class="badge-status ${esc(m.status)}">${esc(m.status)}</span>
              <span style="color:var(--soft);font-family:var(--mono);font-size:0.7rem">${esc(m.created_at)}</span>
            </div>
          </div>
          <p style="font-size:0.88rem;color:var(--text)">${esc(m.message)}</p>
          <div style="display:flex;flex-wrap:wrap;gap:0.4rem">
            ${m.sender_email ? `<a class="btn btn-soft btn-sm" href="mailto:${esc(m.sender_email)}?subject=Re: Prateekkevlog">Reply Email</a>` : ""}
            <button type="button" class="btn btn-soft btn-sm" data-mstat="${m.id}:read">Mark Read</button>
            <button type="button" class="btn btn-soft btn-sm" data-mstat="${m.id}:replied">Mark Replied</button>
            <button type="button" class="btn btn-soft btn-sm" data-del-msg="${m.id}">Delete</button>
          </div>
        </div>`
          )
          .join("")
      : `<div style="color:var(--muted);font-size:0.88rem">No messages yet. Public contact form submissions appear here!</div>`;

    $$("[data-mstat]").forEach((btn) =>
      btn.addEventListener("click", async () => {
        const [id, status] = btn.dataset.mstat.split(":");
        await API.patch(`/api/admin/messages/${id}`, { status });
        await loadMessages();
      })
    );
    $$("[data-del-msg]").forEach((btn) =>
      btn.addEventListener("click", async () => {
        await API.del(`/api/admin/messages/${btn.dataset.delMsg}`);
        toast("Message deleted");
        await loadMessages();
      })
    );
  }

  async function loadComments() {
    const res = await API.get("/api/admin/comments");
    const list = res.comments || [];
    $("#adminCommentsList").innerHTML = list.length
      ? list
          .map(
            (c) => `
        <div class="msg-item" style="grid-template-columns:1fr auto;align-items:center">
          <div>
            <strong>${esc(c.author)}</strong> <span style="color:var(--soft);font-size:0.76rem">on ${esc(c.video_title)}</span>
            <div style="font-size:0.85rem">${esc(c.body)}</div>
          </div>
          <button type="button" class="btn btn-soft btn-sm" data-del-com="${c.id}">Delete</button>
        </div>`
          )
          .join("")
      : `<div style="color:var(--muted);font-size:0.88rem">No comments yet.</div>`;

    $$("[data-del-com]").forEach((btn) =>
      btn.addEventListener("click", async () => {
        await API.del(`/api/admin/comments/${btn.dataset.delCom}`);
        toast("Comment deleted");
        await loadComments();
      })
    );
  }

  function bindEvents() {
    $("#loginForm").addEventListener("submit", async (e) => {
      e.preventDefault();
      $("#loginError").textContent = "";
      try {
        await API.post("/api/auth/login", {
          email: $("#loginEmail").value.trim(),
          password: $("#loginPassword").value
        });
        $("#loginPassword").value = "";
        await checkAuth();
        toast("Welcome back, Prateek!");
      } catch (err) {
        $("#loginError").textContent = err.message;
      }
    });

    $("#logoutBtn").addEventListener("click", async () => {
      await API.post("/api/auth/logout", {});
      await checkAuth();
      toast("Signed out");
    });

    $$("[data-atab]").forEach((t) =>
      t.addEventListener("click", () => {
        $$("[data-atab]").forEach((x) => x.classList.toggle("active", x === t));
        ["stats", "videos", "messages", "comments", "settings"].forEach((id) => {
          $(`#tab-${id}`).style.display = t.dataset.atab === id ? "block" : "none";
        });
      })
    );

    $("#refreshPublicBtn").addEventListener("click", async () => {
      try {
        const res = await API.post("/api/admin/refresh-public", {});
        siteData = res.data;
        renderStatsForm();
        toast(res.message || "Public counts refreshed!");
      } catch (err) {
        toast(err.message);
      }
    });

    $("#snapshotForm").addEventListener("submit", async (e) => {
      e.preventDefault();
      const map = {};
      $$("[data-vid]").forEach((inp) => {
        const id = Number(inp.dataset.vid);
        map[id] = map[id] || { id };
        map[id][inp.dataset.f] = Number(inp.value) || 0;
      });
      try {
        const res = await API.post("/api/admin/snapshot", {
          snap_date: $("#snapDate").value,
          followers: Number($("#snapFollowers").value) || 0,
          posts: Number($("#snapPosts").value) || 0,
          following: Number($("#snapFollowing").value) || 0,
          videos: Object.values(map)
        });
        siteData = res.data;
        renderStatsForm();
        renderVideosList();
        toast("Snapshot saved to SQLite!");
      } catch (err) {
        toast(err.message);
      }
    });

    $("#addVideoForm").addEventListener("submit", async (e) => {
      e.preventDefault();
      try {
        await API.post("/api/admin/videos", {
          title: $("#nvTitle").value.trim(),
          type: $("#nvType").value,
          instagram_url: $("#nvUrl").value.trim(),
          views: Number($("#nvViews").value) || 0,
          reach: Number($("#nvReach").value) || 0,
          likes: Number($("#nvLikes").value) || 0
        });
        e.target.reset();
        await loadAll();
        toast("Video added!");
      } catch (err) {
        toast(err.message);
      }
    });

    $("#profileForm").addEventListener("submit", async (e) => {
      e.preventDefault();
      try {
        await API.put("/api/admin/profile", {
          name: $("#pfName").value.trim(),
          brand_name: $("#pfBrand").value.trim(),
          handle: $("#pfHandle").value.trim(),
          email: $("#pfEmail").value.trim(),
          city: $("#pfCity").value.trim(),
          college: $("#pfCollege").value.trim(),
          instagram_url: $("#pfIgUrl").value.trim(),
          categories: $("#pfCats").value.split(",").map((x) => x.trim()).filter(Boolean),
          bio: $("#pfBio").value.trim()
        });
        await loadAll();
        toast("Profile saved!");
      } catch (err) {
        toast(err.message);
      }
    });

    $("#metaApiForm").addEventListener("submit", async (e) => {
      e.preventDefault();
      const s = $("#apiSyncStatus");
      s.textContent = "Syncing with Meta Graph API...";
      try {
        const res = await API.post("/api/admin/sync-instagram", {
          user_id: $("#apiUid").value.trim(),
          access_token: $("#apiTok").value.trim()
        });
        siteData = res.data;
        renderStatsForm();
        renderVideosList();
        s.textContent = res.message;
        toast("Synced live!");
      } catch (err) {
        s.textContent = err.message;
      }
    });

    $("#pwForm").addEventListener("submit", async (e) => {
      e.preventDefault();
      try {
        await API.post("/api/admin/password", {
          current_password: $("#pwCur").value,
          new_password: $("#pwNew").value
        });
        e.target.reset();
        toast("Password updated!");
      } catch (err) {
        toast(err.message);
      }
    });
  }

  document.addEventListener("DOMContentLoaded", () => {
    bindEvents();
    checkAuth();
  });
})();
