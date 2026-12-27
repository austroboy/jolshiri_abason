// Date picking on the calendar and a live price quote.
(function () {
  var box = document.getElementById("book-box"); if (!box) return;
  var ci = box.querySelector("[name=check_in]"), co = box.querySelector("[name=check_out]");
  var g = box.querySelector("[name=guests]"), out = document.getElementById("quote"), btn = document.getElementById("reserve-btn");
  function money(v) { var n = Math.round(parseFloat(v)); return "৳ " + n.toLocaleString("en-IN"); }
  function mark() {
    document.querySelectorAll(".day").forEach(function (d) {
      var v = d.dataset.day; d.classList.toggle("sel", v === ci.value || v === co.value);
      d.classList.toggle("in", ci.value && co.value && v > ci.value && v < co.value);
    });
  }
  function q() {
    mark();
    if (!ci.value || !co.value) { out.hidden = true; if (btn) btn.disabled = true; return; }
    fetch(box.dataset.quote + "?check_in=" + ci.value + "&check_out=" + co.value + "&guests=" + (g.value || 1))
      .then(function (r) { return r.json(); }).then(function (d) {
        out.hidden = false;
        if (d.error) { out.innerHTML = '<p class="err">' + d.error + "</p>"; if (btn) btn.disabled = true; return; }
        var h = '<div class="row-between"><span>' + money(d.avg) + " × " + d.nights + " nights</span><span>" + money(d.nightly_total) + "</span></div>";
        if (parseFloat(d.discount) > 0) h += '<div class="row-between ok"><span>Discount ' + parseFloat(d.discount_pct) + '%</span><span>−' + money(d.discount) + "</span></div>";
        if (parseFloat(d.cleaning_fee) > 0) h += '<div class="row-between"><span>Cleaning fee</span><span>' + money(d.cleaning_fee) + "</span></div>";
        if (parseFloat(d.extra_guest_total) > 0) h += '<div class="row-between"><span>Extra guests</span><span>' + money(d.extra_guest_total) + "</span></div>";
        h += '<div class="row-between tot"><span>Stay total</span><span>' + money(d.stay_total) + "</span></div>";
        if (parseFloat(d.deposit) > 0) h += '<div class="row-between"><span>Refundable deposit</span><span>' + money(d.deposit) + '</span></div><div class="row-between tot"><span>Pay now</span><span>' + money(d.pay_now) + "</span></div>";
        out.innerHTML = h; if (btn) btn.disabled = false;
      });
  }
  [ci, co, g].forEach(function (el) { el.addEventListener("change", q); });
  document.addEventListener("click", function (e) {
    var d = e.target.closest(".day"); if (!d || d.disabled) return;
    var v = d.dataset.day;
    if (!ci.value || (ci.value && co.value) || v <= ci.value) { ci.value = v; co.value = ""; } else { co.value = v; }
    q();
  });
  q();
})();
