(function () {
  "use strict";

  var DATA_URL = "/dashboard/data.json";
  var statusEl = document.getElementById("dashboard-status");
  var updatedEl = document.getElementById("dashboard-updated");
  var gridEl = document.getElementById("dashboard-grid");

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

  function formatUpdated(iso) {
    if (!iso) {
      return "Last updated —";
    }
    var date = new Date(iso);
    if (isNaN(date.getTime())) {
      return "Last updated —";
    }
    var formatted = new Intl.DateTimeFormat("en-GB", {
      timeZone: "Asia/Kuching",
      year: "numeric",
      month: "short",
      day: "numeric",
      hour: "numeric",
      minute: "2-digit",
      hour12: true,
    }).format(date);
    return "Last updated " + formatted + " MYT";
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
        (height / 2) +
        '" x2="' +
        (width - pad) +
        '" y2="' +
        (height / 2) +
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

  function metric(label, value, extraHtml) {
    return (
      '<div class="dashboard-metric' +
      (label === "Total" ? " dashboard-metric-total" : "") +
      '">' +
      "<dt>" +
      label +
      "</dt>" +
      "<dd>" +
      formatNumber(value) +
      (extraHtml || "") +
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
    var since =
      site.total_since != null
        ? '<span class="dashboard-total-since">since <span class="dashboard-total-since-date">' +
          escapeHtml(site.total_since) +
          "</span></span>"
        : "";
    var note = site.note
      ? '<p class="dashboard-card-note">' + escapeHtml(site.note) + "</p>"
      : "";
    var href = site.url || "#";
    return (
      '<article class="dashboard-card" data-site="' +
      escapeHtml(site.id || "") +
      '">' +
      '<div class="dashboard-card-header">' +
      '<h2 class="dashboard-card-title">' +
      escapeHtml(site.name || site.id || "site") +
      "</h2>" +
      '<a class="section-index-link dashboard-card-link" href="' +
      escapeHtml(href) +
      '" rel="noopener noreferrer">Open</a>' +
      "</div>" +
      '<dl class="dashboard-metrics">' +
      metric("Yesterday", site.yesterday) +
      metric("7 days", site.last_7_days) +
      metric("30 days", site.last_30_days) +
      metric("Total", site.total, since) +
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
    if (!sites.length) {
      gridEl.innerHTML =
        '<p class="dashboard-error">No sites in data.json yet.</p>';
      statusEl.textContent = "No site data.";
      return;
    }

    if (data.status === "placeholder") {
      statusEl.textContent =
        "Placeholder data — waiting for the first Cloudflare refresh.";
    } else {
      statusEl.textContent = "Unique visits (approximate).";
    }

    updatedEl.hidden = false;
    updatedEl.textContent = formatUpdated(data.generated_at);
    gridEl.innerHTML = sites.map(card).join("");
  }

  function fail(message) {
    statusEl.textContent = "Could not load visit data.";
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
