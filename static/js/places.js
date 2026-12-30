/* Map of useful places: Leaflet + OpenStreetMap tiles, filter chips, "nearest to me" and Google Maps directions. */
(function () {
  var el = document.getElementById("pl-map"), list = document.getElementById("pl-list");
  var data = JSON.parse(document.getElementById("pl-data").textContent || "[]");
  var first = document.querySelector(".pl-chip.on"), items = {}, markers = {}, kind = first ? first.dataset.kind : "";
  list.querySelectorAll(".pl-item").forEach(function (li) { items[li.dataset.id] = li; });
  var map = null;
  if (window.L && el) {
    map = L.map(el, {scrollWheelZoom: false}).setView([+el.dataset.lat, +el.dataset.lng], 14);
    L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
      maxZoom: 19, referrerPolicy: "strict-origin-when-cross-origin", attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>'}).addTo(map);
    map.on("focus", function () { map.scrollWheelZoom.enable(); });
    data.forEach(function (p) {
      var m = L.circleMarker([p.lat, p.lng], {radius: 9, weight: 3, color: "#fff", fillColor: p.colour, fillOpacity: 1});
      var esc = function (s) { var d = document.createElement("div"); d.textContent = s || ""; return d.innerHTML; };
      m.bindPopup('<div class="pl-pop"><b>' + esc(p.name) + '</b><small>' + esc(p.type) + (p.sector ? " · " + esc(p.sector) : "") +
        '</small>' + (p.hours || p.open24 ? '<small>' + (p.open24 ? "24/7" : esc(p.hours)) + '</small>' : "") +
        '<a href="' + p.go + '" target="_blank" rel="noopener">' + (document.documentElement.lang === "bn" ? "দিকনির্দেশনা" : "Directions") + '</a></div>');
      m.on("click", function () { mark(p.id, false); });
      markers[p.id] = m;
    });
  }
  function apply() {
    var shown = [];
    data.forEach(function (p) {
      var on = !kind || p.kind === kind;
      if (items[p.id]) items[p.id].hidden = !on;
      if (map) { if (on) { markers[p.id].addTo(map); shown.push([p.lat, p.lng]); } else markers[p.id].remove(); }
    });
    if (map && shown.length) map.fitBounds(shown, {padding: [30, 30], maxZoom: 16, animate: false});
    var url = new URL(location.href); if (kind) url.searchParams.set("kind", kind); else url.searchParams.delete("kind");
    history.replaceState(null, "", url);
  }
  function mark(id, pan) {
    list.querySelectorAll(".pl-item.on").forEach(function (x) { x.classList.remove("on"); });
    if (items[id]) { items[id].classList.add("on"); if (!pan) items[id].scrollIntoView({block: "nearest", behavior: "smooth"}); }
    if (map && pan && markers[id]) { map.setView(markers[id].getLatLng(), 17); markers[id].openPopup(); }
  }
  document.querySelectorAll(".pl-chip").forEach(function (b) {
    b.addEventListener("click", function () {
      document.querySelectorAll(".pl-chip").forEach(function (x) { x.classList.toggle("on", x === b); });
      kind = b.dataset.kind; apply();
    });
  });
  list.addEventListener("click", function (e) {
    var b = e.target.closest("[data-show]"); if (!b) return;
    mark(b.dataset.show, true);
    if (window.innerWidth < 860) el.scrollIntoView({behavior: "smooth"});
  });
  function km(a, b, c, d) {
    var r = Math.PI / 180, x = Math.sin((c - a) * r / 2), y = Math.sin((d - b) * r / 2);
    return 12742 * Math.asin(Math.sqrt(x * x + Math.cos(a * r) * Math.cos(c * r) * y * y));
  }
  var near = document.querySelector("[data-near]");
  if (near) near.addEventListener("click", function () {
    if (!navigator.geolocation) return;
    near.disabled = true;
    navigator.geolocation.getCurrentPosition(function (pos) {
      var me = [pos.coords.latitude, pos.coords.longitude];
      data.forEach(function (p) { p.km = km(me[0], me[1], p.lat, p.lng); });
      data.slice().sort(function (a, b) { return a.km - b.km; }).forEach(function (p) {
        var li = items[p.id]; if (!li) return;
        li.querySelector("[data-dist]").textContent = p.km < 1 ? Math.round(p.km * 1000) + " m" : p.km.toFixed(1) + " km";
        list.appendChild(li);
      });
      if (map) { L.circleMarker(me, {radius: 8, color: "#fff", weight: 3, fillColor: "#0B57D0", fillOpacity: 1}).addTo(map); map.setView(me, 15); }
      near.disabled = false;
    }, function () { near.disabled = false; alertBox(); }, {enableHighAccuracy: true, timeout: 10000});
  });
  function alertBox() {
    var p = document.createElement("p"); p.className = "banner tone-warn";
    p.textContent = document.documentElement.lang === "bn" ? "লোকেশন পাওয়া যায়নি। ব্রাউজারে লোকেশন চালু করুন।" : "Could not get your location. Allow location in your browser and try again.";
    list.parentNode.insertBefore(p, list.parentNode.firstChild); setTimeout(function () { p.remove(); }, 6000);
  }
  apply();
  if (location.hash && location.hash.length > 2) mark(location.hash.slice(2), true);
})();
