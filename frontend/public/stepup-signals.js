(function () {
  'use strict';

  var ACCESS_KEY = 'sterling.auth.access';
  var REFRESH_KEY = 'sterling.auth.refresh';
  var STYLE_KEY = 'sterling.stepup.htmlStyle';
  var STYLES = ['php', 'dark', 'light'];
  var STYLE_LABELS = { php: 'Classic PHP', dark: 'Sterling Dark', light: 'Sterling Light' };

  var lastPayload = null;
  var fetchGeneration = 0;
  var fetchFailed = false;
  var filterQuery = '';
  var timer = null;
  var styleIndex = 0;

  var updatedEl = document.getElementById('updated-time');
  var sessionEl = document.getElementById('session-date');
  var hydratedEl = document.getElementById('hydrated-count');
  var buyMetaEl = document.getElementById('buy-meta');
  var sellMetaEl = document.getElementById('sell-meta');
  var buyBody = document.getElementById('buy-body');
  var sellBody = document.getElementById('sell-body');
  var bannerEl = document.getElementById('status-banner');
  var filterInput = document.getElementById('filter-input');
  var pendingSection = document.createElement('section');
  pendingSection.setAttribute('aria-label', 'Pending and unavailable symbols');
  pendingSection.hidden = true;
  document.body.appendChild(pendingSection);
  var themeBtn = document.getElementById('theme-toggle');
  var refreshBtn = document.getElementById('refresh-btn');
  var resyncBtn = document.getElementById('resync-btn');

  function readStorage(key) {
    try {
      return window.sessionStorage.getItem(key) || window.localStorage.getItem(key) || '';
    } catch (_err) {
      return '';
    }
  }

  function applyStyle(styleName) {
    var idx = STYLES.indexOf(styleName);
    styleIndex = idx >= 0 ? idx : 0;
    var active = STYLES[styleIndex];
    document.body.setAttribute('data-style', active);
    themeBtn.textContent = 'Theme: ' + STYLE_LABELS[active];
    themeBtn.setAttribute('aria-pressed', active === 'php' ? 'true' : 'false');
    try { window.localStorage.setItem(STYLE_KEY, active); } catch (_err) {}
  }

  function escapeHtml(value) {
    return String(value == null ? '' : value)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;');
  }

  function fmtPx(value) {
    if (typeof value !== 'number' || !isFinite(value)) return '—';
    return value.toFixed(2).replace(/\.00$/, '').replace(/(\.\d)0$/, '$1');
  }

  function fmtLevel(label) {
    if (!label) return '—';
    return label === 'open' ? 'Open' : label;
  }

  function ohlSameLabel(open, high, low) {
    if (typeof open !== 'number' || !isFinite(open)) return '';
    var oText = fmtPx(open);
    var sameHigh = typeof high === 'number' && isFinite(high) && fmtPx(high) === oText;
    var sameLow = typeof low === 'number' && isFinite(low) && fmtPx(low) === oText;
    if (sameHigh && sameLow) return 'O-H-L same';
    if (sameHigh) return 'O-H same';
    if (sameLow) return 'O-L same';
    return '';
  }

  function setBanner(tone, message, actionHref, actionLabel) {
    if (!message) {
      bannerEl.hidden = true;
      bannerEl.textContent = '';
      bannerEl.removeAttribute('data-tone');
      return;
    }
    bannerEl.hidden = false;
    bannerEl.setAttribute('data-tone', tone || 'warn');
    var html = '<span>' + escapeHtml(message) + '</span>';
    if (actionHref && actionLabel) {
      html += '<a class="btn" href="' + escapeHtml(actionHref) + '">' + escapeHtml(actionLabel) + '</a>';
    }
    bannerEl.innerHTML = html;
  }

  function renderRows(tbody, rows, emptyText) {
    if (!rows.length) {
      tbody.innerHTML = '<tr><td colspan="8" class="empty-row">' + escapeHtml(emptyText) + '</td></tr>';
      return;
    }
    var out = [];
    for (var i = 0; i < rows.length; i++) {
      var r = rows[i];
      var cls = r.direction === 'SELL' ? 'cell-sell' : 'cell-buy';
      var chgVal = typeof r.chg === 'number' ? r.chg : null;
      var pctVal = typeof r.pct_chg === 'number' ? r.pct_chg : null;
      var moveCls = chgVal == null ? '' : chgVal > 0 ? 'pos' : chgVal < 0 ? 'neg' : '';
      var chgText = chgVal == null ? '—' : fmtPx(chgVal);
      var pctText = pctVal == null ? '' : '(' + pctVal.toFixed(2).replace(/\.00$/, '').replace(/(\.\d)0$/, '$1') + '%)';
      var abstain = r.active === false && r.unavailable_reason
        ? '<span class="abstain-badge" title="' + escapeHtml(r.unavailable_reason) + '">OUT OF BOUNDS</span>'
        : '';
      var sameNote = ohlSameLabel(r.open, r.high, r.low);
      out.push(
        '<tr>' +
          '<td><strong>' + escapeHtml(r.rank + '.' + r.symbol) + '</strong>' + abstain + '</td>' +
          '<td class="num"><strong class="' + moveCls + '">' + escapeHtml(fmtPx(r.ltp)) + '</strong>' +
            (r.settlement_observation ? '<span class="sub" title="Post-close broker observation; not a signal trigger">Settlement: ' + escapeHtml(fmtPx(r.settlement_observation.ltp)) + ' · ' + escapeHtml(r.settlement_observation.time) + '</span>' : '') +
            '<span class="sub ' + moveCls + '">' + escapeHtml(chgText) + ' ' + escapeHtml(pctText) + '</span></td>' +
          '<td class="' + cls + '"' + (r.signal_time_note ? ' title="' + escapeHtml(r.signal_time_note) + '"' : '') + '><strong>' + escapeHtml(r.direction || '—') + '</strong>' +
            '<span class="sub num">' + escapeHtml(r.signal_time || '—') + '</span></td>' +
          '<td class="' + cls + ' num"><strong>' + escapeHtml(fmtPx(r.entry)) + '</strong>' +
            '<span class="sub">(' + escapeHtml(fmtLevel(r.entry_level)) + ')</span></td>' +
          '<td class="' + cls + ' num"><strong>' + escapeHtml(fmtPx(r.exit)) + '</strong>' +
            '<span class="sub">(' + escapeHtml(fmtLevel(r.exit_level)) + ')</span></td>' +
          '<td class="num"><strong>' + escapeHtml(fmtPx(r.stoploss)) + '</strong></td>' +
          '<td class="num">O:' + escapeHtml(fmtPx(r.open)) + '<br />H:' + escapeHtml(fmtPx(r.high)) + '<br />L:' + escapeHtml(fmtPx(r.low)) +
            (sameNote ? '<span class="sub">' + escapeHtml(sameNote) + '</span>' : '') + '</td>' +
          '<td>' + escapeHtml(r.last_signal || '—') + '</td>' +
        '</tr>'
      );
    }
    tbody.innerHTML = out.join('');
  }

  function renderPayload(data, filterOnly) {
    if (!filterOnly) lastPayload = data;
    updatedEl.textContent = data.updated_time || '--:--:--';
    sessionEl.textContent = data.session_date || '----';
    var provSuffix = '';
    if (data.provenance && typeof data.provenance.live_tick_symbols === 'number') {
      provSuffix = data.provenance.backfill_1m_bars > 0
        ? ' (1m close proxy + observed quotes)'
        : ' (coverage unverified)';
    }
    hydratedEl.textContent = (data.hydrated_count || 0) + '/' + (data.total_count || 42) + provSuffix;

    var q = filterQuery.trim().toUpperCase();
    var match = function (row) {
      return !q || String(row.symbol || '').toUpperCase().indexOf(q) !== -1;
    };
    var buyFiltered = (data.buy_rows || []).filter(match);
    var sellFiltered = (data.sell_rows || []).filter(match);

    buyMetaEl.textContent = buyFiltered.length + ' of ' + (data.buy_count || 0) + ' rows';
    sellMetaEl.textContent = sellFiltered.length + ' of ' + (data.sell_count || 0) + ' rows';

    if (!filterOnly) {
    if (data.reason) {
      setBanner('warn', 'Kite account notice: ' + data.reason + '. Connect your live Zerodha session in SterlingHQ.', '/kite', 'Open SterlingHQ');
    } else if (data.hydrating) {
      setBanner('warn', 'Hydrating 09:15 IST 1m Kite candles (' + (data.hydrated_count || 0) + '/' + (data.total_count || 42) + ')…');
    } else if (data.hydrate_error) {
      setBanner('warn', 'Partial backfill notice: ' + data.hydrate_error + '. Use Resync 09:15 if symbols remain pending.');
    } else {
      setBanner('', '');
    }

    }
    var pending = (data.pending_rows || []).filter(match);
    pendingSection.hidden = pending.length === 0;
    pendingSection.innerHTML = '<h2>Pending / unavailable (' + pending.length + ')</h2><ul>' + pending.map(function (r) {
      return '<li><strong>' + escapeHtml(r.symbol) + '</strong> — ' + escapeHtml(r.unavailable_reason || 'Awaiting history') + ' (' + escapeHtml(r.data_source || 'unknown source') + ')</li>';
    }).join('') + '</ul>';
    renderRows(buyBody, fetchFailed || data.reason ? [] : buyFiltered, data.hydrating ? 'Hydrating BUY ladder rows…' : 'No BUY rows');
    renderRows(sellBody, fetchFailed || data.reason ? [] : sellFiltered, data.hydrating ? 'Hydrating SELL ladder rows…' : 'No SELL rows');
  }

  function refreshToken() {
    var rt = readStorage(REFRESH_KEY);
    if (!rt) return Promise.resolve('');
    return fetch('/api/v1/auth/refresh', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ refresh_token: rt }),
    }).then(function (resp) {
      if (!resp.ok) return '';
      return resp.json().then(function (tok) {
        if (tok && tok.access_token) {
          try { window.sessionStorage.setItem(ACCESS_KEY, tok.access_token); } catch (_err) {}
          if (tok.refresh_token) {
            try { window.sessionStorage.setItem(REFRESH_KEY, tok.refresh_token); } catch (_err2) {}
          }
          return tok.access_token;
        }
        return '';
      });
    }).catch(function () { return ''; });
  }

  function failFetch(message, href, label) {
    fetchFailed = true;
    setBanner('error', message, href, label);
    if (lastPayload) renderPayload(lastPayload, true);
  }

  function fetchSignals(forceResync) {
    var generation = ++fetchGeneration;
    var token = readStorage(ACCESS_KEY);
    if (!token) {
      failFetch('Sign in to SterlingHQ first so this page can use your authenticated Kite session.', '/login?next=/stepup-signals.html', 'Sign in');
      return;
    }
    var url = '/api/v1/stepup/signals' + (forceResync ? '?refresh=true' : '');
    fetch(url, {
      method: 'GET',
      cache: 'no-store',
      headers: { Authorization: 'Bearer ' + token },
    }).then(function (resp) {
      if (resp.status === 401) {
        return refreshToken().then(function (nextTok) {
          if (!nextTok) {
            if (generation !== fetchGeneration) return null;
            failFetch('Sterling session expired. Sign in again to stream StepUp signals.', '/login?next=/stepup-signals.html', 'Sign in');
            return null;
          }
          return fetch(url, {
            method: 'GET',
            cache: 'no-store',
            headers: { Authorization: 'Bearer ' + nextTok },
          });
        });
      }
      return resp;
    }).then(function (resp) {
      if (!resp) return;
      if (!resp.ok) {
        throw new Error('HTTP ' + resp.status);
      }
      return resp.json();
    }).then(function (data) {
      if (!data || generation !== fetchGeneration) return;
      fetchFailed = false;
      renderPayload(data, false);
      scheduleNext(data.hydrating ? 1800 : 5000);
    }).catch(function (err) {
      if (generation !== fetchGeneration) return;
      failFetch('Failed to fetch StepUp signals (' + (err && err.message ? err.message : 'network error') + ').');
      scheduleNext(5000);
    });
  }

  function scheduleNext(ms) {
    if (timer) window.clearTimeout(timer);
    timer = window.setTimeout(function () { fetchSignals(false); }, ms);
  }

  themeBtn.addEventListener('click', function () {
    applyStyle(STYLES[(styleIndex + 1) % STYLES.length]);
  });
  filterInput.addEventListener('input', function (ev) {
    filterQuery = ev.target.value || '';
    if (lastPayload) renderPayload(lastPayload, true);
  });
  refreshBtn.addEventListener('click', function () { fetchSignals(false); });
  resyncBtn.addEventListener('click', function () { fetchSignals(true); });

  applyStyle(readStorage(STYLE_KEY) || 'php');
  fetchSignals(false);
})();
