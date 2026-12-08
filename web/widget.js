(() => {
  'use strict';
  const i18n = window.TriBodyI18n;
  const t = k => i18n.t(k);
  const esc = v => String(v ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

  async function poll() {
    try {
      const res = await fetch('/api/state', { cache: 'no-store' });
      const data = await res.json();
      const lang = i18n.getLang();
      document.getElementById('widgetRings').innerHTML = (data.orbit?.nodes || []).map(n => {
        const pct = typeof n.remaining_pct === 'number' ? `${n.remaining_pct.toFixed(0)}%` : '—';
        const burn = typeof n.burn_rate_pct_per_h === 'number' ? `${n.burn_rate_pct_per_h.toFixed(1)}%/h` : '—';
        return `
          <div class="widget-node" style="border-top:2px solid ${esc(n.color)}">
            <small>${esc(n.name)}</small>
            <div class="pct">${pct}</div>
            <small>${burn} · ${n.concurrent || 0}</small>
          </div>
        `;
      }).join('');
      const r = data.routing || {};
      document.getElementById('widgetRoute').textContent = lang === 'zh' ? r.summary_zh : r.summary_en;
    } catch {
      document.getElementById('widgetRoute').textContent = t('statusOffline');
    }
    setTimeout(poll, 6000);
  }

  poll();
})();
