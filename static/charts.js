/* Small canvas charts - no CDN, no dependency. Offline by design. */
(function () {
  "use strict";

  var registry = {};

  function inr(v, decimals) {
    if (v === null || v === undefined || isNaN(v)) return "";
    var neg = v < 0;
    var q = Math.abs(v).toFixed(decimals === undefined ? 0 : decimals);
    var parts = q.split(".");
    var whole = parts[0], tail = parts[1];
    if (whole.length > 3) {
      var last3 = whole.slice(-3), head = whole.slice(0, -3), groups = [];
      while (head.length > 2) { groups.unshift(head.slice(-2)); head = head.slice(0, -2); }
      if (head) groups.unshift(head);
      whole = groups.join(",") + "," + last3;
    }
    return (neg ? "-" : "") + whole + (tail ? "." + tail : "");
  }

  function setup(canvas) {
    if (!canvas) return null;
    if (!canvas.dataset.cssHeight) {
      canvas.dataset.cssHeight = String(parseInt(canvas.getAttribute("height"), 10) || 190);
    }
    var h = parseInt(canvas.dataset.cssHeight, 10);
    var dpr = window.devicePixelRatio || 1;
    var rect = canvas.getBoundingClientRect();
    var w = Math.max(260, Math.round(rect.width || canvas.parentNode.clientWidth || 520));
    canvas.width = Math.round(w * dpr);
    canvas.height = Math.round(h * dpr);
    canvas.style.height = h + "px";
    canvas.style.width = "100%";
    var ctx = canvas.getContext("2d");
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    return { ctx: ctx, w: w, h: h };
  }

  function niceMax(v) {
    if (!v || v <= 0) return 1;
    var pow = Math.pow(10, Math.floor(Math.log(v) / Math.LN10));
    var n = v / pow;
    var step = n <= 1 ? 1 : n <= 2 ? 2 : n <= 5 ? 5 : 10;
    return step * pow;
  }

  function drawBars(id, data, opts) {
    opts = opts || {};
    var canvas = document.getElementById(id);
    var s = setup(canvas);
    if (!s) return;
    registry[id] = { type: "bars", data: data, opts: opts };
    var ctx = s.ctx, w = s.w, h = s.h;
    var labels = (data && data.labels) || [];
    var values = ((data && data.values) || []).map(function (v) { return Number(v) || 0; });
    ctx.clearRect(0, 0, w, h);
    if (!values.length) return;

    var padL = 56, padR = 10, padT = 14, padB = 28;
    var plotW = w - padL - padR, plotH = h - padT - padB;
    var max = niceMax(Math.max.apply(null, values));
    var money = !!opts.money;

    ctx.font = "10px 'Segoe UI', sans-serif";
    ctx.strokeStyle = "#e5eef2";
    ctx.lineWidth = 1;
    for (var i = 0; i <= 4; i++) {
      var y = padT + plotH - (plotH * i / 4);
      ctx.beginPath(); ctx.moveTo(padL, y); ctx.lineTo(w - padR, y); ctx.stroke();
      var raw = max * i / 4;
      var label = money ? inr(raw) : (raw >= 1000 ? inr(raw) : String(Math.round(raw * 10) / 10));
      ctx.fillStyle = "#67818c";
      ctx.textAlign = "right"; ctx.textBaseline = "middle";
      ctx.fillText(label, padL - 6, y);
    }

    var slot = plotW / values.length;
    var barW = Math.max(4, Math.min(46, slot * 0.62));
    var drawEvery = Math.max(1, Math.ceil((ctx.measureText("00-00").width + 8) / slot));
    for (var j = 0; j < values.length; j++) {
      var x = padL + slot * j + (slot - barW) / 2;
      var bh = max ? (values[j] / max) * plotH : 0;
      var yTop = padT + plotH - bh;
      var grad = ctx.createLinearGradient(0, yTop, 0, padT + plotH);
      grad.addColorStop(0, "#2f8fa8");
      grad.addColorStop(1, "#0f5c4a");
      ctx.fillStyle = grad;
      ctx.beginPath();
      var r = Math.min(4, barW / 2);
      ctx.moveTo(x, padT + plotH);
      ctx.lineTo(x, yTop + r);
      ctx.quadraticCurveTo(x, yTop, x + r, yTop);
      ctx.lineTo(x + barW - r, yTop);
      ctx.quadraticCurveTo(x + barW, yTop, x + barW, yTop + r);
      ctx.lineTo(x + barW, padT + plotH);
      ctx.closePath();
      ctx.fill();

      ctx.fillStyle = "#4d6a75";
      ctx.textAlign = "center";
      ctx.textBaseline = "top";
      if (j % drawEvery === 0) ctx.fillText(labels[j] || "", x + barW / 2, h - padB + 7);
    }
  }

  function drawHBars(id, data, opts) {
    opts = opts || {};
    var canvas = document.getElementById(id);
    if (!canvas) return;
    var labels = (data && data.labels) || [];
    var values = ((data && data.values) || []).map(function (v) { return Number(v) || 0; });
    if (!labels.length) return;
    canvas.dataset.cssHeight = String(Math.max(130, labels.length * 30 + 14));
    var s = setup(canvas);
    if (!s) return;
    registry[id] = { type: "hbars", data: data, opts: opts };
    var ctx = s.ctx, w = s.w, h = s.h;
    ctx.clearRect(0, 0, w, h);
    var padL = Math.min(160, Math.round(w * 0.34)), padR = 84, padT = 8, rowH = 30;
    var max = niceMax(Math.max.apply(null, values));
    ctx.font = "11px 'Segoe UI', sans-serif";
    for (var i = 0; i < labels.length; i++) {
      var y = padT + i * rowH + 4;
      ctx.fillStyle = "#3b5865";
      ctx.textAlign = "left"; ctx.textBaseline = "middle";
      var text = String(labels[i]);
      while (ctx.measureText(text).width > padL - 14 && text.length > 4) text = text.slice(0, -2) + "…";
      ctx.fillText(text, 4, y + 7);
      var barMax = w - padL - padR;
      var bw = max ? Math.max(2, (values[i] / max) * barMax) : 2;
      ctx.fillStyle = "#e9f1f4";
      ctx.fillRect(padL, y, barMax, 14);
      var g = ctx.createLinearGradient(padL, 0, padL + barMax, 0);
      g.addColorStop(0, "#0f5c4a"); g.addColorStop(1, "#43b39a");
      ctx.fillStyle = g;
      ctx.fillRect(padL, y, bw, 14);
      ctx.fillStyle = "#10232b";
      ctx.textAlign = "right";
      ctx.fillText(opts.money ? "Rs. " + inr(values[i]) : inr(values[i], 0), w - 4, y + 7);
    }
  }

  var pending = null;
  window.addEventListener("resize", function () {
    if (pending) clearTimeout(pending);
    pending = setTimeout(function () {
      Object.keys(registry).forEach(function (id) {
        var item = registry[id];
        if (item.type === "bars") drawBars(id, item.data, item.opts);
        else drawHBars(id, item.data, item.opts);
      });
    }, 180);
  });

  window.drawBars = drawBars;
  window.drawHBars = drawHBars;
  window.ewInr = inr;
})();
