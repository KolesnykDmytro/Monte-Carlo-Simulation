
(function () {
  'use strict';

  const form = document.getElementById('sim-form');
  const runButton = document.getElementById('run-button');
  const simOut = document.getElementById('simulation-output');
  const resOut = document.getElementById('results-output');
  const expectancyEl = document.getElementById('expectancy-value');

  // Live Server (порты 55xx) отдаёт только статику, поэтому API берём у uvicorn на порту 8000
  const API_BASE = /^55\d\d$/.test(location.port) ? 'http://127.0.0.1:8000' : '';

  const COLORS = { pass: '#009e73', fail_daily: '#d55e00', fail_max: '#d55e00', timeout: '#5b6b82' };

  const DAILY_BASE = { start_of_day_balance: 'start_of_day', initial_balance: 'initial' };
  const SIZING = { fixed: 'fixed', percent: 'progressive' };

  const FIELD_OF = {
    win_rate: 'win-rate', avg_win_r: 'avg-win', avg_loss_r: 'avg-loss', trades_per_day: 'trades-per-day',
    n_trades_sample: 'sample-size', account_size: 'account-size', profit_target: 'profit-target',
    max_daily_loss: 'max-daily-loss', max_loss: 'max-loss', risk_per_trade: 'risk-per-trade',
    horizon_days: 'horizon', seed: 'seed',
  };

  function num(id) { return Number(document.getElementById(id).value); }
  function optNum(id) { const v = document.getElementById(id).value.trim(); return v === '' ? null : Number(v); }
  function radio(name) { return form.querySelector(`input[name="${name}"]:checked`).value; }
  function pct(x, digits = 1) { return (100 * x).toFixed(digits) + '%'; }
  function usd(x) { return Math.round(x).toLocaleString('en-US') + ' $'; }

  function collect() {
    return {
      win_rate_pct: num('win-rate'),
      avg_win_r: num('avg-win'),
      avg_loss_r: num('avg-loss'),
      trades_per_day: num('trades-per-day'),
      n_trades_sample: optNum('sample-size'),
      avg_trade_duration_min: optNum('avg-duration'),
      account_size: num('account-size'),
      profit_target_pct: num('profit-target'),
      max_daily_loss_pct: num('max-daily-loss'),
      daily_loss_base: DAILY_BASE[document.getElementById('daily-loss-base').value],
      max_loss_pct: num('max-loss'),
      max_loss_type: document.getElementById('max-loss-type').value,
      risk_per_trade_pct: num('risk-per-trade'),
      sizing: SIZING[radio('sizing')],
      model: document.getElementById('model').value,
      horizon_days: num('horizon'),
      seed: num('seed'),
      n_runs: Number(radio('runs')),
    };
  }
  function updateExpectancy() {
    const p = num('win-rate') / 100, w = num('avg-win'), l = num('avg-loss');
    if (!(p >= 0 && p <= 1 && w > 0 && l > 0)) { expectancyEl.textContent = '—'; return; }
    const e = p * w - (1 - p) * l;
    expectancyEl.textContent = (e >= 0 ? '+' : '') + e.toFixed(2) + 'R';
  }

  function clearErrors() {
    form.querySelectorAll('.field-error').forEach((p) => { p.textContent = ''; });
  }

  function showError(message) {
    simOut.className = 'empty-state'; simOut.innerHTML = '<strong>No runs yet</strong>';
    const name = Object.keys(FIELD_OF).find((k) => message.startsWith(k + ' '));
    const target = name && document.getElementById(FIELD_OF[name] + '-error');
    if (target) { target.textContent = message; target.closest('.field').scrollIntoView({ block: 'center' }); }
    else { resOut.className = 'empty-state'; resOut.innerHTML = ''; resOut.textContent = message; }
  }

  function wilson(k, n) {
    const z = 1.959964, z2 = z * z, p = k / n, d = 1 + z2 / n;
    const c = (p + z2 / (2 * n)) / d;
    const h = (z / d) * Math.sqrt(p * (1 - p) / n + z2 / (4 * n * n));
    return [Math.max(0, c - h), Math.min(1, c + h)];
  }

  function drawPaths(summary, req) {
    simOut.className = 'sim-chart';
    simOut.innerHTML = '<canvas aria-label="Equity paths"></canvas><p class="sim-legend"></p>';
    const canvas = simOut.querySelector('canvas');
    const w = simOut.clientWidth || 800, h = Math.round(w * 0.45), dpr = window.devicePixelRatio || 1;
    canvas.width = w * dpr; canvas.height = h * dpr;
    canvas.style.width = w + 'px'; canvas.style.height = h + 'px';
    const ctx = canvas.getContext('2d');
    ctx.scale(dpr, dpr);

    const start = req.account_size;
    const target = start * (1 + req.profit_target_pct / 100);
    const floor = start * (1 - req.max_loss_pct / 100);
    const paths = summary.sample_paths;
    const maxLen = Math.max(...paths.map((p) => p.length), 2);

    let lo = start, hi = target;
    paths.forEach((p) => p.forEach((v) => { lo = Math.min(lo, v); hi = Math.max(hi, v); }));
    const pad = (hi - lo) * 0.05;
    if (floor > lo - (hi - lo) * 0.5) lo = Math.min(lo, floor);  
    lo -= pad; hi += pad;

    const tpd = req.trades_per_day || 1;
    const maxDay = (maxLen - 1) / tpd;
    const X = (i) => 40 + ((i / tpd) / maxDay) * (w - 50);
    const Y = (v) => 10 + (1 - (v - lo) / (hi - lo)) * (h - 30);


    [[target, COLORS.pass, 'Target'], [start, '#2b3749', 'Start'], [floor, COLORS.fail_max, 'Max loss']].forEach(([v, c, t]) => {
      if (v < lo || v > hi) return;         
      ctx.strokeStyle = c; ctx.setLineDash([4, 4]); ctx.lineWidth = 1;
      ctx.beginPath(); ctx.moveTo(40, Y(v)); ctx.lineTo(w - 10, Y(v)); ctx.stroke();
      ctx.setLineDash([]); ctx.fillStyle = '#7d8ba1'; ctx.font = '11px system-ui, sans-serif';
      ctx.fillText(t, 44, Y(v) - 4);
    });

    paths.forEach((p, k) => {
      ctx.strokeStyle = COLORS[summary.sample_outcomes[k]] || '#a3afc0';
      ctx.globalAlpha = 0.25; ctx.lineWidth = 1;
      ctx.beginPath();
      p.forEach((v, i) => (i ? ctx.lineTo(X(i), Y(v)) : ctx.moveTo(X(i), Y(v))));
      ctx.stroke();
    });
    ctx.globalAlpha = 1;
    ctx.fillStyle = '#7d8ba1';
    ctx.fillText(`days → (0–${Math.round(maxDay)})`, w - 90, h - 6);
    simOut.querySelector('.sim-legend').textContent =
      `${paths.length} of ${summary.n_runs.toLocaleString('en-US')} runs shown · green — passed, orange — failed, grey — ran out of days`;
  }

  function showResults(s) {
    const n = s.n_runs, k = Math.round(s.p_pass * n), [ciLo, ciHi] = wilson(k, n);
    const q = s.final_balance_q;
    const rows = [
      ['Chance to pass', `${pct(s.p_pass)} <small>95% CI ${pct(ciLo)}–${pct(ciHi)}</small>`],
      ['Failed: daily loss', pct(s.p_fail_daily)],
      ['Failed: max loss', pct(s.p_fail_max)],
      ['Ran out of days', pct(s.p_timeout)],
      ['Median days to pass', s.median_days_to_pass == null ? '—' : String(s.median_days_to_pass)],
      ['Median max drawdown', pct(s.median_max_drawdown)],
      ['Final balance, median', usd(q.p50)],
      ['Final balance, 5–95%', `${usd(q.p5)} – ${usd(q.p95)}`],
      ['Expectancy per trade', (s.expectancy_r >= 0 ? '+' : '') + s.expectancy_r.toFixed(2) + 'R'],
      ['Break-even win rate', pct(s.breakeven_win_rate)],
    ];
    resOut.className = 'results-grid';
    resOut.innerHTML = rows.map(([t, v]) => `<div class="result"><span>${t}</span><strong>${v}</strong></div>`).join('');
  }

  async function onSubmit(event) {
    event.preventDefault();                 
    clearErrors();
    const req = collect();

    simOut.className = 'empty-state'; simOut.innerHTML = '<strong>Running…</strong>';
    resOut.className = 'empty-state'; resOut.innerHTML = '<strong>Running…</strong>';
    runButton.disabled = true;
    const label = runButton.lastChild;
    const oldText = label.textContent;
    label.textContent = ' Running…';
    try {
      const resp = await fetch(API_BASE + '/api/simulate', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(req),
      });
      const data = await resp.json().catch(() => null);
      if (data === null) {
        showError(`Server did not return JSON (HTTP ${resp.status}). Open the app at http://127.0.0.1:8000 or via Live Server on port 5500.`);
        return;
      }
      if (!resp.ok) {
        const msg = typeof data.detail === 'string' ? data.detail
          : (data.detail || []).map((d) => `${d.loc[d.loc.length - 1]}: ${d.msg}`).join('; ');
        showError(msg || `Server error ${resp.status}`);
        return;
      }
      drawPaths(data, req);
      showResults(data);
    } catch (err) {
      showError('No connection to the server. Start it in a terminal: uvicorn app:app --reload');
    } finally {
      runButton.disabled = false;
      label.textContent = oldText;
    }
  }

  form.addEventListener('submit', onSubmit);
  ['win-rate', 'avg-win', 'avg-loss'].forEach((id) => document.getElementById(id).addEventListener('input', updateExpectancy));
  updateExpectancy();
  runButton.disabled = false;    
})();