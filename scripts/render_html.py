"""
Render the token usage report JSON as an interactive HTML dashboard.
Usage: python render_html.py <report.json> <output.html>
"""
import json
import sys
from pathlib import Path


def render(report: dict) -> str:
    """Generate HTML dashboard from report JSON."""

    overview = report["overview"]
    totals = report["totals"]
    models = report["models"]
    families = report["model_families"]
    monthly = report["monthly"]
    daily = report["daily_total"]
    top_days = report["top_days"]
    top_projects = report["top_projects"]
    hours = report.get("hour_counts", {})
    longest = report.get("longest_session")

    grand_total = totals["grand_total"]

    def fmt(n):
        if n >= 1e9: return f"{n/1e9:.2f}B"
        if n >= 1e6: return f"{n/1e6:.1f}M"
        if n >= 1e3: return f"{n/1e3:.1f}K"
        return str(n)

    # Model table rows
    model_rows = ""
    for model, s in models.items():
        if s["total"] == 0:
            continue
        model_rows += f"""<tr>
            <td style="text-align:left">{model}</td>
            <td>{s['total']:,}</td><td>{s['input_tokens']:,}</td>
            <td>{s['output_tokens']:,}</td><td>{s['cache_read']:,}</td>
            <td>{s['cache_creation']:,}</td><td>${s['cost_usd']:,.0f}</td></tr>"""

    # Monthly table rows
    monthly_rows = ""
    for month, v in monthly.items():
        monthly_rows += f"""<tr><td style="text-align:left">{month}</td>
            <td>{v['tokens']:,}</td><td>{v['days']}</td><td>{fmt(v['avg_per_day'])}</td></tr>"""

    # Top days list
    top_days_items = ""
    for d in top_days:
        detail = ", ".join(f"{m['model']}: {fmt(m['tokens'])}" for m in d["top_models"])
        top_days_items += f'<li><strong>{d["date"]}</strong> ({d["weekday"]}): {fmt(d["total"])} <span style="color:#8b8ba7">[{detail}]</span></li>'

    # Top projects list
    top_projects_items = ""
    for p in top_projects[:10]:
        bar_w = p["pct"] * 3
        top_projects_items += f'''<li>
            <span class="proj-name">{p["name"]}</span>
            <span class="proj-bar"><span style="width:{bar_w}px"></span></span>
            <span class="proj-val">{fmt(p["tokens"])} ({p["pct"]}%)</span></li>'''

    # Daily chart data
    daily_labels = json.dumps(list(daily.keys()))
    daily_values = json.dumps(list(daily.values()))

    # Monthly chart
    monthly_labels = json.dumps(list(monthly.keys()))
    monthly_values = json.dumps([v["tokens"] for v in monthly.values()])

    # Family pie
    family_labels = json.dumps(
        [f"{f} ({v['pct']}%)" for f, v in families.items() if v["total"] > 0])
    family_values = json.dumps(
        [v["total"] for v in families.values() if v["total"] > 0])

    # Token type pie
    token_type_labels = json.dumps([
        f"Cache Read ({round(totals['cache_read']/max(grand_total,1)*100,1)}%)",
        f"Cache Creation ({round(totals['cache_creation']/max(grand_total,1)*100,1)}%)",
        f"Input ({round(totals['input_tokens']/max(grand_total,1)*100,1)}%)",
        f"Output ({round(totals['output_tokens']/max(grand_total,1)*100,1)}%)",
    ])
    token_type_values = json.dumps([
        totals["cache_read"], totals["cache_creation"],
        totals["input_tokens"], totals["output_tokens"]
    ])

    # Hour chart
    hour_labels = json.dumps([f"{h}:00" for h in range(24)])
    hour_values = json.dumps([hours.get(str(h), hours.get(h, 0)) for h in range(24)])

    # Project chart
    proj_chart_labels = json.dumps([p["name"][:30] for p in top_projects[:10]])
    proj_chart_values = json.dumps([p["tokens"] for p in top_projects[:10]])

    # Fun facts
    books = grand_total // 333000 if grand_total > 0 else 0
    fav_model = max(families.items(), key=lambda x: x[1]["total"])[0] if families else "N/A"
    fav_pct = max(families.values(), key=lambda x: x["total"])["pct"] if families else 0
    peak_day = top_days[0] if top_days else {"date": "N/A", "total": 0}

    longest_dur = longest["duration_hours"] if longest else 0
    longest_msgs = longest["messages"] if longest else 0

    html = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Claude Code Token Usage Report</title>
<script src="https://cdn.jsdelivr.net/npm/chart.js@4.4.4/dist/chart.umd.min.js"></script>
<style>
*{{margin:0;padding:0;box-sizing:border-box}}
body{{font-family:'Segoe UI',-apple-system,sans-serif;background:#0a0a0f;color:#e0e0e0;min-height:100vh}}
.header{{background:linear-gradient(135deg,#1a1a2e 0%,#16213e 50%,#0f3460 100%);padding:40px 32px;border-bottom:1px solid #2a2a4a}}
.header h1{{font-size:32px;font-weight:700;color:#fff;margin-bottom:8px}}
.header .subtitle{{color:#8b8ba7;font-size:14px}}
.container{{max-width:1400px;margin:0 auto;padding:24px}}
.stats-grid{{display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:16px;margin-bottom:32px}}
.stat-card{{background:#12121a;border:1px solid #2a2a3a;border-radius:12px;padding:20px}}
.stat-card .label{{color:#8b8ba7;font-size:12px;text-transform:uppercase;letter-spacing:1px;margin-bottom:8px}}
.stat-card .value{{font-size:28px;font-weight:700;color:#fff}}
.stat-card .value.hl{{background:linear-gradient(135deg,#667eea,#764ba2);-webkit-background-clip:text;-webkit-text-fill-color:transparent}}
.stat-card .sub{{color:#666;font-size:12px;margin-top:4px}}
.chart-section{{background:#12121a;border:1px solid #2a2a3a;border-radius:12px;padding:24px;margin-bottom:24px}}
.chart-section h2{{font-size:18px;font-weight:600;margin-bottom:16px;color:#fff}}
.chart-row{{display:grid;grid-template-columns:1fr 1fr;gap:24px;margin-bottom:24px}}
@media(max-width:900px){{.chart-row{{grid-template-columns:1fr}}}}
.tbl{{width:100%;border-collapse:collapse;margin-top:12px}}
.tbl th,.tbl td{{padding:10px 12px;text-align:right;border-bottom:1px solid #1a1a2a;font-size:13px}}
.tbl th{{color:#8b8ba7;font-weight:500;text-transform:uppercase;font-size:11px;letter-spacing:.5px}}
.tbl td:first-child,.tbl th:first-child{{text-align:left}}
.tbl tr:hover{{background:#1a1a2a}}
.cost-banner{{background:linear-gradient(135deg,#667eea22,#764ba222);border:1px solid #667eea44;border-radius:12px;padding:24px;text-align:center;margin-bottom:24px}}
.cost-banner .cv{{font-size:48px;font-weight:800;background:linear-gradient(135deg,#667eea,#764ba2);-webkit-background-clip:text;-webkit-text-fill-color:transparent}}
.cost-banner .cn{{color:#8b8ba7;font-size:13px;margin-top:8px}}
ul.top-list{{list-style:none;padding:0}}
ul.top-list li{{padding:8px 0;border-bottom:1px solid #1a1a2a;font-size:13px}}
ul.proj-list{{list-style:none;padding:0}}
ul.proj-list li{{display:flex;align-items:center;gap:12px;padding:8px 0;border-bottom:1px solid #1a1a2a;font-size:13px}}
.proj-name{{flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}}
.proj-bar{{width:100px;height:8px;background:#1a1a2a;border-radius:4px;overflow:hidden;flex-shrink:0}}
.proj-bar span{{display:block;height:100%;background:linear-gradient(90deg,#667eea,#764ba2);border-radius:4px}}
.proj-val{{min-width:130px;text-align:right;color:#8b8ba7;flex-shrink:0}}
.footer{{text-align:center;color:#444;font-size:12px;padding:32px}}
.fun-grid{{display:grid;grid-template-columns:1fr 1fr 1fr;gap:16px}}
@media(max-width:900px){{.fun-grid{{grid-template-columns:1fr}}}}
</style>
</head>
<body>
<div class="header">
  <h1>Claude Code Token Usage Report</h1>
  <div class="subtitle">Period: {overview['data_range']} | Generated: {report['generated_at']}</div>
</div>
<div class="container">

<div class="stats-grid">
  <div class="stat-card"><div class="label">Total Tokens</div><div class="value hl">{fmt(grand_total)}</div><div class="sub">{grand_total:,}</div></div>
  <div class="stat-card"><div class="label">Active Days</div><div class="value">{overview['active_days']}</div><div class="sub">from first session</div></div>
  <div class="stat-card"><div class="label">Sessions</div><div class="value">{overview['files_scanned']:,}</div><div class="sub">JSONL files scanned</div></div>
  <div class="stat-card"><div class="label">API Calls</div><div class="value">{overview['assistant_calls']:,}</div><div class="sub">assistant responses</div></div>
  <div class="stat-card"><div class="label">Avg / Day</div><div class="value">{fmt(totals['daily_avg'])}</div><div class="sub">{totals['daily_avg']:,} tokens</div></div>
  <div class="stat-card"><div class="label">Peak Day</div><div class="value">{fmt(peak_day['total'])}</div><div class="sub">{peak_day['date']}</div></div>
</div>

<div class="cost-banner">
  <div style="color:#8b8ba7;font-size:13px;margin-bottom:4px">Estimated API Cost (at standard pay-per-token rates)</div>
  <div class="cv">${totals['estimated_cost_usd']:,.0f}</div>
  <div class="cn">You pay a flat subscription fee &mdash; this is the equivalent API cost for reference</div>
</div>

<div class="chart-row">
  <div class="chart-section"><h2>Daily Token Usage</h2><canvas id="dailyChart" height="300"></canvas></div>
  <div class="chart-section"><h2>Monthly Token Usage</h2><canvas id="monthlyChart" height="300"></canvas></div>
</div>

<div class="chart-row">
  <div class="chart-section"><h2>Model Family Distribution</h2><canvas id="modelPie" height="300"></canvas></div>
  <div class="chart-section"><h2>Token Type Breakdown</h2><canvas id="tokenTypePie" height="300"></canvas></div>
</div>

<div class="chart-section">
  <h2>Per-Model Details</h2>
  <table class="tbl"><thead><tr>
    <th>Model</th><th>Total Tokens</th><th>Input</th><th>Output</th><th>Cache Read</th><th>Cache Creation</th><th>Est. Cost</th>
  </tr></thead><tbody>{model_rows}</tbody></table>
</div>

<div class="chart-section">
  <h2>Monthly Breakdown</h2>
  <table class="tbl"><thead><tr>
    <th>Month</th><th>Tokens</th><th>Active Days</th><th>Avg/Day</th>
  </tr></thead><tbody>{monthly_rows}</tbody></table>
</div>

<div class="chart-row">
  <div class="chart-section"><h2>Top Projects</h2><canvas id="projectBar" height="350"></canvas></div>
  <div class="chart-section"><h2>Session Start Hour (UTC+8)</h2><canvas id="hourChart" height="350"></canvas></div>
</div>

<div class="chart-row">
  <div class="chart-section">
    <h2>Top 10 Heaviest Days</h2>
    <ul class="top-list">{top_days_items}</ul>
  </div>
  <div class="chart-section">
    <h2>Top 10 Projects</h2>
    <ul class="proj-list">{top_projects_items}</ul>
  </div>
</div>

<div class="chart-section">
  <h2>Fun Facts</h2>
  <div class="fun-grid">
    <div class="stat-card"><div class="label">Longest Session</div><div class="value" style="font-size:22px">{longest_dur:.0f} hrs</div><div class="sub">{longest_msgs:,} messages</div></div>
    <div class="stat-card"><div class="label">Equivalent Books</div><div class="value" style="font-size:22px">~{books:,}</div><div class="sub">at ~333K tokens/book</div></div>
    <div class="stat-card"><div class="label">Favorite Model</div><div class="value" style="font-size:22px">{fav_model}</div><div class="sub">{fav_pct}% of all tokens</div></div>
  </div>
</div>

</div>
<div class="footer">Generated by /token-report skill | Data from local Claude Code session files</div>

<script>
const C={{o:'#667eea',s:'#764ba2',h:'#f093fb',x:'#4ecdc4',g:'#1a1a2a',t:'#8b8ba7'}};
Chart.defaults.color=C.t;Chart.defaults.borderColor=C.g;
Chart.defaults.font.family="'Segoe UI',sans-serif";

new Chart(document.getElementById('dailyChart'),{{
  type:'bar',
  data:{{labels:{daily_labels},datasets:[{{
    data:{daily_values},
    backgroundColor:{daily_values}.map(v=>v>5e8?C.o:v>1e8?C.s:'#3a3a5a'),
    borderRadius:2,barPercentage:.85
  }}]}},
  options:{{responsive:true,plugins:{{legend:{{display:false}}}},
    scales:{{x:{{display:false}},y:{{ticks:{{callback:v=>(v/1e9).toFixed(1)+'B'}},grid:{{color:C.g}}}}}}
  }}
}});

new Chart(document.getElementById('monthlyChart'),{{
  type:'bar',
  data:{{labels:{monthly_labels},datasets:[{{
    data:{monthly_values},
    backgroundColor:{monthly_values}.map((_,i,a)=>{{const r=i/Math.max(a.length-1,1);return `hsl(${{270-r*30}},60%,${{35+r*20}}%)`}}),
    borderRadius:6,barPercentage:.6
  }}]}},
  options:{{responsive:true,plugins:{{legend:{{display:false}}}},
    scales:{{y:{{ticks:{{callback:v=>(v/1e9).toFixed(1)+'B'}},grid:{{color:C.g}}}}}}
  }}
}});

new Chart(document.getElementById('modelPie'),{{
  type:'doughnut',
  data:{{labels:{family_labels},datasets:[{{data:{family_values},backgroundColor:[C.o,C.s,C.h,C.x,'#e8a87c','#95e1d3'],borderWidth:0}}]}},
  options:{{responsive:true,cutout:'60%',plugins:{{legend:{{position:'bottom',labels:{{padding:16,usePointStyle:true}}}}}}}}
}});

new Chart(document.getElementById('tokenTypePie'),{{
  type:'doughnut',
  data:{{labels:{token_type_labels},datasets:[{{data:{token_type_values},backgroundColor:[C.o,C.s,C.h,C.x],borderWidth:0}}]}},
  options:{{responsive:true,cutout:'60%',plugins:{{legend:{{position:'bottom',labels:{{padding:16,usePointStyle:true}}}}}}}}
}});

new Chart(document.getElementById('projectBar'),{{
  type:'bar',
  data:{{labels:{proj_chart_labels},datasets:[{{data:{proj_chart_values},backgroundColor:C.o,borderRadius:4,barPercentage:.7}}]}},
  options:{{indexAxis:'y',responsive:true,plugins:{{legend:{{display:false}}}},
    scales:{{x:{{ticks:{{callback:v=>(v/1e9).toFixed(1)+'B'}},grid:{{color:C.g}}}}}}
  }}
}});

new Chart(document.getElementById('hourChart'),{{
  type:'bar',
  data:{{labels:{hour_labels},datasets:[{{data:{hour_values},
    backgroundColor:{hour_values}.map(v=>v>15?C.o:v>10?C.s:'#3a3a5a'),borderRadius:3,barPercentage:.7}}]}},
  options:{{responsive:true,plugins:{{legend:{{display:false}}}},scales:{{y:{{grid:{{color:C.g}}}}}}}}
}});
</script>
</body></html>"""
    return html


def main():
    if len(sys.argv) < 3:
        print("Usage: python render_html.py <report.json> <output.html>")
        sys.exit(1)

    with open(sys.argv[1], "r", encoding="utf-8") as f:
        report = json.load(f)

    html = render(report)
    with open(sys.argv[2], "w", encoding="utf-8") as f:
        f.write(html)

    print(f"HTML report saved to {sys.argv[2]}")


if __name__ == "__main__":
    main()
