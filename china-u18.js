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
  function localKickoff(value) {
    var d = new Date(String(value || ""));
    if (isNaN(d.getTime())) return "Kickoff TBC";
    return new Intl.DateTimeFormat("en-NG", {
      timeZone: "Africa/Lagos", weekday: "short", day: "numeric", month: "short",
      hour: "2-digit", minute: "2-digit"
    }).format(d) + " WAT";
  }
  function normalizedTeamName(value) {
    return String(value || "").toLowerCase().replace(/under[\s-]*18/g, "")
      .replace(/\bu[\s-]*18\b/g, "").replace(/\b18s?\b/g, "")
      .replace(/[^a-z0-9]+/g, " ").trim().replace(/\s+/g, " ");
  }
  function archiveTeamName(value) {
    var target = normalizedTeamName(value);
    return teamNames().find(function (name) {
      return normalizedTeamName(name) === target;
    }) || null;
  }
  function marketLine(market) {
    var specifier = String(market && market.specifier || "");
    var match = specifier.match(/(?:^|[|,;\s])total\s*=\s*([0-9]+(?:\.[0-9]+)?)/i);
    if (match) return Number(match[1]);
    var label = String(market && (market.name || market.desc || market.title) || "");
    match = label.match(/(?:over\s*\/?\s*under|total)[^0-9]{0,18}([0-9]+(?:\.[0-9]+)?)/i);
    return match ? Number(match[1]) : null;
  }
  function marketOpen(market) {
    var status = String(market && market.status != null ? market.status : "").trim().toLowerCase();
    return status === "" || status === "0" || status === "open" || status === "active";
  }
  function activeOutcome(market, side, line) {
    var outcomes = Array.isArray(market && market.outcomes) ? market.outcomes : [];
    return outcomes.find(function (outcome) {
      var label = String(outcome && (outcome.name || outcome.desc || outcome.title) || "");
      var odds = Number(outcome && outcome.odds);
      var active = outcome && outcome.active !== false && (outcome.isActive == null || outcome.isActive === true || Number(outcome.isActive) === 1);
      var statedLine = (label.match(/\\b(?:over|under)\\s+([0-9]+(?:\\.[0-9]+)?)/i) || [])[1];
      var lineMatch = line == null || statedLine == null || Math.abs(Number(statedLine) - line) < 1e-9;
      return active && Number.isFinite(odds) && odds > 1 && new RegExp("\\b" + side + "\\b", "i").test(label) && lineMatch;
    });
  }
  function marketsFor(event, id) {
    return (Array.isArray(event.markets) ? event.markets : []).filter(function (market) {
      return String(market.id || "") === String(id) && marketOpen(market);
    });
  }
  function totalLinesFor(event) {
    return marketsFor(event, "225").map(function (market) {
      var line = marketLine(market);
      var over = activeOutcome(market, "over", line);
      var under = activeOutcome(market, "under", line);
      if (!Number.isFinite(line) || !over || !under) return null;
      return {
        line: line, over: Number(over.odds), under: Number(under.odds),
        market: market
      };
    }).filter(Boolean).sort(function (a, b) {
      // The mainline usually has balanced prices; prefer it for the first display.
      return Math.abs(Math.log(a.over / a.under)) - Math.abs(Math.log(b.over / b.under));
    });
  }
  function ticketButton(event, market, pick, line, odds, label) {
    return '<button type="button" class="cu18-ticket-pick" data-ms-ticket-add' +
      ' data-ticket-sport="basketball"' +
      ' data-ticket-event="' + esc(event.event_id) + '"' +
      ' data-ticket-sportybet-event="' + esc(event.event_id) + '"' +
      ' data-ticket-market="' + esc(market) + '"' +
      ' data-ticket-pick="' + esc(pick) + '"' +
      ' data-ticket-line="' + (line == null ? "" : esc(line)) + '"' +
      ' data-ticket-market-id="' + (market === "winner" ? "219" : "225") + '"' +
      ' data-ticket-odds="' + esc(odds) + '"' +
      ' data-ticket-start="' + esc(event.start_time) + '"' +
      ' data-ticket-player1="' + esc(event.home) + '"' +
      ' data-ticket-player2="' + esc(event.away) + '"' +
      ' data-ticket-match="' + esc(event.home + " vs " + event.away) + '"' +
      ' data-ticket-model-qualified="false">' + esc(label) + '</button>';
  }
  function isNbaFixture(event) {
    var id = String(event && event.tournament_id || "").trim().toLowerCase();
    var name = String(event && event.tournament || "");
    return id === "sr:tournament:132" || /^nba(?:\b|\s|[-(])/i.test(name) || /national basketball association/i.test(name);
  }
  function renderLiveFixture(event, emphasizeU18) {
    var nbaFixture = isNbaFixture(event);
    var quotesActionable = event.feed_stale !== true;
    var winnerMarkets = marketsFor(event, "219");
    var winner = winnerMarkets.map(function (market) {
      var outcomes = Array.isArray(market.outcomes) ? market.outcomes : [];
      var home = outcomes.find(function (x) { return /\bhome\b/i.test(String(x.name || x.desc || "")) && x.active !== false && (x.isActive == null || x.isActive === true || Number(x.isActive) === 1) && Number(x.odds) > 1; });
      var away = outcomes.find(function (x) { return /\baway\b/i.test(String(x.name || x.desc || "")) && x.active !== false && (x.isActive == null || x.isActive === true || Number(x.isActive) === 1) && Number(x.odds) > 1; });
      return home && away ? { home: Number(home.odds), away: Number(away.odds) } : null;
    }).filter(Boolean)[0] || null;
    var lines = totalLinesFor(event);
    var t1 = archiveTeamName(event.home), t2 = archiveTeamName(event.away);
    var modelHtml = "";
    if (t1 && t2 && t1 !== t2) {
      var prediction = project(t1, t2, model.fullForms, model.ratings);
      var pick = prediction.p1 >= 0.5 ? t1 : t2;
      var chance = Math.max(prediction.p1, prediction.p2);
      var totalRead = "";
      if (lines.length) {
        var firstLine = lines[0];
        var pOver = clamp(1 - normalCdf((firstLine.line - prediction.total) / model.sigma), 0.01, 0.99);
        var pUnder = 1 - pOver;
        totalRead = ' · line ' + num(firstLine.line, 1) + ': Over ' + pct(pOver) + ' / Under ' + pct(pUnder);
      }
      modelHtml = '<div class="cu18-note" style="margin-top:10px"><strong>Historical baseline, not roster-current:</strong> ' +
        esc(pick) + ' ' + pct(chance) + ' · projected total ' + num(prediction.total, 1) + ' points' + esc(totalRead) +
        '. These are exploratory historical probabilities, not a current roster model or qualification signal.</div>';
    } else {
      modelHtml = '<p class="cu18-micro">No matching team sample in the 2026 archive; no model probability is invented for this fixture.</p>';
    }
    var marketHtml = "";
    if (winner) {
      marketHtml += '<div class="cu18-market-row"><span class="cu18-market-chip">' +
        (quotesActionable ? 'Market 219 · Winner incl. OT' : 'Market 219 · STALE prices · research only') + '</span>' +
        (quotesActionable
          ? ticketButton(event, "winner", "p1", null, winner.home, "Add home @ " + winner.home.toFixed(2)) +
            ticketButton(event, "winner", "p2", null, winner.away, "Add away @ " + winner.away.toFixed(2))
          : '<span class="cu18-market-chip">Home @ ' + winner.home.toFixed(2) + ' · Away @ ' + winner.away.toFixed(2) + ' · not bookable</span>') + '</div>';
    } else {
      marketHtml += '<div class="cu18-market-row"><span class="cu18-market-chip">Current market 219 winner prices unavailable</span></div>';
    }
    if (lines.length) {
      marketHtml += '<div class="cu18-market-row"><span class="cu18-market-chip">Market 225 · Full game incl. OT</span>' +
        lines.slice(0, 3).map(function (line) {
          if (nbaFixture || !quotesActionable) {
            return '<span class="cu18-market-chip">' + (quotesActionable ? '' : 'STALE · ') + 'Over ' + num(line.line, 1) + ' @ ' + line.over.toFixed(2) +
              ' · Under @ ' + line.under.toFixed(2) + (quotesActionable ? '' : ' · not bookable') + '</span>';
          }
          return ticketButton(event, "total", "over", line.line, line.over,
            "Over " + num(line.line, 1) + " @ " + line.over.toFixed(2)) +
            ticketButton(event, "total", "under", line.line, line.under,
            "Under " + num(line.line, 1) + " @ " + line.under.toFixed(2));
        }).join("") + '</div>';
      if (nbaFixture) {
        marketHtml += '<p class="cu18-micro">NBA totals are visible for research, but share-code generation remains locked until the independent NBA market-225 release gate passes. No NBA totals selection is offered to the shared ticket before that gate clears.</p>';
      } else if (!quotesActionable) {
        marketHtml += '<p class="cu18-micro">The last successful feed snapshot is stale. Prices are displayed for reference only; refresh/live revalidation is required before adding a selection.</p>';
      }
    } else {
      marketHtml += '<div class="cu18-market-row"><span class="cu18-market-chip">No open market 225 lines; regular-time market 18 is not substituted.</span></div>';
    }
    return '<article class="cu18-fixture"><div class="cu18-fixture-head"><div>' +
      '<span class="cu18-kicker">' + esc(event.tournament || "Basketball competition") + (emphasizeU18 ? " · U18 / youth" : "") + '</span>' +
      '<strong>' + esc(event.home + " vs " + event.away) + '</strong>' +
      '<small>' + esc(localKickoff(event.start_time)) + ' · exact SportyBet fixture ' + esc(event.event_id) + '</small></div>' +
      '<div class="cu18-live-price">' + (winner ? (quotesActionable ? 'Home ' : 'STALE · Home ') + winner.home.toFixed(2) + ' · Away ' + winner.away.toFixed(2) : "Winner prices unavailable") + '</div></div>' +
      marketHtml + modelHtml + '</article>';
  }
  async function fetchBasketballCatalogue() {
    var byId = new Map(), sourceErrors = [], page = 1, hasMore = true, stale = false, fetchedAt = "";
    while (page <= 3 && hasMore) {
      var url = "./api/sportybet-basketball?pageSize=100&timeline=168&pageNum=" + page + "&all=true&_t=" + Date.now();
      try {
        var response = await fetch(url, { cache: "no-store" });
        if (!response.ok) throw new Error("HTTP " + response.status);
        var payload = await response.json();
        if (payload.ok !== true || !Array.isArray(payload.events)) throw new Error(payload.error || "SportyBet basketball feed unavailable");
        stale = stale || payload.stale === true || (response.headers && typeof response.headers.get === "function" && response.headers.get("X-Match-Signal-Cache") === "STALE_FALLBACK");
        fetchedAt = payload.fetched_at || fetchedAt;
        if (Array.isArray(payload.source_errors) && payload.source_errors.length) sourceErrors.push.apply(sourceErrors, payload.source_errors);
        payload.events.forEach(function (rawEvent) {
          var event = stale ? Object.assign({}, rawEvent, { feed_stale: true }) : rawEvent;
          if (event && event.event_id && !byId.has(String(event.event_id))) byId.set(String(event.event_id), event);
          else if (event && event.event_id) {
            var existing = byId.get(String(event.event_id));
            var marketKey = new Set((existing.markets || []).map(function (m) { return String(m.id) + "|" + String(m.specifier || ""); }));
            (event.markets || []).forEach(function (m) {
              var key = String(m.id) + "|" + String(m.specifier || "");
              if (!marketKey.has(key)) { existing.markets.push(m); marketKey.add(key); }
            });
          }
        });
        hasMore = !stale && payload.catalogue_page_has_more === true;
      } catch (error) {
        sourceErrors.push(String(error && error.message || error));
        hasMore = false;
      }
      page += 1;
    }
    if (stale) {
      byId.forEach(function (event, id) { event.feed_stale = true; byId.set(id, event); });
    }
    return { events: Array.from(byId.values()), errors: Array.from(new Set(sourceErrors)), stale: stale, fetchedAt: fetchedAt };
  }
  async function renderUpcoming() {
    var box = $("upcomingFixtures");
    if (box.dataset.refreshing === "1") return;
    box.dataset.refreshing = "1";
    try {
      var payload = await fetchBasketballCatalogue();
      var now = Date.now();
      var upcoming = payload.events.filter(function (event) {
        var start = Date.parse(String(event.start_time || ""));
        var label = [event.home, event.away, event.tournament].join(" ").toLowerCase();
        return Number.isFinite(start) && start > now && !/live|started|finished|settled/.test(String(event.status || "")) && label.length > 0;
      }).sort(function (a, b) { return Date.parse(a.start_time) - Date.parse(b.start_time); });
      var youth = upcoming.filter(function (event) {
        var label = [event.home, event.away, event.tournament].join(" ").toLowerCase();
        return /u\s*18|under\s*-?\s*18|under18|\bu18\b|youth|junior/.test(label);
      });
      var relevant = youth.length ? youth : upcoming.slice(0, 8);
      var status = '<div class="cu18-feed-status"><strong>SportyBet catalogue:</strong> ' + upcoming.length +
        ' future basketball fixture(s) returned over the next 7 days; ' + youth.length +
        ' labelled U18/youth. ' + (youth.length ? "Youth fixtures are shown first." :
        "No future U18/youth fixture is currently listed; current basketball fixtures are shown below as a feed/market check, not as China U18 matches.") + '</div>';
      if (payload.stale) {
        status += '<p class="cu18-note"><strong>STALE FEED · research only.</strong> Last successful capture: ' + esc(localKickoff(payload.fetchedAt)) +
          '. Prices remain visible for reference but all ticket-add controls are disabled until a fresh feed is captured and the booking API revalidates the exact quote.</p>';
      }
      if (payload.errors.length) status += '<p class="cu18-note">Feed diagnostics: ' + esc(payload.errors.join(" · ")) + '</p>';
      if (!relevant.length) {
        box.innerHTML = status + '<p class="cu18-note"><strong>No upcoming basketball fixture could be confirmed from SportyBet right now.</strong> The 2026 China U18 tournament remains in the historical archive; the page retries automatically after the next refresh interval.</p>';
        return;
      }
      box.innerHTML = status + '<div class="cu18-fixture-list">' +
        relevant.map(function (event) {
          var label = [event.home, event.away, event.tournament].join(" ").toLowerCase();
          var isYouth = /u\s*18|under\s*-?\s*18|under18|\bu18\b|youth|junior/.test(label);
          return renderLiveFixture(event, isYouth);
        }).join("") + '</div>';
    } finally {
      box.dataset.refreshing = "0";
    }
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
      if (typeof window !== "undefined" && typeof window.setInterval === "function") {
        window.setInterval(function () { renderUpcoming().catch(function () {}); }, 60000);
      }
    } catch (error) {
      $("archiveContext").textContent = "Archive failed validation";
      $("archiveLoadError").hidden = false;
      $("archiveLoadError").textContent = "Could not load the research archive: " + String(error && error.message || error);
    }
  }
  document.addEventListener("DOMContentLoaded", init);
})();
