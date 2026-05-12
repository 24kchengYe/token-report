---
name: token-report
description: |
  Analyze and visualize all-time Claude Code token usage from local session data.
  Generates terminal reports and interactive HTML dashboards showing total consumption,
  per-model breakdown, daily/monthly trends, project rankings, cost estimates, and more.

  Trigger on these phrases:
  - "/token-report", "/token-report html", "/token-report json"
  - "token统计", "token消耗", "token用量分析", "token report"
  - "我用了多少token", "token使用报告", "历史用量"
  - "analyze my token usage", "how many tokens have I used"
  - "生成用量报告", "导出token统计"
user-invokable: true
---

# Token Usage Report

Analyze all-time Claude Code token consumption by scanning local session JSONL files and stats-cache.

## How It Works

Data sources:
- `~/.claude/projects/**/*.jsonl` — Every session's full conversation log with per-message `usage` fields
- `~/.claude/stats-cache.json` — Pre-computed daily statistics (may cover dates where JSONL is missing)

The analyzer merges both sources, deduplicates by date, and produces a comprehensive report.

## Commands

Parse the user's input to determine the output mode:

### `/token-report` (default: terminal)

Run the analysis and print a formatted terminal report:

```bash
python -X utf8 "C:\Users\ASUS\.claude\skills\token-report\scripts\analyze.py"
```

Then summarize the key findings to the user in a readable format with the most interesting insights highlighted.

### `/token-report html`

Generate an interactive HTML dashboard and open it in the browser:

```bash
python -X utf8 "C:\Users\ASUS\.claude\skills\token-report\scripts\analyze.py" --json-file "C:\Users\ASUS\token_report_data.json" --quiet
python -X utf8 "C:\Users\ASUS\.claude\skills\token-report\scripts\render_html.py" "C:\Users\ASUS\token_report_data.json" "C:\Users\ASUS\token_usage_report.html"
start "" "C:\Users\ASUS\token_usage_report.html"
```

Tell the user the HTML file location after opening.

### `/token-report json`

Output raw JSON for programmatic use:

```bash
python -X utf8 "C:\Users\ASUS\.claude\skills\token-report\scripts\analyze.py" --json
```

### `/token-report json <filepath>`

Save JSON to a specific file:

```bash
python -X utf8 "C:\Users\ASUS\.claude\skills\token-report\scripts\analyze.py" --json-file "<filepath>" --quiet
```

## After Running

After the terminal report, provide a brief summary highlighting:
1. Total token consumption (in human-readable format like "16.7B")
2. Estimated API cost equivalent
3. The dominant model and its percentage
4. Month-over-month growth trend
5. Any interesting patterns (peak day, favorite hours, top project)

## Notes

- The scan can take 10-30 seconds depending on the number of session files (1000+)
- All data is local — nothing is sent to any server
- Cost estimates use standard Anthropic API pricing for reference only (user pays flat subscription)
- `-X utf8` flag is required on Windows to avoid GBK encoding errors with special characters
- stats-cache data may lag behind JSONL data; JSONL is the authoritative source
