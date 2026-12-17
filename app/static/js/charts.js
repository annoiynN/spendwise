// Draws the two dashboard charts with Chart.js.
// The numbers come from the server, inside the <script id="chart-data"> tag.

const data = JSON.parse(document.getElementById("chart-data").textContent);
const barColor = getComputedStyle(document.documentElement).getPropertyValue("--chart").trim();

const money = (value) =>
  value.toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 }) +
  " " + data.currency;

function drawBars(canvasId, labels, values, horizontal) {
  const canvas = document.getElementById(canvasId);
  if (!canvas) return; // There is no category chart in a month without expenses.

  const valueAxis = {
    beginAtZero: true,
    border: { display: false },
    grid: { color: "#e6ecea" },
    ticks: { maxTicksLimit: 5 },
  };
  const labelAxis = { grid: { display: false } };

  new Chart(canvas, {
    type: "bar",
    data: {
      labels,
      datasets: [{ data: values, backgroundColor: barColor, borderRadius: 4, maxBarThickness: 24 }],
    },
    options: {
      indexAxis: horizontal ? "y" : "x",
      maintainAspectRatio: false,
      scales: horizontal ? { x: valueAxis, y: labelAxis } : { x: labelAxis, y: valueAxis },
      interaction: { mode: "index", axis: horizontal ? "y" : "x", intersect: false },
      plugins: {
        legend: { display: false },
        tooltip: { displayColors: false, callbacks: { label: (item) => money(item.raw) } },
      },
    },
  });
}

if (window.Chart) {
  // "December 2026" becomes ["Dec", "2026"], which Chart.js shows on two lines.
  const monthLabels = data.months.labels.map((label) => {
    const [month, year] = label.split(" ");
    return [month.slice(0, 3), year];
  });

  Chart.defaults.font.family = getComputedStyle(document.body).fontFamily;
  drawBars("category-chart", data.categories.labels, data.categories.values, true);
  drawBars("month-chart", monthLabels, data.months.values, false);
}
