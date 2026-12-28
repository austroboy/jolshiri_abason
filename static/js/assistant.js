/* Jolshiri One chat widget. No libraries; answers are rendered from a small, safe markdown subset. */
(function () {
  var root = document.getElementById("jo");
  if (!root) return;
  var panel = root.querySelector(".jo-panel"), fab = root.querySelector(".jo-fab"), body = root.querySelector(".jo-body");
  var form = root.querySelector(".jo-form"), input = form.querySelector("textarea"), sugg = root.querySelector(".jo-sugg");
  var embedded = root.classList.contains("jo-embedded");
  var store = "jo-conv-" + root.dataset.user, conv = null, loaded = false, busy = false;
  try { conv = localStorage.getItem(store); } catch (e) {}

  function esc(s) { return s.replace(/[&<>"']/g, function (c) { return {"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"}[c]; }); }
  function inline(s) {
    s = esc(s);
    s = s.replace(/\[([^\]]{1,120})\]\(([^)\s]{1,300})\)/g, function (m, text, url) {
      var safe = /^\/[^/]/.test(url) || url === "/" || url.indexOf(location.origin + "/") === 0;
      return safe ? '<a href="' + url + '">' + text + "</a>" : text;
    });
    s = s.replace(/\*\*([^*]+)\*\*/g, "<b>$1</b>").replace(/(^|[\s(])_([^_]+)_(?=$|[\s).,!?])/g, "$1<em>$2</em>");
    return s;
  }
  function render(text) {
    var out = [], list = null;
    text.split(/\n/).forEach(function (line) {
      var m = line.match(/^\s*(?:[-*•]|\d+[.)])\s+(.*)$/);
      if (m) { if (!list) { list = []; } list.push("<li>" + inline(m[1]) + "</li>"); return; }
      if (list) { out.push("<ul>" + list.join("") + "</ul>"); list = null; }
      if (line.trim()) out.push("<p>" + inline(line.replace(/^#+\s*/, "")) + "</p>");
    });
    if (list) out.push("<ul>" + list.join("") + "</ul>");
    return out.join("");
  }
  function scroll() { body.scrollTop = body.scrollHeight; }
  function bubble(role, text, id, fb) {
    var el = document.createElement("div");
    el.className = "jo-msg jo-" + role;
    el.innerHTML = '<div class="jo-bubble">' + (role === "user" ? "<p>" + esc(text).replace(/\n/g, "<br>") + "</p>" : render(text)) + "</div>";
    if (role === "assistant" && id) {
      var bar = document.createElement("div");
      bar.className = "jo-fb";
      bar.innerHTML = '<button type="button" data-v="1" aria-label="' + root.dataset.tHelpful + '"><svg><use href="#i-up"/></svg></button>' +
        '<button type="button" data-v="-1" aria-label="' + root.dataset.tUnhelpful + '"><svg><use href="#i-down"/></svg></button>';
      if (fb) bar.querySelector('[data-v="' + fb + '"]').classList.add("is-on");
      bar.addEventListener("click", function (e) {
        var b = e.target.closest("button"); if (!b) return;
        bar.querySelectorAll("button").forEach(function (x) { x.classList.toggle("is-on", x === b); });
        post(root.dataset.feedback, {id: id, value: +b.dataset.v});
      });
      el.appendChild(bar);
    }
    body.appendChild(el);
    scroll();
    return el;
  }
  function typing() {
    var el = document.createElement("div");
    el.className = "jo-msg jo-assistant jo-typing";
    el.innerHTML = '<div class="jo-bubble"><i></i><i></i><i></i></div>';
    body.appendChild(el); scroll();
    return el;
  }
  function post(url, data) {
    return fetch(url, {method: "POST", credentials: "same-origin",
      headers: {"Content-Type": "application/json", "X-CSRFToken": root.dataset.csrf, "X-Requested-With": "fetch"},
      body: JSON.stringify(data)}).then(function (r) { if (!r.ok) throw new Error(r.status); return r.json(); });
  }
  function chips(list) {
    sugg.innerHTML = "";
    (list || []).forEach(function (q) {
      var b = document.createElement("button");
      b.type = "button"; b.className = "jo-chip"; b.textContent = q; b.setAttribute("role", "listitem");
      b.addEventListener("click", function () { send(q); });
      sugg.appendChild(b);
    });
  }
  function load() {
    if (loaded) return;
    loaded = true;
    fetch(root.dataset.history + (conv ? "?conversation=" + encodeURIComponent(conv) : ""), {credentials: "same-origin"})
      .then(function (r) { return r.json(); })
      .then(function (d) {
        if (d.conversation) { conv = String(d.conversation); try { localStorage.setItem(store, conv); } catch (e) {} }
        (d.messages || []).forEach(function (m) { bubble(m.role, m.text, m.role === "assistant" ? m.id : null, m.feedback); });
        if (!(d.messages || []).length) chips(d.suggestions); else { root._sugg = d.suggestions; }
      }).catch(function () {});
  }
  function send(text) {
    text = (text || "").trim();
    if (!text || busy) return;
    busy = true; form.classList.add("is-busy");
    sugg.innerHTML = "";
    var w = body.querySelector(".jo-welcome"); if (w && body.querySelector(".jo-msg") === null) w.classList.add("is-small");
    bubble("user", text);
    input.value = ""; grow();
    var dots = typing();
    post(root.dataset.ask, {message: text, conversation: conv})
      .then(function (d) {
        dots.remove();
        conv = String(d.conversation); try { localStorage.setItem(store, conv); } catch (e) {}
        bubble("assistant", d.reply.text, d.reply.id);
      })
      .catch(function () { dots.remove(); bubble("assistant", root.dataset.tError); })
      .then(function () { busy = false; form.classList.remove("is-busy"); if (!matchMedia("(max-width:720px)").matches) input.focus(); });
  }
  function grow() { input.style.height = "auto"; input.style.height = Math.min(input.scrollHeight, 140) + "px"; }
  function open() {
    panel.hidden = false; root.classList.add("is-open");
    if (fab) fab.setAttribute("aria-expanded", "true");
    document.documentElement.classList.add("jo-lock");
    load();
    setTimeout(function () { if (!matchMedia("(max-width:720px)").matches) input.focus(); scroll(); }, 60);
    try { localStorage.setItem("jo-seen", "1"); } catch (e) {}
  }
  function close() {
    panel.hidden = true; root.classList.remove("is-open");
    if (fab) { fab.setAttribute("aria-expanded", "false"); fab.focus(); }
    document.documentElement.classList.remove("jo-lock");
  }
  if (fab) fab.addEventListener("click", function () { panel.hidden ? open() : close(); });
  var c = root.querySelector(".jo-close"); if (c) c.addEventListener("click", close);
  root.querySelector(".jo-new").addEventListener("click", function () {
    conv = null; try { localStorage.removeItem(store); } catch (e) {}
    body.querySelectorAll(".jo-msg").forEach(function (m) { m.remove(); });
    var w = body.querySelector(".jo-welcome"); if (w) w.classList.remove("is-small");
    loaded = false; load();
  });
  document.addEventListener("keydown", function (e) { if (e.key === "Escape" && !panel.hidden && !embedded) close(); });
  form.addEventListener("submit", function (e) { e.preventDefault(); send(input.value); });
  input.addEventListener("input", grow);
  input.addEventListener("keydown", function (e) { if (e.key === "Enter" && !e.shiftKey && !e.isComposing) { e.preventDefault(); send(input.value); } });
  document.querySelectorAll("[data-jo-open]").forEach(function (a) {
    a.addEventListener("click", function (e) { e.preventDefault(); open(); if (a.dataset.joAsk) send(a.dataset.joAsk); });
  });
  if (embedded) load();
  else { try { if (!localStorage.getItem("jo-seen")) root.classList.add("is-new"); } catch (e) {} }
})();
