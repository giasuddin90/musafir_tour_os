// Charts (CRM reports, vendor dues, expense report), drawn with the vendored Chart.js from the
// `json_script` data the server wrote (includes/chart.html): stacked horizontal bars
// (crm.reports.chart_data), a pie of shares, counts or taka (core.charts.pie_data) or upright
// columns per period, the marked ones in orange (core.charts.column_data). The canvas has no text to read, so
// the figures stay as text: a list kept for screen readers only once the chart shows
// (`.mf-chart__list`), or the tables beside it. Colours and fonts come from the --mf-* tokens.
import "../../vendor/chartjs-4.6.3/chart.umd.min.js";

// Which chart token fills each part (CLAUDE.md, Charts): won is always orange, lost navy.
const FILLS = {
  won: "--mf-accent",
  lost: "--mf-chart-navy",
  assigned: "--mf-chart-ocean",
  added: "--mf-chart-aqua",
};
// A single-part chart (the pipeline) gives each bar its own colour, in this order.
const RAINBOW = [
  "--mf-chart-sky",
  "--mf-chart-aqua",
  "--mf-chart-ocean",
  "--mf-chart-navy",
  "--mf-chart-gold",
  "--mf-chart-amber",
  "--mf-accent",
];
// Pie slices take these in turn, biggest slice first (orange); the folded "N more" slice is grey.
const PIE = [
  "--mf-accent",
  "--mf-chart-ocean",
  "--mf-chart-aqua",
  "--mf-chart-navy",
  "--mf-chart-gold",
  "--mf-chart-sky",
];
// Slices thinner than this share (%) get no label on the pie; the legend still has it.
const PIE_LABEL_MIN = 6;
// Below this chart width the pie's legend goes underneath instead of beside it.
const PIE_STACK = 420;
// Below this width the names column gets short labels, so the bars keep room.
const NARROW = 576;
const NAME_MAX = 14;

function token(name) {
  return getComputedStyle(document.documentElement).getPropertyValue(name).trim();
}

function shortName(name) {
  return window.innerWidth < NARROW && name.length > NAME_MAX
    ? `${name.slice(0, NAME_MAX - 1)}…`
    : name;
}

// Writes each bar's total (and win rate) just past its end, so the figures read without hovering.
const totalsPlugin = {
  id: "mfTotals",
  afterDatasetsDraw(chart, _args, options) {
    const { ctx } = chart;
    const last = chart.data.datasets.length - 1;
    ctx.save();
    ctx.font = `500 ${options.size}px ${options.family}`;
    ctx.fillStyle = options.color;
    ctx.textBaseline = "middle";
    chart.getDatasetMeta(last).data.forEach((bar, i) => {
      const total = chart.data.datasets.reduce((sum, ds) => sum + ds.data[i], 0);
      const rate = options.rates[i];
      const text = rate === null || rate === undefined ? `${total}` : `${total} · ${rate}%`;
      ctx.fillText(text, bar.x + 8, bar.y);
    });
    ctx.restore();
  },
};

// Relative luminance of a #rrggbb token, to pick dark or light text on a slice.
function luminance(hex) {
  const [r, g, b] = [1, 3, 5].map((i) => {
    const c = parseInt(hex.slice(i, i + 2), 16) / 255;
    return c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
  });
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}

// Writes each slice's share on it, in ink or white, whichever reads better on that colour.
const sharesPlugin = {
  id: "mfShares",
  afterDatasetsDraw(chart, _args, options) {
    const { ctx } = chart;
    const colours = chart.data.datasets[0].backgroundColor;
    ctx.save();
    ctx.font = `600 ${options.size}px ${options.family}`;
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    chart.getDatasetMeta(0).data.forEach((arc, i) => {
      const share = Number(options.shares[i]);
      if (!(share >= PIE_LABEL_MIN)) return;
      const { x, y } = arc.tooltipPosition();
      ctx.fillStyle = luminance(colours[i]) > 0.3 ? options.dark : options.light;
      ctx.fillText(`${options.shares[i]}%`, x, y);
    });
    ctx.restore();
  },
};

function drawPie(root, canvas, data, look) {
  const colours = data.labels.map((_, i) =>
    data.rest && i === data.labels.length - 1 ? token("--mf-ink-3") : token(PIE[i % PIE.length]),
  );
  const side = () => (root.clientWidth < PIE_STACK ? "bottom" : "right");
  // data-legend="off": the tooltip alone names each slice (the page lists them elsewhere).
  const legend = root.dataset.legend !== "off";
  root.classList.add("mf-chart__wrap--pie");
  return new window.Chart(canvas, {
    type: "pie",
    data: {
      labels: data.labels,
      datasets: [
        {
          // Amounts come as decimal strings (never floats on the server); drawing needs numbers.
          data: data.values.map(Number),
          backgroundColor: colours,
          borderColor: look.gap,
          borderWidth: 2,
          hoverOffset: 6,
        },
      ],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      animation: false,
      layout: { padding: 8 },
      onResize(chart) {
        if (!legend) return;
        const position = side();
        if (chart.options.plugins.legend.position !== position) {
          chart.options.plugins.legend.position = position;
          chart.update("none");
        }
      },
      plugins: {
        legend: {
          display: legend,
          position: side(),
          labels: {
            color: look.ink,
            usePointStyle: true,
            pointStyle: "circle",
            boxWidth: 10,
            boxHeight: 10,
            padding: 12,
            font: { family: look.font, size: look.size + 1 },
            generateLabels(chart) {
              const base = window.Chart.overrides.pie.plugins.legend.labels.generateLabels(chart);
              return base.map((item, i) => ({
                ...item,
                text: `${data.labels[i]}  ${data.texts[i]} (${data.shares[i]}%)`,
                strokeStyle: colours[i],
              }));
            },
          },
        },
        tooltip: {
          ...look.tooltip,
          callbacks: {
            label(item) {
              const i = item.dataIndex;
              return ` ${data.texts[i]} (${data.shares[i]}%)`;
            },
          },
        },
        mfShares: {
          shares: data.shares,
          family: look.mono,
          size: look.size,
          dark: look.ink,
          light: token("--mf-surface"),
        },
      },
    },
    plugins: [sharesPlugin],
  });
}

// Axis figures in the South-Asian short form (৳1.5L, ৳2Cr); the tooltip has the exact amount.
function shortTaka(value) {
  const steps = [
    [1e7, "Cr"],
    [1e5, "L"],
    [1e3, "K"],
  ];
  const sign = value < 0 ? "-" : "";
  const amount = Math.abs(value);
  for (const [size, unit] of steps) {
    if (amount >= size) return `${sign}৳${Number((amount / size).toFixed(1))}${unit}`;
  }
  return `${sign}৳${amount}`;
}

function drawColumns(root, canvas, data, look) {
  // Marked columns (the months of the report's period) are orange, the rest ocean.
  const colours = data.marked.map((marked) => token(marked ? "--mf-accent" : "--mf-chart-ocean"));
  root.classList.add("mf-chart__wrap--columns");
  return new window.Chart(canvas, {
    type: "bar",
    data: {
      labels: data.labels,
      datasets: [
        {
          data: data.values.map(Number),
          backgroundColor: colours,
          borderRadius: 4,
          maxBarThickness: 36,
        },
      ],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      animation: false,
      scales: {
        x: {
          border: { display: false },
          grid: { display: false },
          ticks: { color: look.ink2, maxRotation: 0, font: { family: look.mono, size: look.size } },
        },
        y: {
          beginAtZero: true,
          border: { display: false },
          grid: { color: look.line },
          ticks: {
            color: look.ink2,
            maxTicksLimit: 5,
            font: { family: look.mono, size: look.size },
            callback: (value) => shortTaka(value),
          },
        },
      },
      plugins: {
        legend: { display: false },
        tooltip: {
          ...look.tooltip,
          callbacks: { label: (item) => ` ${data.texts[item.dataIndex]}` },
        },
      },
    },
  });
}

export function init(root) {
  const source = document.getElementById(root.dataset.source);
  const canvas = root.querySelector("canvas");
  const Chart = window.Chart;
  if (!source || !canvas || !Chart) return;
  const data = JSON.parse(source.textContent);
  const list = root.parentElement.querySelector(".mf-chart__list");

  const ink2 = token("--mf-ink-2");
  const line = token("--mf-border");
  const surface = token("--mf-surface");
  const gap = getComputedStyle(root.closest(".card") || document.body).backgroundColor;
  const font = token("--mf-font");
  const mono = token("--mf-font-mono");
  const size = 12; // px: Chart.js draws on a canvas, so the ramp step (--mf-text-xs) is written out
  const tooltip = {
    backgroundColor: token("--mf-ink"),
    titleColor: surface,
    bodyColor: surface,
    footerColor: surface,
    padding: 10,
    cornerRadius: 6,
    titleFont: { family: font, weight: 600 },
    bodyFont: { family: font },
    footerFont: { family: font, weight: 500 },
  };

  if (data.kind === "pie") {
    root.hidden = false;
    list?.classList.add("visually-hidden");
    drawPie(root, canvas, data, { gap, font, mono, size, tooltip, ink: token("--mf-ink") });
    return;
  }
  if (data.kind === "columns") {
    root.hidden = false;
    list?.classList.add("visually-hidden");
    drawColumns(root, canvas, data, { font, mono, size, tooltip, ink2, line });
    return;
  }
  const showRates = data.series.some((s) => s.key === "won");
  const totals = data.labels.map((_, i) => data.series.reduce((sum, s) => sum + s.values[i], 0));

  root.style.setProperty("--chart-rows", String(data.labels.length));
  root.hidden = false;
  list?.classList.add("visually-hidden");

  new Chart(canvas, {
    type: "bar",
    data: {
      labels: data.labels,
      datasets: data.series.map((s) => ({
        label: s.label,
        data: s.values,
        backgroundColor: FILLS[s.key]
          ? token(FILLS[s.key])
          : s.values.map((_, i) => token(RAINBOW[i % RAINBOW.length])),
        // Parts are split by a line in the card's own colour, so the gap reads as a gap.
        borderColor: gap,
        borderWidth: 2,
        borderRadius: 6,
        borderSkipped: false,
        barPercentage: 0.7,
        categoryPercentage: 0.9,
        maxBarThickness: 22,
      })),
    },
    options: {
      indexAxis: "y",
      responsive: true,
      maintainAspectRatio: false,
      // The app has no entrance animations (brand guideline).
      animation: false,
      layout: { padding: { right: showRates ? 72 : 32 } },
      scales: {
        x: {
          stacked: true,
          beginAtZero: true,
          suggestedMax: Math.max(...totals, 1),
          border: { display: false },
          grid: { color: line },
          ticks: { color: ink2, precision: 0, font: { family: mono, size } },
        },
        y: {
          stacked: true,
          border: { display: false },
          grid: { display: false },
          ticks: {
            color: ink2,
            autoSkip: false,
            font: { family: font, size: size + 1, weight: 500 },
            callback(value) {
              return shortName(this.getLabelForValue(value));
            },
          },
        },
      },
      plugins: {
        legend: { display: false },
        tooltip: {
          ...tooltip,
          callbacks: {
            footer(items) {
              const rate = showRates ? data.rates[items[0].dataIndex] : null;
              return rate === null || rate === undefined ? "" : `${data.rateLabel}: ${rate}%`;
            },
          },
        },
        mfTotals: { rates: showRates ? data.rates : [], color: token("--mf-ink"), family: mono, size },
      },
    },
    plugins: [totalsPlugin],
  });
}
