import React from 'react';
import {
  Chart as ChartJS,
  CategoryScale,
  LinearScale,
  PointElement,
  LineElement,
  BarElement,
  ArcElement,
  Filler,
  Tooltip,
  Legend,
  Title,
} from 'chart.js';
import { Line, Bar, Doughnut, Scatter } from 'react-chartjs-2';

ChartJS.register(CategoryScale, LinearScale, PointElement, LineElement, BarElement, ArcElement, Filler, Tooltip, Legend, Title);

/** Coordinated analytics palette — colour carries meaning, never decoration. */
export const PALETTE = {
  accent: '#1f6f68',
  accentFill: 'rgba(31, 111, 104, 0.13)',
  ink: '#52666d',
  ok: '#2e7853',
  warn: '#a5711d',
  danger: '#ab4a3c',
  info: '#3b6d8d',
  grid: 'rgba(223, 231, 229, 0.85)',
  series: ['#1f6f68', '#3b6d8d', '#a5711d', '#7d6b8a', '#2e7853', '#ab4a3c', '#5f7f8a', '#8c7a5b'],
};

const TEXT = {
  color: PALETTE.ink,
  font: { family: "'IBM Plex Sans', 'Segoe UI', system-ui, sans-serif", size: 10 },
};

const baseOptions = {
  responsive: true,
  maintainAspectRatio: false,
  animation: { duration: 260 },
  interaction: { mode: 'index', intersect: false },
  plugins: {
    legend: {
      labels: {
        ...TEXT,
        boxWidth: 8,
        boxHeight: 8,
        padding: 16,
        usePointStyle: true,
        pointStyle: 'rectRounded',
      },
    },
    tooltip: {
      backgroundColor: '#15262d',
      titleFont: { family: TEXT.font.family, size: 11, weight: '600' },
      bodyFont: { family: TEXT.font.family, size: 11 },
      titleColor: '#ffffff',
      bodyColor: '#dbe7e7',
      padding: 10,
      cornerRadius: 8,
      caretSize: 5,
      displayColors: true,
      boxWidth: 8,
      boxHeight: 8,
      boxPadding: 4,
      usePointStyle: true,
    },
  },
  scales: {
    x: {
      ticks: { ...TEXT, maxRotation: 0, autoSkipPadding: 12 },
      grid: { color: PALETTE.grid, drawTicks: false },
      border: { display: false },
    },
    y: {
      beginAtZero: true,
      ticks: { ...TEXT, padding: 6 },
      grid: { color: PALETTE.grid, drawTicks: false },
      border: { display: false },
    },
  },
};

const merge = (overrides = {}) => ({
  ...baseOptions,
  ...overrides,
  plugins: { ...baseOptions.plugins, ...(overrides.plugins || {}) },
  scales: { ...baseOptions.scales, ...(overrides.scales || {}) },
});

export function LineChart({ labels, datasets, height = 'chart-md', options, title }) {
  return (
    <div className={`chart-box ${height}`}>
      <Line
        data={{ labels, datasets }}
        options={merge({
          ...options,
          plugins: { ...(options?.plugins || {}), title: title ? { display: true, text: title, ...TEXT, font: { size: 12, weight: '600' } } : undefined },
        })}
      />
    </div>
  );
}

export function BarChart({ labels, datasets, height = 'chart-md', options, horizontal = false, stacked = false }) {
  let opts;
  if (horizontal) {
    opts = merge({
      indexAxis: 'y',
      scales: {
        x: { beginAtZero: true, ticks: TEXT, grid: { color: PALETTE.grid }, border: { display: false } },
        y: { ticks: { ...TEXT, autoSkip: false }, grid: { display: false }, border: { display: false } },
      },
      plugins: { legend: { display: datasets.length < 2 } },
    });
  } else {
    opts = merge(options);
    if (stacked) {
      opts.scales = {
        x: { stacked: true, ticks: TEXT, grid: { display: false }, border: { display: false } },
        y: { stacked: true, beginAtZero: true, ticks: TEXT, grid: { color: PALETTE.grid }, border: { display: false } },
      };
    }
  }
  return (
    <div className={`chart-box ${height}`}>
      <Bar data={{ labels, datasets }} options={opts} />
    </div>
  );
}

/** Scatter for Pareto views (accuracy vs cost/latency). Points may carry
 *  extra fields (e.g. model) for the tooltip callback. */
export function ScatterPlot({ datasets, xLabel, yLabel, height = 'chart-md', tooltipLabel }) {
  const opts = merge({
    interaction: { mode: 'nearest', intersect: true },
    plugins: {
      tooltip: {
        ...baseOptions.plugins.tooltip,
        callbacks: tooltipLabel ? { label: tooltipLabel } : undefined,
      },
    },
      scales: {
        x: {
          title: xLabel ? { display: true, text: xLabel, ...TEXT } : undefined,
          ticks: TEXT, grid: { color: PALETTE.grid }, border: { display: false },
        },
        y: {
          beginAtZero: true,
          title: yLabel ? { display: true, text: yLabel, ...TEXT } : undefined,
          ticks: TEXT, grid: { color: PALETTE.grid }, border: { display: false },
        },
      },
  });
  return (
    <div className={`chart-box ${height}`}>
      <Scatter data={{ datasets }} options={opts} />
    </div>
  );
}

export function DoughnutChart({ labels, values, height = 'chart-md', colors, title }) {
  const opts = merge({
    scales: {},
    cutout: '64%',
    plugins: {
      legend: {
        position: 'right',
        labels: { ...TEXT, boxWidth: 8, boxHeight: 8, padding: 13, usePointStyle: true, pointStyle: 'rectRounded' },
      },
      title: title ? { display: true, text: title, ...TEXT, font: { size: 12, weight: '600' } } : undefined,
    },
  });
  return (
    <div className={`chart-box ${height}`}>
      <Doughnut
        data={{
          labels,
          datasets: [
            {
              data: values,
              backgroundColor: colors || PALETTE.series,
              borderColor: '#ffffff',
              borderWidth: 2,
              hoverOffset: 4,
            },
          ],
        }}
        options={opts}
      />
    </div>
  );
}

export function lineDataset(label, values, color = PALETTE.accent, fill = true) {
  return {
    label,
    data: values,
    borderColor: color,
    backgroundColor: fill ? `${color}1f` : 'transparent',
    borderWidth: 2,
    pointRadius: 0,
    pointBackgroundColor: color,
    pointHoverRadius: 4,
    tension: 0.3,
    fill,
  };
}

export function barDataset(label, values, color = PALETTE.accent) {
  return {
    label,
    data: values,
    backgroundColor: color,
    borderColor: color,
    borderWidth: 0,
    borderRadius: 4,
    maxBarThickness: 30,
  };
}

export function scatterDataset(label, points, color = PALETTE.info) {
  return {
    label,
    data: points,
    backgroundColor: color,
    borderColor: color,
    pointRadius: 5,
    pointHoverRadius: 7,
  };
}
