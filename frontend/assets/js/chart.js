import { button, el, emptyState, iconButton, svg, table } from './components.js';

const types = [
  ['line', 'Courbes', 'chart-spline'],
  ['bars', 'Barres', 'chart-column'],
  ['table', 'Tableau de valeurs', 'table-2'],
];
const formatDay = (day, full = false) => new Intl.DateTimeFormat('fr-FR', {
  timeZone: 'UTC', day: 'numeric', month: full ? 'long' : 'short',
}).format(new Date(day));
const labels = (day, series) => series.map(({ label }, i) => label + ' ' + day.values[i]);

// L’échelle commence à zéro et emploie des graduations entières.
export function scaleFor(max) {
  const power = 10 ** Math.floor(Math.log10(Math.max(1, max / 4)));
  const step = [1, 2, 3, 4, 5, 6, 8, 10].find((n) => n * power * 4 >= max) * power;
  return { step, ceiling: 4 * step };
}

// Courbes cubiques bornées par les deux mesures, sans dépassement entre jours.
export function curve(points) {
  return points.map(([x, y], index) => {
    if (!index) return 'M' + x + ' ' + y;
    const [prevX, prevY] = points[index - 1];
    const d = (x - prevX) * 0.4;
    return 'C' + [prevX + d, prevY, x - d, y, x, y].join(' ');
  }).join(' ');
}

function drawChart(container, daily, series, visible, mode) {
  const width = Math.max(210, Math.floor(container.clientWidth));
  const height = 222;
  const both = visible.every(Boolean);
  const max = Math.max(...daily.flatMap((day) => day.values.filter((_, i) => visible[i])));
  const { step, ceiling } = scaleFor(max);
  const left = 15 + String(ceiling).length * 8;
  const right = width - 22;
  const top = 13;
  const bottom = height - 31;
  const bars = mode === 'bars';
  const stride = (right - left) / (daily.length - (bars ? 0 : 1));
  const x = (i) => left + (i + (bars ? 0.5 : 0)) * stride;
  const y = (n) => bottom - n * (bottom - top) / ceiling;
  const graph = svg('svg', { viewBox: '0 0 ' + width + ' ' + height, 'aria-hidden': true });
  const textAt = (value, xx, yy, anchor = 'middle') => {
    const text = svg('text', { x: xx, y: yy, 'text-anchor': anchor });
    text.textContent = value;
    graph.append(text);
  };
  for (let n = 0; n <= ceiling; n += step) {
    graph.append(svg('line', { x1: left, x2: right, y1: y(n), y2: y(n), class: 'gridline' }));
    textAt(n, left - 10, y(n) + 4, 'end');
  }
  const ticks = daily.length === 7 && stride < 62 ? 4
    : Math.min(daily.length, Math.max(3, Math.floor((right - left) / 72) + 1));
  for (let tick = 0; tick < ticks; tick++) {
    const index = Math.round(tick * (daily.length - 1) / (ticks - 1));
    textAt(formatDay(daily[index].date), x(index), height - 5);
  }

  const defs = svg('defs');
  graph.append(defs);
  for (let i = 0; i < 2; i++) {
    if (!visible[i]) continue;
    const points = daily.map((day, j) => [x(j), y(day.values[i])]);
    const layer = svg('g', { class: 'series-' + i });
    if (bars) {
      const w = Math.min(36, stride * 0.74) / (both ? 2 : 1);
      for (const [px, py] of points) {
        layer.append(svg('rect', {
          x: px - (both ? (1 - i) * w : w / 2), y: py,
          width: w * 0.91, height: bottom - py, rx: Math.min(w / 4, 4), fill: 'currentColor',
        }));
      }
    } else {
      const fill = svg('linearGradient', { id: 'fill-' + i, x1: 0, x2: 0, y1: 0, y2: 1, class: 'series-' + i });
      fill.append(svg('stop', { offset: '0%', 'stop-color': 'currentColor', 'stop-opacity': 0.21 }),
        svg('stop', { offset: '100%', 'stop-color': 'currentColor', 'stop-opacity': 0.008 }));
      defs.append(fill);
      const path = curve(points);
      layer.append(svg('path', { d: path + ' L' + right + ' ' + bottom + ' H' + left + 'Z', fill: 'url(#fill-' + i + ')' }),
        svg('path', { d: path, stroke: 'currentColor', fill: 'none', 'stroke-width': 2.6,
          'stroke-dasharray': i === 1 && both ? '6 4' : 'none', 'stroke-linecap': 'round' }));
      if (daily.length === 7) {
        for (const [cx, cy] of points) layer.append(svg('circle', { cx, cy, r: 3.6, class: 'point' }));
      }
    }
    graph.append(layer);
  }

  const ruler = svg('g');
  graph.append(ruler);
  const detail = el('div', { className: 'plot-detail', attrs: { 'aria-hidden': 'true' } });
  const slider = el('div', { className: 'plot-control', attrs: {
    role: 'slider', tabindex: 0, 'aria-label': 'Activité par jour UTC',
    'aria-valuemin': 1, 'aria-valuemax': daily.length,
  } }, [graph, detail]);
  container.replaceChildren(slider);
  let dayIndex = daily.length - 1;
  function hide() {
    ruler.replaceChildren();
    detail.hidden = true;
  }
  function inspect(index, show = true) {
    dayIndex = Math.min(daily.length - 1, Math.max(0, index));
    const { date, values } = daily[dayIndex];
    const dateLabel = formatDay(date, true);
    const fields = labels(daily[dayIndex], series).filter((_, i) => visible[i]);
    slider.setAttribute('aria-valuenow', dayIndex + 1);
    slider.setAttribute('aria-valuetext', [dateLabel, ...fields].join(', '));
    if (!show) return hide();
    const xx = x(dayIndex);
    ruler.replaceChildren(svg('line', { x1: xx, x2: xx, y1: top, y2: bottom, class: 'ruler' }));
    values.forEach((v, i) => {
      const barOffset = bars && both ? (i - 0.5) * Math.min(36, stride * 0.74) / 2 : 0;
      if (visible[i]) ruler.append(svg('circle', {
        cx: xx + barOffset, cy: y(v), r: 5, class: 'point series-' + i,
      }));
    });
    detail.hidden = false;
    detail.classList.toggle('on-left', xx > width / 2);
    detail.replaceChildren(el('strong', { text: dateLabel }), ...fields.map((s) => el('span', { text: s })));
  }
  inspect(dayIndex, false);
  function pointer(event) {
    const box = graph.getBoundingClientRect();
    inspect(Math.round(((event.clientX - box.left) * width / box.width - x(0)) / stride));
  }
  // En émulation tactile Firefox peut émettre uniquement les événements souris au survol.
  slider.onmousemove = pointer;
  slider.onmouseleave = hide;
  slider.onpointermove = (event) => { if (event.pointerType !== 'mouse') pointer(event); };
  slider.onpointerdown = pointer;
  slider.onpointerleave = (event) => { if (event.pointerType !== 'touch') hide(); };
  slider.onfocus = () => inspect(dayIndex);
  slider.onblur = hide;
  slider.onkeydown = (event) => {
    const next = {
      ArrowLeft: dayIndex - 1, ArrowRight: dayIndex + 1, ArrowDown: dayIndex - 1,
      ArrowUp: dayIndex + 1, Home: 0, End: daily.length - 1,
    }[event.key];
    if (event.key === 'Escape') hide();
    if (typeof next === 'number') {
      event.preventDefault();
      inspect(next);
    }
  };
}

export function activityChart({ daily, series }, preferences, signal, extendPeriod) {
  const view = el('section', { className: 'card trends' });
  const body = el('div', { className: 'plot' });
  const toolbar = el('div', { className: 'segmented', attrs: { role: 'group', 'aria-label': 'Affichage de l’activité' } });
  const legends = el('div', { className: 'legend' });
  const visible = preferences.visibleSeries ??= [true, true];
  view.append(el('div', { className: 'panel-heading' }, [
    el('h2', { text: 'Activité quotidienne' }), toolbar,
  ]), legends, body);
  function plot() {
    const type = preferences.chart || 'line';
    [...toolbar.children].forEach((b, i) => b.setAttribute('aria-pressed', types[i][0] === type));
    legends.querySelectorAll('button').forEach((b, i) => b.setAttribute('aria-pressed', visible[i]));
    const filter = (items) => items.filter((_, i) => visible[i]);
    if (type === 'table') {
      body.replaceChildren(table(['Jour UTC', ...filter(series).map((s) => s.label)],
        daily.map((d) => [formatDay(d.date), ...filter(d.values)])));
    } else if (daily.every((day) => filter(day.values).every((value) => value === 0))) {
      const empty = emptyState('Aucune opération pour cette sélection.');
      if (visible.includes(false)) {
        empty.append(button('Afficher les deux séries', { className: 'button-small',
          on: { click: () => { visible.fill(true); plot(); toolbar.querySelector('[aria-pressed=true]').focus(); } },
        }));
      } else if (daily.length === 7) {
        empty.append(button('Étendre à 30 jours', {
          icon: 'calendar-range', className: 'button-small', on: { click: extendPeriod },
        }));
      }
      body.replaceChildren(empty);
    } else {
      drawChart(body, daily, series, visible, type);
    }
  }
  types.forEach(([type, label, symbol]) => toolbar.append(iconButton(label, symbol, () => {
    preferences.chart = type;
    plot();
  })));
  series.forEach(({ label }, i) => legends.append(el('button', {
    className: 'legend-item series-' + i,
    on: { click: () => {
      visible[i] = !visible[i];
      if (!visible.some(Boolean)) visible[1 - i] = true;
      plot();
    } },
  }, [el('span', { className: 'series-key' }), label])));
  legends.append(el('small', { text: 'UTC' }));
  let width, frame;
  const observer = new ResizeObserver(() => {
    if (width === body.clientWidth) return;
    width = body.clientWidth;
    // WebKit signale une boucle si le dessin change la hauteur pendant l’observation.
    cancelAnimationFrame(frame);
    frame = requestAnimationFrame(() => {
      if (!body.childElementCount || body.querySelector('.plot-control')) plot();
    });
  });
  observer.observe(body);
  signal.addEventListener('abort', () => {
    observer.disconnect();
    cancelAnimationFrame(frame);
  }, { once: true });
  return view;
}
