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

  function generatedAt(data) {
    return (data && (data.generatedAt || data.generated_at)) || "";
  }

  function buildMeta(data) {
    var iso = generatedAt(data);
    if (!iso) {
      return "Last updated: —";
    }
    var updated = formatUpdatedStamp(iso);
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

  function statsRow(label, visits, views) {
    return (
      "<tr>" +
      '<th scope="row">' +
      escapeHtml(label) +
      "</th>" +
      '<td class="dashboard-stat-num">' +
      formatNumber(visits) +
      "</td>" +
      '<td class="dashboard-stat-num">' +
      formatNumber(views) +
      "</td>" +
      "</tr>"
    );
  }

  function statsTable(site) {
    var last7 =
      site.last7 !== undefined ? site.last7 : site.last_7_days;
    var last30 =
      site.last30 !== undefined ? site.last30 : site.last_30_days;
    var views = viewsBlock(site);
    return (
      '<table class="dashboard-stats">' +
      "<colgroup>" +
      '<col class="dashboard-stats-period">' +
      '<col class="dashboard-stats-num">' +
      '<col class="dashboard-stats-num">' +
      "</colgroup>" +
      "<thead>" +
      "<tr>" +
      '<th scope="col"><span class="visually-hidden">Period</span></th>' +
      '<th scope="col">Visits</th>' +
      '<th scope="col">Views</th>' +
      "</tr>" +
      "</thead>" +
      "<tbody>" +
      statsRow("Yesterday", site.yesterday, views.yesterday) +
      statsRow("Last 7 days", last7, views.last7) +
      statsRow("Last 30 days", last30, views.last30) +
      statsRow("All time", site.total, views.total) +
      "</tbody>" +
      "</table>"
    );
  }

  function escapeHtml(value) {
    return String(value)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function mytYmd(date) {
    var parts = new Intl.DateTimeFormat("en-CA", {
      timeZone: "Asia/Kuching",
      year: "numeric",
      month: "2-digit",
      day: "2-digit",
    }).formatToParts(date);
    var map = {};
    parts.forEach(function (part) {
      if (part.type !== "literal") {
        map[part.type] = part.value;
      }
    });
    return map.year + "-" + map.month + "-" + map.day;
  }

  function addMytDays(ymd, delta) {
    // Interpret ymd as a MYT calendar day, shift by delta days, return ymd.
    var noonUtc = new Date(ymd + "T04:00:00Z"); // noon MYT ≈ 04:00Z
    noonUtc.setUTCDate(noonUtc.getUTCDate() + delta);
    return mytYmd(noonUtc);
  }

  function seriesFromRows(rows, siteId, endYmd, length) {
    var byDate = {};
    (rows || []).forEach(function (row) {
      if (!row || row.site !== siteId) {
        return;
      }
      byDate[row.date] = Number(row.visits) || 0;
    });
    var out = [];
    var i;
    for (i = length - 1; i >= 0; i -= 1) {
      var day = addMytDays(endYmd, -i);
      out.push({ date: day, visits: byDate[day] || 0 });
    }
    return out;
  }

  function trendEndDate(data) {
    // Prefer yesterday relative to generatedAt; fall back to opening through.
    var iso = generatedAt(data);
    if (iso) {
      var today = mytYmd(new Date(iso));
      return addMytDays(today, -1);
    }
    return data.openingBalanceThrough || "2026-12-02";
  }

  function siteId(site) {
    return site.site || site.id || "";
  }

  function viewsBlock(site) {
    return (site && site.views) || {};
  }

  function card(site, data) {
    // Opening-balance notes stay in data.json / docs — never render on the page.
    var href = site.url || "#";
    var name = site.name || siteId(site) || "site";
    var id = siteId(site);
    var daily =
      site.daily_30 ||
      seriesFromRows(data.rows, id, trendEndDate(data), 30);
    return (
      '<article class="dashboard-card" data-site="' +
      escapeHtml(id) +
      '">' +
      '<h2 class="dashboard-card-title">' +
      '<a href="' +
      escapeHtml(href) +
      '" target="_blank" rel="noopener noreferrer">' +
      escapeHtml(name) +
      '<span class="visually-hidden"> (opens in a new tab)</span>' +
      "</a>" +
      "</h2>" +
      statsTable(site) +
      '<div class="dashboard-trend">' +
      '<p class="dashboard-trend-label">30-day trend</p>' +
      sparkline(daily) +
      "</div>" +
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
    gridEl.innerHTML = sites
      .map(function (site) {
        return card(site, data);
      })
      .join("");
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
