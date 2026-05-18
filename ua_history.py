# ua_history.py - Claude Code Session History
# Place at: C:/Users/<user>/.claude/scripts/ua_history.py
import io, json, sys, re
from datetime import datetime, timedelta
from pathlib import Path

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

HISTORY_FILE = Path.home() / ".claude" / "ua_history.jsonl"

R="\033[0m"; BOLD="\033[1m"; DIM="\033[2m"
ORG="\033[38;5;208m"; WHT="\033[97m"; GRY="\033[90m"; GRN="\033[92m"; RED="\033[91m"

def co(t,col):  return f"{col}{t}{R}"
def vl(s):      return len(re.sub(r'\033\[[0-9;]*m','',s))
def rpad(s,w):  return s+" "*max(0,w-vl(s))
def fmt(n):
    if n>=1_000_000: return f"{n/1_000_000:.1f}M"
    if n>=1_000:     return f"{n/1_000:.1f}k"
    return str(n)
def fmtc(v): return f"${v:.4f}"
def fmtm(s): return f"{int(s//60)}m {int(s%60)}s" if s>=60 else f"{s:.1f}s"

W=86
def hbar(): print(co("\u2500"*W,GRY))
def dbar(): print(co("\u2550"*W,ORG))

def load():
    if not HISTORY_FILE.exists(): return []
    entries=[]
    for line in HISTORY_FILE.read_text(encoding="utf-8").splitlines():
        line=line.strip()
        if not line: continue
        try: entries.append(json.loads(line))
        except: pass
    entries.sort(key=lambda e:(e.get("date",""),e.get("time","")),reverse=True)
    return entries

def render(entries):
    if not entries:
        print(co("\n  No history yet. Run /ua in a session first.\n",ORG))
        return

    now   = datetime.now()
    week  = (now-timedelta(days=7)).strftime("%Y-%m-%d")
    month = (now-timedelta(days=30)).strftime("%Y-%m-%d")

    cost_all    = sum(e["total_cost"]    for e in entries)
    cost_week   = sum(e["total_cost"]    for e in entries if e.get("date","")>=week)
    cost_month  = sum(e["total_cost"]    for e in entries if e.get("date","")>=month)
    avg_session = cost_all/len(entries)
    total_prompts  = sum(e["prompt_count"]   for e in entries)
    total_output   = sum(e.get("total_output",0)  for e in entries)
    total_duration = sum(e.get("total_duration",0) for e in entries)

    # ── Header ────────────────────────────────────────────────────────────────
    print()
    dbar()
    print(co(BOLD+f"  UA HISTORY  \u00b7  {len(entries)} sessions  \u00b7  {now.strftime('%d/%m/%Y %H:%M')}",ORG))
    dbar()
    print()

    # ── Summary totals ─────────────────────────────────────────────────────────
    W4=20
    vals=[fmtc(cost_all), fmtc(cost_week), fmtc(cost_month), fmtc(avg_session)]
    lbls=["ALL TIME",     "LAST 7 DAYS",   "LAST 30 DAYS",   "AVG / SESSION"]
    print("  "+"  ".join(co(f"{v:^{W4}}",ORG) for v in vals))
    print("  "+"  ".join(co(f"{l:^{W4}}",GRY) for l in lbls))
    print()

    # Secondary totals
    s1=rpad(f"  {co(str(total_prompts),WHT)} total prompts",30)
    s2=rpad(f"  {co(fmt(total_output),WHT)} tokens generated",34)
    s3=f"  {co(fmtm(total_duration),WHT)} total API time"
    print(co("  TOTALS  ",GRY+DIM)+co("\u2500"*(W-9),GRY))
    print(f"{s1}{s2}{s3}")
    print()
    hbar()

    # ── Session table ─────────────────────────────────────────────────────────
    print()
    print(co(BOLD+"  SESSIONS",ORG)+co("  newest first",GRY))
    print()
    hdr=f"  {'DATE':<13}  {'TITLE':<30}  {'MODEL':<20}  {'P':>4}  {'COST':>8}  {'CACHE':>5}  {'AVG':>7}"
    print(co(hdr,GRY))
    print()

    max_cost=max(e["total_cost"] for e in entries) or 1

    for e in entries:
        date  = f"{e.get('date','?')} {e.get('time','')}".strip()
        t=e.get("ai_title","Session"); title=(t[:28]+"…") if len(t)>30 else t[:30].ljust(30); title=title.ljust(30)
        model = e.get("model","?")[:20].ljust(20)
        n     = e.get("prompt_count",0)
        cost  = e.get("total_cost",0)
        cache = e.get("cache_pct",0)
        avg   = e.get("avg_cost",0)

        bw  = max(1,round(cost/max_cost*14))
        bar = co("\u2588"*bw,ORG)+co("\u2591"*(14-bw),GRY)
        cc  = GRN if cache>=70 else (ORG if cache>=30 else RED)

        print(f"  {co(date[:13],GRY):<13}  {co(title,WHT)}  {co(model,GRY)}  "
              f"{co(str(n).rjust(4),WHT)}  {co(fmtc(cost).rjust(8),ORG)}  "
              f"{co((str(cache)+'%').rjust(5),cc)}  {co(fmtc(avg).rjust(7),GRY)}")
        print(f"  {' '*13}  [{bar}]")
        print()

    hbar()

    # ── Cost trend ────────────────────────────────────────────────────────────
    chrono=list(reversed(entries))
    if len(chrono)>=2:
        print()
        print(co(BOLD+"  COST TREND  "+co(DIM+"oldest \u2192 newest",GRY),ORG))
        costs=[e["total_cost"] for e in chrono]
        max_c=max(costs) or 1

        # Horizontal bar chart — one row per session
        for i,e in enumerate(chrono):
            cost=e["total_cost"]
            bw=max(1,round(cost/max_c*30))
            bar=co("\u2588"*bw,ORG)
            t=e.get("ai_title","Session"); label=(t[:21]+"…") if len(t)>22 else t[:22]
            print(f"  {co(label[:22],GRY):<24} {bar}  {co(fmtc(cost),WHT)}")

        print()
        first,last_c=costs[0],costs[-1]
        if last_c>first*1.2:   trend=co("\u2197 Getting costlier",RED)
        elif last_c<first*0.8: trend=co("\u2198 Getting cheaper",GRN)
        else:                  trend=co("\u2192 Stable",GRY)
        print(f"  {trend}  {co(' \u2192 '.join(fmtc(c) for c in costs),GRY+DIM)}")
        print()

    dbar()
    print()


if __name__=="__main__":
    render(load())
