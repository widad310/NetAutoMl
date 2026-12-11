// ── Donut Chart ──
document.addEventListener('DOMContentLoaded', () => {
  const canvas = document.getElementById('donutChart');
  if (!canvas) return;

  // Read distribution data embedded in the template
  const dataEl = document.getElementById('chart-data');
  let dist = {};
  try {
    if (dataEl) dist = JSON.parse(dataEl.dataset.dist || '{}');
  } catch (e) {
    console.error('Failed to parse chart data', e);
    dist = {};
  }
  if (!dist || Object.keys(dist).length === 0) return;

  const fitCanvasToCSS = (c) => {
    const r = c.getBoundingClientRect();
    const w = Math.max(1, Math.round(r.width));
    const h = Math.max(1, Math.round(r.height));
    if (c.width !== w || c.height !== h) {
      c.width = w;
      c.height = h;
    }
  };

  fitCanvasToCSS(canvas);

  const ctx = canvas.getContext('2d');
  const colors = {
    Router:   '#38bdf8',
    Switch:   '#818cf8',
    Firewall: '#f0883e',
    Server:   '#3fb950',
  };

  const labels = Object.keys(dist);
  const values = Object.values(dist);
  const total  = values.reduce((a, b) => a + b, 0);

  const cx = canvas.width  / 2;
  const cy = canvas.height / 2;
  const r  = Math.min(canvas.width, canvas.height) * 0.36; // responsive
  const inner = r * 0.62;

  // clear
  ctx.clearRect(0, 0, canvas.width, canvas.height);

  let startAngle = -Math.PI / 2;

  // draw slices
  values.forEach((val, i) => {
    const slice = (val / total) * 2 * Math.PI;
    const endAngle = startAngle + slice;
    ctx.beginPath();
    ctx.moveTo(cx, cy);
    ctx.arc(cx, cy, r, startAngle, endAngle);
    ctx.closePath();
    ctx.fillStyle = colors[labels[i]] || '#8b949e';
    ctx.fill();
    startAngle = endAngle;
  });

  // cut inner circle once (donut)
  ctx.save();
  ctx.globalCompositeOperation = 'destination-out';
  ctx.beginPath();
  ctx.arc(cx, cy, inner, 0, 2 * Math.PI);
  ctx.fill();
  ctx.restore();

  // Center label
  ctx.globalCompositeOperation = 'source-over';
  ctx.fillStyle = '#e6edf3';
  ctx.font = 'bold 26px Sora, sans-serif';
  ctx.textAlign = 'center';
  ctx.textBaseline = 'middle';
  ctx.fillText(total, cx, cy - 8);
  ctx.font = '11px Sora, sans-serif';
  ctx.fillStyle = '#8b949e';
  ctx.fillText('devices', cx, cy + 14);

  // ── Network traffic chart (line) + circles resource meters (mini gauge) ──
  // Uses server-rendered values in the DOM to draw on extra canvases.
  const trafficCanvas = document.getElementById('trafficChart');
  const resourceCanvases = {
    cpu: document.getElementById('cpuGauge'),
    memory: document.getElementById('memoryGauge'),
    interface: document.getElementById('ifaceGauge'),
  };

  // Resource values are rendered as text like "32%"
  const readPct = (id) => {
    const el = document.getElementById(id);
    if (!el) return null;
    const txt = (el.textContent || '').trim();
    const m = txt.match(/(\d+(?:\.\d+)?)%/);
    return m ? Number(m[1]) : null;
  };

const drawRingGauge = (canvas, value, color) => {
    const fitCanvasToCSS = (c) => {
      const r = c.getBoundingClientRect();
      const w = Math.max(1, Math.round(r.width));
      const h = Math.max(1, Math.round(r.height));
      if (c.width !== w || c.height !== h) {
        c.width = w;
        c.height = h;
      }
    };
    fitCanvasToCSS(canvas);
    if (!canvas || value === null || Number.isNaN(value)) return;
    const ctx2 = canvas.getContext('2d');
    const w = canvas.width, h = canvas.height;
    ctx2.clearRect(0, 0, w, h);

    const radius = Math.min(w, h) * 0.36;
    const cx2 = w / 2, cy2 = h / 2;
    const start = -Math.PI / 2;
    const end = start + (Math.max(0, Math.min(100, value)) / 100) * 2 * Math.PI;

    // background ring
    ctx2.beginPath();
    ctx2.arc(cx2, cy2, radius, 0, 2 * Math.PI);
    ctx2.strokeStyle = 'rgba(48,54,61,.8)';
    ctx2.lineWidth = 8;
    ctx2.stroke();

    // progress ring
    ctx2.beginPath();
    ctx2.arc(cx2, cy2, radius, start, end);
    ctx2.strokeStyle = color;
    ctx2.lineWidth = 8;
    ctx2.lineCap = 'round';
    ctx2.stroke();

    // center text
    ctx2.fillStyle = '#e6edf3';
    ctx2.font = 'bold 14px Sora, sans-serif';
    ctx2.textAlign = 'center';
    ctx2.textBaseline = 'middle';
    ctx2.fillText(`${Math.round(value)}%`, cx2, cy2);
  };

  drawRingGauge(resourceCanvases.cpu, readPct('cpuPct'), '#2dd4bf');
  drawRingGauge(resourceCanvases.memory, readPct('memPct'), '#3fb950');
  drawRingGauge(resourceCanvases.interface, readPct('ifacePct'), '#fbbf24');

  if (trafficCanvas) {
    // traffic_series is embedded as json on a hidden element
    const tEl = document.getElementById('traffic-data');
    let series = [];
    try {
      if (tEl) series = JSON.parse(tEl.dataset.series || '[]');
    } catch (e) {
      console.error('Failed to parse traffic series', e);
    }

    if (series && series.length > 1) {
      const r3 = trafficCanvas.getBoundingClientRect();
      const w3 = Math.max(1, Math.round(r3.width));
      const h3 = Math.max(1, Math.round(r3.height));
      if (trafficCanvas.width !== w3 || trafficCanvas.height !== h3) {
        trafficCanvas.width = w3;
        trafficCanvas.height = h3;
      }

      const ctx3 = trafficCanvas.getContext('2d');
      const w = trafficCanvas.width, h = trafficCanvas.height;

      const pad = 28;
      const plotW = w - pad * 2;
      const plotH = h - pad * 2;

      const maxY = Math.max(
        ...series.map(p => Math.max(p.entrant, p.sortant)),
        1
      );

      const xAt = (i) => pad + (plotW * i / (series.length - 1));
      const yAt = (val) => pad + plotH * (1 - (val / maxY));

      const draw = () => {
        ctx3.clearRect(0, 0, w, h);

        // axes grid
        ctx3.strokeStyle = 'rgba(48,54,61,.8)';
        ctx3.lineWidth = 1;
        for (let i = 0; i <= 4; i++) {
          const y = pad + (plotH * i / 4);
          ctx3.beginPath();
          ctx3.moveTo(pad, y);
          ctx3.lineTo(w - pad, y);
          ctx3.stroke();
        }

        const drawLine = (key, color) => {
          ctx3.beginPath();
          ctx3.strokeStyle = color;
          ctx3.lineWidth = 2.5;
          series.forEach((p, i) => {
            const x = xAt(i);
            const y = yAt(p[key]);
            if (i === 0) ctx3.moveTo(x, y);
            else ctx3.lineTo(x, y);
          });
          ctx3.stroke();
        };

        drawLine('entrant', '#2dd4bf');
        drawLine('sortant', '#3fb950');

        // labels (every ~6)
        ctx3.fillStyle = '#8b949e';
        ctx3.font = '11px JetBrains Mono, monospace';
        ctx3.textAlign = 'center';
        series.forEach((p, i) => {
          if (i % 6 !== 0 && i !== series.length - 1) return;
          const x = xAt(i);
          ctx3.fillText(p.hour, x, h - 10);
        });
      };

      draw();

      const tooltip = (() => {
        let el = document.getElementById('trafficTooltip');
        if (!el) {
          el = document.createElement('div');
          el.id = 'trafficTooltip';
          el.style.position = 'absolute';
          el.style.pointerEvents = 'none';
          el.style.background = 'rgba(26,34,48,.95)';
          el.style.border = '1px solid rgba(34,47,62,1)';
          el.style.borderRadius = '8px';
          el.style.padding = '8px 10px';
          el.style.color = '#e2e8f0';
          el.style.fontFamily = 'monospace';
          el.style.fontSize = '12px';
          el.style.display = 'none';
          document.body.appendChild(el);
        }
        return el;
      })();

      const nearestIndex = (mouseX) => {
        const i = Math.round((mouseX - pad) / (plotW / (series.length - 1)));
        return Math.max(0, Math.min(series.length - 1, i));
      };

      const renderHover = (idx, clientX, clientY) => {
        const p = series[idx];
        if (!p) return;

        draw();

        const x = xAt(idx);
        const yIn = yAt(p.entrant);
        const yOut = yAt(p.sortant);

        // points
        ctx3.fillStyle = '#2dd4bf';
        ctx3.beginPath();
        ctx3.arc(x, yIn, 4, 0, 2 * Math.PI);
        ctx3.fill();

        ctx3.fillStyle = '#3fb950';
        ctx3.beginPath();
        ctx3.arc(x, yOut, 4, 0, 2 * Math.PI);
        ctx3.fill();

        tooltip.innerHTML = `
          <div style="font-weight:800; margin-bottom:4px;">${p.hour}</div>
          <div style="display:flex; gap:10px; align-items:center; margin-bottom:2px;">
            <span style="width:9px; height:9px; border-radius:50%; background:#2dd4bf; display:inline-block;"></span>
            <span>Entrant: <b>${p.entrant}</b></span>
          </div>
          <div style="display:flex; gap:10px; align-items:center;">
            <span style="width:9px; height:9px; border-radius:50%; background:#3fb950; display:inline-block;"></span>
            <span>Sortant: <b>${p.sortant}</b></span>
          </div>
        `;

        tooltip.style.left = `${clientX + 12}px`;
        tooltip.style.top = `${clientY + 12}px`;
        tooltip.style.display = 'block';
      };

      trafficCanvas.addEventListener('mousemove', (e) => {
        const rect = trafficCanvas.getBoundingClientRect();
        const mouseX = e.clientX - rect.left;
        const idx = nearestIndex(mouseX);
        renderHover(idx, e.clientX, e.clientY);
      });

      trafficCanvas.addEventListener('mouseleave', () => {
        tooltip.style.display = 'none';
        draw();
      });
    }
  }
});
