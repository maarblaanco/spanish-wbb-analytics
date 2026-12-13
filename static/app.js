// Render every Plotly figure embedded as <script type="application/json" class="plot-data" data-target="id">.
document.querySelectorAll("script.plot-data").forEach(function (s) {
  var fig = JSON.parse(s.textContent);
  Plotly.newPlot(s.dataset.target, fig.data, fig.layout, {responsive: true, displaylogo: false});
});
