// Prateekkevlog helper chatbot — answers visitors using live site data.
(function () {
  var data = null;
  function fmt(n) { return (n || 0).toLocaleString("en-IN"); }
  function load() {
    fetch("/api/site").then(function (r) { return r.json(); })
      .then(function (d) { data = d; }).catch(function () {});
  }
  load(); setInterval(load, 60000);

  var wrap = document.createElement("div");
  wrap.innerHTML =
    '<button id="chatFab" aria-label="Chat kholo">💬</button>' +
    '<div id="chatPanel" hidden>' +
    '  <div id="chatHead"><div><strong>Prateekkevlog Assistant</strong><br><small>Live jawab · Hinglish / English</small></div>' +
    '  <button id="chatClose" aria-label="Band karo">✕</button></div>' +
    '  <div id="chatMsgs"></div>' +
    '  <div id="chatChips"></div>' +
    '  <div id="chatInputRow"><input id="chatInput" type="text" placeholder="Sawal likho… jaise: kitne followers hain?" />' +
    '  <button id="chatSend">➤</button></div>' +
    "</div>";
  document.body.appendChild(wrap);

  var panel = document.getElementById("chatPanel");
  var msgs = document.getElementById("chatMsgs");
  var input = document.getElementById("chatInput");
  var greeted = false;

  function add(text, me) {
    var d = document.createElement("div");
    d.className = "chat-msg " + (me ? "me" : "bot");
    d.textContent = text;
    msgs.appendChild(d);
    msgs.scrollTop = msgs.scrollHeight;
  }
  function bot(text) { setTimeout(function () { add(text, false); }, 350); }

  var chips = ["Kitne followers hain?", "Sabse best reel kaunsi hai?", "Total views kitne?",
    "Collab kaise karu?", "Prateek kaun hai?", "Instagram link do"];
  var chipBox = document.getElementById("chatChips");
  chips.forEach(function (c) {
    var b = document.createElement("button");
    b.textContent = c;
    b.onclick = function () { ask(c); };
    chipBox.appendChild(b);
  });

  function answer(q) {
    var s = q.toLowerCase();
    var p = (data && data.profile) || {};
    var t = (data && data.totals) || {};
    var vids = (data && data.videos) || [];
    var best = vids.slice().sort(function (a, b) { return (b.views || 0) - (a.views || 0); })[0];
    function has() { for (var i = 0; i < arguments.length; i++) if (s.indexOf(arguments[i]) > -1) return true; return false; }

    if (has("hello", "hi", "hey", "namaste", "hii"))
      return "Namaste! 🙏 Main Prateekkevlog ka assistant hu. Followers, views, best reel, collab — jo puchna hai pucho!";
    if (has("follower", "followers", "kitne log"))
      return "Abhi @prateekkevlog ke " + fmt(p.followers) + " followers hain. Target hai 1,000 — tumhara ek follow is safar ka hissa hai! ❤️";
    if (has("best", "sabse", "top", "popular") && has("reel", "video", "post", "best", "sabse"))
      return best ? ("Sabse zyada dekhi gayi reel: \"" + best.title + "\" — " + fmt(best.views) + " views, " + fmt(best.likes) + " likes. Site ke reels section me photo par click karke dekh sakte ho! 🎬")
                  : "Reels section me sab reels dikh rahi hain, dekh lo!";
    if (has("view", "views", "reach", "like"))
      return "Live stats: total " + fmt(t.views) + " views, " + fmt(t.reach) + " reach aur " + fmt(t.likes) + " likes across " + fmt(p.posts || vids.length) + " posts. Ye numbers Instagram se khud update hote hain 📊";
    if (has("collab", "brand", "sponsor", "promotion", "business", "media kit"))
      return "Brand collab ke liye site ke 'Brand Collab & Media Kit' section me live stats diye hain. Baat karne ke liye Instagram @prateekkevlog par DM karo ya neeche contact form se message bhejo 🤝";
    if (has("contact", "message", "email", "baat", "sampark"))
      return "Prateek se baat karne ke 2 tarike: 1) Instagram @prateekkevlog par DM, 2) site ke neeche wala contact form. Dono par jawab milega! ✉️";
    if (has("instagram", "insta", "link", "id", "profile"))
      return "Instagram: @prateekkevlog — https://www.instagram.com/prateekkevlog/ Follow karna mat bhoolna! 📸";
    if (has("kaun", "who", "prateek", "about", "kahani", "jaunpur", "kahan"))
      return "Prateek Jaunpur se hai aur dil ki baat, motivational aur daily vlog videos banata hai. Uski kahani site ke 'Meri Kahani' section me hai — shuruaat se 1,000 followers ke safar tak 🌱";
    if (has("video", "reel", "post", "kitni", "kitne"))
      return "Abhi total " + fmt(p.posts || vids.length) + " posts hain. Saari reels site ke 'Live Instagram Reels' section me photo aur views ke saath dikh rahi hain 🎥";
    if (has("goal", "target", "1000", "1,000", "hazar"))
      return "Goal hai 1,000 followers! Abhi " + fmt(p.followers) + " ho gaye hain — bas " + fmt(Math.max(0, 1000 - (p.followers || 0))) + " aur chahiye. Tum bhi jud jao! 🚀";
    if (has("thank", "dhanyavaad", "shukriya", "acha", "accha", "badia", "badhiya"))
      return "Bahut shukriya! ❤️ Prateek ko Instagram par follow karke support karo, wahi sabse badi khushi hai.";
    if (has("site", "website", "kaise bani", "kisne"))
      return "Ye site Prateek ke liye khaas bani hai — live Instagram stats, reels, kahani aur collab kit ke saath, aur ye khud update hoti rehti hai ✨";
    return "Ye sawal main pakka nahi samjha 😅 Inme se kuch pucho: followers kitne hain, sabse best reel, total views, collab kaise karu, ya Prateek kaun hai. Ya Instagram @prateekkevlog par DM kar do!";
  }

  function ask(text) {
    var q = (text || input.value || "").trim();
    if (!q) return;
    add(q, true);
    input.value = "";
    bot(answer(q));
  }

  document.getElementById("chatFab").onclick = function () {
    panel.hidden = !panel.hidden;
    if (!panel.hidden && !greeted) {
      greeted = true;
      add("Namaste! 🙏 Main Prateekkevlog assistant hu. Kuch bhi pucho — followers, views, best reel ya collab ke baare me.", false);
    }
    if (!panel.hidden) input.focus();
  };
  document.getElementById("chatClose").onclick = function () { panel.hidden = true; };
  document.getElementById("chatSend").onclick = function () { ask(); };
  input.addEventListener("keydown", function (e) { if (e.key === "Enter") ask(); });
})();
