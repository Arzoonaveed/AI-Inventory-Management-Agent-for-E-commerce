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

/** Muted, professional palette — solid fills only, never gradients. */
export const PALETTE = {
  accent: '#866a43',
  accentFill: 'rgba(134, 106, 67, 0.12)',
  ink: '#5d5850',
  ok: '#3d6b47',
  warn: '#9a6f13',
  danger: '#a83a2e',
  info: '#3f6076',
  grid: 'rgba(226, 221, 210, 0.75)',
};

const TEXT = {
  color: PALETTE.ink,
  font: { family: "'Segoe UI', system-ui, sans-serif", size: 10 },
};

const baseOptions = {
  responsive: true,
  maintainAspectRatio: false,
  animation: { duration: 300 },
  interaction: { mode: 'index', intersect: false },
  plugins: {
    legend: { labels: { ...TEXT, boxWidth: 12, padding: 14, usePointStyle: false } },
    tooltip: {
      backgroundColor: '#26231f',
      titleFont: { size: 11 },
      bodyFont: { size: 11 },
      padding: 9,
      cornerRadius: 2,
      displayColors: true,
    },
  },
  scales: {
    x: { ticks: TEXT, grid: { color: PALETTE.grid }, border: { color: PALETTE.grid } },
    y: { beginAtZero: true, ticks: TEXT, grid: { color: PALETTE.grid }, border: { color: PALETTE.grid } },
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
        x: { beginAtZero: true, ticks: TEXT, grid: { color: PALETTE.grid } },
        y: { ticks: TEXT, grid: { display: false } },
      },
      plugins: { legend: { display: datasets.length < 2 } },
    });
  } else {
    opts = merge(options);
    if (stacked) {
      opts.scales = {
        x: { stacked: true, ticks: TEXT, grid: { color: PALETTE.grid } },
        y: { stacked: true, beginAtZero: true, ticks: TEXT, grid: { color: PALETTE.grid } },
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
        ticks: TEXT, grid: { color: PALETTE.grid }, border: { color: PALETTE.grid },
      },
      y: {
        beginAtZero: true,
        title: yLabel ? { display: true, text: yLabel, ...TEXT } : undefined,
        ticks: TEXT, grid: { color: PALETTE.grid }, border: { color: PALETTE.grid },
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
    cutout: '58%',
    plugins: {
      legend: { position: 'right', labels: { ...TEXT, boxWidth: 12, padding: 12 } },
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
              backgroundColor: colors || ['#866a43', '#3f6076', '#3d6b47', '#9a6f13', '#a83a2e', '#9b8b70', '#6e7a86', '#8a6b6b'],
              borderColor: '#ffffff',
              borderWidth: 1,
              hoverOffset: 3,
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
    backgroundColor: fill ? PALETTE.accentFill : 'transparent',
    borderWidth: 2,
    pointRadius: 0,
    pointHoverRadius: 3,
    tension: 0.25,
    fill,
  };
}

export function barDataset(label, values, color = PALETTE.accent) {
  return {
    label,
    data: values,
    backgroundColor: color,
    borderColor: color,
    borderWidth: 1,
    borderRadius: 1,
    maxBarThickness: 42,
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
