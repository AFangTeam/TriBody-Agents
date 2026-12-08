/* TriBody 3D Optical-Volume Orbital Visualizer
 * Renders three customizable planetary agents, pulsing activity rings,
 * Bezier light-stream handoffs, and 3D orbiting session satellites.
 */
(() => {
  'use strict';

  const DEFAULT_MODELS = {
    hub: { id: 'hub', name: 'Hub', provider: 'Gemini', role_en: 'Coordinate & Verify', role_zh: '中枢调度与验收', color: '#3B82F6', accent: '#7C3AED', radius: 0.59, at: [0, -0.20, 0] },
    executor: { id: 'executor', name: 'Executor', provider: 'Codex', role_en: 'Execute & Deliver', role_zh: '主力执行与交付', color: '#10A37F', accent: '#34D399', radius: 0.31, at: [0, -0.20, -1.35] },
    advisor: { id: 'advisor', name: 'Advisor', provider: 'Claude', role_en: 'Consult on Gates', role_zh: '关键关口顾问', color: '#D97757', accent: '#FFB547', radius: 0.34, at: [0, 1.24, -0.10] },
  };

  const esc = v => String(v ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const bezier = (a, c, b) => t => {
    const u = 1 - t;
    return a.map((v, i) => u * u * v + 2 * u * t * c[i] + t * t * b[i]);
  };

  window.TriBodyOrbit = {
    mount(root, options = {}) {
      const i18n = window.TriBodyI18n;
      const t = k => i18n.t(k);
      const models = structuredClone(DEFAULT_MODELS);

      root.classList.add('orbit-view');
      root.innerHTML = `
        <header>
          <span class="orbit-wordmark" data-i18n="orbitTitle"></span>
          <span class="orbit-sync" role="status"></span>
        </header>
        <div class="orbit-stage">
          <span class="orbit-demo-badge" hidden>DEMO</span>
          <canvas tabindex="0"></canvas>
          <div class="orbit-nodes"></div>
          <div class="orbit-route-labels" aria-hidden="true">
            <span data-route="dispatch" data-i18n="routeDispatch"></span>
            <span data-route="receipt" data-i18n="routeReceipt"></span>
            <span data-route="consult" data-i18n="routeConsult"></span>
          </div>
          <div class="orbit-toolbar">
            <p class="orbit-hint" data-i18n="orbitHint"></p>
            <div class="orbit-tools">
              <button type="button" data-action="reset" data-i18n="orbitReset"></button>
              <button type="button" data-action="in" aria-label="Zoom in">+</button>
              <button type="button" data-action="out" aria-label="Zoom out">−</button>
              <button type="button" data-action="pause"></button>
            </div>
          </div>
        </div>
        <aside class="orbit-card" hidden>
          <button type="button" class="orbit-close" aria-label="Close">×</button>
          <div class="orbit-card-content" aria-live="polite"></div>
        </aside>
        <details class="orbit-events">
          <summary>
            <strong data-i18n="orbitActiveLog"></strong>
            <span data-i18n="orbitActiveNote"></span>
          </summary>
          <ol></ol>
        </details>
      `;

      const $ = s => root.querySelector(s);
      const canvas = $('canvas');
      const ctx = canvas.getContext('2d');
      const nodesLayer = $('.orbit-nodes');
      const card = $('.orbit-card');
      const syncEl = $('.orbit-sync');
      const demoBadge = $('.orbit-demo-badge');
      const stage = $('.orbit-stage');

      let state = null;
      let selected = null;
      let offline = false;
      let dirty = true;
      let paused = matchMedia('(prefers-reduced-motion: reduce)').matches;
      let yaw = -0.18;
      let pitch = 0.16;
      let zoom = 1.0;
      let panX = 0;
      let panY = 0;
      let velocity = 0;
      let tiltVelocity = 0;
      let clock = 0;
      let previous = 0;
      let frameId = 0;
      let drag = null;
      let suppressClick = false;
      let points = [];
      let paint = [];
      const textures = new Map();
      const nodeButtons = {};

      for (const [id, m] of Object.entries(models)) {
        const b = document.createElement('button');
        b.type = 'button';
        b.dataset.node = id;
        b.style.setProperty('--node-color', m.color);
        b.innerHTML = `<strong>${esc(m.name)}</strong><small>${esc(m.provider)}</small>`;
        b.onclick = () => choose(id);
        nodesLayer.append(b);
        nodeButtons[id] = b;
      }

      const A = models.hub.at;
      const B = models.executor.at;
      const C = models.advisor.at;

      const mainOrbit = u => {
        const a = u * Math.PI * 2;
        const z = 1.38 * Math.sin(a);
        return [1.96 * Math.cos(a), A[1] + z * Math.sin(Math.PI / 10), z * Math.cos(Math.PI / 10)];
      };

      const tracks = {
        main: mainOrbit,
        dispatch: u => bezier(A, [B[0] * 0.5, B[1] + 0.34, B[2] * 0.5], B)(u),
        receipt: u => bezier(B, [B[0] * 0.5, B[1] - 0.32, B[2] * 0.5], A)(u),
        consultHub: u => bezier(A, [-0.28, (A[1] + C[1]) * 0.52, -0.16], C)(u),
        consultExec: u => bezier(B, [B[0] * 0.35, 0.85, B[2] * 0.35], C)(u),
      };

      function ring(center, r, tilt, turn = 0) {
        return u => {
          const a = u * Math.PI * 2;
          const x = r * Math.cos(a);
          const z = r * Math.sin(a);
          const y = z * Math.sin(tilt);
          const zz = z * Math.cos(tilt);
          return [
            center[0] + x * Math.cos(turn) - y * Math.sin(turn),
            center[1] + x * Math.sin(turn) + y * Math.cos(turn),
            center[2] + zz,
          ];
        };
      }

      function project(v, w, h) {
        let [x, y, z] = v;
        [x, z] = [x * Math.cos(yaw) + z * Math.sin(yaw), -x * Math.sin(yaw) + z * Math.cos(yaw)];
        [y, z] = [y * Math.cos(pitch) - z * Math.sin(pitch), y * Math.sin(pitch) + z * Math.cos(pitch)];
        const scale = Math.min(w / 5.7, h / 3.55) * zoom * 9 / (9 + z);
        return { x: w * 0.5 + panX + x * scale, y: h * 0.54 + panY - y * scale, z, scale };
      }

      function occluded(x, y, z) {
        return points.some(p => {
          const r = p.r || p.scale * models[p.id].radius;
          const d = Math.hypot(x - p.x, y - p.y);
          return d < r && z > p.z - Math.sqrt(Math.max(0, r * r - d * d)) / p.scale;
        });
      }

      function clipDepth(z, w, h) {
        for (const p of points) {
          const r = p.scale * models[p.id].radius;
          const dz = (p.z - z) * p.scale;
          if (dz >= r) continue;
          const cut = dz <= 0 ? r : Math.sqrt(r * r - dz * dz);
          ctx.beginPath();
          ctx.rect(-w, -h, w * 3, h * 3);
          ctx.moveTo(p.x + cut, p.y);
          ctx.arc(p.x, p.y, cut, 0, Math.PI * 2);
          ctx.clip('evenodd');
        }
      }

      function glowDot(p, r, color, alpha, w, h) {
        paint.push({
          z: p.z,
          draw() {
            if (occluded(p.x, p.y, p.z)) return;
            ctx.save();
            clipDepth(p.z, w, h);
            ctx.globalAlpha = alpha;
            const g = ctx.createRadialGradient(p.x, p.y, 0, p.x, p.y, r * 3.4);
            g.addColorStop(0, color);
            g.addColorStop(0.28, color + 'b0');
            g.addColorStop(1, color + '00');
            ctx.fillStyle = g;
            ctx.beginPath();
            ctx.arc(p.x, p.y, r * 3.4, 0, Math.PI * 2);
            ctx.fill();
            ctx.fillStyle = document.documentElement.dataset.theme === 'dark' ? '#eaffff' : color;
            ctx.beginPath();
            ctx.arc(p.x, p.y, r * 0.6, 0, Math.PI * 2);
            ctx.fill();
            ctx.restore();
          },
        });
      }

      function drawCurve(pathFn, w, h, color, { alpha = 1, width = 1, dashed = false, samples = 56 } = {}) {
        for (let i = 0; i < samples; i++) {
          if (dashed && i % 4 >= 2) continue;
          const a = project(pathFn(i / samples), w, h);
          const b = project(pathFn((i + 1) / samples), w, h);
          const depth = (a.z + b.z) / 2;
          paint.push({
            z: depth,
            draw() {
              if (occluded((a.x + b.x) / 2, (a.y + b.y) / 2, depth)) return;
              ctx.save();
              clipDepth(depth, w, h);
              ctx.globalAlpha = alpha * (depth > 0 ? 0.62 : 1);
              ctx.strokeStyle = color;
              ctx.lineWidth = width;
              ctx.beginPath();
              ctx.moveTo(a.x, a.y);
              ctx.lineTo(b.x, b.y);
              ctx.stroke();
              ctx.restore();
            },
          });
        }
      }

      function sphere(p, r, color) {
        const m = models[p.id];
        const hubPt = points.find(q => q.id === 'hub');
        let angle = -2.3;
        let lz = 0.65;
        let phase = 0;
        if (p.id === 'executor' && hubPt) {
          angle = Math.atan2(hubPt.y - p.y, hubPt.x - p.x);
          const dist = Math.hypot(...B.map((v, i) => v - A[i])) || 1;
          lz = Math.max(-0.95, Math.min(0.95, (p.z - hubPt.z) / dist));
          phase = Math.round((lz + 1) * 16);
          lz = phase / 16 - 1;
        }
        const key = `${color}:${m.accent}:${phase}`;
        if (!textures.has(key)) {
          const tile = document.createElement('canvas');
          tile.width = tile.height = 256;
          const c = tile.getContext('2d');
          const img = c.createImageData(256, 256);
          const base = [1, 3, 5].map(i => parseInt(color.slice(i, i + 2), 16));
          const acc = [1, 3, 5].map(i => parseInt(m.accent.slice(i, i + 2), 16));
          const lx = Math.sqrt(Math.max(0, 1 - lz * lz));
          for (let y = 0; y < 256; y++) {
            for (let x = 0; x < 256; x++) {
              const nx = (x - 127.5) / 112;
              const ny = (y - 127.5) / 112;
              const rr = nx * nx + ny * ny;
              if (rr > 1) continue;
              const nz = Math.sqrt(1 - rr);
              const lit = Math.max(0, nx * lx + nz * lz);
              const rim = Math.pow(1 - nz, 3) * 0.28;
              const spec = Math.pow(Math.max(0, nx * lx * 0.5 + nz * (0.5 + lz * 0.5)), 28) * 0.4;
              const idx = (y * 256 + x) * 4;
              for (let k = 0; k < 3; k++) {
                img.data[idx + k] = Math.min(
                  255,
                  (base[k] * (0.4 + 0.6 * nz) + acc[k] * (1 - nz) * 0.45) * (0.2 + 0.8 * lit) + rim * acc[k] + spec * 255
                );
              }
              img.data[idx + 3] = Math.min(255, (1 - Math.sqrt(rr)) * 112 * 255);
            }
          }
          c.putImageData(img, 0, 0);
          textures.set(key, tile);
        }
        ctx.save();
        ctx.translate(p.x, p.y);
        ctx.rotate(angle);
        ctx.drawImage(textures.get(key), -r * 256 / 224, -r * 256 / 224, r * 256 / 112, r * 256 / 112);
        ctx.restore();
      }

      function globeGrid(id, w, h) {
        const m = models[id];
        const spin = clock / 18000;
        const local = (x, y, z) => [
          m.at[0] + x * Math.cos(spin) + z * Math.sin(spin),
          m.at[1] + y,
          m.at[2] - x * Math.sin(spin) + z * Math.cos(spin),
        ];
        for (const lat of [-0.5, 0, 0.5]) {
          const rr = m.radius * Math.sqrt(1 - lat * lat);
          drawCurve(u => local(rr * Math.cos(u * Math.PI * 2), m.radius * lat, rr * Math.sin(u * Math.PI * 2)), w, h, '#cce7ff', { alpha: 0.2, width: 0.6, samples: 40 });
        }
        for (let i = 0; i < 6; i++) {
          const phi = i * Math.PI / 6;
          drawCurve(u => {
            const a = u * Math.PI * 2;
            return local(m.radius * Math.cos(a) * Math.cos(phi), m.radius * Math.sin(a), m.radius * Math.cos(a) * Math.sin(phi));
          }, w, h, '#dceaff', { alpha: 0.16, width: 0.6, samples: 36 });
        }
      }

      function drawSatellites(id, nodeData, w, h) {
        const sats = nodeData?.satellites || [];
        if (!sats.length) return;
        const m = models[id];
        const count = Math.min(sats.length, 6);
        const satRingR = m.radius + 0.24;
        const tilt = id === 'hub' ? 0.55 : id === 'executor' ? -0.48 : 0.35;
        const turn = id === 'hub' ? -0.35 : id === 'executor' ? 0.42 : 0.18;
        const satPath = ring(m.at, satRingR, tilt, turn);

        // Faint dedicated satellite orbit track
        drawCurve(satPath, w, h, m.accent, { alpha: 0.34, width: 0.9, dashed: true, samples: 48 });

        for (let i = 0; i < count; i++) {
          const phase = ((clock / (7500 + i * 900)) + i / count) % 1;
          const pos3 = satPath(phase);
          const sp = project(pos3, w, h);
          glowDot(sp, 3.0, m.accent, 0.95, w, h);
          // Mini solid satellite node core
          paint.push({
            z: sp.z - 0.01,
            draw() {
              if (occluded(sp.x, sp.y, sp.z)) return;
              ctx.save();
              clipDepth(sp.z, w, h);
              ctx.fillStyle = m.accent;
              ctx.strokeStyle = '#ffffffcc';
              ctx.lineWidth = 0.8;
              ctx.beginPath();
              ctx.arc(sp.x, sp.y, 3.2, 0, Math.PI * 2);
              ctx.fill();
              ctx.stroke();
              ctx.restore();
            },
          });
        }
      }

      function linkActive(src, tgt) {
        if (offline || !state?.links) return false;
        return state.links.some(l => l.source === src && l.target === tgt && l.active);
      }

      function drawLightStream(pathFn, color, src, tgt, w, h, phaseOffset = 0) {
        if (!linkActive(src, tgt)) return false;
        const light = document.documentElement.dataset.theme !== 'dark';
        const ink = light ? ({ hub: '#2563eb', executor: '#059669', advisor: '#b45309' }[src] || color) : color;
        drawCurve(pathFn, w, h, ink, { alpha: light ? 0.14 : 0.16, width: 7.5, samples: 52 });
        drawCurve(pathFn, w, h, ink, { alpha: 0.78, width: 1.7, samples: 52 });

        // Active pulse rings around source & target planets
        for (const [id, offset] of [[src, 0], [tgt, 0.5]]) {
          const m = models[id];
          for (let i = 0; i < 2; i++) {
            const p = (clock / 2200 + offset + i * 0.5) % 1;
            drawCurve(ring(m.at, m.radius + 0.07 + p * 0.24, 0.42), w, h, ink, { alpha: (1 - p) * 0.46, width: 1.3, samples: 40 });
          }
        }

        const head = (clock / 3600 + phaseOffset) % 1;
        for (let j = 11; j >= 0; j--) {
          const u = head - j * 0.014;
          if (u < 0) continue;
          glowDot(project(pathFn(u), w, h), j === 0 ? 2.7 : 1.5, ink, (1 - j / 12) * 0.9, w, h);
        }
        return true;
      }

      function draw() {
        const w = canvas.clientWidth;
        const h = canvas.clientHeight;
        const dpr = Math.min(devicePixelRatio || 1, 1.8);
        if (!w || !h) return;
        if (canvas.width !== Math.round(w * dpr) || canvas.height !== Math.round(h * dpr)) {
          canvas.width = Math.round(w * dpr);
          canvas.height = Math.round(h * dpr);
        }
        ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
        ctx.clearRect(0, 0, w, h);

        const orbitPhase = (0.88 + clock / 44000) % 1;
        B.splice(0, 3, ...mainOrbit(orbitPhase));

        paint = [];
        const light = document.documentElement.dataset.theme !== 'dark';
        const blue = models.hub.color;
        const mint = models.executor.color;
        const amber = models.advisor.color;

        points = Object.entries(models).map(([id, m]) => ({ id, ...project(m.at, w, h) })).sort((a, b) => b.z - a.z);

        // Primary orbital path & armillary rings
        drawCurve(tracks.main, w, h, light ? '#64748b' : '#94a3b8', { alpha: 0.32, width: 1 });
        for (const [tilt, turn] of [[0.7, 0.4], [-0.65, -0.45]]) {
          const path = ring(A, 0.86, tilt, turn);
          drawCurve(path, w, h, blue, { alpha: 0.52, width: 1, samples: 56 });
          for (let i = 0; i < 48; i++) {
            const u = path(i / 48);
            const k = i % 4 === 0 ? 1.07 : 1.032;
            const v = u.map((x, j) => A[j] + (x - A[j]) * k);
            drawCurve(s => u.map((x, j) => x + (v[j] - x) * s), w, h, light ? '#4e6aa2' : '#93c5fd', { alpha: 0.5, width: 0.7, samples: 1 });
          }
        }
        drawCurve(ring(C, 0.50, 0.08), w, h, amber, { alpha: 0.65, width: 1.1, samples: 44 });
        drawCurve(u => mainOrbit(orbitPhase - 0.14 + u * 0.14), w, h, mint, { alpha: 0.48, width: 2.1, samples: 24 });

        // Base transfer guide arcs
        drawCurve(tracks.dispatch, w, h, blue, { alpha: 0.28, width: 1, samples: 44 });
        drawCurve(tracks.receipt, w, h, mint, { alpha: 0.28, width: 1, samples: 44 });
        drawCurve(tracks.consultHub, w, h, amber, { alpha: 0.22, width: 1, samples: 44 });

        // Active luminous transfer streams
        const dispLit = drawLightStream(tracks.dispatch, blue, 'hub', 'executor', w, h, 0.0);
        const recLit = drawLightStream(tracks.receipt, mint, 'executor', 'hub', w, h, 0.33);
        const consLit = drawLightStream(tracks.consultHub, amber, 'hub', 'advisor', w, h, 0.62)
          || drawLightStream(u => tracks.consultHub(1 - u), amber, 'advisor', 'hub', w, h, 0.18);
        drawLightStream(tracks.consultExec, amber, 'executor', 'advisor', w, h, 0.45);

        points = Object.entries(models).map(([id, m]) => ({ id, ...project(m.at, w, h) })).sort((a, b) => b.z - a.z);
        for (const p of points) {
          const m = models[p.id];
          const r = p.scale * m.radius;
          p.r = r;
          const nodeData = state?.nodes?.find(n => n.id === p.id);
          const isWorking = !!(nodeData?.active || linkActive(p.id, 'executor') || linkActive('hub', p.id) || linkActive('advisor', p.id));
          const breath = isWorking ? 0.5 + 0.5 * Math.sin(clock / 950) : 0;

          // Independent expanding 3D pulse rings whenever a planet is actively working (even without any active link!)
          if (nodeData?.active) {
            for (let k = 0; k < 2; k++) {
              const phase = (clock / 2100 + k * 0.5) % 1;
              drawCurve(
                ring(m.at, m.radius + 0.08 + phase * 0.30, 0.44),
                w, h, m.accent,
                { alpha: (1 - phase) * 0.62, width: 1.8, samples: 44 }
              );
            }
          }

          paint.push({ z: p.z, draw: () => sphere(p, r, m.color) });
          paint.push({
            z: p.z + 0.001,
            draw() {
              ctx.save();
              clipDepth(p.z, w, h);
              const outer = r + (isWorking ? 9 + breath * 5 : 3);
              const g = ctx.createRadialGradient(p.x, p.y, r * 0.96, p.x, p.y, outer);
              g.addColorStop(0, m.color + (isWorking ? '85' : '45'));
              g.addColorStop(1, m.color + '00');
              ctx.fillStyle = g;
              ctx.beginPath();
              ctx.arc(p.x, p.y, outer, 0, Math.PI * 2);
              ctx.fill();
              ctx.restore();
            },
          });

          globeGrid(p.id, w, h);
          drawSatellites(p.id, nodeData, w, h);

          if (selected === p.id || ['warning', 'critical'].includes(nodeData?.pressure)) {
            const ringCol = nodeData?.pressure === 'critical' ? '#f87171' : nodeData?.pressure === 'warning' ? '#f5a642' : m.color;
            drawCurve(ring(m.at, m.radius + 0.08, 0.35), w, h, ringCol, { alpha: 0.72, width: 1.4, samples: 40 });
          }

          // Position upright HTML label outside each sphere
          const b = nodeButtons[p.id];
          const lw = b.offsetWidth || 96;
          const lh = b.offsetHeight || 40;
          let lx = p.id === 'hub' ? p.x - r - lw - 14 : p.x + r + 14;
          let ly = p.y - lh / 2;
          if (lx < 8 || lx + lw > w - 8) {
            lx = p.x - lw / 2;
            ly = p.id === 'hub' ? p.y + r + 10 : p.y - r - lh - 10;
          }
          b.style.transform = `translate3d(${Math.max(8, Math.min(w - lw - 8, lx))}px, ${Math.max(8, Math.min(h - lh - 8, ly))}px, 0)`;
          b.style.zIndex = String(Math.round(100 - p.z * 10));
        }

        const activeNodes = (state?.nodes || []).filter(n => n.active).map(n => n.id);
        root.dataset.activePulses = activeNodes.join(',');
        paint.sort((a, b) => b.z - a.z);
        for (const item of paint) item.draw();

        // Update floating route badges when streams are active
        const labelSpecs = [
          ['dispatch', tracks.dispatch, 0.5, -18, dispLit],
          ['receipt', tracks.receipt, 0.52, 18, recLit],
          ['consult', tracks.consultHub, 0.52, -16, consLit],
        ];
        for (const [key, fn, u, dy, isLit] of labelSpecs) {
          const el = $(`[data-route="${key}"]`);
          const pt = project(fn(u), w, h);
          el.style.left = `${pt.x}px`;
          el.style.top = `${pt.y + dy}px`;
          el.classList.toggle('lit', !!isLit);
        }
      }

      function choose(id) {
        selected = id;
        card.hidden = false;
        renderDetail();
        invalidate();
      }

      function renderDetail() {
        for (const [id, b] of Object.entries(nodeButtons)) {
          b.setAttribute('aria-pressed', String(id === selected));
        }
        const n = state?.nodes?.find(item => item.id === selected);
        const content = $('.orbit-card-content');
        if (!n) {
          content.textContent = t(offline ? 'orbitLost' : 'orbitWaiting');
          return;
        }
        const lang = i18n.getLang();
        const pct = typeof n.remaining_pct === 'number' ? `${n.remaining_pct.toFixed(1)}%` : t('unknown');
        const burn = typeof n.burn_rate_pct_per_h === 'number' ? `${n.burn_rate_pct_per_h.toFixed(1)}%/h` : '—';
        const eta = typeof n.eta_minutes === 'number' ? (n.eta_minutes >= 60 ? `${(n.eta_minutes / 60).toFixed(1)}h` : `${n.eta_minutes}m`) : '—';
        const pKey = { normal: 'pressureNormal', warning: 'pressureWarning', critical: 'pressureCritical' }[n.pressure] || 'pressureUnknown';
        const satsHtml = n.satellites?.length
          ? `<ul>${n.satellites.map(s => `<li><strong>${esc(s.id)}</strong> · ${esc(s.label)}</li>`).join('')}</ul>`
          : `<p class="empty-note">${t('orbitNoSat')}</p>`;

        content.innerHTML = `
          <div class="orbit-card-heading">
            <h2>${esc(n.name)}${n.provider ? ` · ${esc(n.provider)}` : ''}</h2>
            <span class="pressure-tag" data-pressure="${esc(n.pressure)}">${t(pKey)}</span>
            <small class="empty-note">${esc(lang === 'zh' ? n.role_zh : n.role_en)}</small>
          </div>
          <dl>
            <div><dt>${t('remaining')}</dt><dd>${pct}</dd></div>
            <div><dt>${t('burnRate')}</dt><dd>${burn}</dd></div>
            <div><dt>${t('eta')}</dt><dd>${eta}</dd></div>
            <div><dt>${t('satellites')}</dt><dd>${n.concurrent ?? 0}</dd></div>
          </dl>
          <div class="orbit-sats">
            <h3>${t('orbitSatHeading')}</h3>
            ${satsHtml}
          </div>
          ${options.standalone ? '' : `
            <div class="orbit-actions">
              <button type="button" data-filter-role="${esc(n.id)}">${t('orbitFilterTasks')}</button>
              <button type="button" data-filter-role="">${t('orbitShowAll')}</button>
            </div>
          `}
        `;
      }

      function renderEvents() {
        const list = $('.orbit-events ol');
        const evs = state?.events || [];
        if (!evs.length) {
          list.innerHTML = `<li><span class="empty-note">${t('dispatchesEmpty')}</span></li>`;
          return;
        }
        list.innerHTML = evs.map(ev => {
          const sName = models[ev.source]?.name || ev.source;
          const tName = models[ev.target]?.name || ev.target;
          return `<li>
            <span class="route-tag">${esc(sName)} → ${esc(tName)}</span>
            <span>${esc(ev.summary || ev.kind)}</span>
            <small>${esc(ev.status)} · ${esc((ev.at || '').slice(11, 19))}</small>
          </li>`;
        }).join('');
      }

      function renderLabels() {
        const lang = i18n.getLang();
        root.querySelectorAll('[data-i18n]').forEach(el => { el.textContent = t(el.dataset.i18n); });
        $('[data-action="pause"]').textContent = t(paused ? 'orbitResume' : 'orbitPause');
        demoBadge.hidden = !state?.is_demo;
        syncEl.textContent = offline
          ? t('statusOffline')
          : state?.server_time
            ? `${state.is_demo ? t('statusDemo') : t('statusLive')} · ${new Date(state.server_time).toLocaleTimeString(lang === 'zh' ? 'zh-CN' : 'en-GB')}`
            : t('statusConnecting');

        for (const [id, m] of Object.entries(models)) {
          const b = nodeButtons[id];
          b.style.setProperty('--node-color', m.color);
          const n = state?.nodes?.find(item => item.id === id);
          const satCount = n?.concurrent ? ` · ${n.concurrent}` : '';
          b.innerHTML = `<strong>${esc(m.name)}${m.provider ? ` · ${esc(m.provider)}` : ''}</strong><small>${esc(lang === 'zh' ? m.role_zh : m.role_en)}${satCount}</small>`;
        }
        renderDetail();
        renderEvents();
        invalidate();
      }

      $('.orbit-close').onclick = () => {
        selected = null;
        card.hidden = true;
        renderDetail();
        invalidate();
      };

      card.addEventListener('click', e => {
        const btn = e.target.closest('[data-filter-role]');
        if (btn) window.dispatchEvent(new CustomEvent('tribody-filter-role', { detail: btn.dataset.filterRole }));
      });

      function resetView() {
        yaw = -0.18; pitch = 0.16; zoom = 1.0; panX = 0; panY = 0; velocity = 0; tiltVelocity = 0;
        invalidate();
      }

      $('.orbit-tools').onclick = e => {
        const act = e.target.closest('button')?.dataset.action;
        if (!act) return;
        if (act === 'reset') resetView();
        if (act === 'in') { zoom = Math.min(2.4, zoom + 0.14); invalidate(); }
        if (act === 'out') { zoom = Math.max(0.6, zoom - 0.14); invalidate(); }
        if (act === 'pause') { paused = !paused; renderLabels(); }
      };

      // Interactive pointer orbit & wheel zoom
      stage.onpointerdown = e => {
        if (e.button !== 0 || e.target.closest('.orbit-tools') || e.target.closest('.orbit-nodes button')) return;
        velocity = 0; tiltVelocity = 0; suppressClick = false;
        drag = { id: e.pointerId, x: e.clientX, y: e.clientY, sx: e.clientX, sy: e.clientY, t: e.timeStamp };
        stage.setPointerCapture(e.pointerId);
      };
      stage.onpointermove = e => {
        if (!drag || e.pointerId !== drag.id) return;
        const dx = e.clientX - drag.x;
        const dy = e.clientY - drag.y;
        if (Math.hypot(e.clientX - drag.sx, e.clientY - drag.sy) > 4) suppressClick = true;
        const dt = Math.max(8, e.timeStamp - drag.t);
        yaw -= dx / 180;
        pitch = Math.max(-0.85, Math.min(0.85, pitch - dy / 180));
        velocity = (-dx / 180) / dt;
        tiltVelocity = (-dy / 180) / dt;
        drag.x = e.clientX; drag.y = e.clientY; drag.t = e.timeStamp;
        invalidate();
      };
      const endDrag = e => {
        if (!drag || e.pointerId !== drag.id) return;
        if (stage.hasPointerCapture(drag.id)) stage.releasePointerCapture(drag.id);
        drag = null;
      };
      stage.onpointerup = endDrag;
      stage.onpointercancel = endDrag;
      stage.addEventListener('wheel', e => {
        e.preventDefault();
        zoom = Math.max(0.6, Math.min(2.4, zoom * Math.exp(-e.deltaY * 0.002)));
        invalidate();
      }, { passive: false });
      stage.addEventListener('dblclick', e => {
        if (!e.target.closest('.orbit-tools')) resetView();
      });

      const ro = new ResizeObserver(() => invalidate());
      ro.observe(canvas);
      const mo = new MutationObserver(() => invalidate());
      mo.observe(document.documentElement, { attributes: true, attributeFilter: ['data-theme'] });
      window.addEventListener('tribody-lang', renderLabels);

      function invalidate() {
        dirty = true;
        if (!frameId) frameId = requestAnimationFrame(tick);
      }

      function tick(now) {
        frameId = 0;
        if (!root.isConnected || document.hidden) { previous = 0; return; }
        const dt = previous ? Math.min(now - previous, 40) : 16;
        previous = now;
        if (!drag && (Math.abs(velocity) + Math.abs(tiltVelocity) > 0.00002)) {
          const decay = Math.exp(-dt / 180);
          yaw += velocity * dt * 0.7;
          pitch = Math.max(-0.85, Math.min(0.85, pitch + tiltVelocity * dt * 0.7));
          velocity *= decay;
          tiltVelocity *= decay;
          dirty = true;
        }
        if (!paused) {
          clock += dt;
          dirty = true;
        }
        if (dirty) {
          draw();
          dirty = false;
        }
        if (!paused || Math.abs(velocity) + Math.abs(tiltVelocity) > 0.00002) {
          frameId = requestAnimationFrame(tick);
        }
      }

      document.addEventListener('visibilitychange', () => {
        if (!document.hidden) invalidate();
      });

      renderLabels();
      invalidate();

      return {
        update(orbitState) {
          if (!orbitState) return;
          state = orbitState;
          offline = false;
          for (const node of orbitState.nodes || []) {
            if (models[node.id]) {
              models[node.id].name = node.name || models[node.id].name;
              models[node.id].provider = node.provider ?? models[node.id].provider;
              models[node.id].role_en = node.role_en || models[node.id].role_en;
              models[node.id].role_zh = node.role_zh || models[node.id].role_zh;
              models[node.id].color = node.color || models[node.id].color;
              models[node.id].accent = node.accent || models[node.id].accent;
            }
          }
          renderLabels();
        },
        offline() {
          offline = true;
          renderLabels();
        },
      };
    },
  };
})();
