# ua_data.py - Claude Code Usage Analytics
# Place at: C:/Users/<user>/.claude/scripts/ua_data.py
import io, json, sys, os, re
from collections import defaultdict
from datetime import datetime
from pathlib import Path

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

CLAUDE_DIR   = Path.home() / ".claude" / "projects"
HISTORY_FILE = Path.home() / ".claude" / "ua_history.jsonl"
CTX_WINDOW   = 200_000
PRICING = {
    "input":       3.00 / 1_000_000,
    "output":     15.00 / 1_000_000,
    "cache_read":  0.30 / 1_000_000,
    "cache_write": 3.75 / 1_000_000,
}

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
def strip_tags(t): return re.sub(r'<[^>]+>','',t).strip()

def parse_ts(s):
    if not s or not isinstance(s,str): return None
    try: return datetime.fromisoformat(s.replace("Z","+00:00"))
    except: return None

def get_text(e):
    msg=e.get("message")
    if not isinstance(msg,dict): return ""
    c=msg.get("content","")
    if isinstance(c,str): return strip_tags(c.strip())
    if isinstance(c,list):
        return strip_tags(" ".join(x.get("text","") for x in c
                          if isinstance(x,dict) and x.get("type")=="text").strip())
    return ""

def find_pid(byid,uuid,d=0):
    if d>40 or not uuid: return None
    e=byid.get(uuid)
    if not isinstance(e,dict): return None
    p=e.get("promptId")
    return p if p else find_pid(byid,e.get("parentUuid",""),d+1)

def find_session(cwd):
    files=list(CLAUDE_DIR.rglob("*.jsonl"))
    if not files: return None
    slug=Path(cwd).name.lower()
    proj=[f for f in files if slug in str(f.parent).lower()]
    return max(proj if proj else files,key=lambda f:f.stat().st_mtime)

def parse(filepath):
    byid={}; prompts={}; ordered=[]
    ai_title=""; model="unknown"

    with open(filepath,encoding="utf-8",errors="replace") as f:
        for raw in f:
            raw=raw.strip()
            if not raw: continue
            try: e=json.loads(raw)
            except: continue
            if not isinstance(e,dict): continue

            uid=e.get("uuid")
            if uid: byid[uid]=e
            etype=e.get("type")

            if etype=="ai-title":
                ai_title=e.get("aiTitle","")

            if etype=="user" and not e.get("toolUseResult"):
                pid=e.get("promptId"); text=get_text(e)
                # Skip /ua calls from the prompt list
                if re.match(r'^\/?(ua(-history)?(\s|$))', text.strip()):
                    continue
                if pid and text and pid not in prompts:
                    prompts[pid]={
                        "text":text[:140],"model":"",
                        "user_ts":e.get("timestamp"),"last_ts":None,
                        "input":0,"output":0,"cache_read":0,"cache_write":0,
                        "web":0,"iterations":0,"tool_calls":0,
                        "stop_reason":"end_turn","truncated":False,
                    }
                    ordered.append(pid)

            if etype=="user" and e.get("toolUseResult"):
                pid=e.get("promptId")
                if pid and pid in prompts:
                    prompts[pid]["tool_calls"]+=1

            if etype=="assistant":
                msg=e.get("message")
                if not isinstance(msg,dict): continue
                usage=msg.get("usage")
                if not isinstance(usage,dict): continue
                m=msg.get("model") or ""
                if m: model=m
                stop=msg.get("stop_reason","end_turn")
                iters=usage.get("iterations") or []
                iter_count=len(iters) if isinstance(iters,list) else 0
                pid=e.get("promptId") or find_pid(byid,e.get("parentUuid",""))
                if pid and pid in prompts:
                    p=prompts[pid]
                    p["input"]      +=usage.get("input_tokens",0) or 0
                    p["output"]     +=usage.get("output_tokens",0) or 0
                    p["cache_read"] +=usage.get("cache_read_input_tokens",0) or 0
                    p["cache_write"]+=usage.get("cache_creation_input_tokens",0) or 0
                    st=usage.get("server_tool_use") or {}
                    if isinstance(st,dict): p["web"]+=st.get("web_search_requests",0) or 0
                    p["iterations"]+=iter_count
                    if m: p["model"]=m
                    if e.get("timestamp"): p["last_ts"]=e.get("timestamp")
                    if stop=="max_tokens": p["truncated"]=True
                    if p["stop_reason"]!="max_tokens": p["stop_reason"]=stop

    rows=[]
    for pid in ordered:
        p=prompts[pid]
        if not p["output"]: continue
        t1,t2=parse_ts(p["user_ts"]),parse_ts(p["last_ts"])
        dur=round((t2-t1).total_seconds(),1) if t1 and t2 else None
        cost=(p["input"]*PRICING["input"]+p["output"]*PRICING["output"]
             +p["cache_read"]*PRICING["cache_read"]+p["cache_write"]*PRICING["cache_write"])
        denom=p["input"]+p["cache_read"]+p["cache_write"]
        cpct=round(p["cache_read"]/denom*100) if denom else 0
        ctx=p["input"]+p["cache_read"]
        rows.append({
            "text":       p["text"],
            "input":      p["input"],
            "output":     p["output"],
            "cache_read": p["cache_read"],
            "cache_write":p["cache_write"],
            "ctx":        ctx,
            "ctx_pct":    round(ctx/CTX_WINDOW*100,1),
            "cache_pct":  cpct,
            "cost":       round(cost,5),
            "duration":   dur,
            "web":        p["web"],
            "iterations": p["iterations"],
            "tool_calls": p["tool_calls"],
            "truncated":  p["truncated"],
        })

    n=len(rows); tc=sum(r["cost"] for r in rows)
    tcr=sum(r["cache_read"] for r in rows)
    tcw=sum(r["cache_write"] for r in rows)
    td=sum(r["duration"] for r in rows if r["duration"])
    tw=sum(r["web"] for r in rows)
    denom=sum(r["input"]+r["cache_read"] for r in rows)
    cache_pct=round(tcr/denom*100,1) if denom else 0

    last=rows[0] if rows else None
    last_ctx=last["ctx"] if last else 0
    last_ctx_pct=last["ctx_pct"] if last else 0
    last_ctx_rem=max(0,CTX_WINDOW-last_ctx)

    # Trend: rows is oldest-first here, no reversal needed
    trend=None; trend_str=""
    if n>=3:
        costs=[r["cost"] for r in rows]
        first,last_c=costs[0],costs[-1]
        trend_str=" \u2192 ".join(fmtc(c) for c in costs)
        if last_c>first*1.3:   trend="up"
        elif last_c<first*0.7: trend="down"
        else:                  trend="flat"

    return {
        "ai_title":     ai_title or "Session",
        "model":        model,
        "generated_at": datetime.now().strftime("%d/%m/%Y %H:%M"),
        "prompt_count": n,
        "total_cost":   round(tc,4),
        "total_output": sum(r["output"] for r in rows),
        "total_duration": round(td,1),
        "total_web":    tw,
        "cache_pct":    cache_pct,
        "avg_cost":     round(tc/n,4) if n else 0,
        "avg_duration": round(td/n,1) if n else 0,
        "last_ctx":     last_ctx,
        "last_ctx_pct": last_ctx_pct,
        "last_ctx_rem": last_ctx_rem,
        "trend":        trend,
        "trend_str":    trend_str,
        "total_cache_read":  tcr,
        "total_cache_write": tcw,
        "prompts":      list(reversed(rows)),
    }


def save_history(data, session_id):
    entry={
        "session_id":    session_id,
        "date":          datetime.now().strftime("%Y-%m-%d"),
        "time":          datetime.now().strftime("%H:%M"),
        "ai_title":      data["ai_title"],
        "model":         data["model"],
        "prompt_count":  data["prompt_count"],
        "total_cost":    data["total_cost"],
        "total_output":  data["total_output"],
        "total_duration":data["total_duration"],
        "cache_pct":     data["cache_pct"],
        "avg_cost":      data["avg_cost"],
    }
    existing=[]
    if HISTORY_FILE.exists():
        for line in HISTORY_FILE.read_text(encoding="utf-8").splitlines():
            line=line.strip()
            if not line: continue
            try:
                e=json.loads(line)
                if e.get("session_id")!=session_id:
                    existing.append(e)
            except: pass
    existing.append(entry)
    HISTORY_FILE.write_text(
        "\n".join(json.dumps(e,ensure_ascii=False) for e in existing)+"\n",
        encoding="utf-8"
    )


W=86
def hbar(): print(co("\u2500"*W,GRY))
def dbar(): print(co("\u2550"*W,ORG))

def ctx_bar(pct,width=34):
    filled=max(0,min(width,round(pct/100*width)))
    col=GRN if pct<40 else (ORG if pct<75 else RED)
    return co("\u2588"*filled,col)+co("\u2591"*(width-filled),GRY)


def render(d):
    rows=d["prompts"]; n=d["prompt_count"]; tc=d["total_cost"]
    tcr=d["total_cache_read"]; tcw=d["total_cache_write"]

    print()
    dbar()
    print(co(BOLD+f"  UA  \u00b7  {d['ai_title']}  \u00b7  {d['model']}  \u00b7  {d['generated_at']}",ORG))
    dbar()
    print(co(f"  {n} prompts  \u00b7  {fmtc(tc)}  \u00b7  {d['total_duration']}s  \u00b7  "
             f"{d['cache_pct']}% cache  \u00b7  ~{fmtc(d['avg_cost'])}/prompt"
             f"{'  \u00b7  '+str(d['total_web'])+' web search(es)' if d['total_web'] else ''}",GRY))
    print(co("  Session & weekly limits \u2192 /usage  \u00b7  History \u2192 /ua-history",GRY+DIM))
    print()
    hbar()

    # Prompt table
    print()
    print(co(BOLD+"  PROMPT TOKEN BREAKDOWN",ORG)+
          co("  (GEN = tokens generated  \u00b7  CTX = context size  \u00b7  ITER = reasoning iterations)",GRY+DIM))
    print()
    hdr=f"  {'#':>2}  {'PROMPT':<36}  {'GEN':>6}  {'CTX':>6}  {'CACHE':>5}  {'ITER':>4}  {'TOOLS':>5}  {'TIME':>5}  {'COST':>8}"
    print(co(hdr,GRY))
    print()

    any_truncated=False
    for i,p in enumerate(rows,1):
        num=len(rows)-i+1
        txt=p["text"].replace("\n"," ")[:36].ljust(36)
        gen=co(fmt(p["output"]).rjust(6),ORG+BOLD)
        ctx=co(fmt(p["ctx"]).rjust(6),WHT)
        cpct=p["cache_pct"]
        cc=GRN if cpct>=80 else (ORG if cpct>=50 else RED)
        cstr=co(f"{cpct}%".rjust(5),cc)
        iters=p["iterations"]
        iter_s=co(str(iters).rjust(4),WHT if iters<=2 else ORG)
        tools=p["tool_calls"]
        tool_s=co(str(tools).rjust(5),GRY if tools==0 else WHT)
        dur=co((f"{p['duration']}s").rjust(5),GRY) if p["duration"] is not None else co("    -",GRY)
        cs=co(fmtc(p["cost"]).rjust(8),WHT)
        trunc=""
        if p["truncated"]:
            trunc=co(" \u26a0 TRUNCATED",RED); any_truncated=True
        web=co(" \U0001f50d",GRY) if p["web"]>0 else ""
        print(f"  {co(str(num).rjust(2),GRY)}  {co(txt,WHT)}  {gen}  {ctx}  {cstr}  {iter_s}  {tool_s}  {dur}  {cs}{web}{trunc}")
        bar=ctx_bar(p["ctx_pct"])
        print(f"      [{bar}] {co(str(p['ctx_pct'])+'% of 200k window',GRY+DIM)}")
        print()

    hbar()
    print()

    # Bottom panels
    LP=46
    lp=d["last_ctx_pct"]; lr=d["last_ctx_rem"]; lc=d["last_ctx"]
    lcol=GRN if lp<40 else (ORG if lp<75 else RED)

    left=[
        co(BOLD+"  CONTEXT WINDOW  "+co(DIM+"last call",GRY),ORG),
        f"  [{ctx_bar(lp,32)}]",
        f"  {co(str(lp)+'%',lcol)}  \u00b7  {co(fmt(lc)+' / 200k tokens',GRY)}",
        f"  {co(fmt(lr)+' tokens remaining',GRY+DIM)}",
    ]

    right=[]
    if d["trend"]:
        icons={"up":co("\u2197 Increasing \u2014 prompts getting costlier",RED),
               "down":co("\u2198 Decreasing \u2014 prompts getting cheaper",GRN),
               "flat":co("\u2192 Stable",GRY)}
        right=[
            co(BOLD+"  COST TREND",ORG),
            f"  {icons[d['trend']]}",
            f"  {co(d['trend_str'],GRY+DIM)}",
        ]

    items=[
        ("Input",   sum(r["input"]  for r in rows)*PRICING["input"]),
        ("Output",  sum(r["output"] for r in rows)*PRICING["output"]),
        ("Cache r", tcr*PRICING["cache_read"]),
        ("Cache w", tcw*PRICING["cache_write"]),
    ]
    bt=sum(v for _,v in items) or 0.000001; BAR=14
    right+=["",co(BOLD+"  COST BREAKDOWN",ORG)]
    for lbl,val in items:
        bw=max(1,round(val/bt*BAR))
        # ljust on plain text BEFORE coloring so padding is on visible chars
        right.append(f"  {co(lbl.ljust(10),GRY)} {co(chr(9608)*bw,ORG)}{' '*(BAR-bw)}  {co(fmtc(val),WHT)}")

    for idx in range(max(len(left),len(right))):
        l=left[idx]  if idx<len(left)  else ""
        r=right[idx] if idx<len(right) else ""
        print(f"{rpad(l,LP)}{r}")

    print()
    dbar()

    notes=[]
    if d["cache_pct"]>70:
        notes.append(co(f"\u2713 Cache {d['cache_pct']}%",GRN))
    elif d["cache_pct"]<30:
        notes.append(co(f"\u26a0 Low cache ({d['cache_pct']}%)",RED))
    if lp>80:
        notes.append(co(f"\u26a0 Context {lp}% full \u2014 {fmt(lr)} left",RED))
    if n>0 and tc>0:
        exp=max(rows,key=lambda r:r["cost"])
        pct=round(exp["cost"]/tc*100)
        if pct>40:
            idx2=len(rows)-rows.index(exp)
            notes.append(co(f"\u26a0 Prompt #{idx2} = {pct}% of cost",ORG))
    if any_truncated:
        notes.append(co("\u26a0 Some responses TRUNCATED",RED))
    if d["total_web"]>0:
        notes.append(co(f"\u2139 {d['total_web']} web search(es)",GRY))
    notes.append(co("Session limits \u2192 /usage",GRY+DIM))
    print("  "+"   ".join(notes))
    print()


if __name__=="__main__":
    cwd=sys.argv[1] if len(sys.argv)>1 else os.getcwd()
    session=find_session(cwd)
    if not session:
        print(co("No Claude Code session found.",RED)); sys.exit(1)
    try: data=parse(session)
    except Exception as ex:
        print(co(f"Error: {ex}",RED)); import traceback; traceback.print_exc(); sys.exit(1)
    if data["prompt_count"]==0:
        print(co("Session has no completed prompts yet.",ORG)); sys.exit(0)
    save_history(data, session.stem)
    render(data)
