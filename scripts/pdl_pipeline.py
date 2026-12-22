"""England U21 Professional Development League prediction pipeline.

Historical results: BetStudy current-season results page.
Upcoming fixtures: Match Signal's SportyBet NG proxy, filtered to the exact
PDL tournament name. Model fitting is independent of bookmaker prices.
"""
from __future__ import annotations
import json, math, re
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo
import requests
from bs4 import BeautifulSoup

ROOT=Path(__file__).resolve().parents[1]
DATA=ROOT/"data"
SPORTY="https://match-signal.pages.dev/api/sportybet"
LEAGUE="England Amateur - U21 Professional Development League"
RESULTS_URL="https://www.betstudy.com/soccer-stats/c/england/u21-professional-development-league-2/d/results/"
TRUESCORES_URL="https://truescores.ai/fixtures/english-u21-professional-development-league-2-t1008.html"
YALLASPORT_URL="https://yallasport.com/en/league/professional-development-league-703/fixtures"
FULL_SCHEDULE_SOURCES={"TrueScores","YallaSport","VerifiedScheduleSnapshot"}
MIN_FULL_SCHEDULE_FUTURE_FIXTURES=12
MIN_SNAPSHOT_HISTORICAL_ROWS=50
LAST_UPCOMING_SOURCE_DIAGNOSTICS=[]
S=requests.Session()
S.headers.update({"User-Agent":"Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36","Accept":"text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8","Accept-Language":"en-GB,en-US;q=0.9,en;q=0.8","Cache-Control":"no-cache"})

def parse_date(v):
    try:return datetime.fromisoformat(str(v).replace("Z","+00:00")).replace(tzinfo=timezone.utc) if "+" not in str(v) else datetime.fromisoformat(str(v).replace("Z","+00:00"))
    except Exception:
        for f in ("%d.%m.%Y","%Y-%m-%d"):
            try:return datetime.strptime(str(v).strip(),f).replace(tzinfo=timezone.utc)
            except Exception:pass
    return None


def future_only(rows, now=None):
    """Return only fixtures with a valid kickoff strictly in the future."""
    now = now or datetime.now(timezone.utc)
    future = []
    for row in rows or []:
        start = parse_date(row.get("start_time"))
        if start and start > now:
            future.append(row)
    return sorted(future, key=lambda row: parse_date(row.get("start_time")) or now)

def betstudy_history():
    response=S.get(RESULTS_URL,timeout=30)
    response.raise_for_status()

    # BetStudy's current results page is card/list markup, not an HTML table.
    # Parse the visible result sequence directly: date -> home -> score -> away.
    soup=BeautifulSoup(response.text,"html.parser")
    strings=list(soup.stripped_strings)
    stop=next(
        (i for i,value in enumerate(strings)
         if "quick stats" in value.lower()),
        len(strings),
    )
    strings=strings[:stop]

    date_re=re.compile(r"^(\d{2}\.\d{2}\.\d{4})(?:\s+.*)?$")
    score_re=re.compile(r"^(\d+)\s*-\s*(\d+)$")
    rows=[]
    current_date=None

    for i,value in enumerate(strings):
        dm=date_re.match(value)
        if dm:
            current_date=dm.group(1)
            continue

        sm=score_re.match(value)
        if not sm or not current_date:
            continue

        # The visible result card sequence places the home team immediately
        # before the score and the away team immediately after it.
        before=strings[i-1].strip() if i else ""
        after=strings[i+1].strip() if i+1<len(strings) else ""
        if not before or not after:
            continue

        # Skip UI/control text that can occur around the result list.
        blocked={"HOME","AWAY","ODDS","PREDICTIONS","RESULTS","SHOW MORE"}
        if before.upper() in blocked or after.upper() in blocked:
            continue

        d=parse_date(current_date)
        if not d:
            continue

        rows.append({
            "event_id":f"betstudy|{d.date()}|{before}|{after}",
            "start_time":d.isoformat(),
            "home":before,
            "away":after,
            "home_score":float(sm.group(1)),
            "away_score":float(sm.group(2)),
            "source":"BetStudy current-season PDL results",
        })

    rows=[x for x in rows if x["home"] and x["away"]]
    if not rows:
        raise RuntimeError("BetStudy PDL result cards were not parsed")
    return sorted(
        {x["event_id"]:x for x in rows}.values(),
        key=lambda x:x["start_time"]
    )




def verified_results_snapshot(now=None):
    """Load the dated current-season results snapshot if BetStudy history is blocked."""
    path=DATA/"pdl_results_snapshot.json"
    if not path.exists():
        raise RuntimeError("verified PDL results snapshot is missing")
    body=json.loads(path.read_text(encoding="utf-8"))
    effective_now=now or datetime.now(timezone.utc)
    expires=parse_date(body.get("expires_at"))
    if not expires or effective_now > expires:
        raise RuntimeError(f"verified PDL results snapshot expired at {body.get('expires_at')}")
    if body.get("competition") != LEAGUE or not body.get("source_url") or not body.get("captured_at"):
        raise RuntimeError("verified PDL results snapshot metadata is incomplete")
    fixtures=body.get("fixtures")
    if not isinstance(fixtures,list) or len(fixtures) < MIN_SNAPSHOT_HISTORICAL_ROWS:
        raise RuntimeError("verified PDL results snapshot contains too few matches")
    rows=[]
    for fixture in fixtures:
        if not isinstance(fixture,dict):
            continue
        start=parse_date(fixture.get("start_time"))
        home=_canonical_pdl_team(fixture.get("home"))
        away=_canonical_pdl_team(fixture.get("away"))
        try:
            home_score=float(fixture.get("home_score"))
            away_score=float(fixture.get("away_score"))
        except (TypeError,ValueError):
            continue
        if not start or start > effective_now or not home or not away:
            continue
        rows.append({
            "event_id":str(fixture.get("event_id") or f"verified-pdl-result|{start.date()}|{home}|{away}"),
            "start_time":start.isoformat(),
            "home":home,
            "away":away,
            "home_score":home_score,
            "away_score":away_score,
            "source":f"Verified {body.get('source_name','external')} result snapshot captured {body.get('captured_at')}",
        })
    unique={row["event_id"]:row for row in rows}
    if len(unique) < MIN_SNAPSHOT_HISTORICAL_ROWS:
        raise RuntimeError("verified PDL results snapshot has too few valid past matches")
    return sorted(unique.values(),key=lambda row:row["start_time"])


def history():
    try:
        return betstudy_history(), "BetStudy"
    except Exception as primary_error:
        # The official-looking public fixture/results page was inspected and
        # its completed current-season results captured on 2026-12-22. Use that
        # dated snapshot only when BetStudy history is unavailable; it expires
        # explicitly and is not presented as a live results feed.
        try:
            rows=verified_results_snapshot()
            return rows, "YallaSport results snapshot as of 2026-12-22"
        except Exception as fallback_error:
            raise RuntimeError(
                f"BetStudy history unavailable: {primary_error}; "
                f"YallaSport results snapshot unavailable: {fallback_error}; "
                "SofaScore fallback disabled after upstream 403 challenge"
            ) from primary_error



def _competition_text(value):
    if isinstance(value, dict):
        return str(value.get("name") or value.get("tournamentName") or value.get("competition") or "")
    return str(value or "")


def _is_pdl2_competition(tournament_name, category_name=""):
    """Match the specific English U21 PDL2 competition, not other youth leagues."""
    combined=" ".join((str(tournament_name or ""),str(category_name or ""))).lower()
    normalized=re.sub(r"[^a-z0-9]+"," ",combined).strip()
    canonical=re.sub(r"[^a-z0-9]+"," ",LEAGUE.lower()).strip()
    if canonical in normalized:
        return True
    has_age_group=("u21" in normalized) or ("under 21" in normalized)
    return (
        "professional development league" in normalized
        and has_age_group
        and ("league 2" in normalized or "england amateur" in normalized)
    )


def _sportybet_tournament_event_pairs(body):
    """Return (tournament metadata, event) pairs from nested or array responses."""
    data=body.get("data",body) if isinstance(body,dict) else body
    if isinstance(data,dict):
        groups=data.get("tournaments")
        if isinstance(groups,list):
            pairs=[]
            for group in groups:
                if not isinstance(group,dict):
                    continue
                for event in group.get("events") or []:
                    if isinstance(event,dict):
                        pairs.append((group,event))
            return pairs
        if isinstance(data.get("events"),list):
            return [(data,event) for event in data["events"] if isinstance(event,dict)]
        return []
    if isinstance(data,list):
        pairs=[]
        for item in data:
            if not isinstance(item,dict):
                continue
            if isinstance(item.get("events"),list):
                pairs.extend((item,event) for event in item["events"] if isinstance(event,dict))
            else:
                pairs.append(({},item))
        return pairs
    return []


def _sportybet_pair_labels(tournament,event):
    event_sport=event.get("sport") if isinstance(event.get("sport"),dict) else {}
    event_category=event_sport.get("category") if isinstance(event_sport.get("category"),dict) else {}
    tournament_obj=event_category.get("tournament") or event.get("tournament")
    tournament_name=(
        _competition_text(tournament.get("name") or tournament.get("tournamentName") or tournament.get("competition"))
        or _competition_text(tournament_obj)
        or _competition_text(event.get("tournamentName") or event.get("competition"))
    )
    category_obj=tournament.get("category") or event.get("category") or event_category
    if isinstance(category_obj,dict):
        category_name=str(
            tournament.get("categoryName")
            or category_obj.get("name")
            or event.get("categoryName")
            or ""
        )
    else:
        category_name=str(tournament.get("categoryName") or event.get("categoryName") or category_obj or "")
    return tournament_name,category_name


def sportybet_upcoming():
    params={"sportId":"sr:sport:1","marketId":"1,18,10,14,16,29,45,47","pageSize":"100","pageNum":"1","timeline":"168"}
    r=S.get(SPORTY,params=params,timeout=30)
    r.raise_for_status()
    body=r.json()
    if isinstance(body,dict) and body.get("bizCode") not in (None,10000):
        raise RuntimeError(f"SportyBet bizCode {body.get('bizCode')}")
    if isinstance(body,dict) and body.get("ok") is False:
        raise RuntimeError(str(body.get("error") or "SportyBet proxy returned ok=false"))
    events=[]
    for tournament,event in _sportybet_tournament_event_pairs(body):
        tournament_name,category_name=_sportybet_pair_labels(tournament,event)
        if not _is_pdl2_competition(tournament_name,category_name):
            continue
        raw_start=event.get("estimateStartTime") or event.get("start_time_ms") or event.get("startTime") or event.get("start_time")
        start=None
        if isinstance(raw_start,(int,float)) or (isinstance(raw_start,str) and raw_start.strip().isdigit()):
            try:
                numeric=float(raw_start)
                if numeric>0:
                    seconds=numeric/1000 if numeric>100000000000 else numeric
                    start=datetime.fromtimestamp(seconds,tz=timezone.utc)
            except (TypeError,ValueError,OverflowError,OSError):
                start=None
        elif raw_start:
            start=parse_date(raw_start)
        if not start:
            continue
        home=_canonical_pdl_team(event.get("homeTeamName") or event.get("home") or event.get("team_1") or "")
        away=_canonical_pdl_team(event.get("awayTeamName") or event.get("away") or event.get("team_2") or "")
        if not home or not away:
            continue
        event_id=str(event.get("eventId") or event.get("event_id") or event.get("id") or "").strip()
        if not event_id:
            event_id=f"sportybet-pdl|{start.date()}|{home}|{away}"
        events.append({
            "event_id":event_id,
            "start_time":start.isoformat(),
            "home":home,
            "away":away,
            "home_score":None,
            "away_score":None,
            "source":"SportyBet NG via Match Signal proxy",
        })
    return sorted(
        {x["event_id"]:x for x in events}.values(),
        key=lambda x:x["start_time"]
    )


def _team_key(value):
    text=str(value or "").lower()
    text=re.sub(r"\(\s*r\s*\)"," ",text)
    text=re.sub(r"\b(?:u\s*21|under\s*21|res|reserves)\b"," ",text)
    text=re.sub(r"\butd\b","united",text)
    text=re.sub(r"\bwed\b","wednesday",text)
    key=" ".join(re.sub(r"[^a-z0-9]+"," ",text).split())
    # Competition providers shorten several official team names differently.
    aliases={
        "wigan":"wigan athletic",
        "sheffield wed":"sheffield wednesday",
        "sheffield utd":"sheffield united",
        "peterborough":"peterborough united",
        "colchester":"colchester united",
        "coventry":"coventry city",
        "hull":"hull city",
        "cardiff":"cardiff city",
        "swansea":"swansea city",
        "fleetwood":"fleetwood town",
        "huddersfield":"huddersfield town",
        "charlton":"charlton athletic",
        "bolton":"bolton wanderers",
        "qpr":"queens park rangers",
    }
    return aliases.get(key,key)


def _canonical_pdl_team(value):
    """Map common provider variants to the team labels used by PDL history."""
    key=_team_key(value)
    canonical={
        "wigan athletic":"Wigan Athletic U21",
        "huddersfield town":"Huddersfield Town U21",
        "fleetwood town":"Fleetwood Town U21",
        "millwall":"Millwall U21",
        "peterborough united":"Peterborough United U21",
        "colchester united":"Colchester United U21",
        "coventry city":"Coventry City U21",
        "sheffield wednesday":"Sheffield Wednesday U21",
        "sheffield united":"Sheffield United U21",
        "barnsley":"Barnsley U21",
        "bolton wanderers":"Bolton Wanderers U21",
        "queens park rangers":"Queens Park Rangers U21",
        "swansea city":"Swansea City U21",
        "bristol city":"Bristol City U21",
        "cardiff city":"Cardiff City U21",
        "hull city":"Hull City U21",
        "charlton athletic":"Charlton Athletic U21",
    }
    return canonical.get(key,str(value or "").strip())


def _fixture_key(row):
    start=parse_date(row.get("start_time"))
    return (
        start.date().isoformat() if start else "",
        _team_key(row.get("home")),
        _team_key(row.get("away")),
    )


def _betstudy_schedule_fixtures(strings):
    """Parse all dated fixture cards before the page switches to historical results."""
    now_date=datetime.now(timezone.utc).date()
    date_re=re.compile(r"^(\d{1,2})\.(\d{1,2})\.(\d{4})(?:\s+.*)?$")
    time_re=re.compile(r"^(\d{1,2}):(\d{2})$")
    rows=[]
    current_date=None
    started_schedule=False
    blocked={"SHOW MORE","HOME","AWAY","ODDS","RESULTS","PREDICTIONS"}
    for i,value in enumerate(strings):
        dm=date_re.match(str(value).strip())
        if dm:
            try:
                candidate=datetime(int(dm.group(3)),int(dm.group(2)),int(dm.group(1))).date()
            except ValueError:
                current_date=None
                continue
            if candidate>=now_date:
                current_date=candidate
                started_schedule=True
            elif started_schedule:
                # The BetStudy page lists the current/future fixture cards first,
                # then switches to past results. Stop at that boundary.
                break
            else:
                current_date=None
            continue
        tm=time_re.match(str(value).strip())
        if not tm or current_date is None or i==0 or i+1>=len(strings):
            continue
        home=_canonical_pdl_team(strings[i-1])
        away=_canonical_pdl_team(strings[i+1])
        if not home or not away or home.upper() in blocked or away.upper() in blocked:
            continue
        hour,minute=int(tm.group(1)),int(tm.group(2))
        if hour>23 or minute>59:
            continue
        start=datetime(
            current_date.year,current_date.month,current_date.day,hour,minute,
            tzinfo=timezone.utc
        )
        rows.append({
            "event_id":f"betstudy-upcoming|{start.date()}|{home}|{away}",
            "start_time":start.isoformat(),
            "home":home,
            "away":away,
            "home_score":None,
            "away_score":None,
            "source":"BetStudy full PDL league fixture schedule",
        })
    return sorted(
        {_fixture_key(row):row for row in rows if row.get("home") and row.get("away")}.values(),
        key=lambda row:row["start_time"]
    )


def _betstudy_computer_prediction_fixtures(strings):
    """Legacy fallback for pages where the full fixture schedule is not rendered."""
    start_idx=next(
        (i for i,value in enumerate(strings) if "computer prediction" in value.lower()),
        0,
    )
    stop=next(
        (i for i in range(start_idx+1,len(strings))
         if "u21 professional development league 2 predictions" in strings[i].lower()),
        len(strings),
    )
    date_re=re.compile(r"^(\d{1,2})\s+([A-Za-z]+)\s+(\d{4})\s+(\d{1,2}):(\d{2})$")
    rows=[]
    for i in range(start_idx+1,stop):
        dm=date_re.match(strings[i])
        if not dm or i==0:
            continue
        match_name=str(strings[i-1]).strip()
        parts=[x.strip() for x in match_name.split(" - ",1)]
        if len(parts)!=2:
            continue
        try:
            start=datetime.strptime(strings[i],"%d %B %Y %H:%M").replace(tzinfo=timezone.utc)
        except Exception:
            continue
        rows.append({
            "event_id":f"betstudy-upcoming|{start.date()}|{parts[0]}|{parts[1]}",
            "start_time":start.isoformat(),
            "home":_canonical_pdl_team(parts[0]),
            "away":_canonical_pdl_team(parts[1]),
            "home_score":None,
            "away_score":None,
            "source":"BetStudy PDL computer-prediction fixture fallback",
        })
    return sorted(
        {_fixture_key(row):row for row in rows}.values(),
        key=lambda row:row["start_time"]
    )


def betstudy_upcoming():
    response=S.get(RESULTS_URL,timeout=30)
    response.raise_for_status()
    strings=list(BeautifulSoup(response.text,"html.parser").stripped_strings)
    rows=_betstudy_schedule_fixtures(strings)
    if not rows:
        rows=_betstudy_computer_prediction_fixtures(strings)
    if not rows:
        raise RuntimeError("BetStudy PDL upcoming schedule cards were not parsed")
    return rows


def yallasport_upcoming():
    """Read the broad 2026/27 Professional Development League fixture agenda."""
    response=S.get(YALLASPORT_URL,timeout=30)
    response.raise_for_status()
    strings=list(BeautifulSoup(response.text,"html.parser").stripped_strings)
    # The fixture cards are made from nested text nodes on the live page.
    # Matching each stripped string separately silently drops almost every row.
    # Rejoin the readable text before scanning each date/team card boundary.
    page_text=" ".join(str(value).strip() for value in strings if str(value).strip())
    row_re=re.compile(
        r"(?:Mon|Tue|Wed|Thu|Fri|Sat|Sun)\s+"
        r"(?P<day>\d{1,2})\s+(?P<month>[A-Za-z]{3}),?\s+"
        r"(?P<hour>\d{1,2}):(?P<minute>\d{2})\s+"
        r"(?P<home>[^#×]+?)#\d+\s*·.*?×\s*(?P<away>[^#×]+?)#\d+\s*·.*?Match Center",
        re.I,
    )
    today=datetime.now(ZoneInfo("Europe/London")).date()
    rows=[]
    for match in row_re.finditer(page_text):
        if not match:
            continue
        day=int(match.group("day"))
        month=datetime.strptime(match.group("month"),"%b").month
        year=today.year+(1 if month < today.month else 0)
        hour=int(match.group("hour"))
        minute=int(match.group("minute"))
        try:
            local_start=datetime(year,month,day,hour,minute,tzinfo=timezone(timedelta(hours=3)))
        except ValueError:
            continue
        start=local_start.astimezone(timezone.utc)
        home=_canonical_pdl_team(match.group("home"))
        away=_canonical_pdl_team(match.group("away"))
        if not home or not away:
            continue
        rows.append({
            "event_id":f"yallasport-pdl|{start.date()}|{home}|{away}",
            "start_time":start.isoformat(),
            "home":home,
            "away":away,
            "home_score":None,
            "away_score":None,
            "source":"Yalla Sport 2026/27 Professional Development League fixture agenda",
        })
    deduplicated={_fixture_key(row):row for row in rows}
    if not deduplicated:
        raise RuntimeError("Yalla Sport PDL fixture cards were not parsed")
    return sorted(deduplicated.values(),key=lambda row:row["start_time"])


def truescores_upcoming():
    """Read the full upcoming schedule from the independent TrueScores PDL2 fixtures page."""
    response=S.get(TRUESCORES_URL,timeout=30)
    response.raise_for_status()
    strings=list(BeautifulSoup(response.text,"html.parser").stripped_strings)
    page_text=" ".join(str(value).strip() for value in strings if str(value).strip())
    # As with YallaSport, fixtures may be split across nested spans. Scan the
    # combined document text and stop each away-team capture at the next dated
    # fixture or a clear page-section boundary.
    row_re=re.compile(
        r"(?P<day>\d{1,2})/(?P<month>\d{1,2})(?:/(?P<year>\d{4}))?\s+"
        r"(?P<hour>\d{1,2}):(?P<minute>\d{2})\s+"
        r"(?:ENG\s+U21\s+League\s+2|English\s+U21\s+Professional\s+Development\s+League\s+2)\s+"
        r"(?P<home>.+?)\s+(?:vs\.?|v\.?)\s+(?P<away>.+?)"
        r"(?=\s+\d{1,2}/\d{1,2}(?:/\d{4})?\s+\d{1,2}:\d{2}\s+"
        r"(?:ENG\s+U21\s+League\s+2|English\s+U21\s+Professional\s+Development\s+League\s+2)"
        r"|\s+(?:Match Center|Full Table|Open match|Standings|Fixtures|Results)\b|$)",
        re.I,
    )
    today=datetime.now(ZoneInfo("Europe/London")).date()
    rows=[]
    for match in row_re.finditer(page_text):
        if not match:
            continue
        day=int(match.group("day"))
        month=int(match.group("month"))
        year=int(match.group("year") or today.year)
        if not match.group("year") and month < today.month:
            year+=1
        hour=int(match.group("hour"))
        minute=int(match.group("minute"))
        try:
            local_start=datetime(year,month,day,hour,minute,tzinfo=ZoneInfo("Europe/London"))
        except ValueError:
            continue
        start=local_start.astimezone(timezone.utc)
        home=_canonical_pdl_team(match.group("home"))
        away=_canonical_pdl_team(match.group("away"))
        if not home or not away:
            continue
        rows.append({
            "event_id":f"truescores-pdl|{start.date()}|{home}|{away}",
            "start_time":start.isoformat(),
            "home":home,
            "away":away,
            "home_score":None,
            "away_score":None,
            "source":"TrueScores England U21 PDL2 fixture schedule",
        })
    deduplicated={_fixture_key(row):row for row in rows}
    if not deduplicated:
        raise RuntimeError("TrueScores PDL2 dated fixture rows were not parsed")
    return sorted(deduplicated.values(),key=lambda row:row["start_time"])


def verified_schedule_snapshot(now=None):
    """Load the dated, source-attributed full schedule if live providers fail."""
    path=DATA/"pdl_schedule_snapshot.json"
    if not path.exists():
        raise RuntimeError("verified PDL schedule snapshot is missing")
    body=json.loads(path.read_text(encoding="utf-8"))
    effective_now=now or datetime.now(timezone.utc)
    expires=parse_date(body.get("expires_at"))
    if not expires or effective_now > expires:
        raise RuntimeError(f"verified PDL schedule snapshot expired at {body.get('expires_at')}")
    if body.get("competition") != LEAGUE or not body.get("source_url") or not body.get("captured_at"):
        raise RuntimeError("verified PDL schedule snapshot metadata is incomplete")
    fixtures=body.get("fixtures")
    if not isinstance(fixtures,list) or len(fixtures) < MIN_FULL_SCHEDULE_FUTURE_FIXTURES:
        raise RuntimeError("verified PDL schedule snapshot contains too few fixtures")
    rows=[]
    for fixture in fixtures:
        if not isinstance(fixture,dict):
            continue
        start=parse_date(fixture.get("start_time"))
        home=_canonical_pdl_team(fixture.get("home"))
        away=_canonical_pdl_team(fixture.get("away"))
        if not start or not home or not away:
            continue
        rows.append({
            "event_id":str(fixture.get("event_id") or f"verified-pdl-snapshot|{start.date()}|{home}|{away}"),
            "start_time":start.isoformat(),
            "home":home,
            "away":away,
            "home_score":None,
            "away_score":None,
            "source":f"Verified {body.get('source_name','external')} fixture snapshot captured {body.get('captured_at')}",
        })
    if len({_fixture_key(row) for row in rows}) < MIN_FULL_SCHEDULE_FUTURE_FIXTURES:
        raise RuntimeError("verified PDL schedule snapshot has too few unique fixtures")
    return rows


def upcoming(now=None):
    """Union independent fixture schedules and block partial feeds.

    If live full-schedule pages cannot be parsed, use the dated, source-attributed
    schedule snapshot as a temporary fallback. The snapshot has an explicit expiry;
    after that date the feed remains blocked unless a live source works.
    """
    global LAST_UPCOMING_SOURCE_DIAGNOSTICS
    errors=[]
    combined={}
    sources_used=[]
    source_diagnostics=[]
    effective_now=now or datetime.now(timezone.utc)
    for source,fetch in (
        ("TrueScores",truescores_upcoming),
        ("BetStudy",betstudy_upcoming),
        ("SportyBet",sportybet_upcoming),
        ("YallaSport",yallasport_upcoming),
    ):
        try:
            raw_events=fetch()
            events=future_only(raw_events,effective_now)
            # Yalla's page displays a timezone-shifted kickoff. Same-day rows
            # remain withheld until another provider corroborates the date.
            if source=="YallaSport":
                current_date=effective_now.astimezone(ZoneInfo("Europe/London")).date()
                events=[row for row in events if (parse_date(row.get("start_time")) or effective_now).astimezone(ZoneInfo("Europe/London")).date()>current_date]
            diagnostic={
                "source":source,
                "status":"OK" if events else "NO_FUTURE_FIXTURES",
                "parsed_fixtures":len(raw_events or []),
                "future_fixtures":len(events),
                "new_unique_fixtures":0,
                "error":None,
            }
            if not events:
                errors.append(f"{source}: no future fixtures")
                source_diagnostics.append(diagnostic)
                continue
            added=0
            for event in events:
                key=_fixture_key(event)
                if not key[1] or not key[2]:
                    continue
                if key not in combined:
                    combined[key]=event
                    added+=1
            diagnostic["new_unique_fixtures"]=added
            source_diagnostics.append(diagnostic)
            if added:
                sources_used.append(source)
        except Exception as exc:
            message=f"{type(exc).__name__}: {str(exc)[:300]}"
            errors.append(f"{source}: {message}")
            source_diagnostics.append({
                "source":source,"status":"ERROR","parsed_fixtures":0,
                "future_fixtures":0,"new_unique_fixtures":0,"error":message,
            })

    live_full_schedule_rows=max(
        (item["future_fixtures"] for item in source_diagnostics
         if item["source"] in {"TrueScores","YallaSport"} and item["status"]=="OK"),
        default=0,
    )
    if live_full_schedule_rows < MIN_FULL_SCHEDULE_FUTURE_FIXTURES:
        try:
            raw_events=verified_schedule_snapshot(effective_now)
            events=future_only(raw_events,effective_now)
            diagnostic={
                "source":"VerifiedScheduleSnapshot",
                "status":"OK" if events else "NO_FUTURE_FIXTURES",
                "parsed_fixtures":len(raw_events or []),
                "future_fixtures":len(events),
                "new_unique_fixtures":0,
                "error":None,
                "source_url":"https://yallasport.com/en/league/professional-development-league-703/fixtures",
                "captured_at":"2026-12-22",
            }
            added=0
            for event in events:
                key=_fixture_key(event)
                if not key[1] or not key[2]:
                    continue
                if key not in combined:
                    combined[key]=event
                    added+=1
            diagnostic["new_unique_fixtures"]=added
            source_diagnostics.append(diagnostic)
            if added:
                sources_used.append("VerifiedScheduleSnapshot")
        except Exception as exc:
            message=f"{type(exc).__name__}: {str(exc)[:300]}"
            errors.append(f"VerifiedScheduleSnapshot: {message}")
            source_diagnostics.append({
                "source":"VerifiedScheduleSnapshot","status":"ERROR",
                "parsed_fixtures":0,"future_fixtures":0,
                "new_unique_fixtures":0,"error":message,
                "source_url":"https://yallasport.com/en/league/professional-development-league-703/fixtures",
            })

    LAST_UPCOMING_SOURCE_DIAGNOSTICS=source_diagnostics
    if combined:
        full_schedule_rows=max(
            (item["future_fixtures"] for item in source_diagnostics
             if item["source"] in FULL_SCHEDULE_SOURCES and item["status"]=="OK"),
            default=0,
        )
        if full_schedule_rows < MIN_FULL_SCHEDULE_FUTURE_FIXTURES:
            raise RuntimeError(
                "Full-schedule coverage gate blocked a partial PDL feed: "
                f"best full-schedule source returned {full_schedule_rows} future fixtures; "
                f"at least {MIN_FULL_SCHEDULE_FUTURE_FIXTURES} required. "
                "Source diagnostics="+json.dumps(source_diagnostics,ensure_ascii=False)
            )
        rows=sorted(combined.values(),key=lambda row:(row.get("start_time") or "",row.get("home") or "",row.get("away") or ""))
        return rows,"+".join(sources_used)
    raise RuntimeError("No future PDL fixtures from configured sources: "+"; ".join(errors)+"; diagnostics="+json.dumps(source_diagnostics,ensure_ascii=False))


def pois(lam,k):return math.exp(-lam)*lam**k/math.factorial(k)

def outcome(lh,la):
    hp=[pois(lh,k) for k in range(13)];ap=[pois(la,k) for k in range(13)];h=d=a=0.0
    for i,x in enumerate(hp):
        for j,y in enumerate(ap):
            if i>j:h+=x*y
            elif i==j:d+=x*y
            else:a+=x*y
    s=h+d+a;return h/s,d/s,a/s

def over(total,line):return 1-sum(pois(total,k) for k in range(math.floor(line)+1))

def build(hist,future):
    now=datetime.now(timezone.utc)
    lh=sum(x["home_score"] for x in hist)/len(hist);la=sum(x["away_score"] for x in hist)/len(hist)
    stats={}
    for x in hist:
        d=parse_date(x["start_time"]);age=max(0,(now-d).total_seconds()/86400) if d else 0;w=math.exp(-math.log(2)*age/120)
        for t,gf,ga in ((x["home"],x["home_score"],x["away_score"]),(x["away"],x["away_score"],x["home_score"])):
            q=stats.setdefault(t,{"gf":0,"ga":0,"w":0});q["gf"]+=w*gf;q["ga"]+=w*ga;q["w"]+=w
    out=[]
    for x in future:
        h=stats.get(x["home"],{});a=stats.get(x["away"],{});hw=min(1,h.get("w",0)/(h.get("w",0)+4));aw=min(1,a.get("w",0)/(a.get("w",0)+4))
        ha=h.get("gf",0)/max(h.get("w",1),1e-9);hd=h.get("ga",0)/max(h.get("w",1),1e-9);aa=a.get("gf",0)/max(a.get("w",1),1e-9);ad=a.get("ga",0)/max(a.get("w",1),1e-9)
        hatk=hw*(ha/max(lh,.5))+(1-hw);hdef=hw*(hd/max(la,.4))+(1-hw);aatk=aw*(aa/max(la,.4))+(1-aw);adef=aw*(ad/max(lh,.5))+(1-aw)
        ex_h=max(.2,lh*hatk*adef);ex_a=max(.15,la*aatk*hdef);total=ex_h+ex_a;hp,dp,ap=outcome(ex_h,ex_a);probs={"p1":round(hp,4),"draw":round(dp,4),"p2":round(ap,4)}
        pick=max((("p1",hp),("draw",dp),("p2",ap)),key=lambda z:z[1])[0];ladder={}
        for line in (1.5,2.5,3.5,4.5):
            o=over(total,line);ladder[str(line)]={"line":line,"over":round(o,4),"under":round(1-o,4),"pick":"over" if o>=.5 else "under","fair_over":round(1/max(o,1e-9),2),"fair_under":round(1/max(1-o,1e-9),2)}
        btts=(1-math.exp(-ex_h))*(1-math.exp(-ex_a))
        out.append({"sport":"football","league":LEAGUE,"event_id":x["event_id"],"start_time":x["start_time"],"player_1":x["home"],"player_2":x["away"],"probabilities":probs,"pick":pick,"confidence":round(max(hp,dp,ap),4),"expected_goals":{"p1":round(ex_h,2),"p2":round(ex_a,2),"total":round(total,2)},"markets":{"over_under":{"line":2.5,"over":ladder["2.5"]["over"],"under":ladder["2.5"]["under"],"pick":ladder["2.5"]["pick"],"source":"PDL time-safe recency-weighted attack/defence + Poisson","ladder":ladder},"btts":{"yes":round(btts,4),"no":round(1-btts,4)}},"fair_odds":{"p1":round(1/max(hp,1e-9),2),"draw":round(1/max(dp,1e-9),2),"p2":round(1/max(ap,1e-9),2)},"model":"PDL time-safe recency-weighted attack/defence + Poisson","model_version":"PDL-1.2-2026.09.22","prediction_status":"research_only","paper_only":True})
    return out

def main():
    now=datetime.now(timezone.utc).isoformat()
    status_path=DATA/"pdl_status.json"
    predictions_path=DATA/"pdl_predictions.json"
    previous={}
    try:
        previous=json.loads(status_path.read_text(encoding="utf-8"))
    except Exception:
        previous={}
    try:
        hist,history_source=history()
        future,fixture_source=upcoming()
        if fixture_source=="none":
            raise RuntimeError("all configured upcoming-fixture sources are unavailable")
        pred=build(hist,future)
    except Exception as exc:
        # Do not replace a last-known-good feed with fabricated empty data when
        # external providers block the runner (for example HTTP 403 responses).
        status={
            **previous,
            "status":"STALE_SOURCE_UNAVAILABLE",
            "last_attempt_at":now,
            "last_error":f"{type(exc).__name__}: {str(exc)[:1000]}",
            "fixture_source_diagnostics":LAST_UPCOMING_SOURCE_DIAGNOSTICS,
            "fixture_coverage_gate":"BLOCKED_PARTIAL_OR_UNAVAILABLE",
            "current_upcoming":0,
            "last_successful_update_at":previous.get("updated_at"),
            "preserved_last_known_good_predictions":predictions_path.exists(),
            "competition":LEAGUE,
            "model":"PDL-1.2-2026.09.22",
            "paper_only":True,
            "gates":{"model_live_trading_approved":False,"requires_walk_forward_validation":True,"requires_market_benchmark":True},
        }
        status_path.write_text(json.dumps(status,indent=2,ensure_ascii=False)+"\n",encoding="utf-8")
        print(json.dumps(status,indent=2))
        return
    status={"status":"CURRENT","updated_at":now,"last_attempt_at":now,"competition":LEAGUE,"historical_rows":len(hist),"current_upcoming":len(pred),"historical_source":history_source,"fixture_source":fixture_source,"fixture_source_diagnostics":LAST_UPCOMING_SOURCE_DIAGNOSTICS,"fixture_coverage_gate":"PASS","model":"PDL-1.2-2026.09.22","paper_only":True,"gates":{"model_live_trading_approved":False,"requires_walk_forward_validation":True,"requires_market_benchmark":True}}
    predictions_path.write_text(json.dumps(pred,indent=2,ensure_ascii=False)+"\n",encoding="utf-8")
    status_path.write_text(json.dumps(status,indent=2,ensure_ascii=False)+"\n",encoding="utf-8")
    print(json.dumps(status,indent=2))
if __name__=="__main__":main()
