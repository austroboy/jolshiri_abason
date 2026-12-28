// Small helpers for menus, sidebar and confirmations. No framework needed.
(function () {
  document.addEventListener("click", function (e) {
    var btn = e.target.closest("[data-menu-btn]");
    document.querySelectorAll("[data-menu].open").forEach(function (m) {
      if (!btn || m !== btn.closest("[data-menu]")) m.classList.remove("open");
    });
    if (btn) { btn.closest("[data-menu]").classList.toggle("open"); return; }
    if (e.target.closest("[data-toggle=sidebar]")) { document.body.classList.toggle("side-open"); }
    var x = e.target.closest("[data-dismiss]");
    if (x) { x.parentElement.remove(); }
  });
  document.addEventListener("keydown", function (e) {
    if (e.key === "Escape") {
      document.querySelectorAll("[data-menu].open").forEach(function (m) { m.classList.remove("open"); });
      document.body.classList.remove("side-open");
    }
  });
  document.addEventListener("submit", function (e) {
    var msg = e.target.getAttribute("data-confirm");
    if (msg && !window.confirm(msg)) e.preventDefault();
  });
})();
// Re-render the checkout summary when another plan is chosen.
document.addEventListener("change", function (e) {
  if (e.target.matches("[data-autosubmit]")) {
    var f = e.target.form, u = new URL(window.location.href);
    var agree = f.querySelector("[name=agree]");
    if (agree && !agree.checked) {
      // Post without agreeing: the server redraws the page with the new total.
      var fd = new FormData(f);
      fetch(f.action || window.location.href, {method: "POST", body: fd, credentials: "same-origin"})
        .then(function (r) { return r.text(); })
        .then(function (html) {
          var doc = new DOMParser().parseFromString(html, "text/html");
          var s = doc.querySelector(".summary"), cur = document.querySelector(".summary");
          if (s && cur) { cur.querySelector(".sum").replaceWith(s.querySelector(".sum")); cur.querySelector("p.small").replaceWith(s.querySelector("p.small")); }
        });
    }
  }
});
// Share a listing link, and confirm-before-click buttons.
document.addEventListener("click", function (e) {
  var s = e.target.closest("[data-share]");
  if (s) {
    e.preventDefault();
    var url = s.getAttribute("data-share");
    if (navigator.share) { navigator.share({url: url}).catch(function () {}); }
    else if (navigator.clipboard) { navigator.clipboard.writeText(url); s.lastChild.textContent = " Link copied"; }
  }
  var c = e.target.closest("[data-confirm-click]");
  if (c && !window.confirm(c.getAttribute("data-confirm-click"))) e.preventDefault();
});
// Add another row to a table of inputs.
document.addEventListener("click", function (e) {
  var b = e.target.closest("[data-add-row]");
  if (!b) return;
  var body = document.getElementById(b.getAttribute("data-add-row"));
  var row = body.lastElementChild.cloneNode(true);
  row.querySelectorAll("input").forEach(function (i) { i.value = ""; });
  body.appendChild(row);
});
// Toggle a hidden panel by id.
document.addEventListener("click", function (e) {
  var b = e.target.closest("[data-open]");
  if (b) { var el = document.getElementById(b.getAttribute("data-open")); if (el) el.hidden = !el.hidden; }
});

/* Landing finder: one form, three destinations. */
document.querySelectorAll("[data-finder]").forEach(function (f) {
  f.querySelectorAll(".finder-tabs button").forEach(function (b, i) {
    b.addEventListener("click", function () {
      f.querySelectorAll(".finder-tabs button").forEach(function (x) { x.classList.toggle("is-on", x === b); });
      f.action = b.dataset.go;
      f.querySelectorAll("[data-only=property]").forEach(function (el) {
        el.hidden = i !== 0;
        el.querySelectorAll("select").forEach(function (s) { s.disabled = i !== 0; });
      });
    });
  });
});
