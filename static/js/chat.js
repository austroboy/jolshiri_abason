// Messaging: send without reload, poll for new messages, ticks, typing, replies, voice notes.
(function () {
  var box = document.getElementById("msgs");
  var list = document.getElementById("conv-list");
  var form = document.getElementById("composer");
  var csrf = (document.querySelector("[name=csrfmiddlewaretoken]") || {}).value;
  function bottom() { if (box) box.scrollTop = box.scrollHeight; }
  function add(html) {
    var t = document.createElement("template"); t.innerHTML = html.trim();
    var el = t.content.firstChild; if (!document.getElementById(el.id)) box.appendChild(el);
  }
  if (box) {
    bottom();
    if (location.hash) { var h = document.querySelector(location.hash); if (h) { h.scrollIntoView(); h.classList.add("flash-hl"); } }
    var after = parseInt(box.dataset.after || "0", 10);
    var every = parseInt(box.dataset.interval || "3000", 10);
    function poll() {
      if (document.hidden) return;
      fetch(box.dataset.poll + "?after=" + after, {headers: {"x-requested-with": "fetch"}, credentials: "same-origin"})
        .then(function (r) { return r.json(); }).then(function (d) {
          var near = box.scrollHeight - box.scrollTop - box.clientHeight < 120;
          d.messages.forEach(function (m) { add(m.html); after = Math.max(after, m.id); });
          if (d.messages.length && near) bottom();
          Object.keys(d.ticks).forEach(function (id) {
            var t = document.querySelector("#m" + id + " [data-tick]");
            if (t) { t.className = "tick tick-" + d.ticks[id]; t.textContent = d.ticks[id] === "sent" ? "✓" : "✓✓"; }
          });
          d.deleted.forEach(function (id) { var el = document.getElementById("m" + id); if (el && !el.classList.contains("deleted")) location.reload(); });
          var st = document.getElementById("peer-status"); if (st && d.status) st.textContent = d.status;
        }).catch(function () {});
    }
    setInterval(poll, every);
  }
  if (list && list.dataset.src) {
    setInterval(function () {
      if (document.hidden) return;
      fetch(list.dataset.src, {credentials: "same-origin"}).then(function (r) { return r.text(); })
        .then(function (html) { list.innerHTML = html; });
    }, 10000);
  }
  if (!form) return;
  var text = document.getElementById("msg-text"), file = document.getElementById("file-input");
  var chip = document.getElementById("file-chip"), replyTo = document.getElementById("reply-to");
  var replyBar = document.getElementById("reply-bar"), lastTyping = 0;
  function grow() { text.style.height = "auto"; text.style.height = Math.min(text.scrollHeight, 130) + "px"; }
  text.addEventListener("input", function () {
    grow();
    if (Date.now() - lastTyping > 3000) {
      lastTyping = Date.now();
      fetch(form.dataset.typing, {method: "POST", headers: {"X-CSRFToken": csrf}, credentials: "same-origin"});
    }
  });
  text.addEventListener("keydown", function (e) {
    if (e.key === "Enter" && !e.shiftKey && window.innerWidth > 860) { e.preventDefault(); form.requestSubmit(); }
  });
  file.addEventListener("change", function () {
    chip.hidden = !file.files.length; chip.textContent = file.files.length ? "📎 " + file.files[0].name : "";
  });
  function submit(extraBlob) {
    var fd = new FormData(form);
    if (extraBlob) fd.set("file", extraBlob, "voice-note.webm");
    if (!fd.get("text").trim() && !(fd.get("file") && fd.get("file").size)) return;
    fetch(form.action, {method: "POST", body: fd, headers: {"x-requested-with": "fetch"}, credentials: "same-origin"})
      .then(function (r) { return r.json(); }).then(function (d) {
        if (d.error) { alert(d.error); return; }
        add(d.html); bottom(); form.reset(); chip.hidden = true; replyTo.value = ""; replyBar.hidden = true; grow();
        var a = parseInt(box.dataset.after || "0", 10); box.dataset.after = Math.max(a, d.id);
      });
  }
  form.addEventListener("submit", function (e) { e.preventDefault(); submit(); });
  document.addEventListener("click", function (e) {
    var q = e.target.closest("[data-quick]");
    if (q) { text.value = q.dataset.quick; grow(); text.focus(); }
    var r = e.target.closest("[data-reply]");
    if (r) {
      var m = r.closest(".msg"); replyTo.value = m.dataset.id; replyBar.hidden = false;
      document.getElementById("reply-text").textContent = m.dataset.preview; text.focus();
    }
    if (e.target.closest("[data-cancel-reply]")) { replyTo.value = ""; replyBar.hidden = true; }
  });
  // Voice notes: click to start, click again to send.
  var vb = document.getElementById("voice-btn"), rec = null, chunks = [];
  if (vb && navigator.mediaDevices && window.MediaRecorder) {
    vb.addEventListener("click", function () {
      if (rec && rec.state === "recording") { rec.stop(); return; }
      navigator.mediaDevices.getUserMedia({audio: true}).then(function (stream) {
        chunks = []; rec = new MediaRecorder(stream);
        rec.ondataavailable = function (ev) { chunks.push(ev.data); };
        rec.onstop = function () {
          vb.classList.remove("rec"); stream.getTracks().forEach(function (t) { t.stop(); });
          submit(new Blob(chunks, {type: "audio/webm"}));
        };
        rec.start(); vb.classList.add("rec");
      }).catch(function () { alert("Microphone not available."); });
    });
  } else if (vb) { vb.hidden = true; }
})();
