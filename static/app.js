/* UI behaviour: confirmations, live trip preview, live bill totals, small conveniences. */
(function () {
  "use strict";
  var NE = "NOT ENTERED";

  /* ------------------------------------------------ destructive confirmations */
  document.addEventListener("submit", function (event) {
    var form = event.target;
    if (!(form instanceof HTMLFormElement)) return;

    if (form.dataset.typed) {
      var hidden = form.querySelector('input[name="confirm_text"]');
      var want = form.dataset.typed.toUpperCase();
      if (hidden && hidden.value.trim().toUpperCase() === want) return; // already confirmed
      event.preventDefault();
      var typed = window.prompt('Yeh action permanent hai. Confirm karne ke liye "' + want + '" type karein:');
      if (typed && typed.trim().toUpperCase() === want) {
        if (hidden) hidden.value = typed.trim().toUpperCase();
        if (form.requestSubmit) form.requestSubmit();
        else form.submit();
      }
      return;
    }

    if (form.dataset.confirm) {
      if (!window.confirm(form.dataset.confirm)) event.preventDefault();
    }
  });

  /* mobile sidebar: close after choosing a link */
  document.querySelectorAll(".nav a").forEach(function (a) {
    a.addEventListener("click", function () { document.body.classList.remove("nav-open"); });
  });

  /* ------------------------------------------------ helpers */
  function val(form, name) {
    var el = form.querySelector('[name="' + name + '"]');
    return el ? el.value : "";
  }
  function n(v) {
    if (v === "" || v === null || v === undefined) return null;
    var x = Number(String(v).replace(/,/g, ""));
    return isNaN(x) ? null : x;
  }
  function rs(v, dec) {
    if (v === null || v === undefined || isNaN(v)) return NE;
    return "Rs. " + window.ewInr(v, dec === undefined ? 0 : dec);
  }
  function setText(id, text) {
    var el = document.getElementById(id);
    if (el) el.textContent = text;
  }

  /* ------------------------------------------------ vehicle body cft -> cum */
  var cft = document.querySelector('input[name="body_cft"]');
  var cum = document.querySelector('input[name="body_cum"]');
  if (cft && cum) {
    cft.addEventListener("input", function () {
      var v = n(cft.value);
      if (v !== null && cum.value === "") cum.value = (v / 35.3147).toFixed(2);
    });
  }

  /* ------------------------------------------------ trip live preview */
  var tripForm = document.querySelector("form[data-trip-form]");
  if (tripForm) {
    var timer = null;
    var fields = ["vehicle_id", "measured_cum", "estimated_cum", "approved_cum", "rejected_cum",
                  "load_time", "depart_time", "arrive_time", "unload_time", "one_way_km"];
    var refresh = function () {
      var params = new URLSearchParams();
      fields.forEach(function (f) {
        var v = val(tripForm, f);
        if (v !== "") params.set(f, v);
      });
      fetch(tripForm.dataset.previewUrl + "?" + params.toString(), { headers: { "Accept": "application/json" } })
        .then(function (r) { return r.json(); })
        .then(function (d) {
          setText("pvCum", d.payable_cum === null ? NE : window.ewInr(d.payable_cum, 2) + " cum");
          var t = d.times || {};
          function mins(key) {
            var m = t[key];
            if (m === null || m === undefined) return NE;
            return Math.round(m) + " min";
          }
          setText("pvLoad", mins("loading_min"));
          setText("pvLoaded", mins("loaded_travel_min"));
          setText("pvUnload", mins("unloading_min"));
          setText("pvEmpty", mins("empty_return_min"));
          setText("pvCycle", mins("cycle_min"));
        })
        .catch(function () { /* offline-safe: preview is a convenience only */ });
    };
    var schedule = function () {
      if (timer) clearTimeout(timer);
      timer = setTimeout(refresh, 220);
    };
    fields.forEach(function (f) {
      var el = tripForm.querySelector('[name="' + f + '"]');
      if (el) { el.addEventListener("input", schedule); el.addEventListener("change", schedule); }
    });
    refresh();
  }

  /* ------------------------------------------------ bill live totals */
  var billForm = document.querySelector("form[data-bill-form]");
  if (billForm) {
    var paint = function () {
      var cum = n(val(billForm, "approved_cum"));
      var rate = n(val(billForm, "rate"));
      if (rate === null) rate = n(billForm.dataset.rate);
      var mode = val(billForm, "gst_mode") || billForm.dataset.gstMode || "none";
      var gstPct = n(val(billForm, "gst_rate"));
      if (gstPct === null) gstPct = n(billForm.dataset.gstRate) || 0;
      var tdsPct = n(val(billForm, "tds_rate"));
      if (tdsPct === null) tdsPct = n(billForm.dataset.tdsRate) || 0;
      var diesel = n(val(billForm, "diesel_deduction")) || 0;
      var other = n(val(billForm, "other_deduction")) || 0;

      if (cum === null || rate === null) {
        setText("bvGross", NE); setText("bvGst", NE); setText("bvTds", NE);
        setText("bvDed", NE); setText("bvNet", NE);
        return;
      }
      var gross = cum * rate;
      var g = gstPct / 100, t = tdsPct / 100;
      var taxable, gst, total;
      if (mode === "exclusive") { taxable = gross; gst = gross * g; total = gross + gst; }
      else if (mode === "inclusive") { taxable = g ? gross / (1 + g) : gross; gst = gross - taxable; total = gross; }
      else { taxable = gross; gst = 0; total = gross; }
      var tds = taxable * t;
      var net = total - diesel - other - tds;
      setText("bvGross", rs(gross));
      setText("bvGst", rs(gst) + " (" + gstPct + "%)");
      setText("bvTds", "− " + rs(tds) + " (" + tdsPct + "%)");
      setText("bvDed", "− " + rs(diesel + other));
      setText("bvNet", rs(net));
    };
    ["approved_cum", "rate", "gst_mode", "gst_rate", "tds_rate", "diesel_deduction", "other_deduction"]
      .forEach(function (f) {
        var el = billForm.querySelector('[name="' + f + '"]');
        if (el) { el.addEventListener("input", paint); el.addEventListener("change", paint); }
      });
    paint();
  }
})();
