/* China U18 archive and independent research model.
   Tournament results are fixed historical data. Predictions are exploratory only;
   this module does not create bookmaker prices or qualification status. */
(function () {
  "use strict";
  var $ = function (id) { return document.getElementById(id); };
  var PRIOR_PPG = 78;
  var PRIOR_GAMES = 3;
  var ELO_K = 18;
  var LINE_GRID = [150.5, 160.5, 170.5, 180.5, 190.5];
  var archive = null;
  var model = null;

  function esc(v) {
    return String(v == null ? "" : v).replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  }
  function n(v) { return Number.isFinite(Number(v)) ? Number(v) : null; }
  function pct(v) { return v == null || !Number.isFinite(v) ? "—" : (v * 100).toFixed(1) + "%"; }
  function num(v, dp) { return v == null || !Number.isFinite(v) ? "—" : Number(v).toFixed(dp == null ? 1 : dp); }
  function dateLabel(v) {
    var d = new Date(String(v || "") + "T12:00:00Z");
    return isNaN(d.getTime()) ? String(v || "—") : d.toLocaleDateString("en-GB", { day: "2-digit", month: "short", year: "numeric", timeZone: "UTC" });
  }
  function logistic(z) { return 1 / (1 + Math.exp(-z)); }
  function clamp(v, lo, hi) { return Math.max(lo, Math.min(hi, v)); }
  function normalCdf(z) {
    var sign = z < 0 ? -1 : 1;
    var x = Math.abs(z) / Math.sqrt(2);
    var t = 1 / (1 + 0.3275911 * x);
    var erf = 1 - (((((1.061405429 * t - 1.453152027) * t) + 1.421413741) * t - 0.284496736) * t + 0.254829592) * t * Math.exp(-x * x);
    return 0.5 * (1 + sign * erf);
  }
  function blankForm() { return { n: 0, pf: 0, pa: 0, w: 0, l: 0 }; }
  function getForm(forms, team) { return forms.get(team) || blankForm(); }
  function adjusted(form, which) {
    var sum = which === "pf" ? form.pf : form.pa;
    return (sum + PRIOR_PPG * PRIOR_GAMES) / (form.n + PRIOR_GAMES);
  }
  function eloExpected(r1, r2) { return 1 / (1 + Math.pow(10, (r2 - r1) / 400)); }
  function project(team1, team2, forms, ratings) {
    var f1 = getForm(forms, team1);
    var f2 = getForm(forms, team2);
    var r1 = Number.isFinite(ratings[team1]) ? ratings[team1] : 1500;
    var r2 = Number.isFinite(ratings[team2]) ? ratings[team2] : 1500;
    var points1 = (adjusted(f1, "pf") + adjusted(f2, "pa")) / 2;
    var points2 = (adjusted(f2, "pf") + adjusted(f1, "pa")) / 2;
    var margin = points1 - points2;
    var eloP1 = eloExpected(r1, r2);
    var marginP1 = logistic(margin / 13.5);
    var p1 = clamp(0.45 * eloP1 + 0.55 * marginP1, 0.03, 0.97);
    return {
      team1: team1, team2: team2,
      points1: points1, points2: points2, total: points1 + points2,
      margin: margin, p1: p1, p2: 1 - p1,
      rating1: r1, rating2: r2,
      sample1: f1.n, sample2: f2.n
    };
  }
  function updateElo(ratings, team1, team2, score1, score2) {
    var r1 = Number.isFinite(ratings[team1]) ? ratings[team1] : 1500;
    var r2 = Number.isFinite(ratings[team2]) ? ratings[team2] : 1500;
    var expected = eloExpected(r1, r2);
    var result = score1 > score2 ? 1 : score1 < score2 ? 0 : 0.5;
    var margin = Math.abs(score1 - score2);
    var marginFactor = clamp(Math.log(margin + 1) / Math.log(10), 0.7, 1.5);
    var delta = ELO_K * marginFactor * (result - expected);
    ratings[team1] = r1 + delta;
    ratings[team2] = r2 - delta;
  }
  function record(forms, team, scored, allowed) {
    var f = getForm(forms, team);
    f.n += 1;
    f.pf += scored;
    f.pa += allowed;
    if (scored > allowed) f.w += 1;
    else if (scored < allowed) f.l += 1;
    forms.set(team, f);
  }
  function processTournament(matches) {
    var forms = new Map();
    var ratings = Object.create(null);
    var predictions = [];
    var dates = Array.from(new Set(matches.map(function (m) { return m.date; }))).sort();
    dates.forEach(function (day) {
      var games = matches.filter(function (m) { return m.date === day; });
      var dayPredictions = [];
      // Every game on one date is forecast from prior dates only; same-day
      // results cannot leak into another fixture's forecast.
      games.forEach(function (m) {
        var p = project(m.team1, m.team2, forms, ratings);
        var actualTotal = m.score1 + m.score2;
        var actualMargin = m.score1 - m.score2;
        var predictedWinner = p.p1 >= 0.5 ? m.team1 : m.team2;
        var actualWinner = m.score1 >= m.score2 ? m.team1 : m.team2;
        var result = Object.assign({}, m, {
          forecast: p,
          actualTotal: actualTotal,
          actualMargin: actualMargin,
          predictedWinner: predictedWinner,
          actualWinner: actualWinner,
          winnerCorrect: predictedWinner === actualWinner,
          totalError: p.total - actualTotal,
          marginError: p.margin - actualMargin
        });
        predictions.push(result);
        dayPredictions.push(result);
      });
      // Update history and Elo only after the full day's predictions were made.
      games.forEach(function (m) {
        updateElo(ratings, m.team1, m.team2, m.score1, m.score2);
        record(forms, m.team1, m.score1, m.score2);
        record(forms, m.team2, m.score2, m.score1);
      });
    });
    var winnerCorrect = predictions.filter(function (p) { return p.winnerCorrect; }).length;
    var totalAbs = predictions.reduce(function (s, p) { return s + Math.abs(p.totalError); }, 0);
    var totalSq = predictions.reduce(function (s, p) { return s + p.totalError * p.totalError; }, 0);
    var marginAbs = predictions.reduce(function (s, p) { return s + Math.abs(p.marginError); }, 0);
    var byLine = LINE_GRID.map(function (line) {
      var nPicks = 0, correct = 0, actualOvers = 0, actualUnders = 0;
      predictions.forEach(function (p) {
        var gap = p.forecast.total - line;
        var pick = gap >= 3 ? "Over" : gap <= -3 ? "Under" : null;
        if (!pick) return;
        nPicks += 1;
        var actual = p.actualTotal > line ? "Over" : "Under";
        if (actual === "Over") actualOvers += 1; else actualUnders += 1;
        if (pick === actual) correct += 1;
      });
      var baselineHitRate = nPicks ? Math.max(actualOvers, actualUnders) / nPicks : null;
      return { line: line, n: nPicks, correct: correct, hitRate: nPicks ? correct / nPicks : null, baselineHitRate: baselineHitRate };
    });
    return {
      predictions: predictions,
      forms: forms,
      ratings: ratings,
      winnerAccuracy: predictions.length ? winnerCorrect / predictions.length : null,
      winnerCorrect: winnerCorrect,
      games: predictions.length,
      totalMae: predictions.length ? totalAbs / predictions.length : null,
      totalRmse: predictions.length ? Math.sqrt(totalSq / predictions.length) : null,
      marginMae: predictions.length ? marginAbs / predictions.length : null,
      sigma: Math.max(17, predictions.length ? Math.sqrt(totalSq / predictions.length) : 17),
      byLine: byLine
    };
  }
  function finalStats(matches) {
    var forms = new Map();
    matches.forEach(function (m) {
      record(forms, m.team1, m.score1, m.score2);
      record(forms, m.team2, m.score2, m.score1);
    });
    return forms;
  }
  function teamNames() {
    return Array.from(new Set(archive.matches.reduce(function (a, m) { a.push(m.team1, m.team2); return a; }, []))).sort(function (a, b) { return a.localeCompare(b); });
  }
  function teamStatRow(name, form) {
    var played = form.n || 0;
    var winRate = played ? form.w / played : 0;
    return {
      name: name, played: played, w: form.w, l: form.l, winRate: winRate,
      ppg: played ? form.pf / played : null,
      oppg: played ? form.pa / played : null,
      margin: played ? (form.pf - form.pa) / played : null,
      total: played ? (form.pf + form.pa) / played : null
    };
  }
  function allTeamStats() {
    return teamNames().map(function (name) { return teamStatRow(name, getForm(model.fullForms, name)); }).sort(function (a, b) {
      return b.winRate - a.winRate || b.margin - a.margin || b.ppg - a.ppg;
    });
  }
  function winnerText(f) { return f.p1 >= 0.5 ? f.team1 : f.team2; }
  function safeId(team) { return "cu18-" + team.toLowerCase().replace(/[^a-z0-9]+/g, "-"); }
  function renderSummary() {
    var china = teamStatRow("China U18", getForm(model.fullForms, "China U18"));
    var avgTotal = archive.matches.reduce(function (s, m) { return s + m.score1 + m.score2; }, 0) / archive.matches.length;
    $("archiveGames").textContent = String(archive.matches.length);
    $("archiveRecord").textContent = china.w + "–" + china.l;
    $("archivePpg").textContent = num(china.ppg, 1) + " / " + num(china.oppg, 1);
    $("archiveTotal").textContent = num(avgTotal, 1);
    $("backtestWinner").textContent = pct(model.winnerAccuracy);
    $("backtestGames").textContent = model.winnerCorrect + " / " + model.games + " correctly called";
    $("backtestTotalMae").textContent = num(model.totalMae, 1) + " pts";
    $("backtestMarginMae").textContent = num(model.marginMae, 1) + " pts";
    $("sigmaValue").textContent = num(model.sigma, 1) + " pts";
    $("archiveContext").textContent = archive.competition + " · " + dateLabel(archive.event_start) + " – " + dateLabel(archive.event_end) + " · completed";
    $("archiveUpdate").textContent = "Archive checked " + dateLabel(archive.archive_checked_at);
  }
  function renderTeamStats() {
    var rows = allTeamStats();
    $("teamStats").innerHTML = '<div class="cu18-table-wrap"><table class="cu18-table"><thead><tr><th>Team</th><th>W–L</th><th>Win %</th><th>PPG</th><th>Opp. PPG</th><th>Margin</th><th>Avg total</th></tr></thead><tbody>' +
      rows.map(function (r) {
        return '<tr><td>' + esc(r.name) + '</td><td>' + r.w + '–' + r.l + '</td><td>' + pct(r.winRate) + '</td><td>' + num(r.ppg, 1) + '</td><td>' + num(r.oppg, 1) + '</td><td class="' + (r.margin >= 0 ? "cu18-pos" : "cu18-neg") + '">' + (r.margin > 0 ? "+" : "") + num(r.margin, 1) + '</td><td>' + num(r.total, 1) + '</td></tr>';
      }).join("") + '</tbody></table></div>';
  }
  function renderSyntheticLines() {
    $("syntheticLines").innerHTML = '<div class="cu18-table-wrap"><table class="cu18-table"><thead><tr><th>Test line</th><th>Forecasts with ≥3 pt gap</th><th>Correct</th><th>Model hit rate</th><th>Constant-side baseline</th></tr></thead><tbody>' +
      model.byLine.map(function (r) {
        return '<tr><td>' + num(r.line, 1) + '</td><td>' + r.n + '</td><td>' + (r.n ? r.correct : "—") + '</td><td>' + pct(r.hitRate) + '</td><td>' + pct(r.baselineHitRate) + '</td></tr>';
      }).join("") + '</tbody></table></div><p class="cu18-micro">The baseline always chooses the more common actual side within the same eligible set. These are synthetic test lines, not historical sportsbook prices or proof of a betting edge.</p>';
  }
  function setTeamOptions() {
    var names = teamNames();
    ["team1Select", "team2Select", "h2hTeam1", "h2hTeam2", "teamFilter"].forEach(function (id) {
      var el = $(id);
      if (!el) return;
      var isFilter = id === "teamFilter";
      var options = names.map(function (name) { return '<option value="' + esc(name) + '">' + esc(name) + '</option>'; }).join("");
      el.innerHTML = (isFilter ? '<option value="">All teams</option>' : "") + options;
    });
    $("team1Select").value = "China U18";
    $("team2Select").value = "Australia U18";
    $("h2hTeam1").value = "China U18";
    $("h2hTeam2").value = "Australia U18";
  }
  function renderH2H() {
    var team1 = $("h2hTeam1").value, team2 = $("h2hTeam2").value;
    var rows = archive.matches.filter(function (m) {
      return (m.team1 === team1 && m.team2 === team2) || (m.team1 === team2 && m.team2 === team1);
    });
    if (team1 === team2) {
      $("h2hBox").innerHTML = '<p class="cu18-note">Choose two different teams to inspect their head-to-head record.</p>';
      return;
    }
    if (!rows.length) {
      $("h2hBox").innerHTML = '<p class="cu18-note">No direct meeting between ' + esc(team1) + ' and ' + esc(team2) + ' is recorded in this 2026 tournament archive. No H2H result has been inferred.</p>';
      return;
    }
    $("h2hBox").innerHTML = '<div class="cu18-h2h-list">' + rows.map(function (m) {
      var win = m.score1 === m.score2 ? "Level" : m.score1 > m.score2 ? m.team1 : m.team2;
      return '<article class="cu18-h2h-row"><div><strong>' + esc(dateLabel(m.date)) + '</strong><span>' + esc(m.stage) + '</span></div><div class="cu18-h2h-score"><b>' + esc(m.team1) + ' ' + m.score1 + '</b><span>–</span><b>' + esc(m.score2) + ' ' + esc(m.team2) + '</b></div><span class="cu18-h2h-winner">' + esc(win) + ' won</span></article>';
    }).join("") + '</div>';
  }
  function renderForecast() {
    var team1 = $("team1Select").value, team2 = $("team2Select").value;
    var line = $("modelLine").value === "" ? null : n($("modelLine").value);
    if (team1 === team2) {
      $("forecastResult").innerHTML = '<p class="cu18-note">Select two different teams.</p>';
      return;
    }
    var f = project(team1, team2, model.fullForms, model.ratings);
    var team1Win = f.p1 >= 0.5;
    var winner = team1Win ? team1 : team2;
    var winnerP = team1Win ? f.p1 : f.p2;
    var score = (f.points1).toFixed(1) + " – " + (f.points2).toFixed(1);
    var ouHtml = '<div class="cu18-ou-empty">Enter the total line quoted for the exact match to evaluate an Over/Under lean. No sportsbook price is fetched or assumed here.</div>';
    if (line != null && line > 0 && Number.isFinite(line)) {
      var pOver = clamp(1 - normalCdf((line - f.total) / model.sigma), 0.01, 0.99);
      var pUnder = 1 - pOver;
      var gap = f.total - line;
      var lean = gap >= 3 ? "OVER lean" : gap <= -3 ? "UNDER lean" : "NO CLEAR LEAN";
      var leanClass = gap >= 3 ? "cu18-pos" : gap <= -3 ? "cu18-neg" : "";
      ouHtml = '<div class="cu18-ou-result"><div><span>Supplied total line</span><strong>' + num(line, 1) + '</strong></div><div><span>Over probability</span><strong>' + pct(pOver) + '</strong></div><div><span>Under probability</span><strong>' + pct(pUnder) + '</strong></div><div class="cu18-ou-lean ' + leanClass + '"><span>Model read</span><strong>' + lean + '</strong><small>Projection gap: ' + (gap > 0 ? "+" : "") + num(gap, 1) + ' points</small></div></div>';
    }
    $("forecastResult").innerHTML =
      '<div class="cu18-forecast-head"><div><span class="cu18-kicker">ESTIMATED WINNER</span><h3>' + esc(winner) + '</h3><p>' + pct(winnerP) + ' model win probability · ' + esc(team1) + ' ' + pct(f.p1) + ' / ' + esc(team2) + ' ' + pct(f.p2) + '</p></div><div class="cu18-scoreline"><span>Projected score</span><strong>' + score + '</strong><small>Projected combined total: ' + num(f.total, 1) + '</small></div></div>' +
      '<div class="cu18-prob-track"><span style="width:' + (f.p1 * 100).toFixed(1) + '%"></span></div><div class="cu18-prob-labels"><span>' + esc(team1) + ' ' + pct(f.p1) + '</span><span>' + esc(team2) + ' ' + pct(f.p2) + '</span></div>' +
      ouHtml +
      '<p class="cu18-micro">Baseline: completed tournament averages plus Elo ratings; samples are small and the tournament roster is historical. Forecast is exploratory, not a live-feed or qualified bet. The current opponent must be checked for roster changes and fixture context.</p>';
  }
  function renderResults() {
    var team = $("teamFilter").value;
    var term = $("gameSearch").value.trim().toLowerCase();
    var rows = model.predictions.filter(function (m) {
      var teamPass = !team || m.team1 === team || m.team2 === team;
      var hay = [m.date, m.stage, m.team1, m.team2].join(" ").toLowerCase();
      return teamPass && (!term || hay.indexOf(term) !== -1);
    }).slice().reverse();
    $("resultCount").textContent = rows.length + " match" + (rows.length === 1 ? "" : "es");
    $("historyResults").innerHTML = rows.length ? '<div class="cu18-table-wrap"><table class="cu18-table"><thead><tr><th>Date</th><th>Stage</th><th>Match</th><th>Final</th><th>Pre-game model pick</th><th>Win probability</th><th>Projected total</th><th>Actual total</th><th>Total error</th></tr></thead><tbody>' +
      rows.map(function (m) {
        var p = m.forecast;
        var correct = m.winnerCorrect ? "cu18-pos" : "cu18-neg";
        return '<tr><td>' + esc(dateLabel(m.date)) + '</td><td>' + esc(m.stage) + '</td><td><strong>' + esc(m.team1) + '</strong><span class="cu18-vs">vs</span><strong>' + esc(m.team2) + '</strong></td><td><strong>' + m.score1 + ' – ' + m.score2 + '</strong></td><td><span class="' + correct + '">' + esc(m.predictedWinner) + '</span></td><td>' + pct(Math.max(p.p1, p.p2)) + '</td><td>' + num(p.total, 1) + '</td><td>' + m.actualTotal + '</td><td class="' + (m.totalError >= 0 ? "cu18-pos" : "cu18-neg") + '">' + (m.totalError > 0 ? "+" : "") + num(m.totalError, 1) + '</td></tr>';
      }).join("") + '</tbody></table></div>' : '<p class="cu18-note">No matches match these filters.</p>';
  }
  function isChinaU18Fixture(row) {
    var names = [row.team1, row.team2, row.home, row.away, row.player_1, row.player_2].filter(Boolean).join(" ");
    var league = [row.league, row.competition, row.tournament].filter(Boolean).join(" ");
    return /china[\s_-]*u[\s_-]*18|中国u18/i.test(names) || /fiba u18 asia cup/i.test(league);
  }
  function renderUpcomingRow(row) {
    var t1 = row.team1 || row.home || row.player_1 || "Team 1";
    var t2 = row.team2 || row.away || row.player_2 || "Team 2";
    var f = project(t1, t2, model.fullForms, model.ratings);
    var line = row.markets && row.markets.over_under ? n(row.markets.over_under.line) : n(row.total_line);
    var ou = line != null ? "Line " + num(line, 1) + " · model total " + num(f.total, 1) : "No verified total line available";
    return '<article class="cu18-upcoming-row"><div><span class="cu18-kicker">' + esc(row.league || row.competition || "Published system feed") + '</span><strong>' + esc(t1) + ' vs ' + esc(t2) + '</strong><small>' + esc(row.start_time || row.date || "Kickoff time not supplied") + '</small></div><div><b>' + esc(winnerText(f)) + '</b><span>' + pct(Math.max(f.p1, f.p2)) + ' · ' + esc(ou) + '</span></div></article>';
  }
  async function renderUpcoming() {
    var box = $("upcomingFixtures");
    var paths = ["./data/predictions.json", "./data/pdl_predictions.json"];
    var payloads = await Promise.all(paths.map(async function (path) {
      try {
        var response = await fetch(path + "?v=" + Date.now(), { cache: "no-store" });
        if (!response.ok) return [];
        var value = await response.json();
        return Array.isArray(value) ? value : [];
      } catch (e) { return []; }
    }));
    var now = Date.now();
    var upcoming = payloads.reduce(function (all, rows) { return all.concat(rows); }, []).filter(function (row) {
      var start = Date.parse(row.start_time || row.date || "");
      return Number.isFinite(start) && start > now && isChinaU18Fixture(row);
    });
    if (!upcoming.length) {
      box.innerHTML = '<p class="cu18-note"><strong>No verified upcoming China U18 fixture is currently present in Match Signal’s published prediction feed.</strong> The archive and manual matchup predictor are available now; automatic fixture predictions will require a new fixture to enter the published feed. This page does not manufacture future matches or bookmaker lines.</p>';
      return;
    }
    box.innerHTML = '<div class="cu18-upcoming-list">' + upcoming.map(renderUpcomingRow).join("") + '</div>';
  }
  function renderSources() {
    $("sources").innerHTML = archive.sources.map(function (s) {
      return '<li><a href="' + esc(s.url) + '" target="_blank" rel="noopener noreferrer">' + esc(s.label) + '</a><span>' + esc(s.coverage) + '</span></li>';
    }).join("");
  }
  async function init() {
    try {
      var response = await fetch("./data/china_u18_history.json?v=" + Date.now(), { cache: "no-store" });
      if (!response.ok) throw new Error("History file returned HTTP " + response.status);
      archive = await response.json();
      if (!archive || !Array.isArray(archive.matches) || archive.matches.length !== archive.match_count) throw new Error("The archived match count did not pass validation.");
      archive.matches.forEach(function (m) {
        if (!m.date || !m.team1 || !m.team2 || !Number.isFinite(Number(m.score1)) || !Number.isFinite(Number(m.score2))) throw new Error("A match row is missing a valid date, team or score.");
      });
      archive.matches.sort(function (a, b) { return a.date.localeCompare(b.date) || a.id.localeCompare(b.id); });
      model = processTournament(archive.matches);
      model.fullForms = finalStats(archive.matches);
      // Calculate final Elo ratings in the published match chronology for hypothetical matchups.
      model.ratings = Object.create(null);
      archive.matches.forEach(function (m) { updateElo(model.ratings, m.team1, m.team2, m.score1, m.score2); });
      renderSummary();
      setTeamOptions();
      renderTeamStats();
      renderSyntheticLines();
      renderH2H();
      renderForecast();
      renderResults();
      renderSources();
      $("team1Select").addEventListener("change", renderForecast);
      $("team2Select").addEventListener("change", renderForecast);
      $("modelLine").addEventListener("input", renderForecast);
      $("h2hTeam1").addEventListener("change", renderH2H);
      $("h2hTeam2").addEventListener("change", renderH2H);
      $("teamFilter").addEventListener("change", renderResults);
      $("gameSearch").addEventListener("input", renderResults);
      $("forecastButton").addEventListener("click", renderForecast);
      await renderUpcoming();
    } catch (error) {
      $("archiveContext").textContent = "Archive failed validation";
      $("archiveLoadError").hidden = false;
      $("archiveLoadError").textContent = "Could not load the research archive: " + String(error && error.message || error);
    }
  }
  document.addEventListener("DOMContentLoaded", init);
})();
