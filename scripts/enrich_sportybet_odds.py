"""Attach current SportyBet NG market prices to Match Signal predictions.\n\nV5.2 live-sync checkpoint: bookmaker prices remain separate from model fair odds.

Read-only. Uses the production Cloudflare proxy because GitHub-hosted runners can
be rejected by SportyBet directly. Never substitutes model fair odds for bookmaker
prices: if SportyBet data is unavailable, the bookmaker fields remain absent.
"""
from __future__ import annotations
import json, math, os, re
from difflib import SequenceMatcher
from datetime import datetime, timezone
from pathlib import Path
from tennis_total_model import over_probability, recommend_total_line
from football_competition_match import football_market_identity_matches, football_market_identity_metadata
import requests
try:
    from curl_cffi import requests as curl_requests
except Exception:
    curl_requests = None

ROOT=Path(__file__).resolve().parents[1]
DATA=ROOT/'data'
BASE=os.getenv('MATCH_SIGNAL_PUBLIC_BASE','https://match-signal.pages.dev').rstrip('/')
ENDPOINT=f'{BASE}/api/sportybet'
SPORT_IDS={'tennis':'sr:sport:5','football':'sr:sport:1'}
MARKET_IDS={'tennis':'186,210,202,204,189,203,188,187','football':'1,18,10,14,16,29,45,47'}


def load(path, default):
    try:return json.loads(path.read_text(encoding='utf-8'))
    except Exception:return default


def norm(s):
    s=str(s or '').lower()
    s=re.sub(r'[^a-z0-9]+',' ',s)
    tokens=[t for t in s.split() if t not in {'fc','cf','sc','afc','ac','club','the'}]
    return ' '.join(tokens)


def person_key(s):
    return ' '.join(sorted(norm(s).split()))


def number(v):
    try:
        x=float(v)
        return x if x>0 else None
    except (TypeError,ValueError):return None


def line_from_specifier(spec):
    m=re.search(r'(?:total|line)=([0-9]+(?:\.[0-9]+)?)',str(spec or ''),re.I)
    return float(m.group(1)) if m else None


def fetch(sport, page=1):
    params={'sportId':SPORT_IDS[sport],'marketId':MARKET_IDS[sport],'pageSize':'100','pageNum':str(page),'timeline':'168'}
    headers={'Accept':'application/json','Content-Type':'application/json','Current-Country':'NG','Origin':'https://www.sportybet.com','Referer':'https://www.sportybet.com/ng/','User-Agent':'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/152.0.0.0 Safari/537.36'}
    direct_error=None
    # GitHub runners may be challenged by SportyBet. curl_cffi first gives the
    # upstream the same TLS/browser fingerprint shape used by normal browsers.
    if curl_requests is not None:
        try:
            r=curl_requests.get('https://www.sportybet.com/api/ng/factsCenter/pcUpcomingEvents',params=params,headers=headers,timeout=30,impersonate='chrome')
            if r.status_code==200 and r.text.strip():
                body=r.json()
                # A 200 response with an empty or differently shaped body is not
                # evidence that SportyBet has no fixtures. Only accept direct data
                # when it contains usable market events; otherwise try the proxy.
                if isinstance(body,dict) and body.get('ok') is not False and flatten(body):
                    return body
                direct_error='HTTP 200 but no usable fixtures in direct SportyBet payload'
            else:
                direct_error=f'HTTP {r.status_code}' if r is not None else 'no response'
        except Exception as exc:
            direct_error=str(exc)
    try:
        r=requests.get(ENDPOINT,params=params,timeout=30,headers={'Accept':'application/json','User-Agent':'MatchSignal/5.2'})
        r.raise_for_status()
        body=r.json()
        if not isinstance(body,dict):raise RuntimeError('SportyBet proxy returned non-object JSON')
        if body.get('ok') is False:raise RuntimeError(body.get('error') or 'SportyBet proxy error')
        if not flatten(body):
            raise RuntimeError('SportyBet proxy returned no usable market fixtures')
        return body
    except Exception as proxy_error:
        raise RuntimeError(f'direct SportyBet={direct_error}; proxy={proxy_error}')


def flatten(body):
    data=body.get('data') or {}
    tournaments=data.get('tournaments') or []
    out=[]
    for t in tournaments:
        for e in t.get('events') or []:
            e=dict(e)
            e['_league']=t.get('name')
            e['_category']=t.get('categoryName')
            e['_identity_metadata']=football_market_identity_metadata(
                e, tournament=t.get('name'), category=t.get('categoryName')
            )
            out.append(e)
    return out


def market_rows(event):
    rows=[]
    for m in event.get('markets') or []:
        desc=str(m.get('desc') or m.get('name') or m.get('title') or '').strip()
        low=desc.lower()
        spec=m.get('specifier')
        line=line_from_specifier(spec)
        outcomes=[]
        for o in m.get('outcomes') or []:
            odds=number(o.get('odds'))
            if odds is None:continue
            outcomes.append({'name':str(o.get('desc') or o.get('name') or ''),'odds':odds,'id':str(o.get('id') or '')})
        rows.append({'id':str(m.get('id') or ''),'desc':desc,'specifier':spec,'line':line,'outcomes':outcomes,'lastOddsChangeTime':m.get('lastOddsChangeTime')})
    return rows


def _football_market_event_valid(pred, event, max_hours=3.0):
    """Fail closed unless a football market has the same competition and kickoff."""
    if str(pred.get('sport') or '').lower() != 'football':
        return True
    if not football_market_identity_matches(
        pred.get('league'),
        event.get('_league'),
        market_category=event.get('_category'),
        prediction_teams=(pred.get('home_team') or pred.get('player_1'), pred.get('away_team') or pred.get('player_2')),
        market_metadata=event.get('_identity_metadata') or football_market_identity_metadata(
            event, tournament=event.get('_league'), category=event.get('_category')
        ),
        market_teams=(event.get('homeTeamName'), event.get('awayTeamName')),
    ):
        return False
    pstart = pred.get('start_time')
    try:
        pt = datetime.fromisoformat(str(pstart).replace('Z', '+00:00')).astimezone(timezone.utc) if pstart else None
    except (TypeError, ValueError):
        pt = None
    try:
        raw_start = float(event.get('estimateStartTime') or 0)
        et = datetime.fromtimestamp(raw_start if raw_start < 100000000000 else raw_start / 1000, tz=timezone.utc) if raw_start > 0 else None
    except (TypeError, ValueError, OverflowError):
        et = None
    if pt is None or et is None:
        return False
    return abs((et - pt).total_seconds()) <= max_hours * 3600


def find_event(pred, events):
    pid=str(pred.get('event_id') or '')
    if pid:
        for e in events:
            if str(e.get('eventId') or '') == pid:
                if _football_market_event_valid(pred, e):
                    return e, 'event_id'
                # Do not let an ID override a competition or kickoff mismatch.

    if pred.get('sport')=='football':
        home_name=pred.get('home_team') or pred.get('player_1')
        away_name=pred.get('away_team') or pred.get('player_2')
        pnames=(norm(home_name),norm(away_name))
        if not pnames[0] or not pnames[1]:return None,None
    else:
        pnames=(person_key(pred.get('player_1')),person_key(pred.get('player_2')))
        if not pnames[0] or not pnames[1]:return None,None
    pstart=pred.get('start_time')
    try:pt=datetime.fromisoformat(str(pstart).replace('Z','+00:00')).astimezone(timezone.utc) if pstart else None
    except ValueError:pt=None
    best=None
    for e in events:
        if pred.get('sport')=='football' and not _football_market_event_valid(pred, e):
            continue
        names=(person_key(e.get('homeTeamName')),person_key(e.get('awayTeamName'))) if pred.get('sport')=='tennis' else (norm(e.get('homeTeamName')),norm(e.get('awayTeamName')))
        def similarity(a,b):
            if a==b:return 1.0
            sa=set(a.split()); sb=set(b.split())
            overlap=len(sa&sb)/max(1,len(sa|sb))
            return max(overlap,SequenceMatcher(None,a,b).ratio())
        if pred.get('sport')=='football':
            if similarity(names[0],pnames[0])<0.78 or similarity(names[1],pnames[1])<0.78:continue
        elif names!=pnames:
            if similarity(names[0],pnames[0])<0.84 or similarity(names[1],pnames[1])<0.84:continue
        est=e.get('estimateStartTime')
        try:et=datetime.fromtimestamp(float(est) if float(est) < 100000000000 else float(est)/1000,tz=timezone.utc) if est else None
        except (TypeError,ValueError,OverflowError):et=None
        delta=abs((et-pt).total_seconds()) if et and pt else 0
        max_seconds = 3 * 3600 if pred.get('sport') == 'football' else 72 * 3600
        if (pred.get('sport') != 'football' or (et is not None and pt is not None)) and delta<=max_seconds and (best is None or delta<best[0]):
            best=(delta,e)
    return (best[1],'name_time') if best else (None,None)

def extract_markets(pred,event):
    p1=person_key(pred.get('player_1') or pred.get('home_team'))
    p2=person_key(pred.get('player_2') or pred.get('away_team'))
    winner=None; totals=[]
    for m in market_rows(event):
        desc=m['desc'].lower()
        is_total = 'total games' in desc or (pred.get('sport')=='tennis' and m['id']=='189')
        if is_total:
            for o in m['outcomes']:
                ol=person_key(o['name'])
                oid=str(o.get('id') or '')
                side='over' if ('over' in desc+' '+ol or oid.endswith('/12') or oid in {'12','4'}) else 'under' if ('under' in desc+' '+ol or oid.endswith('/13') or oid in {'13','5'}) else None
                if side and m['line'] is not None:
                    totals.append({'line':m['line'],'side':side,'odds':o['odds'],'outcome':o['name'],'market_id':m['id'],'specifier':m['specifier'],'lastOddsChangeTime':m['lastOddsChangeTime']})
        elif (('winner' in desc or 'match winner' in desc or desc in {'win','1x2'}) or (pred.get('sport')=='tennis' and m['id']=='186')) and not winner:
            mapped={}
            for o in m['outcomes']:
                ol=person_key(o['name'])
                oid=str(o.get('id') or '')
                if ol==p1 or (m['id']=='186' and oid in {'4','4.0'}):mapped['p1']=o['odds']
                elif ol==p2 or (m['id']=='186' and oid in {'5','5.0'}):mapped['p2']=o['odds']
            if len(mapped)==2:
                winner={'p1':mapped['p1'],'p2':mapped['p2'],'market_id':m['id'],'market':m['desc'],'lastOddsChangeTime':m['lastOddsChangeTime']}
    return winner,totals



def available_tennis_total_lines(totals):
    """Return only full-match Total Games lines with both current quote sides."""
    sides_by_line = {}
    for item in totals or []:
        if not isinstance(item, dict) or str(item.get("market_id") or "") != "189":
            continue
        specifier = str(item.get("specifier") or "")
        if re.search(r"(?:^|[|])setnr=", specifier, re.I):
            continue
        line = number(item.get("line"))
        side = str(item.get("side") or "").lower()
        odds = number(item.get("odds"))
        if line is None or side not in {"over", "under"} or odds is None or odds <= 1:
            continue
        sides_by_line.setdefault(round(line * 2) / 2, set()).add(side)
    return sorted(line for line, sides in sides_by_line.items() if sides == {"over", "under"})


def align_tennis_total_prediction(prediction, totals, history, missing_status=None, updated_at=None):
    """Recalculate published tennis totals on an exact, observed SportyBet line.

    The prior model line is retained for research traceability, but it is never
    exposed as the live line when the current event does not offer that market.
    """
    if prediction.get("sport") != "tennis":
        return False
    analytics = prediction.setdefault("analytics", {})
    total = analytics.get("total_games")
    if not isinstance(total, dict):
        total = {}
    original_line = number(total.get("model_line_before_market_alignment"))
    if original_line is None:
        original_line = number(total.get("line"))
    if original_line is not None:
        total["model_line_before_market_alignment"] = original_line

    available_lines = available_tennis_total_lines(totals)
    target = {
        "sport": "tennis",
        "league": prediction.get("league"),
        "player_1": prediction.get("player_1"),
        "player_2": prediction.get("player_2"),
        "start_time": prediction.get("start_time"),
        "probabilities": prediction.get("probabilities") or {},
        "rankings": prediction.get("rankings") or {},
        "form": prediction.get("form") or {},
    }

    selected = recommend_total_line(target, history, minimum_probability=0.60, available_lines=available_lines) if available_lines else None
    status = "EXACT_SPORTYBET_TOTAL_LINE_RECALCULATED"
    if selected is None and available_lines:
        # Do not reuse the probability from a different line. If no side reaches
        # the model's 60% research threshold, keep the closest available line
        # as research-only and calculate its own probability from the same model.
        anchor = original_line if original_line is not None else 22.5
        fallback_line = min(available_lines, key=lambda line: (abs(line - anchor), line))
        selected = over_probability(target, history, fallback_line)
        if selected is not None:
            selected["recommended_line"] = fallback_line
            selected["recommended_pick"] = selected["pick"]
            selected["recommended_probability"] = selected[selected["pick"]]
            status = "EXACT_SPORTYBET_TOTAL_LINE_RESEARCH_ONLY"

    if selected is None or number(selected.get("recommended_line", selected.get("line"))) is None:
        total.update({
            "line": None,
            "pick": None,
            "over": None,
            "under": None,
            "market_alignment_status": missing_status or ("NO_EXACT_LINE_PROBABILITY" if available_lines else "NO_EXACT_SPORTYBET_TOTAL_LINE"),
            "market_available_lines": available_lines,
            "market_alignment_updated_at": updated_at,
        })
        analytics["total_games"] = total
        prediction["analytics"] = analytics
        return False

    selected_line = float(selected.get("recommended_line", selected.get("line")))
    selected_side = str(selected.get("recommended_pick") or selected.get("pick") or "").lower()
    if selected_side not in {"over", "under"}:
        total.update({"line": None, "pick": None, "over": None, "under": None,
                      "market_alignment_status": "NO_EXACT_LINE_PROBABILITY",
                      "market_available_lines": available_lines,
                      "market_alignment_updated_at": updated_at})
        analytics["total_games"] = total
        prediction["analytics"] = analytics
        return False

    total.update({
        "line": selected_line,
        "over": round(float(selected["over"]), 6),
        "under": round(float(selected["under"]), 6),
        "pick": selected_side,
        "base_model_over": round(float(selected["over"]), 6),
        "base_model_under": round(float(selected["under"]), 6),
        "expected_total": selected.get("expected_total", total.get("expected_total")),
        "model": selected.get("model", total.get("model")),
        "market_alignment_status": status,
        "market_line_source": "SportyBet NG full-match Total Games market 189",
        "market_available_lines": available_lines,
        "market_alignment_updated_at": updated_at,
        "confidence_floor_met": status == "EXACT_SPORTYBET_TOTAL_LINE_RECALCULATED",
    })
    analytics["total_games"] = total
    prediction["analytics"] = analytics
    return True


def apply_tennis_winner_value(prediction, winner, fetched_at):
    """Attach exact, no-vig winner edge/EV values used by the selective paper gate.

    The provider's raw prices are retained unchanged. The gate compares each
    model probability with the market's normalized (overround-removed) implied
    probability, then calculates expected return at the selected side's price.
    """
    if str(prediction.get("sport") or "").lower() != "tennis":
        return None

    prediction["model_edge_vs_market"] = None
    prediction["model_edge"] = None
    prediction["expected_value"] = None
    insights = {
        "provider": "SportyBet NG",
        "available": False,
        "snapshot_at": None,
        "winner_model_edge_vs_market": None,
        "winner_expected_value": None,
        "winner_value_signal": False,
        "winner": None,
    }
    if not isinstance(winner, dict):
        prediction["market_insights"] = insights
        return None

    p1_odds, p2_odds = number(winner.get("p1")), number(winner.get("p2"))
    if p1_odds is None or p2_odds is None or p1_odds <= 1 or p2_odds <= 1:
        prediction["market_insights"] = insights
        return None

    model_probs = prediction.get("probabilities") or {}
    model_p1, model_p2 = number(model_probs.get("p1")), number(model_probs.get("p2"))
    if model_p1 is None or model_p2 is None or not (0 < model_p1 < 1 and 0 < model_p2 < 1):
        insights.update({
            "available": True,
            "snapshot_at": fetched_at,
            "reason": "exact bookmaker winner quote present but model probabilities unavailable",
        })
        prediction["market_insights"] = insights
        return None

    implied_p1, implied_p2 = 1.0 / p1_odds, 1.0 / p2_odds
    overround = implied_p1 + implied_p2
    if not (overround > 0 and math.isfinite(overround)):
        prediction["market_insights"] = insights
        return None
    fair_p1, fair_p2 = implied_p1 / overround, implied_p2 / overround

    pick = str(prediction.get("pick") or "").lower()
    if pick not in {"p1", "p2"}:
        insights.update({
            "available": True,
            "snapshot_at": fetched_at,
            "reason": "no model winner side",
        })
        prediction["market_insights"] = insights
        return None

    model_pick_probability = model_p1 if pick == "p1" else model_p2
    market_fair_probability = fair_p1 if pick == "p1" else fair_p2
    picked_odds = p1_odds if pick == "p1" else p2_odds
    edge = model_pick_probability - market_fair_probability
    expected_value = model_pick_probability * picked_odds - 1.0
    value_signal = edge >= 0.035 and expected_value >= 0.05

    prediction["model_edge_vs_market"] = round(edge, 6)
    prediction["model_edge"] = round(edge, 6)
    prediction["expected_value"] = round(expected_value, 6)
    prediction["market_insights"] = {
        "provider": "SportyBet NG",
        "available": True,
        "snapshot_at": fetched_at,
        "winner": {
            "market_id": winner.get("market_id"),
            "market": winner.get("market"),
            "p1_book_odds": p1_odds,
            "p2_book_odds": p2_odds,
            "p1_raw_implied_probability": round(implied_p1, 6),
            "p2_raw_implied_probability": round(implied_p2, 6),
            "overround": round(overround, 6),
            "p1_fair_probability": round(fair_p1, 6),
            "p2_fair_probability": round(fair_p2, 6),
            "model_p1_probability": round(model_p1, 6),
            "model_p2_probability": round(model_p2, 6),
        },
        "picked_side": pick,
        "picked_model_probability": round(model_pick_probability, 6),
        "picked_bookmaker_odds": picked_odds,
        "picked_market_fair_probability": round(market_fair_probability, 6),
        "winner_model_edge_vs_market": round(edge, 6),
        "winner_expected_value": round(expected_value, 6),
        "winner_value_signal": bool(value_signal),
        "value_gate": {
            "minimum_model_edge": 0.035,
            "minimum_expected_value": 0.05,
            "model_edge_passed": edge >= 0.035,
            "expected_value_passed": expected_value >= 0.05,
        },
    }
    return {"edge": edge, "expected_value": expected_value, "value_signal": value_signal}


def main():
    predictions=load(DATA/'predictions.json',[])
    tennis_history=load(DATA/'tennis_prediction_archive.json',[])
    fetched_at=datetime.now(timezone.utc).isoformat()
    all_events=[]; errors=[]; diagnostics={'sportybet_samples':{},'prediction_samples':{}}
    for sport in ('football','tennis'):
        try:
            events=[]
            for page in range(1,11):
                body=fetch(sport,page=page)
                batch=flatten(body)
                events.extend(batch)
                if len(batch)<100:break
            dedup={str(e.get('eventId')):e for e in events if e.get('eventId')}
            events=list(dedup.values())
            all_events.extend((sport,e) for e in events)
            diagnostics['sportybet_samples'][sport]=[{'event_id':e.get('eventId'),'home':e.get('homeTeamName'),'away':e.get('awayTeamName'),'start':e.get('estimateStartTime'),'market_count':len(e.get('markets') or [])} for e in events[:10]]
            print(f'SportyBet {sport}: {len(events)} fixtures received across pages')
        except Exception as exc:
            errors.append(f'{sport}:{exc}')
            print(f'SportyBet {sport}: ERROR {exc}')
    matched=0; winner_prices=0; total_prices=0
    for sport in ('football','tennis'):
        diagnostics['prediction_samples'][sport]=[{'event_id':p.get('event_id'),'p1':p.get('player_1') or p.get('home_team'),'p2':p.get('player_2') or p.get('away_team'),'start':p.get('start_time')} for p in predictions if p.get('sport')==sport][:10]
    for p in predictions:
        sport=p.get('sport')
        if sport not in SPORT_IDS:continue
        event,match_type=find_event(p,[e for s,e in all_events if s==sport])
        if not event:
            if sport=='tennis':
                align_tennis_total_prediction(p,[],tennis_history,missing_status='SPORTYBET_EVENT_UNMATCHED',updated_at=fetched_at)
                apply_tennis_winner_value(p,None,fetched_at)
            continue
        winner,totals=extract_markets(p,event)
        if sport=='tennis':
            align_tennis_total_prediction(p,totals,tennis_history,updated_at=fetched_at)
            apply_tennis_winner_value(p,winner,fetched_at)
        snap={'source':'SportyBet NG web API via Cloudflare proxy','fetched_at':fetched_at,'match_type':match_type,'sportybet_event_id':event.get('eventId'),'league':event.get('_league'),'sportybet_start_time':event.get('estimateStartTime')}
        if winner:
            snap['winner']=winner; winner_prices+=1
        if totals:
            snap['total_games']=totals; total_prices+=len(totals)
        if winner or totals:
            p['sportybet_market_snapshot']=snap
            p['market_source']='SportyBet NG'
            p['odds_timestamp']=fetched_at
            if winner:
                p['sportybet_winner_odds']=winner
            if totals:
                p['sportybet_total_games_odds']=totals
            matched+=1
    status={'updated_at':fetched_at,'source':'SportyBet NG web API via Cloudflare proxy','endpoint':ENDPOINT,'sports_requested':['football','tennis'],'fixtures_received':len(all_events),'predictions_seen':sum(1 for p in predictions if p.get('sport') in SPORT_IDS),'predictions_matched':matched,'winner_price_records':winner_prices,'total_games_price_records':total_prices,'errors':errors,'status':'LIVE_MARKET_SYNC' if matched else 'NO_CURRENT_SPORTYBET_MATCHES','diagnostics':diagnostics}
    (DATA/'sportybet_odds_snapshot.json').write_text(json.dumps(status,indent=2)+'\n',encoding='utf-8')
    (DATA/'predictions.json').write_text(json.dumps(predictions,indent=2,ensure_ascii=False)+'\n',encoding='utf-8')
    print(json.dumps(status,indent=2))


if __name__=='__main__':main()
