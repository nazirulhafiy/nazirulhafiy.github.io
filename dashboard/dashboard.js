(function () {
  "use strict";

  var DATA_URL = "/dashboard/data.json";
  var metaEl = document.getElementById("dashboard-meta");
  var gridEl = document.getElementById("dashboard-grid");
  var MONTHS = [
    "Jan",
    "Feb",
    "Mar",
    "Apr",
    "May",
    "Jun",
    "Jul",
    "Aug",
    "Sep",
    "Oct",
    "Nov",
    "Dec",
  ];

  function formatNumber(value) {
    if (value === null || value === undefined || value === "") {
      return "—";
    }
    var n = Number(value);
    if (!isFinite(n)) {
      return "—";
    }
    return n.toLocaleString("en-MY");
  }

  function partsInMyt(iso) {
    var date = new Date(iso);
    if (isNaN(date.getTime())) {
      return null;
    }
    var parts = new Intl.DateTimeFormat("en-GB", {
      timeZone: "Asia/Kuching",
      year: "numeric",
      month: "numeric",
      day: "numeric",
      hour: "numeric",
      minute: "2-digit",
      hour12: true,
    }).formatToParts(date);
    var map = {};
    parts.forEach(function (part) {
      if (part.type !== "literal") {
        map[part.type] = part.value;
      }
    });
    return map;
  }

  function formatUpdatedStamp(iso) {
    var parts = partsInMyt(iso);
    if (!parts) {
      return null;
    }
    var hour = Number(parts.hour);
    var minute = parts.minute;
    var dayLabel =
      Number(parts.day) +
      " " +
      MONTHS[Number(parts.month) - 1] +
      " " +
      parts.year;
    var period = (parts.dayPeriod || "").toUpperCase();
    // D Mon YYYY, h:mm AM/PM — no MYT suffix on the page.
    return dayLabel + ", " + hour + ":" + minute + " " + period;
  }

  function buildMeta(data) {
    if (!data || data.status === "placeholder" || !data.generated_at) {
      return "Last updated: —";
    }
    var updated = formatUpdatedStamp(data.generated_at);
    if (!updated) {
      return "Last updated: —";
    }
    return "Last updated: " + updated + ".";
  }

  function sparkline(daily) {
    var width = 240;
    var height = 40;
    var pad = 2;
    var values = (daily || []).map(function (row) {
      var v = row && row.visits;
      return typeof v === "number" && isFinite(v) ? v : 0;
    });
    if (!values.length) {
      return (
        '<svg viewBox="0 0 ' +
        width +
        " " +
        height +
        '" role="img" aria-label="No trend data yet">' +
        '<line x1="' +
        pad +
        '" y1="' +
        height / 2 +
        '" x2="' +
        (width - pad) +
        '" y2="' +
        height / 2 +
        '" stroke="currentColor" stroke-opacity="0.25" stroke-width="1" /></svg>'
      );
    }
    var max = Math.max.apply(null, values.concat([1]));
    var step = values.length === 1 ? 0 : (width - pad * 2) / (values.length - 1);
    var points = values
      .map(function (v, i) {
        var x = pad + i * step;
        var y = height - pad - (v / max) * (height - pad * 2);
        return x.toFixed(1) + "," + y.toFixed(1);
      })
      .join(" ");
    return (
      '<svg viewBox="0 0 ' +
      width +
      " " +
      height +
      '" role="img" aria-label="30-day visit trend">' +
      '<polyline fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" points="' +
      points +
      '" /></svg>'
    );
  }

  function metric(label, value) {
    return (
      '<div class="dashboard-metric">' +
      "<dt>" +
      label +
      "</dt>" +
      "<dd>" +
      formatNumber(value) +
      "</dd>" +
      "</div>"
    );
  }

  function pathBlock(paths) {
    if (!paths || !paths.length) {
      return "";
    }
    var rows = paths
      .map(function (path) {
        var note = path.note ? " · " + path.note : "";
        return (
          '<div class="dashboard-path">' +
          '<p class="dashboard-path-name">' +
          escapeHtml(path.name || path.id || "path") +
          "</p>" +
          '<p class="dashboard-path-stats">' +
          formatNumber(path.yesterday) +
          " yday · " +
          formatNumber(path.last_7_days) +
          " 7d · " +
          formatNumber(path.last_30_days) +
          " 30d · " +
          formatNumber(path.total) +
          " total" +
          escapeHtml(note) +
          "</p>" +
          "</div>"
        );
      })
      .join("");
    return '<div class="dashboard-paths"><h3>Paths</h3>' + rows + "</div>";
  }

  function escapeHtml(value) {
    return String(value)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function card(site) {
    var note = site.note
      ? '<p class="dashboard-card-note">' + escapeHtml(site.note) + "</p>"
      : "";
    var href = site.url || "#";
    var name = site.name || site.id || "site";
    return (
      '<article class="dashboard-card" data-site="' +
      escapeHtml(site.id || "") +
      '">' +
      '<h2 class="dashboard-card-title">' +
      '<a href="' +
      escapeHtml(href) +
      '" rel="noopener noreferrer">' +
      escapeHtml(name) +
      "</a>" +
      "</h2>" +
      '<dl class="dashboard-metrics">' +
      metric("Yesterday", site.yesterday) +
      metric("7 days", site.last_7_days) +
      metric("30 days", site.last_30_days) +
      metric("Total", site.total) +
      "</dl>" +
      '<div class="dashboard-trend">' +
      '<p class="dashboard-trend-label">30-day trend</p>' +
      sparkline(site.daily_30) +
      "</div>" +
      note +
      pathBlock(site.paths) +
      "</article>"
    );
  }

  function render(data) {
    var sites = (data && data.sites) || [];
    metaEl.textContent = buildMeta(data);
    if (!sites.length) {
      gridEl.innerHTML =
        '<p class="dashboard-error">No sites in data.json yet.</p>';
      return;
    }
    gridEl.innerHTML = sites.map(card).join("");
  }

  function fail(message) {
    metaEl.textContent = "Could not load visit data.";
    gridEl.innerHTML =
      '<p class="dashboard-error">' + escapeHtml(message) + "</p>";
  }

  fetch(DATA_URL, { credentials: "same-origin", cache: "no-cache" })
    .then(function (response) {
      if (!response.ok) {
        throw new Error("HTTP " + response.status + " loading data.json");
      }
      return response.json();
    })
    .then(render)
    .catch(function (err) {
      fail(err && err.message ? err.message : "Failed to load data.json");
    });
})();
