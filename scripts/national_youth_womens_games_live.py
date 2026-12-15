"""Live research-only feed for China's 2026 National Youth Women's Football Games."""
from __future__ import annotations
import html, json, math, re, unicodedata
from datetime import datetime, timedelta, timezone
from html.parser import HTMLParser
from pathlib import Path
import requests

SCOREBOARD_URL = "https://www.aiscore.com/tournament--national-youth-women%27s-football-games/2jr7owirr4a1q0e"
LEAGUE = "National Youth Women's Football Games"
MODEL_SCOPE = "national-youth-u18-research"
MIN_RESULT_AGE_MINUTES = 135
SESSION = requests.Session()
SESSION.headers.update({"User-Agent": "MatchSignal/3.0 (research-only youth competition feed)", "Accept": "text/html,application/xhtml+xml"})
TEAM_ALIASES = {
 "Chongqing U18 Women":r"Chongqing\s+U18\s+Women","Tianjin U18 Women":r"Tianjin\s+U18\s+(?:Women|W)",
 "Hubei U18 Women":r"Hubei\s+U18\s+Women","Beijing U18 Women":r"Beijing\s+U18\s+Women",
 "Shandong U18 Women":r"Shandong\s+U18\s+Women","Liaoning U18 Women":r"Liaoning\s+U18\s+Women",
 "Jiangsu U18 Women":r"Jiangsu\s+U18\s+Women","Jiangxi U18 Women":r"Jiangxi\s+U18(?:\s+Women)?",
 "Guangdong U18 Women":r"Guangdong\s+U18\s+Women","Hunan U18 Women":r"Hunan\s+U18\s+Women",
 "Shaanxi U18 Women":r"Shaanxi\s+U18\s+Women","Sichuan U18 Women":r"Sichuan\s+U18\s+Women",
 "Shanghai U18 Women":r"Shanghai\s+U18\s+Women","Fujian U18 Women":r"Fujian\s+U18\s+Women",
 "Zhejiang U18 Women":r"Zhejiang\s+U18\s+Women","Henan U18 Women":r"Henan\s+U18\s+Women",
}
def _now(): return datetime.now(timezone.utc)
def _dt(v):
    try: x=datetime.fromisoformat(str(v).replace("Z","+00:00"))
    except (TypeError,ValueError): return None
    return x.replace(tzinfo=timezone.utc) if x.tzinfo is None else x.astimezone(timezone.utc)
def _key(v):
    t=unicodedata.normalize("NFKD",str(v or "")); t="".join(c for c in t if not unicodedata.combining(c))
    return re.sub(r"\s+"," ",re.sub(r"[^a-z0-9]+"," ",t.lower()).strip())
def _slug(v):
    t=unicodedata.normalize("NFKD",str(v or "")); t="".join(c for c in t if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9]+","-",t.lower()).strip("-")
def fixture_id(f):
    if f.get("event_id"): return str(f["event_id"])
    return f"NYWFG26-{f.get('date','unknown-date')}-R{f.get('round',1)}-G{str(f.get('group') or 'X').upper()}-{_slug(f.get('home'))}-{_slug(f.get('away'))}"
def kickoff(f):
    x=_dt(f.get("kickoff_utc"))
    if x: return x
    date=str(f.get("date") or ""); group=str(f.get("group") or "").upper()
    return _dt(f"{date}T{'02:00:00' if group in {'A','B'} else '07:00:00'}Z")
def all_fixtures(research):
    rows=[]
    for original in research.get("verified_current_tournament_results",[]):
        f=dict(original); f.setdefault("round",1)
        f.setdefault("kickoff_utc",f"{f.get('date')}T{'02:00:00' if str(f.get('group','')).upper() in {'A','B'} else '07:00:00'}Z")
        f["event_id"]=fixture_id(f); rows.append(f)
    for original in research.get("unreconciled_round_1_fixtures",[]):
        f=dict(original); f.setdefault("round",1); f["event_id"]=fixture_id(f); rows.append(f)
    for original in research.get("scheduled_round_2_3_fixtures",[]):
        f=dict(original); f["event_id"]=fixture_id(f); rows.append(f)
    unique={}
    for f in rows: unique[(str(f.get("date")),_key(f.get("home")),_key(f.get("away")))]=f
    return list(unique.values())
class _Text(HTMLParser):
    def __init__(self): super().__init__(convert_charrefs=True); self.parts=[]
    def handle_data(self,d):
        d=html.unescape(d or "").strip()
        if d: self.parts.append(d)
def flatten_html(source):
    p=_Text(); p.feed(source or ""); p.close()
    return re.sub(r"\s+"," "," ".join(p.parts)).strip()
def _team_re(name):
    return TEAM_ALIASES.get(str(name or ""),re.escape(str(name or "")).replace(r"\ ",r"\s+"))
def _score_rows(text):
    marker="National Youth Women's Football Games Matches 2026"; start=text.lower().find(marker.lower())
    if start<0: return []
    body=text[start+len(marker):]
    end=re.search(r"\bStandings\b",body,re.I)
    if end: body=body[:end.start()]
    dates=list(re.finditer(r"\b\d{1,2}\s+Dec(?:ember)?\s+\d{1,2}:\d{2}\b",body,re.I))
    return [body[m.start():dates[i+1].start() if i+1<len(dates) else len(body)].strip() for i,m in enumerate(dates)]
def parse_scoreboard_results(source,fixtures,now=None):
    current=now or _now()
    if current.tzinfo is None: current=current.replace(tzinfo=timezone.utc)
    text=flatten_html(source) if "<" in (source or "") else re.sub(r"\s+"," ",str(source or "")).strip()
    rows=_score_rows(text); found=[]
    for f in fixtures:
        start=kickoff(f)
        if not start or current.astimezone(timezone.utc)<start+timedelta(minutes=MIN_RESULT_AGE_MINUTES): continue
        hp,ap=_team_re(f.get("home")), _team_re(f.get("away"))
        for row in rows:
            if not re.search(hp,row,re.I) or not re.search(ap,row,re.I): continue
            m=re.search(hp+r".{0,100}?(\d{1,2})\s*[-–:]\s*(\d{1,2}).{0,100}?"+ap,row,re.I)
            if m:
                found.append({"date":f.get("date"),"group":f.get("group"),"round":f.get("round",1),
                    "home":f.get("home"),"away":f.get("away"),"home_goals":int(m.group(1)),"away_goals":int(m.group(2)),
                    "status":"final_primary_scoreboard","source_count":1,"sources":["aiscore_competition"],
                    "source_url":SCOREBOARD_URL,"event_id":fixture_id(f)})
                break
    return found
def load_context(path,now=None):
    r=json.loads(Path(path).read_text(encoding="utf-8")); current=now or _now(); fs=all_fixtures(r)
    results=[]; known=set()
    for original in r.get("verified_current_tournament_results",[]):
        x=dict(original); x["event_id"]=fixture_id(x); x.setdefault("status","final_primary_scoreboard")
        x.setdefault("source_count",1); x.setdefault("source_url",SCOREBOARD_URL); results.append(x)
        known.add((str(x.get("date")),_key(x.get("home")),_key(x.get("away"))))
    status={"competition":LEAGUE,"age_group":"U18","mode":"RESEARCH_ONLY_LIVE","source":SCOREBOARD_URL,
        "last_checked_at":current.astimezone(timezone.utc).isoformat(),"refresh_status":"pinned_results_only",
        "pinned_results":len(results),"dynamic_results_added":0,"prediction_count":0,"betting_qualified":False,
        "production_scope":"Football prediction desk only; excluded from qualified betting/value lanes"}
    try:
        resp=SESSION.get(SCOREBOARD_URL,timeout=8); resp.raise_for_status()
        if len(resp.text)<500: raise RuntimeError("AiScore response empty or unexpectedly short")
        for x in parse_scoreboard_results(resp.text,fs,now=current):
            k=(str(x.get("date")),_key(x.get("home")),_key(x.get("away")))
            if k not in known: results.append(x); known.add(k); status["dynamic_results_added"]+=1
        status["refresh_status"]="updated" if status["dynamic_results_added"] else "refreshed_no_new_results"
    except Exception as exc:
        status["refresh_status"]="degraded_using_pinned_results"; status["refresh_error"]=str(exc)[:240]
    status["results_available"]=len(results)
    return {"research":r,"fixtures":fs,"results":results,"source_status":status}
def _pois(k,l): return math.exp(-l)*l**k/math.factorial(k)
def _outcomes(lh,la):
    vals=[0.,0.,0.]; best=(0,0,-1.)
    for i in range(11):
        for j in range(11):
            p=_pois(i,lh)*_pois(j,la); vals[0 if i>j else 1 if i==j else 2]+=p
            if p>best[2]: best=(i,j,p)
    s=sum(vals); return [x/s for x in vals],best
def _ratings(ctx):
    prior=ctx["research"].get("team_priors_before_opening_round_adjustment") or {}
    ratings={str(k):float(v.get("rating",1400)) for k,v in prior.items()}
    for result in ctx.get("results",[]):
        h,a=str(result.get("home") or ""),str(result.get("away") or "")
        if h not in ratings or a not in ratings: continue
        try: margin=float(result["home_goals"])-float(result["away_goals"])
        except (KeyError,TypeError,ValueError): continue
        d=max(-28.,min(28.,margin*6)); ratings[h]+=d; ratings[a]-=d
    return ratings
def build_predictions(ctx,now=None):
    current=now or _now()
    if current.tzinfo is None: current=current.replace(tzinfo=timezone.utc)
    current=current.astimezone(timezone.utc); ratings=_ratings(ctx); out=[]
    for f in ctx.get("fixtures",[]):
        start=kickoff(f)
        if not start or start<=current+timedelta(seconds=120) or str(f.get("status") or "").startswith("final"): continue
        h,a=str(f.get("home") or ""),str(f.get("away") or "")
        if h not in ratings or a not in ratings: continue
        diff=ratings[h]-ratings[a]; total=2.6+min(.85,abs(diff)/500.); gd=1.8*math.tanh(diff/250.)
        lh=max(.2,(total+gd)/2); la=max(.2,(total-gd)/2); total=lh+la
        probs,mode=_outcomes(lh,la); pm={"p1":round(probs[0],4),"draw":round(probs[1],4),"p2":round(probs[2],4)}
        pick=max(("p1","draw","p2"),key=lambda k:pm[k]); under=sum(_pois(k,total) for k in range(3)); over=max(0.,min(1.,1-under))
        btts=(1-math.exp(-lh))*(1-math.exp(-la))
        out.append({"sport":"football","league":LEAGUE,"event_id":fixture_id(f),"start_time":start.isoformat().replace("+00:00","Z"),
          "player_1":h,"player_2":a,"venue":None,"surface":"Grass","probabilities":pm,"pick":pick,"confidence":pm[pick],
          "expected_goals":{"p1":round(lh,2),"p2":round(la,2),"total":round(total,2)},
          "markets":{"over_under":{"line":2.5,"over":round(over,4),"under":round(1-over,4),"pick":"over" if over>=.5 else "under","source":"Uncalibrated youth-team Poisson research model"},
          "btts":{"yes":round(btts,4),"no":round(1-btts,4),"pick":"yes" if btts>=.5 else "no","source":"Uncalibrated youth-team Poisson research model"}},
          "handicap":{"line":None,"home_cover":None,"away_cover":None},
          "model":"NYWFG U18 evidence-weighted rating prior + independent Poisson score grid (uncalibrated)",
          "model_version":"NYWFG-U18-POISSON-0.2","model_scope":MODEL_SCOPE,"research_only":True,"research_tier":"LOW_CONFIDENCE",
          "research_group":str(f.get("group") or "Unknown"),"research_round":int(f.get("round") or 1),"source_url":SCOREBOARD_URL,
          "source_evidence_count":len(ctx.get("results",[])),"qualification_status":"RESEARCH_ONLY_NOT_BETTING_QUALIFIED",
          "betting_qualified":False,"qualified_for_builder":False,"prediction_status":"research_only_projection","paper_only":True,
          "market_insights":{"provider":"SportyBet NG","available":False,"reason":"Research-only youth lane excluded from market-value qualification."},
          "sportybet_market":{"available":False,"provider":"SportyBet NG","reason":"Research-only youth lane excluded from market enrichment."},
          "most_likely_score":f"{mode[0]}-{mode[1]}","calibrated":False})
    ctx["source_status"]["prediction_count"]=len(out); ctx["source_status"]["ratings_updated_from_results"]=len(ctx.get("results",[]))
    return out
def settle_predictions(history,ctx,now=None):
    current=now or _now()
    if current.tzinfo is None: current=current.replace(tzinfo=timezone.utc)
    lookup={str(x.get("event_id") or fixture_id(x)):x for x in ctx.get("results",[]) if x.get("home_goals") is not None and x.get("away_goals") is not None}
    for row in history if isinstance(history,list) else []:
        if not isinstance(row,dict) or row.get("league")!=LEAGUE or not row.get("research_only") or row.get("settled"): continue
        x=lookup.get(str(row.get("event_id") or ""))
        if not x: continue
        try: hs,ass=float(x["home_goals"]),float(x["away_goals"]); start=_dt(row.get("start_time"))
        except (TypeError,ValueError,KeyError): continue
        if not start or current.astimezone(timezone.utc)<start+timedelta(minutes=MIN_RESULT_AGE_MINUTES): continue
        actual="p1" if hs>ass else "p2" if ass>hs else "draw"; p=row.get("probabilities") or {}
        brier=sum((float(p.get(k,0))-(1. if k==actual else 0.))**2 for k in ("p1","draw","p2"))
        m=row.get("markets") or {}; total=hs+ass; line=float((m.get("over_under") or {}).get("line",2.5)); ou="over" if total>line else "under"
        row.update({"settled":True,"settled_at":current.astimezone(timezone.utc).isoformat(),"actual":actual,"correct":row.get("pick")==actual,
          "final_score":[hs,ass],"actual_markets":{"over_under":ou,"over_under_line":line,"over_under_correct":(m.get("over_under") or {}).get("pick")==ou,"btts":"yes" if hs>0 and ass>0 else "no"},
          "brier":round(brier,6),"settlement_source":x.get("source_url") or SCOREBOARD_URL,"settlement_status":x.get("status") or "final_primary_scoreboard"})
    return history
