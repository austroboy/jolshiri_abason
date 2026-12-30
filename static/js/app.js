// Small helpers for menus, sidebar and confirmations. No framework needed.
(function () {
  document.addEventListener("click", function (e) {
    var btn = e.target.closest("[data-menu-btn]");
    document.querySelectorAll("[data-menu].open").forEach(function (m) {
      if (!btn || m !== btn.closest("[data-menu]")) m.classList.remove("open");
    });
    if (btn) { btn.closest("[data-menu]").classList.toggle("open"); return; }
    if (e.target.closest("[data-toggle=sidebar]")) { document.body.classList.toggle("side-open"); }
    var gm = e.target.closest("[data-toggle=guestnav]");
    if (gm) { var on = document.body.classList.toggle("guest-open"); gm.setAttribute("aria-expanded", on ? "true" : "false"); }
    else if (document.body.classList.contains("guest-open") && !e.target.closest(".guest-nav")) { document.body.classList.remove("guest-open"); }
    var x = e.target.closest("[data-dismiss]");
    if (x) { x.parentElement.remove(); }
  });
  document.addEventListener("keydown", function (e) {
    if (e.key === "Escape") {
      document.querySelectorAll("[data-menu].open").forEach(function (m) { m.classList.remove("open"); });
      document.body.classList.remove("side-open");
      document.body.classList.remove("guest-open");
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
      var pu = f.querySelector('input[name=purpose]');
      if (pu) { pu.value = b.dataset.purpose || ""; pu.disabled = !b.dataset.purpose; }
      f.querySelectorAll("[data-only=property]").forEach(function (el) {
        var on = !!b.dataset.purpose;
        el.hidden = !on;
        el.querySelectorAll("select").forEach(function (s) { s.disabled = !on; });
      });
    });
  });
});

/* Calculators: home-loan EMI and land area. */
(function () {
  var fmt = function (n) { return "৳ " + Math.round(n).toLocaleString("en-IN"); };
  document.querySelectorAll("[data-emi]").forEach(function (box) {
    function calc() {
      var get = function (k, d) { var el = box.querySelector('[data-k="' + k + '"]'); return el ? parseFloat(el.value) || 0 : d; };
      var price = box.dataset.free !== undefined ? get("price", 0) : parseFloat(box.dataset.price) || 0;
      var loan = price * (1 - get("down", 30) / 100), r = get("rate", 9) / 1200, n = get("years", 20) * 12;
      var emi = n ? (r ? loan * r * Math.pow(1 + r, n) / (Math.pow(1 + r, n) - 1) : loan / n) : 0;
      box.querySelector('[data-out="emi"]').textContent = loan > 0 ? fmt(emi) : "—";
      var l = box.querySelector('[data-out="loan"]'); if (l) l.textContent = loan > 0 ? "Loan " + fmt(loan) : "";
      var t = box.querySelector('[data-out="total"]'); if (t) t.textContent = loan > 0 ? "Total paid " + fmt(emi * n) : "";
    }
    box.addEventListener("input", calc); calc();
  });
  document.querySelectorAll("[data-area]").forEach(function (box) {
    var SQFT = {katha: 720, sqft: 1, decimal: 435.6, bigha: 14400, sqm: 10.7639, acre: 43560};
    var inputs = box.querySelectorAll("[data-u]");
    function from(src) {
      var v = parseFloat(src.value); if (isNaN(v)) return;
      var sq = v * SQFT[src.dataset.u];
      inputs.forEach(function (i) { if (i !== src) { var x = sq / SQFT[i.dataset.u]; i.value = x >= 100 ? x.toFixed(0) : x.toFixed(x < 1 ? 4 : 2).replace(/\.?0+$/, ""); } });
    }
    inputs.forEach(function (i) { i.addEventListener("input", function () { from(i); }); });
    from(box.querySelector('[data-u="katha"]'));
  });
})();

/* Home: sector explorer (map, chips and the detail card stay in step). */
(function () {
  var box = document.querySelector("[data-se]"); if (!box) return;
  var data = JSON.parse(document.getElementById("se-data").textContent || "[]");
  var card = box.querySelector(".se-card"), base = box.querySelector('[data-href="property"]').getAttribute("href").split("?")[0];
  function show(i) {
    var s = data[i]; if (!s) return;
    box.querySelectorAll(".se-sec, .se-chips button").forEach(function (el) { el.classList.toggle("on", +el.dataset.i === i); });
    ["name", "sale", "rent", "stays", "tenders"].forEach(function (k) { card.querySelector('[data-f="' + k + '"]').textContent = s[k === "name" ? "name" : k]; });
    var from = card.querySelector('[data-f="from"]'); from.hidden = !s.price;
    card.querySelector('[data-f="price"]').textContent = "৳ " + s.price;
    card.querySelector('[data-href="property"]').href = base + "?sector=" + s.pk;
    card.querySelector('[data-href="rent"]').href = base + "?purpose=rent&sector=" + s.pk;
  }
  box.querySelectorAll(".se-sec").forEach(function (el) {
    el.addEventListener("mouseenter", function () { show(+el.dataset.i); });
    el.addEventListener("focus", function () { show(+el.dataset.i); });
  });
  box.querySelectorAll(".se-chips button").forEach(function (b) { b.addEventListener("click", function () { show(+b.dataset.i); }); });
})();
