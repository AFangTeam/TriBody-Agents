/* TriBody Cockpit frontend controller. */
(() => {
  'use strict';

  const i18n = window.TriBodyI18n;
  const t = k => i18n.t(k);
  const $ = id => document.getElementById(id);
  const esc = v => String(v ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const compact = n => Intl.NumberFormat('en', { notation: 'compact', maximumFractionDigits: 2 }).format(n || 0);

  let state = null;
  let tokenDays = 7;
  let filterRole = '';
  let filterQuery = '';
  let activeTab = 'overview';
  let pollTimer = 0;

  // Theme initialization
  const savedTheme = localStorage.getItem('tribody-theme');
  if (savedTheme === 'light' || savedTheme === 'dark') {
    document.documentElement.dataset.theme = savedTheme;
  }

  // Mount 3D Orbit
  const orbitScene = window.TriBodyOrbit.mount($('orbitMount'), { standalone: false });

  async function api(path, opts = {}) {
    const res = await fetch(path, {
      cache: 'no-store',
      headers: opts.body ? { 'Content-Type': 'application/json' } : undefined,
      ...opts,
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(data.error || `HTTP ${res.status}`);
    return data;
  }

  function applyI18nStatic() {
    const lang = i18n.getLang();
    document.documentElement.lang = lang === 'zh' ? 'zh-CN' : 'en';
    document.querySelectorAll('[data-i18n]').forEach(el => {
      el.textContent = t(el.dataset.i18n);
    });
    document.querySelectorAll('[data-i18n-ph]').forEach(el => {
      el.placeholder = t(el.dataset.i18nPh);
    });
    document.querySelectorAll('[data-set-lang]').forEach(b => {
      b.setAttribute('aria-pressed', String(b.dataset.setLang === lang));
    });
    $('starterPromptBox').value = t('starterPrompt');
    if (state) renderAll();
  }

  function renderRouting() {
    const lang = i18n.getLang();
    const routing = state?.routing || {};
    $('routingText').textContent = lang === 'zh' ? (routing.summary_zh || '') : (routing.summary_en || '');
    $('routingTier').textContent = (routing.tier || 'standard').replace(/_/g, ' ');
  }

  function renderQuotas() {
    const nodes = state?.orbit?.nodes || [];
    const lang = i18n.getLang();
    $('quotaGrid').innerHTML = nodes.map(n => {
      const hasPct = typeof n.remaining_pct === 'number';
      const pctText = hasPct ? `${n.remaining_pct.toFixed(1)}%` : t('unknown');
      const barWidth = hasPct ? Math.max(0, Math.min(100, n.remaining_pct)) : 0;
      const burn = typeof n.burn_rate_pct_per_h === 'number' ? `${n.burn_rate_pct_per_h.toFixed(1)}%/h` : '—';
      const eta = typeof n.eta_minutes === 'number' ? (n.eta_minutes >= 60 ? `${(n.eta_minutes / 60).toFixed(1)}h` : `${n.eta_minutes}m`) : '—';
      const pKey = { normal: 'pressureNormal', warning: 'pressureWarning', critical: 'pressureCritical' }[n.pressure] || 'pressureUnknown';
      return `
        <article class="quota-card" style="--card-accent:${esc(n.color)}">
          <div class="quota-head">
            <div class="quota-name">
              <span class="role-orb"></span>
              <strong>${esc(n.name)}</strong>
              <small>${esc(n.provider || (lang === 'zh' ? n.role_zh : n.role_en))}</small>
            </div>
            <span class="pressure-tag" data-pressure="${esc(n.pressure)}">${t(pKey)}</span>
          </div>
          <div class="quota-main">
            <div class="quota-pct">${pctText}</div>
            <button type="button" class="ghost" data-edit-quota="${esc(n.id)}">${t('calibrateBtn')}</button>
          </div>
          <div class="quota-bar"><i style="width:${barWidth}%"></i></div>
          <div class="quota-stats">
            <div>${t('burnRate')}<b>${burn}</b></div>
            <div>${t('eta')}<b>${eta}</b></div>
            <div>${t('satellites')}<b>${n.concurrent ?? 0}</b></div>
          </div>
        </article>
      `;
    }).join('');
  }

  function renderDecisions() {
    const list = (state?.decisions || []).filter(d => d.status === 'pending');
    if (!list.length) {
      $('decisionsList').innerHTML = `<p class="empty-note">${t('decisionsEmpty')}</p>`;
      return;
    }
    $('decisionsList').innerHTML = list.map(d => `
      <div class="decision-card">
        <p>${esc(d.question)}</p>
        <div class="decision-options">
          ${(d.options || []).map(opt => {
            const isRec = opt === d.recommended;
            return `<button type="button" class="${isRec ? 'rec' : ''}" data-resolve-decision="${esc(d.decision_id)}" data-choice="${esc(opt)}">${esc(opt)}${isRec ? ` · ${t('recommended')}` : ''}</button>`;
          }).join('')}
        </div>
      </div>
    `).join('');
  }

  function renderRoleFilters() {
    const nodes = state?.orbit?.nodes || [];
    const chips = [
      `<button type="button" data-filter-chip="" aria-pressed="${filterRole === ''}">${t('filterAll')}</button>`,
      ...nodes.map(n => `<button type="button" data-filter-chip="${esc(n.id)}" aria-pressed="${filterRole === n.id}">${esc(n.name)}</button>`),
    ];
    $('roleFilters').innerHTML = chips.join('');
  }

  function renderTasks() {
    const roles = state?.config?.roles || {};
    const q = filterQuery.trim().toLowerCase();
    const tasks = (state?.tasks || []).filter(task => {
      if (filterRole && task.owner !== filterRole) return false;
      if (q && !`${task.title} ${task.project} ${task.notes}`.toLowerCase().includes(q)) return false;
      return true;
    });
    $('taskCount').textContent = `${tasks.length}`;
    if (!tasks.length) {
      $('tasksList').innerHTML = `<p class="empty-note">${t('tasksEmpty')}</p>`;
      return;
    }
    const statusLabel = s => ({
      in_progress: t('statusInProgress'),
      review: t('statusReview'),
      done: t('statusDone'),
      blocked: t('statusBlocked'),
    }[s] || s);

    $('tasksList').innerHTML = tasks.map(task => {
      const ownerName = roles[task.owner]?.name || task.owner;
      const canMutate = !state.is_demo && task.status !== 'done';
      return `
        <article class="task-row">
          <div class="task-top">
            <span class="task-title">${esc(task.title)}</span>
            <span class="badge" data-status="${esc(task.status)}">${esc(statusLabel(task.status))}</span>
          </div>
          <div class="task-meta">
            <span>${esc(task.task_id)}</span>
            <span>${esc(ownerName)}</span>
            <span>${esc(task.project)}</span>
            <span>${esc(task.track)}</span>
            ${task.receipt_verified === true ? '<span>SHA-256 ✓</span>' : ''}
          </div>
          ${task.notes ? `<p class="task-notes">${esc(task.notes)}</p>` : ''}
          ${canMutate ? `
            <div class="task-actions">
              ${task.status !== 'review' ? `<button type="button" data-task-status="${esc(task.task_id)}" data-next="review">${t('markReview')}</button>` : ''}
              <button type="button" data-task-status="${esc(task.task_id)}" data-next="done">${t('markDone')}</button>
            </div>
          ` : ''}
        </article>
      `;
    }).join('');
  }

  function renderFeeds() {
    const roles = state?.config?.roles || {};
    const dispatches = state?.dispatches || [];
    $('dispatchesFeed').innerHTML = dispatches.length
      ? dispatches.slice(0, 10).map(ev => `
          <li>
            <div class="feed-meta">
              <span>${esc(roles[ev.source]?.name || ev.source)} → ${esc(roles[ev.target]?.name || ev.target)} · ${esc(ev.kind)}</span>
              <span>${esc((ev.at || '').slice(11, 19))}</span>
            </div>
            <p>${esc(ev.summary)}</p>
          </li>
        `).join('')
      : `<li class="empty-note">${t('dispatchesEmpty')}</li>`;

    const budget = state?.routing?.gate_budget || { remaining: 0, limit: 3 };
    $('gatesBudget').textContent = `${t('gatesBudget')}: ${budget.remaining}/${budget.limit}`;
    const gates = state?.gates || [];
    $('gatesFeed').innerHTML = gates.length
      ? gates.slice(0, 8).map(g => `
          <li>
            <div class="feed-meta">
              <span>${esc(g.gate)}</span>
              <span>${esc((g.at || '').slice(11, 19))}</span>
            </div>
            <p>${esc(g.reason || g.event_id)}</p>
          </li>
        `).join('')
      : `<li class="empty-note">${t('gatesEmpty')}</li>`;
  }

  function renderRoleCustomizer() {
    const roles = state?.config?.roles || {};
    const form = $('rolesForm');
    if (form.dataset.bound === '1' && document.activeElement?.closest('#rolesForm')) return;
    form.innerHTML = ['hub', 'executor', 'advisor'].map(id => {
      const r = roles[id] || {};
      return `
        <div class="role-edit-card">
          <div class="quota-name">
            <span class="role-orb" style="background:${esc(r.color || '#3B82F6')}"></span>
            <strong>${id.toUpperCase()}</strong>
          </div>
          <label>${t('fieldName')}<input name="${id}_name" value="${esc(r.name || id)}"></label>
          <label>${t('fieldProvider')}<input name="${id}_provider" value="${esc(r.provider || '')}"></label>
        </div>
      `;
    }).join('');
    form.dataset.bound = '1';
  }

  function renderStatusBar() {
    const pill = $('statusPill');
    const demoBtn = $('demoToggle');
    const isDemo = !!state?.is_demo;
    pill.dataset.mode = isDemo ? 'demo' : 'live';
    $('statusText').textContent = isDemo ? t('statusDemo') : t('statusLive');
    demoBtn.setAttribute('aria-pressed', String(isDemo));
    demoBtn.textContent = isDemo ? t('btnDemoOn') : t('btnDemoOff');
  }

  function renderAll() {
    renderStatusBar();
    renderRouting();
    renderQuotas();
    renderDecisions();
    renderRoleFilters();
    renderTasks();
    renderFeeds();
    renderRoleCustomizer();
    orbitScene.update(state?.orbit);
  }

  async function loadTokens() {
    try {
      const data = await api(`/api/tokens?days=${tokenDays}`);
      const hasData = (data.series || []).length > 0 && (data.totals?.total || 0) > 0;
      $('usageEmpty').hidden = hasData;
      $('usageCharts').hidden = !hasData;
      if (!hasData) return;

      const roles = state?.config?.roles || {};
      const ids = ['hub', 'executor', 'advisor'];
      const colors = {
        hub: roles.hub?.color || '#3B82F6',
        executor: roles.executor?.color || '#10A37F',
        advisor: roles.advisor?.color || '#D97757',
      };
      const names = {
        hub: roles.hub?.name || 'Hub',
        executor: roles.executor?.name || 'Executor',
        advisor: roles.advisor?.name || 'Advisor',
      };

      // Donut
      let angle = -Math.PI / 2;
      const arcs = ids.map(id => {
        const sweep = 2 * Math.PI * (data.shares[id] || 0);
        const start = angle;
        angle += sweep;
        if (sweep < 0.01) return '';
        const trim = Math.min(sweep * 0.4, 0.05);
        const a0 = start + trim;
        const a1 = angle - trim;
        const pt = a => `${(100 + 80 * Math.cos(a)).toFixed(2)} ${(100 + 80 * Math.sin(a)).toFixed(2)}`;
        return `<path d="M ${pt(a0)} A 80 80 0 ${a1 - a0 > Math.PI ? 1 : 0} 1 ${pt(a1)}" fill="none" stroke="${colors[id]}" stroke-width="18" stroke-linecap="round"/>`;
      }).join('');

      $('donutWrap').innerHTML = `
        <h3>${t('usageShare')}</h3>
        <svg viewBox="0 0 200 200" width="200" height="200">
          ${arcs}
          <text x="100" y="96" class="sum">${compact(data.totals.total)}</text>
          <text x="100" y="118" class="sub">${data.days}d ${t('totalLabel')}</text>
        </svg>
        <div class="legend-list">
          ${ids.map(id => `
            <div class="legend-row">
              <span><i style="background:${colors[id]}"></i>${esc(names[id])}</span>
              <b>${compact(data.totals[id])} (${((data.shares[id] || 0) * 100).toFixed(1)}%)</b>
            </div>
          `).join('')}
        </div>
      `;

      // Stacked bars
      const series = data.series || [];
      const w = Math.max(480, series.length * 36 + 60);
      const left = 48;
      const step = (w - left - 12) / Math.max(1, series.length);
      const maxVal = Math.max(1, ...series.map(r => r.total || 0));
      const grid = [0, 0.5, 1].map(f => `<path d="M ${left} ${190 - f * 170} H ${w - 10}"/><text x="4" y="${194 - f * 170}">${compact(maxVal * f)}</text>`).join('');
      const bars = series.map((r, idx) => {
        const x = left + (idx + 0.5) * step;
        const bw = Math.min(26, step * 0.58);
        let y = 190;
        const segs = ids.map(id => {
          const h = 170 * (r[id] || 0) / maxVal;
          y -= h;
          return h > 0.5 ? `<rect x="${(x - bw / 2).toFixed(1)}" y="${y.toFixed(1)}" width="${bw.toFixed(1)}" height="${Math.max(1, h - 1).toFixed(1)}" rx="2" fill="${colors[id]}"/>` : '';
        }).join('');
        return `<g>${segs}<text x="${x.toFixed(1)}" y="208" text-anchor="middle">${esc(r.label)}</text></g>`;
      }).join('');

      $('barsWrap').innerHTML = `
        <h3>${t('usageDaily')}</h3>
        <svg viewBox="0 0 ${w} 220" width="100%" height="220">
          <g class="grid">${grid}</g>
          ${bars}
        </svg>
      `;
    } catch {}
  }

  async function refresh() {
    clearTimeout(pollTimer);
    try {
      state = await api('/api/state');
      renderAll();
      if (activeTab === 'usage') loadTokens();
    } catch {
      $('statusPill').dataset.mode = 'offline';
      $('statusText').textContent = t('statusOffline');
      orbitScene.offline();
    } finally {
      pollTimer = setTimeout(refresh, 5000);
    }
  }

  // Event bindings
  document.querySelectorAll('[data-set-lang]').forEach(btn => {
    btn.onclick = () => i18n.setLang(btn.dataset.setLang);
  });
  window.addEventListener('tribody-lang', applyI18nStatic);

  $('themeBtn').onclick = () => {
    const next = document.documentElement.dataset.theme === 'dark' ? 'light' : 'dark';
    document.documentElement.dataset.theme = next;
    localStorage.setItem('tribody-theme', next);
  };

  $('refreshBtn').onclick = () => refresh();

  $('demoToggle').onclick = async () => {
    const next = !state?.is_demo;
    await api('/api/demo/toggle', { method: 'POST', body: JSON.stringify({ enabled: next }) });
    await refresh();
  };

  document.querySelectorAll('[data-tab]').forEach(btn => {
    btn.onclick = () => {
      activeTab = btn.dataset.tab;
      document.querySelectorAll('[data-tab]').forEach(b => b.setAttribute('aria-pressed', String(b.dataset.tab === activeTab)));
      ['overview', 'usage', 'setup'].forEach(name => {
        $(`tab-${name}`).hidden = name !== activeTab;
      });
      if (activeTab === 'usage') loadTokens();
    };
  });

  $('usageRangeGroup').onclick = e => {
    const b = e.target.closest('[data-days]');
    if (!b) return;
    tokenDays = Number(b.dataset.days);
    $('usageRangeGroup').querySelectorAll('[data-days]').forEach(el => el.setAttribute('aria-pressed', String(el === b)));
    loadTokens();
  };

  $('roleFilters').onclick = e => {
    const b = e.target.closest('[data-filter-chip]');
    if (!b) return;
    filterRole = b.dataset.filterChip;
    renderRoleFilters();
    renderTasks();
  };

  window.addEventListener('tribody-filter-role', e => {
    filterRole = e.detail || '';
    renderRoleFilters();
    renderTasks();
  });

  $('taskSearch').oninput = e => {
    filterQuery = e.target.value;
    renderTasks();
  };

  $('decisionsList').onclick = async e => {
    const btn = e.target.closest('[data-resolve-decision]');
    if (!btn || state?.is_demo) return;
    await api('/api/decisions/resolve', {
      method: 'POST',
      body: JSON.stringify({ decision_id: btn.dataset.resolveDecision, chosen: btn.dataset.choice }),
    });
    await refresh();
  };

  $('tasksList').onclick = async e => {
    const btn = e.target.closest('[data-task-status]');
    if (!btn || state?.is_demo) return;
    await api('/api/tasks/update', {
      method: 'POST',
      body: JSON.stringify({ task_id: btn.dataset.taskStatus, status: btn.dataset.next }),
    });
    await refresh();
  };

  $('quotaGrid').onclick = e => {
    const btn = e.target.closest('[data-edit-quota]');
    if (!btn) return;
    const form = $('quotaForm');
    form.role.value = btn.dataset.editQuota;
    $('quotaDialog').showModal();
  };

  $('newTaskBtn').onclick = () => $('newTaskDialog').showModal();
  document.querySelectorAll('[data-close-modal]').forEach(btn => {
    btn.onclick = () => btn.closest('dialog').close();
  });

  $('newTaskForm').onsubmit = async e => {
    e.preventDefault();
    const fd = new FormData(e.target);
    if (state?.is_demo) {
      await api('/api/demo/toggle', { method: 'POST', body: JSON.stringify({ enabled: false }) });
    }
    await api('/api/tasks', {
      method: 'POST',
      body: JSON.stringify(Object.fromEntries(fd.entries())),
    });
    e.target.reset();
    $('newTaskDialog').close();
    await refresh();
  };

  $('quotaForm').onsubmit = async e => {
    e.preventDefault();
    const fd = new FormData(e.target);
    const payload = {
      role: fd.get('role'),
      remaining_pct: Number(fd.get('remaining_pct')),
      burn_rate_pct_per_h: fd.get('burn_rate_pct_per_h') ? Number(fd.get('burn_rate_pct_per_h')) : null,
      window_label: fd.get('window_label') || '5h window',
      source: 'manual',
    };
    if (state?.is_demo) {
      await api('/api/demo/toggle', { method: 'POST', body: JSON.stringify({ enabled: false }) });
    }
    await api('/api/quotas', { method: 'POST', body: JSON.stringify(payload) });
    $('quotaDialog').close();
    await refresh();
  };

  $('copyPromptBtn').onclick = async () => {
    try {
      await navigator.clipboard.writeText($('starterPromptBox').value);
      $('copyPromptBtn').textContent = t('copied');
      setTimeout(() => { $('copyPromptBtn').textContent = t('copyPrompt'); }, 1800);
    } catch {}
  };

  $('saveRolesBtn').onclick = async () => {
    const fd = new FormData($('rolesForm'));
    const roles = {};
    for (const id of ['hub', 'executor', 'advisor']) {
      roles[id] = {
        name: String(fd.get(`${id}_name`) || id).trim(),
        provider: String(fd.get(`${id}_provider`) || '').trim(),
      };
    }
    await api('/api/config', { method: 'POST', body: JSON.stringify({ roles }) });
    $('saveRolesBtn').textContent = t('saved');
    setTimeout(() => { $('saveRolesBtn').textContent = t('saveRoles'); }, 1600);
    await refresh();
  };

  applyI18nStatic();
  refresh();
})();
