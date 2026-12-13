"""Plotly figures, returned as plain dicts so templates can embed them with |tojson."""
import json

import plotly.graph_objects as go

COLOR_A, COLOR_B = "#1d4e89", "#e8590c"   # court blue, ball orange
LAYOUT = dict(margin=dict(l=48, r=16, t=48, b=48), height=340,
              font=dict(family="Barlow, system-ui, sans-serif", size=13, color="#17202e"),
              title=dict(font=dict(family="Barlow Condensed, Barlow, sans-serif", size=20)),
              paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
              xaxis=dict(gridcolor="#e6eaf0", zerolinecolor="#dde2ea"),
              yaxis=dict(gridcolor="#e6eaf0", zerolinecolor="#dde2ea"))


def _to_dict(fig):
    title = fig.layout.title.text
    xt, yt = fig.layout.xaxis.title.text, fig.layout.yaxis.title.text
    fig.update_layout(**LAYOUT)
    fig.update_layout(title_text=title)
    fig.update_xaxes(title_text=xt)
    fig.update_yaxes(title_text=yt)
    return json.loads(fig.to_json())


def scatter_points_minutes(rows, min_games):
    pts = [r for r in rows if r["ppg"] is not None and r["mpg"] is not None
           and (r["games"] or 0) >= min_games]
    fig = go.Figure(go.Scatter(
        x=[r["mpg"] for r in pts], y=[r["ppg"] for r in pts], mode="markers",
        text=[f"{r['name']} ({r['team']}), {r['games']} GP" for r in pts],
        hovertemplate="%{text}<br>MPG %{x:.1f} · PPG %{y:.1f}<extra></extra>",
        marker=dict(color=COLOR_A, size=8, opacity=0.75)))
    fig.update_layout(title="Points vs minutes per game",
                      xaxis_title="Minutes per game", yaxis_title="Points per game")
    return _to_dict(fig)


def scatter_three_point(rows, min_games):
    pts = [r for r in rows if r["pct_3p"] is not None and r["a3"] is not None and (r["games"] or 0) >= min_games]
    fig = go.Figure(go.Scatter(
        x=[r["a3"] for r in pts], y=[r["pct_3p"] for r in pts], mode="markers",
        text=[f"{r['name']} ({r['team']}): {int(r['m3'])}/{int(r['a3'])}" for r in pts],
        hovertemplate="%{text}<br>%{y:.1f}%<extra></extra>",
        marker=dict(color=COLOR_B, size=8, opacity=0.8)))
    fig.update_layout(title="3-point % vs attempts",
                      xaxis_title="3-point attempts (season total)", yaxis_title="3-point %")
    return _to_dict(fig)


def histogram_ppg(rows, min_games):
    vals = [r["ppg"] for r in rows if r["ppg"] is not None and (r["games"] or 0) >= min_games]
    fig = go.Figure(go.Histogram(x=vals, xbins=dict(size=2), marker_color=COLOR_A))
    fig.update_layout(title="Points per game, distribution",
                      xaxis_title="Points per game", yaxis_title="Players")
    return _to_dict(fig)


def compare_bars(comp, keys, title):
    labels = {r["key"]: r["label"] for r in comp["rows"]}
    rows = {r["key"]: r for r in comp["rows"]}
    fig = go.Figure()
    for side, color in (("a", COLOR_A), ("b", COLOR_B)):
        fig.add_bar(name=comp[side]["name"], marker_color=color,
                    x=[labels[k] for k in keys], y=[rows[k][side] for k in keys])
    fig.update_layout(title=title, barmode="group")
    return _to_dict(fig)
