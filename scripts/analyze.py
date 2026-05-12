"""
Claude Code Token Usage Analyzer
Scans all session JSONL files + stats-cache to produce comprehensive usage statistics.
Outputs JSON for downstream rendering (terminal report or HTML).
"""
import json
import os
import sys
import argparse
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

CLAUDE_DIR = Path.home() / ".claude"
PROJECTS_DIR = CLAUDE_DIR / "projects"
STATS_CACHE = CLAUDE_DIR / "stats-cache.json"


def parse_timestamp(ts):
    """Parse various timestamp formats to date string (YYYY-MM-DD)."""
    if ts is None:
        return None
    if isinstance(ts, (int, float)):
        if ts > 1e12:
            ts = ts / 1000
        return datetime.fromtimestamp(ts).strftime("%Y-%m-%d")
    if isinstance(ts, str) and len(ts) >= 10:
        return ts[:10]
    return None


def scan_sessions():
    """Scan all session JSONL files for token usage data."""
    model_totals = defaultdict(lambda: {
        "input_tokens": 0, "output_tokens": 0,
        "cache_read": 0, "cache_creation": 0,
        "total": 0, "api_calls": 0
    })
    daily_tokens = defaultdict(lambda: defaultdict(int))
    daily_total = defaultdict(int)
    project_tokens = defaultdict(int)
    files_scanned = 0
    files_with_data = 0
    assistant_calls = 0

    if not PROJECTS_DIR.exists():
        return {
            "model_totals": {}, "daily_tokens": {}, "daily_total": {},
            "project_tokens": {}, "files_scanned": 0, "files_with_data": 0,
            "assistant_calls": 0
        }

    all_files = list(PROJECTS_DIR.rglob("*.jsonl"))

    for fpath in all_files:
        files_scanned += 1
        rel = fpath.relative_to(PROJECTS_DIR)
        project = rel.parts[0] if len(rel.parts) > 1 else str(rel)
        file_has_data = False

        try:
            with open(fpath, "r", encoding="utf-8", errors="replace") as fp:
                for line in fp:
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        data = json.loads(line)
                    except (json.JSONDecodeError, ValueError):
                        continue

                    if data.get("type") != "assistant":
                        continue

                    msg = data.get("message")
                    if not isinstance(msg, dict):
                        continue

                    usage = msg.get("usage")
                    model = msg.get("model", "unknown")
                    if not usage:
                        continue

                    file_has_data = True
                    assistant_calls += 1

                    inp = usage.get("input_tokens", 0) or 0
                    out = usage.get("output_tokens", 0) or 0
                    cr = usage.get("cache_read_input_tokens", 0) or 0
                    cc = usage.get("cache_creation_input_tokens", 0) or 0
                    total = inp + out + cr + cc

                    mt = model_totals[model]
                    mt["input_tokens"] += inp
                    mt["output_tokens"] += out
                    mt["cache_read"] += cr
                    mt["cache_creation"] += cc
                    mt["total"] += total
                    mt["api_calls"] += 1

                    date_str = parse_timestamp(data.get("timestamp"))
                    if date_str:
                        daily_tokens[date_str][model] += total
                        daily_total[date_str] += total

                    project_tokens[project] += total

        except Exception:
            pass

        if file_has_data:
            files_with_data += 1

    return {
        "model_totals": {k: dict(v) for k, v in model_totals.items()},
        "daily_tokens": {k: dict(v) for k, v in daily_tokens.items()},
        "daily_total": dict(daily_total),
        "project_tokens": dict(project_tokens),
        "files_scanned": files_scanned,
        "files_with_data": files_with_data,
        "assistant_calls": assistant_calls,
    }


def load_stats_cache():
    """Load stats-cache.json for supplementary data."""
    if not STATS_CACHE.exists():
        return {}
    try:
        with open(STATS_CACHE, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def merge_stats_cache(scan, cache):
    """Merge stats-cache dailyModelTokens for dates not in JSONL scan."""
    daily_total = dict(scan["daily_total"])
    daily_tokens = {k: dict(v) for k, v in scan["daily_tokens"].items()}

    for entry in cache.get("dailyModelTokens", []):
        date_str = entry.get("date")
        if not date_str or date_str in daily_total:
            continue
        for model, tokens in entry.get("tokensByModel", {}).items():
            if date_str not in daily_tokens:
                daily_tokens[date_str] = {}
            daily_tokens[date_str][model] = daily_tokens[date_str].get(model, 0) + tokens
            daily_total[date_str] = daily_total.get(date_str, 0) + tokens

    return daily_total, daily_tokens


def merge_model_usage(scan_models, cache):
    """Combine JSONL scan model totals with stats-cache modelUsage."""
    combined = {}
    for model, stats in cache.get("modelUsage", {}).items():
        combined[model] = {
            "input_tokens": stats.get("inputTokens", 0),
            "output_tokens": stats.get("outputTokens", 0),
            "cache_read": stats.get("cacheReadInputTokens", 0),
            "cache_creation": stats.get("cacheCreationInputTokens", 0),
            "api_calls": 0,
            "source": "stats-cache",
        }
        combined[model]["total"] = sum([
            combined[model]["input_tokens"], combined[model]["output_tokens"],
            combined[model]["cache_read"], combined[model]["cache_creation"]
        ])

    for model, stats in scan_models.items():
        if model in combined:
            for k in ["input_tokens", "output_tokens", "cache_read", "cache_creation", "total", "api_calls"]:
                combined[model][k] = combined[model].get(k, 0) + stats.get(k, 0)
            combined[model]["source"] = "both"
        else:
            combined[model] = dict(stats)
            combined[model]["source"] = "jsonl-scan"

    return combined


def estimate_cost(model, stats):
    """Estimate API cost based on standard Anthropic pricing."""
    m = model.lower()
    inp = stats.get("input_tokens", 0)
    out = stats.get("output_tokens", 0)
    cr = stats.get("cache_read", 0)
    cc = stats.get("cache_creation", 0)
    if "opus" in m:
        return (inp * 15 + out * 75 + cr * 1.5 + cc * 18.75) / 1e6
    elif "sonnet" in m:
        return (inp * 3 + out * 15 + cr * 0.30 + cc * 3.75) / 1e6
    elif "haiku" in m:
        return (inp * 0.80 + out * 4 + cr * 0.08 + cc * 1.0) / 1e6
    else:
        return (inp * 2 + out * 10 + cr * 0.2 + cc * 2.5) / 1e6


def classify_model_family(model):
    m = model.lower()
    if "opus" in m:
        return "Claude Opus"
    elif "sonnet" in m:
        return "Claude Sonnet"
    elif "haiku" in m:
        return "Claude Haiku"
    elif "glm" in m:
        return "GLM (Zhipu)"
    elif "minimax" in m:
        return "MiniMax"
    else:
        return "Other"


def decode_project_name(encoded):
    """Decode project directory name back to human-readable path."""
    # C--Users-ASUS-Desktop -> C:/Users/ASUS/Desktop
    # But the encoding is: first -- is :/, rest - are /
    # Actually the pattern is: drive letter, then -- for :/, then - for / or literal hyphens
    # Heuristic: replace first -- with :/, then -- with /
    # The real encoding: each path separator is encoded as -
    # But C--Users means C:/Users (double dash = colon+slash)
    result = encoded
    # First occurrence of -- is drive letter separator
    if "--" in result:
        idx = result.index("--")
        result = result[:idx] + ":/" + result[idx+2:]
    # Remaining single - could be path separators or literal hyphens
    # This is lossy, but good enough for display
    result = result.replace("-", "/")
    return result


def build_report(scan, cache):
    """Build the complete report data structure."""
    daily_total, daily_tokens = merge_stats_cache(scan, cache)
    combined_models = merge_model_usage(scan["model_totals"], cache)

    dates = sorted(daily_total.keys())
    first_date = dates[0] if dates else "N/A"
    last_date = dates[-1] if dates else "N/A"
    active_days = len(dates)

    grand_total = sum(m["total"] for m in combined_models.values())
    grand_input = sum(m["input_tokens"] for m in combined_models.values())
    grand_output = sum(m["output_tokens"] for m in combined_models.values())
    grand_cache_r = sum(m["cache_read"] for m in combined_models.values())
    grand_cache_c = sum(m["cache_creation"] for m in combined_models.values())

    # Cost by model
    cost_by_model = {m: estimate_cost(m, s) for m, s in combined_models.items()}
    total_cost = sum(cost_by_model.values())

    # Model family aggregation
    family_totals = defaultdict(lambda: {"total": 0, "cost": 0.0})
    for model, stats in combined_models.items():
        fam = classify_model_family(model)
        family_totals[fam]["total"] += stats["total"]
        family_totals[fam]["cost"] += cost_by_model.get(model, 0)

    # Monthly aggregation
    monthly = defaultdict(lambda: {"tokens": 0, "days": 0})
    for d, total in daily_total.items():
        month = d[:7]
        monthly[month]["tokens"] += total
        monthly[month]["days"] += 1

    # Top days
    top_days = sorted(daily_total.items(), key=lambda x: -x[1])[:10]
    top_days_detail = []
    for date_str, total in top_days:
        try:
            weekday = datetime.strptime(date_str, "%Y-%m-%d").strftime("%a")
        except ValueError:
            weekday = "?"
        top_models = sorted(daily_tokens.get(date_str, {}).items(), key=lambda x: -x[1])[:2]
        top_days_detail.append({
            "date": date_str, "weekday": weekday, "total": total,
            "top_models": [{"model": m.split("/")[-1], "tokens": t} for m, t in top_models]
        })

    # Top projects
    top_projects = sorted(scan["project_tokens"].items(), key=lambda x: -x[1])[:15]
    top_projects_detail = [
        {"name": decode_project_name(p), "tokens": t,
         "pct": round(t / grand_total * 100, 1) if grand_total > 0 else 0}
        for p, t in top_projects
    ]

    # Hour distribution from stats-cache
    hour_counts = cache.get("hourCounts", {})

    # Longest session
    longest = cache.get("longestSession", {})

    report = {
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "overview": {
            "first_session": cache.get("firstSessionDate", first_date),
            "data_range": f"{first_date} ~ {last_date}",
            "active_days": active_days,
            "total_sessions_cache": cache.get("totalSessions", 0),
            "files_scanned": scan["files_scanned"],
            "files_with_data": scan["files_with_data"],
            "assistant_calls": scan["assistant_calls"],
            "total_messages_cache": cache.get("totalMessages", 0),
        },
        "totals": {
            "grand_total": grand_total,
            "input_tokens": grand_input,
            "output_tokens": grand_output,
            "cache_read": grand_cache_r,
            "cache_creation": grand_cache_c,
            "daily_avg": grand_total // max(active_days, 1),
            "estimated_cost_usd": round(total_cost, 2),
        },
        "models": {
            model: {
                **stats,
                "cost_usd": round(cost_by_model.get(model, 0), 2),
                "family": classify_model_family(model),
            }
            for model, stats in sorted(combined_models.items(), key=lambda x: -x[1]["total"])
        },
        "model_families": {
            fam: {"total": v["total"], "cost_usd": round(v["cost"], 2),
                   "pct": round(v["total"] / grand_total * 100, 1) if grand_total > 0 else 0}
            for fam, v in sorted(family_totals.items(), key=lambda x: -x[1]["total"])
        },
        "monthly": {
            month: {"tokens": v["tokens"], "days": v["days"],
                     "avg_per_day": v["tokens"] // max(v["days"], 1)}
            for month, v in sorted(monthly.items())
        },
        "daily_total": {d: daily_total[d] for d in dates},
        "daily_tokens": {d: dict(daily_tokens[d]) for d in dates},
        "top_days": top_days_detail,
        "top_projects": top_projects_detail,
        "hour_counts": {int(h): c for h, c in hour_counts.items()},
        "longest_session": {
            "session_id": longest.get("sessionId", "N/A"),
            "duration_hours": round(longest.get("duration", 0) / 3600000, 1),
            "messages": longest.get("messageCount", 0),
            "date": longest.get("timestamp", "N/A"),
        } if longest else None,
    }
    return report


def format_num(n):
    """Format large numbers with human-readable suffix."""
    if n >= 1e9:
        return f"{n/1e9:.2f}B"
    if n >= 1e6:
        return f"{n/1e6:.1f}M"
    if n >= 1e3:
        return f"{n/1e3:.1f}K"
    return str(n)


def print_terminal_report(report):
    """Print a nicely formatted terminal report."""
    o = report["overview"]
    t = report["totals"]

    print()
    print("=" * 75)
    print("  CLAUDE CODE TOKEN USAGE REPORT")
    print("=" * 75)

    print(f"\n  [Overview]")
    print(f"  First session:       {o['first_session']}")
    print(f"  Data range:          {o['data_range']}")
    print(f"  Active days:         {o['active_days']}")
    print(f"  Sessions scanned:    {o['files_scanned']} files ({o['files_with_data']} with data)")
    print(f"  API calls (JSONL):   {o['assistant_calls']:,}")

    print(f"\n  [Token Consumption]")
    print(f"  GRAND TOTAL:         {t['grand_total']:>20,}  ({format_num(t['grand_total'])})")
    print(f"    Input tokens:      {t['input_tokens']:>20,}")
    print(f"    Output tokens:     {t['output_tokens']:>20,}")
    print(f"    Cache read:        {t['cache_read']:>20,}")
    print(f"    Cache creation:    {t['cache_creation']:>20,}")
    print(f"  Daily average:       {t['daily_avg']:>20,}  ({format_num(t['daily_avg'])})")

    print(f"\n  [Estimated API Cost]")
    print(f"  ${t['estimated_cost_usd']:,.2f}  (at standard API rates; you pay flat subscription)")

    print(f"\n  [Model Family Summary]")
    for fam, v in report["model_families"].items():
        if v["total"] == 0:
            continue
        print(f"    {fam:<20} {format_num(v['total']):>10}  ({v['pct']:>5.1f}%)  ~${v['cost_usd']:,.2f}")

    print(f"\n  [Per-Model Details]")
    print(f"    {'Model':<38} {'Total':>12} {'Input':>10} {'Output':>10} {'CacheR':>12} {'CacheC':>12} {'Cost':>8}")
    print(f"    {'─'*38} {'─'*12} {'─'*10} {'─'*10} {'─'*12} {'─'*12} {'─'*8}")
    for model, s in report["models"].items():
        if s["total"] == 0:
            continue
        print(f"    {model:<38} {format_num(s['total']):>12} {format_num(s['input_tokens']):>10} "
              f"{format_num(s['output_tokens']):>10} {format_num(s['cache_read']):>12} "
              f"{format_num(s['cache_creation']):>12} ${s['cost_usd']:>7,.0f}")

    print(f"\n  [Monthly Usage]")
    print(f"    {'Month':<10} {'Tokens':>16} {'Days':>6} {'Avg/Day':>14}")
    print(f"    {'─'*10} {'─'*16} {'─'*6} {'─'*14}")
    for month, v in report["monthly"].items():
        print(f"    {month:<10} {v['tokens']:>16,} {v['days']:>6} {format_num(v['avg_per_day']):>14}")

    print(f"\n  [Top 10 Heaviest Days]")
    for d in report["top_days"]:
        detail = ", ".join(f"{m['model']}: {format_num(m['tokens'])}" for m in d["top_models"])
        print(f"    {d['date']} ({d['weekday']}): {format_num(d['total']):>10}  [{detail}]")

    print(f"\n  [Top Projects]")
    for p in report["top_projects"][:10]:
        print(f"    {p['name']:<50} {format_num(p['tokens']):>10} ({p['pct']:>5.1f}%)")

    if report.get("longest_session") and report["longest_session"]["messages"] > 0:
        ls = report["longest_session"]
        print(f"\n  [Longest Session]")
        print(f"    Duration: {ls['duration_hours']:.1f} hours, {ls['messages']:,} messages")
        print(f"    Date:     {ls['date']}")

    print(f"\n  [Session Hours (UTC+8)]")
    hc = report.get("hour_counts", {})
    if hc:
        max_c = max(hc.values()) if hc else 1
        for h in range(24):
            c = hc.get(h, 0)
            bar = "#" * int(c / max(max_c, 1) * 35)
            print(f"    {h:02d}:00  {bar:<35} ({c})")

    print(f"\n{'='*75}")
    print(f"  Generated: {report['generated_at']}")
    print(f"{'='*75}")


def main():
    parser = argparse.ArgumentParser(description="Claude Code Token Usage Analyzer")
    parser.add_argument("--json", action="store_true", help="Output raw JSON")
    parser.add_argument("--json-file", type=str, help="Write JSON report to file")
    parser.add_argument("--quiet", action="store_true", help="Suppress progress messages")
    args = parser.parse_args()

    if not args.quiet:
        print("Scanning session files...", file=sys.stderr, flush=True)

    scan = scan_sessions()
    cache = load_stats_cache()
    report = build_report(scan, cache)

    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    elif args.json_file:
        with open(args.json_file, "w", encoding="utf-8") as f:
            json.dump(report, f, ensure_ascii=False, indent=2)
        if not args.quiet:
            print(f"Report saved to {args.json_file}", file=sys.stderr)
    else:
        print_terminal_report(report)


if __name__ == "__main__":
    main()
