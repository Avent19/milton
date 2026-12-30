/* Milton's trade charts (Results page). Click a trade row: its own small file /data/trades/trade_<id>.json is fetched
   (only then), and drawn with TradingView Lightweight Charts (bundled locally, never loaded from another website).
   Times are shown in Central Time (CT). Text from the data file is inserted as plain text, never as HTML. */
(function () {
  var panel = document.getElementById('tchart');
  var LC = window.LightweightCharts;
  if (!panel || !LC) return;
  var box = document.getElementById('tchart-box'), head = document.getElementById('tchart-head');
  var note = document.getElementById('tchart-note'), chart = null, current = null, wanted = null;
  var C = { bg: '#0b0e14', grid: '#151b25', line: '#1f2633', text: '#94a3b8', up: '#22c55e', down: '#ef4444',
            amber: '#f59e0b', white: '#e5e7eb' };
  var MONO = 'ui-monospace,"SF Mono","JetBrains Mono","Cascadia Mono",Menlo,Consolas,monospace';

  function ny(t, withDate) {
    var o = { timeZone: 'America/Chicago', hour: '2-digit', minute: '2-digit', hour12: false };
    if (withDate) { o.month = 'short'; o.day = 'numeric'; }
    return new Date(t * 1000).toLocaleString('en-US', o);
  }
  function epoch(s) { return s ? Math.floor(Date.parse(s.replace(' ', 'T') + 'Z') / 1000) : null; }
  function usd(x) { return x == null ? '-' : '$' + Number(x).toFixed(2); }
  function signed(x, d, suffix) { return x == null ? '-' : (x >= 0 ? '+' : '') + Number(x).toFixed(d) + (suffix || ''); }
  function dur(s) { s = Math.max(0, s); var h = Math.floor(s / 3600), m = Math.floor((s % 3600) / 60);
    return h ? h + 'h ' + (m < 10 ? '0' : '') + m + 'm' : m + 'm'; }
  function snap(candles, t) {           // the candle the event happened in (the last one that had started by then)
    var best = candles[0].t;
    for (var i = 0; i < candles.length; i++) { if (candles[i].t <= t) best = candles[i].t; else break; }
    return best;
  }
  function item(label, value, cls) {
    var d = document.createElement('div'), s = document.createElement('span'), b = document.createElement('b');
    s.textContent = label; b.textContent = value; if (cls) b.className = cls;
    d.appendChild(s); d.appendChild(b); return d;
  }

  function render(d) {
    if (chart) { chart.remove(); chart = null; }
    var candles = d.candles || [];
    if (!candles.length) { note.textContent = 'No candles in this file.'; return; }
    var tIn = epoch(d.entry.time), tOut = d.exit ? epoch(d.exit.time) : candles[candles.length - 1].t;
    var pnlCls = d.pnl.usd >= 0 ? 'pos-c' : 'neg-c';
    head.textContent = '';
    var title = document.createElement('div'); title.className = 'tc-title';
    var sym = document.createElement('b'); sym.textContent = d.symbol;
    var meta = document.createElement('span');
    meta.textContent = ' ' + d.timeframe + ' bars · ' + (d.signal.plan || '') + ' exit plan · ' +
      (d.status === 'open' ? 'still open' : (d.exit.reason || 'closed')) + ' · ' + (d.signal.mode || '') + ' trade';
    title.appendChild(sym); title.appendChild(meta); head.appendChild(title);
    var grid = document.createElement('div'); grid.className = 'tc-grid';
    grid.appendChild(item('Entry', usd(d.entry.price) + ' · ' + ny(tIn, true) + ' CT'));
    grid.appendChild(item('Exit', d.exit ? usd(d.exit.price) + ' · ' + ny(tOut, true) + ' CT' : 'open'));
    grid.appendChild(item('Stop loss', usd(d.stop)));
    grid.appendChild(item('Target', usd(d.target)));
    grid.appendChild(item('Held', dur(tOut - tIn)));
    grid.appendChild(item('Size', usd(d.size.stake_usd) + ' · ' + Number(d.size.shares).toFixed(4) + ' sh'));
    grid.appendChild(item(d.pnl.kind === 'realized' ? 'P&L (after costs)' : 'P&L so far',
                          signed(d.pnl.usd, 2, '') .replace(/^([+-])/, '$1$') + ' · ' + signed(d.pnl.pct, 2, '%'), pnlCls));
    head.appendChild(grid);
    document.getElementById('tchart-delay').textContent = 'Delayed up to 15 min · Data as of ' +
      ny(candles[candles.length - 1].t, false) + ' CT';
    note.textContent = 'The website updates every 15 minutes while Milton trades, so this chart can be up to 15 minutes behind. ' +
      'Candles: the same ' + d.timeframe + ' bars Milton used, from ' + d.window.minutes_before_entry +
      ' min before the entry' + (d.exit ? ' to ' + d.window.minutes_after_exit + ' min after the exit.' : ' to the latest bar.') +
      ' Times: Central (CT).' + (d.entry.confirmed_by ? ' Entry price confirmed by ' + d.entry.confirmed_by + '.' : '');

    chart = LC.createChart(box, {
      autoSize: true,
      layout: { background: { type: 'solid', color: C.bg }, textColor: C.text, fontFamily: MONO, fontSize: 11 },
      grid: { vertLines: { color: C.grid }, horzLines: { color: C.grid } },
      rightPriceScale: { borderColor: C.line }, crosshair: { mode: LC.CrosshairMode.Normal },
      timeScale: { borderColor: C.line, timeVisible: true, secondsVisible: false,
                   tickMarkFormatter: function (t) { return ny(t, false); } },
      localization: { timeFormatter: function (t) { return ny(t, true); }, priceFormatter: function (p) { return '$' + p.toFixed(2); } }
    });
    var cs = chart.addSeries(LC.CandlestickSeries, { upColor: C.up, downColor: C.down, wickUpColor: C.up,
      wickDownColor: C.down, borderVisible: false, priceLineVisible: false });
    cs.setData(candles.map(function (c) { return { time: c.t, open: c.o, high: c.h, low: c.l, close: c.c }; }));
    var levels = [d.entry.price, d.stop, d.target, d.exit && d.exit.price].filter(function (x) { return x != null; });
    cs.applyOptions({ autoscaleInfoProvider: function (original) {     // keep the stop, target, entry and exit in view
      var r = original(); if (!r || !r.priceRange) return r;
      r.priceRange.minValue = Math.min.apply(null, [r.priceRange.minValue].concat(levels));
      r.priceRange.maxValue = Math.max.apply(null, [r.priceRange.maxValue].concat(levels));
      return r; } });
    cs.priceScale().applyOptions({ scaleMargins: { top: 0.08, bottom: 0.24 } });
    if (candles.some(function (c) { return c.v; })) {
      var vs = chart.addSeries(LC.HistogramSeries, { priceFormat: { type: 'volume' }, priceScaleId: 'vol',
        lastValueVisible: false, priceLineVisible: false });
      chart.priceScale('vol').applyOptions({ scaleMargins: { top: 0.82, bottom: 0 } });
      vs.setData(candles.map(function (c) { return { time: c.t, value: c.v || 0,
        color: c.c >= c.o ? 'rgba(34,197,94,.35)' : 'rgba(239,68,68,.35)' }; }));
    }
    function line(price, color, style, title, width) {
      if (price == null) return;
      cs.createPriceLine({ price: price, color: color, lineWidth: width || 1, lineStyle: style, axisLabelVisible: true, title: title });
    }
    line(d.entry.price, C.white, LC.LineStyle.Solid, 'Entry', 1);
    line(d.stop, C.down, LC.LineStyle.Dashed, 'Stop loss', 1);
    line(d.target, C.up, LC.LineStyle.Dashed, 'Target', 1);
    if (d.exit) line(d.exit.price, d.pnl.usd >= 0 ? C.up : C.amber, LC.LineStyle.Dotted, 'Exit', 2);
    var marks = [{ time: snap(candles, tIn), position: 'belowBar', color: C.up, shape: 'arrowUp',
                   text: 'Buy ' + usd(d.entry.price) + ' ' + ny(tIn, false) }];
    if (d.exit) marks.push({ time: snap(candles, tOut), position: 'aboveBar', color: C.down, shape: 'arrowDown',
                             text: 'Sell ' + usd(d.exit.price) + ' ' + ny(tOut, false) });
    LC.createSeriesMarkers(cs, marks);
    chart.timeScale().fitContent();
  }

  function open(id, row, quiet) {
    if (current) current.classList.remove('sel');
    wanted = id;                                       // a slow answer for an earlier click must not replace this one
    current = row; if (row) row.classList.add('sel');
    panel.hidden = false;
    head.textContent = ''; note.textContent = 'Loading trade ' + id + '…';
    if (!quiet) panel.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
    fetch('/data/trades/trade_' + encodeURIComponent(id) + '.json', { cache: 'no-store' })
      .then(function (r) { if (!r.ok) throw new Error('HTTP ' + r.status); return r.json(); })
      .then(function (d) { if (wanted === id) render(d); })
      .catch(function (e) {
        if (wanted !== id) return;
        if (chart) { chart.remove(); chart = null; }
        note.textContent = 'No chart for this trade yet (' + e.message + '). Charts are written by the next run.';
      });
  }
  function close() { panel.hidden = true; wanted = null; if (chart) { chart.remove(); chart = null; } if (current) current.classList.remove('sel'); }

  [].slice.call(document.querySelectorAll('tr[data-trade]')).forEach(function (r) {
    r.addEventListener('click', function () { open(r.getAttribute('data-trade'), r); });
    r.addEventListener('keydown', function (e) { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); open(r.getAttribute('data-trade'), r); } });
  });
  document.getElementById('tchart-close').addEventListener('click', close);
  var auto = panel.getAttribute('data-autoload');                 // Live Trading opens the current trade by itself
  if (auto) open(auto, document.querySelector('tr[data-trade="' + auto + '"]'), true);
  document.addEventListener('keydown', function (e) { if (e.key === 'Escape' && !panel.hidden) close(); });
})();
