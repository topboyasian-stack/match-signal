#!/usr/bin/env python3
"""Collect live SportyBet NG eFootball/virtual events for Match Signal."""
from __future__ import annotations
import json, os, re
from datetime import datetime, timezone
from pathlib import Path
import requests

ROOT=Path(__file__).resolve().parents[1]
DATA=ROOT/"data"
BASE=os.getenv("MATCH_SIGNAL_PUBLIC_BASE","https://match-signal.pages.dev").rstrip("/")
PROXY=f"{BASE}/api/sportybet-virtual"
DIRECT_PC="https://www.sportybet.com/api/ng/factsCenter/pcUpcomingEvents"
DIRECT_VFL="https://www.sportybet.com/api/ng/factsCenter/wapConfigurableUpcomingEvents"
HEADERS={"Accept":"application/json, text/plain, */*","Content-Type":"application/json","Current-Country":"NG","Origin":"https://www.sportybet.com","Referer":"https://www.sportybet.com/ng/","User-Agent":"Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/152.0.0.0 Safari/537.36"}
SPORTY_MARKETS="1,18,10,29,11,26,36,14,60100,186,189,202,204,210"
SYNC_BUILD="2027-01-01-vl-v3"

def request(url, params):
    r=requests.get(url,params=params,headers=HEADERS,timeout=25)
    r.raise_for_status()
    body=r.json()
    if not isinstance(body,(dict,list)): raise RuntimeError("upstream JSON was not an object or event list")
    if isinstance(body,dict) and body.get("bizCode") not in (None,10000): raise RuntimeError(f"bizCode={body.get('bizCode')}")
    return body

def tournament_event_pairs(body):
    """Yield (tournament metadata, event) for all supported SportyBet JSON shapes."""
# Recovery trigger: re-publish current eFootball feed after the Upcoming desk freshness incident.
    data=body.get("data",body) if isinstance(body,dict) else body
    if isinstance(data,dict):
        groups=data.get("tournaments")
        if isinstance(groups,list):
            pairs=[]
            for group in groups:
                if not isinstance(group,dict): continue
                for event in group.get("events") or []:
                    if isinstance(event,dict): pairs.append((group,event))
            if pairs or groups: return pairs
        events=data.get("events")
        if isinstance(events,list):
            return [(data,event) for event in events if isinstance(event,dict)]
        return []
    if not isinstance(data,list): return []
    pairs=[]
    for item in data:
        if not isinstance(item,dict): continue
        nested_category=item.get("category")
        sport_category=((item.get("sport") or {}).get("category") if isinstance(item.get("sport"),dict) else None)
        category=sport_category if isinstance(sport_category,dict) else (nested_category if isinstance(nested_category,dict) else {})
        nested_tournament=category.get("tournament") or item.get("tournament")
        tournament=(nested_tournament if isinstance(nested_tournament,dict) else {})
        if isinstance(item.get("events"),list):
            pairs.extend((item,event) for event in item["events"] if isinstance(event,dict))
            continue
        group={
            "id":item.get("tournamentId") or item.get("tournament_id") or tournament.get("id") or "",
            "name":item.get("tournamentName") or item.get("competition") or (nested_tournament if isinstance(nested_tournament,str) else tournament.get("name")) or "",
            "categoryName":item.get("categoryName") or (nested_category if isinstance(nested_category,str) else category.get("name")) or "",
            "categoryId":item.get("categoryId") or item.get("category_id") or category.get("id") or "",
        }
        pairs.append((group,item))
    return pairs

def product_for(t,c,h,a):
    blob=f"{t} {c} {h} {a}".lower()
    if "eadriatic" in blob: return "efootball_adriatic"
    if "gt sports league" in blob or "gt leagues" in blob or "efootball" in blob or "e soccer" in blob or "esoccer" in blob: return "efootball_gt"
    if "virtual football" in blob or "vfootball" in blob: return "vfootball"
    if "zoom" in blob or "turbo" in blob: return "zoom"
    if "virtual" in blob or "simulated" in blob: return "other"
    return None

def compact(raw,fallback_product=None):
    if not isinstance(raw,dict): return None
    t=str(raw.get("tournament") or raw.get("competition") or "")
    c=str(raw.get("category") or "")
    team_h=str(raw.get("homeTeamName") or raw.get("team_1") or "")
    team_a=str(raw.get("awayTeamName") or raw.get("team_2") or "")
    explicit_h=str(raw.get("participant_1") or raw.get("homeParticipant") or raw.get("homePlayer") or raw.get("homeCompetitor") or "").strip()
    explicit_a=str(raw.get("participant_2") or raw.get("awayParticipant") or raw.get("awayPlayer") or raw.get("awayCompetitor") or "").strip()
    def derived(value):
        m=re.search(r"\\(([^()]+)\\)\\s*$",str(value or ""))
        return m.group(1).strip() if m else ""
    h=explicit_h or derived(team_h) or team_h
    a=explicit_a or derived(team_a) or team_a
    product=raw.get("product") or product_for(t,c,team_h,team_a) or fallback_product
    if not product:return None
    markets=[]
    for m in raw.get("markets") or []:
        outs=[]
        for o in m.get("outcomes") or []:
            try:odds=float(o.get("odds"))
            except (TypeError,ValueError):continue
            if odds<=0:continue
            outs.append({"id":str(o.get("id") or ""),"name":str(o.get("name") or o.get("desc") or ""),"odds":odds,"active":o.get("active",o.get("isActive",True)) is not False})
        if outs:
            spec=m.get("specifier")
            mm=re.search(r"(?:total|line)=([0-9]+(?:\.[0-9]+)?)",str(spec or ""),re.I)
            markets.append({"id":str(m.get("id") or ""),"name":str(m.get("name") or m.get("desc") or m.get("title") or ""),"specifier":spec,"line":float(mm.group(1)) if mm else m.get("line"),"status":m.get("status"),"outcomes":outs,"odds_changed_at":m.get("odds_changed_at",m.get("lastOddsChangeTime"))})
    start=raw.get("start_time")
    if not start and raw.get("start_time_ms") is not None:
        try:start=datetime.fromtimestamp(float(raw["start_time_ms"])/1000,tz=timezone.utc).isoformat().replace("+00:00","Z")
        except (TypeError,ValueError):start=None
    return {"product":product,"provider":"SportyBet NG","event_id":str(raw.get("event_id") or raw.get("eventId") or ""),
        "category_id":str(raw.get("category_id") or raw.get("categoryId") or ""),
        "tournament_id":str(raw.get("tournament_id") or raw.get("tournamentId") or ""),"timestamp":datetime.now(tz=timezone.utc).isoformat(),"competition":t,"category":c,"participant_1":h,"participant_2":a,"start_time":start,"match_status":raw.get("match_status",raw.get("matchStatus")),"markets":markets,"source":"SportyBet NG via Match Signal live virtual connector"}

def collect_proxy():
    events=[]
    for page in range(1,6):
        p={"pageSize":100,"pageNum":page,"timeline":168,"sources":"efootball,vfootball","_t":int(datetime.now(tz=timezone.utc).timestamp()*1000)}
        body=request(PROXY,p)
        batch=body.get("events") or []
        events.extend(batch)
        if len(batch)<100:break
    return events,"cloudflare_proxy"

def collect_direct():
    events=[]
    for page in range(1,6):
        base={"pageSize":100,"pageNum":page,"timeline":168,"todayGames":"false","_t":int(datetime.now(tz=timezone.utc).timestamp()*1000)}
        for sport_id,product_hint,url in [
            ("sr:sport:137","efootball_gt",DIRECT_PC),
            ("sr:sport:202120001","vfootball",DIRECT_VFL)
        ]:
            p=dict(base);p["sportId"]=sport_id
            if url==DIRECT_PC:p["marketId"]=SPORTY_MARKETS
            body=request(url,p)
            for t,e in tournament_event_pairs(body):
                tn=str(t.get("name") or e.get("tournamentName") or e.get("competition") or "")
                cat=str(t.get("categoryName") or e.get("categoryName") or "")
                event_category=e.get("sport",{}).get("category",{}) if isinstance(e.get("sport"),dict) else {}
                event_tournament=event_category.get("tournament",{}) if isinstance(event_category,dict) else {}
                events.append({
                    "product":product_for(tn,cat,str(e.get("homeTeamName") or ""),str(e.get("awayTeamName") or "")) or product_hint,
                    "tournament":tn or str(event_tournament.get("name") or ""),
                    "category":cat or str(event_category.get("name") or ""),
                    "event_id":str(e.get("eventId") or e.get("event_id") or e.get("id") or ""),
                    "tournament_id":str(t.get("id") or t.get("tournamentId") or t.get("tournament_id") or e.get("tournamentId") or e.get("tournament_id") or event_tournament.get("id") or ""),
                    "category_id":str(t.get("categoryId") or (t.get("category") or {}).get("id") or (t.get("category") or {}).get("categoryId") or t.get("category_id") or e.get("categoryId") or e.get("category_id") or (event_category.get("id") if isinstance(event_category,dict) else "") or ""),
                    "participant_1":str(e.get("homeTeamName") or e.get("team_1") or ""),
                    "participant_2":str(e.get("awayTeamName") or e.get("team_2") or ""),
                    "start_time_ms":e.get("estimateStartTime") or e.get("startTime") or e.get("start_time_ms"),
                    "match_status":e.get("matchStatus") or e.get("match_status"),
                    "markets":e.get("markets") or []
                })
        if not events: break
    return events,"sportybet_web_api_direct"

def main():
    now=datetime.now(tz=timezone.utc).isoformat()
    raw=[];source="";errors=[]
    try:
        raw,source=collect_proxy()
        # A successful HTTP response with zero fixtures is not a healthy live
        # snapshot. Use the direct SportyBet endpoint as the same fallback path
        # used by the collector rather than publishing an empty live artifact.
        if not raw:
            errors.append("proxy: returned zero events; attempting direct fallback")
            raw,source=collect_direct()
    except Exception as exc:
        errors.append("proxy: "+str(exc))
        try:
            raw,source=collect_direct()
        except Exception as direct_exc:
            errors.append("direct: "+str(direct_exc))
    def compact_rows(items):
        result={}
        for item in items:
            row=compact(item)
            if row and row["event_id"] and row["product"] in {"efootball_gt","efootball_adriatic","vfootball","zoom","other"}:
                result[row["event_id"]]=row
        return result

    rows=compact_rows(raw)
    # A proxy response can be non-empty yet contain an unfamiliar row shape.
    # Treat "no usable rows" like an empty snapshot and retry the direct source.
    if not rows and source=="cloudflare_proxy":
        errors.append("proxy: no usable event rows; attempting direct fallback")
        try:
            raw,source=collect_direct()
            rows=compact_rows(raw)
        except Exception as direct_exc:
            errors.append("direct: "+str(direct_exc))
            rows={}
    rows=sorted(rows.values(),key=lambda x:(x.get("start_time") or "",x.get("product") or "",x.get("event_id") or ""))
    counts={}
    for x in rows:counts[x["product"]]=counts.get(x["product"],0)+1
    status="LIVE" if rows else "UPSTREAM_EMPTY"
    out=DATA/"virtual_lab_live.json"
    previous={}
    if out.exists():
        try: previous=json.loads(out.read_text(encoding="utf-8"))
        except Exception: previous={}
    candidate={"status":status,"source":[source] if source else [],"endpoint":PROXY,"events_count":len(rows),"product_counts":counts,"events":rows}
    payload={"updated_at":now,**candidate,"errors":errors,"refresh_seconds":30,"sync_build":SYNC_BUILD}
    # A successful poll is itself a fresh observation even when the upstream fixture set is unchanged.
    # Never preserve an old timestamp merely because the payload is identical; the watchdog uses this
    # timestamp to distinguish a healthy unchanged feed from a dead collector.
    payload={"updated_at":now,**candidate,"errors":errors,"refresh_seconds":30,"sync_build":SYNC_BUILD}
    out.write_text(json.dumps(payload,indent=2,ensure_ascii=False)+"\n",encoding="utf-8")
    print(json.dumps({"status":payload["status"],"events_count":len(rows),"product_counts":counts,"errors":errors},indent=2))
    if not rows:raise SystemExit("ABORT: no live eFootball/virtual events collected")

if __name__=="__main__":main()

# Live-refresh marker: keep scheduled feed and builder timestamps traceable.
