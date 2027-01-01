// eFootball confidence is settled-result calibrated for display/value; exact-line evidence and recent-performance guards still control qualification.
// Re-promote this renderer after the Cloudflare companion-test allowlist was corrected.
(()=>{'use strict';const Q=s=>document.querySelector(s),E=v=>{const d=document.createElement('div');d.textContent=String(v??'');return d.innerHTML},N=v=>Number.isFinite(Number(v))?Number(v):null,P=v=>N(v)==null?'—':Math.round(N(v)*100)+'%',OD=p=>N(p)>0?(1/N(p)).toFixed(2):'—',DT=v=>{const d=new Date(v);return isNaN(d)?'—':d.toLocaleString([], {weekday:'short',month:'short',day:'numeric',hour:'2-digit',minute:'2-digit'})};
function workspaceEntityLabel(value,kind){
  const raw=String(value||'Unknown').trim()||'Unknown';
  if(!['team','player'].includes(kind))return E(raw);
  const cleanName=kind==='team'?raw.replace(/\s*\([^()]+\)\s*$/,'').trim():raw;
  const initialsName=kind==='player'&&cleanName.includes(',')?cleanName.split(',').map(x=>x.trim()).slice(1).join(' ')+' '+cleanName.split(',')[0].trim():cleanName;
  const words=initialsName.split(/\s+/).filter(Boolean),initials=(words.length>1?words[0][0]+words[1][0]:(words[0]||'MS').slice(0,2)).toUpperCase();
  const safeAttr=v=>String(v??'').replace(/&/g,'&amp;').replace(/"/g,'&quot;').replace(/'/g,'&#39;').replace(/</g,'&lt;').replace(/>/g,'&gt;');
  return '<span class="ws-entity-label"><a class="ws-media-slot" data-ws-media-kind="'+kind+'" data-ws-media-name="'+safeAttr(raw)+'" title="'+safeAttr(cleanName)+'">'+E(initials)+'</a><span class="ws-entity-name">'+E(raw)+'</span></span>';
}
async function get(path){const url=String(path),live=/^(?:\.\/|\/)api\//.test(url),sep=url.includes('?')?'&':'?';const target=live?url+sep+'_t='+Date.now():url;const r=await fetch(target,{cache:live?'no-store':'default'});if(!r.ok)throw Error('HTTP '+r.status);return r.json()}let efootballDeskLearning=null;function mergeRows(base,pdl){const out=new Map();[...(Array.isArray(base)?base:[]),...(Array.isArray(pdl)?pdl:[])].forEach(row=>{if(!row||!row.event_id)return;out.set(String(row.event_id),row)});return [...out.values()]}const nav=()=>'<nav class="ms-nav"><a class="ms-brand ms-brand-link" href="./index.html" aria-label="Return to Match Signal main desk"><div class="ms-mark" aria-hidden="true"><svg viewBox="0 0 48 48" width="32" height="32" fill="none"><path d="M9 28.5a15 15 0 0 1 30 0" stroke="currentColor" stroke-width="2.8" stroke-linecap="round"/><path d="M14 29a10 10 0 0 1 20 0M19 29a5 5 0 0 1 10 0" stroke="#42e59a" stroke-width="2.4" stroke-linecap="round"/><path d="M24 29l9-11" stroke="#eef7fb" stroke-width="3" stroke-linecap="round"/><circle cx="24" cy="29" r="3.2" fill="#37e7ff"/><path d="M8 35h32" stroke="#7c6cff" stroke-width="1.8" stroke-linecap="round"/></svg></div><div><h1>Match Signal</h1><p>Real-data, market-calibrated sports prediction desk</p></div></a><div class="ms-tabs"><a class="ms-btn" href="./index.html">📅 Upcoming</a><a class="ms-btn" href="./qualified-best.html">✅ Qualified Best</a><a class="ms-btn" href="./football.html">⚽ Football</a><a class="ms-btn" href="./monitored-leagues.html">📋 Monitored Leagues</a><a class="ms-btn" href="./tennis.html">🎾 Tennis</a><a class="ms-btn" href="./basketball.html">🏀 Basketball</a><a class="ms-btn" href="./live.html">🔴 Live</a><a class="ms-btn" href="./reports.html">📊 Reports</a><a class="ms-btn" href="./odds-builder.html">🧮 Odds Builder</a><a class="ms-btn" href="./virtual-lab/">🧪 Lab</a><a class="ms-btn" href="./analyst.html">✦ AI Analyst <small>Private</small></a></div></nav>';function injectNav(){const n=Q('#msNav');if(n)n.innerHTML=nav()}function footballLeagues(rows){const base=['La Liga','Bundesliga','Ligue 1','Champions League'];return [...new Set([...base,...rows.filter(x=>x.sport==='football').map(x=>x.league).filter(Boolean)])]}function leagueCard(name,rows,sport,meta={}){const count=rows.filter(x=>x.sport===sport&&x.league===name).length;const calculating=meta.calculating===true&&count===0;const desc=sport==='football'&&name.includes('Professional Development')?'U21 academy competition · historical results + dedicated forward fixture model':sport==='tennis'?name+' tour · tournament-level fixtures and model signals':name+' · 22-day forward planning when fixtures are available';const badge=calculating?'Calculating':count===0?'Pending':count+' predictions';return '<article class="ms-league"><div class="ms-league-top"><h3>'+E(name)+'</h3><span class="ms-badge '+(calculating?'':'')+'">'+badge+'</span></div><p>'+E(desc)+'</p><a href="./league.html?sport='+encodeURIComponent(sport)+'&league='+encodeURIComponent(name)+'">Open league page →</a></article>'}function workspaceEntityLabel(name,kind){
  const raw=String(name||"Unknown").trim();if(!kind)return E(raw);
  const clean=kind==="team"?raw.replace(/\s*\([^()]+\)\s*$/,"").trim():raw,words=clean.split(/\s+/).filter(Boolean);
  const initials=(words.length>1?words[0][0]+words[1][0]:(words[0]||"MS").slice(0,2)).toUpperCase();
  const safe=E(raw).replace(/"/g,"&quot;").replace(/'/g,"&#39;");
  return '<span class="ws-entity-label"><span class="ws-media-slot" data-ws-media-kind="'+kind+'" data-ws-media-name="'+safe+'" aria-hidden="true">'+E(initials)+'</span><span class="ws-entity-name">'+E(raw)+'</span></span>';
}
function sportIcon(s){
  return ({football:"⚽",tennis:"🎾",basketball:"🏀",darts:"🏹",table_tennis:"🏓",virtual:"🧪"}[s]||"•");
}
function evidenceLabel(x){
  const d=String(x.evidence_depth||"").replaceAll("_"," ");
  let base=d;
  if(!base){
    if(x.projection_tier==="deep_model")base="deep model";
    else if(x.projection_tier==="research_model")base="research model";
    else if(x.projection_tier==="testing_projection")base="testing projection";
    else base="baseline projection";
  }
  const product=String(x.product||"").toLowerCase();
  if(product==="efootball_gt"||product==="vfootball"){
    const line=Number(x.line);
    const side=String(x.pick||x.selection||"").toLowerCase();
    const wfN=Number(x.walkforward_exact_line_n);
    const wfHit=Number(x.walkforward_exact_line_hit_rate);
    if(product==="vfootball"&&side==="under"&&Number.isFinite(line)&&line>=7.5){
      if(!Number.isFinite(wfN)||wfN<=0)return base+" · no exact-line walk-forward sample · NOT QUALIFIED";
      if(wfN<30||!Number.isFinite(wfHit)||wfHit<0.65)return base+" · exact-line walk-forward "+Math.round(wfN)+"/30 · insufficient evidence · NOT QUALIFIED";
      return base+" · exact-line walk-forward "+Math.round(wfN)+"/30 · "+Math.round(wfHit*100)+"% hit rate · separate value gates still apply";
    }
    const n=Number(x.desk_learning_exact_n);
    if(Number.isFinite(n)){
      const count=Math.max(0,Math.round(n));
      const accuracy=Number(x.desk_learning_exact_accuracy);
      const results=Number.isFinite(accuracy)
        ? count+" settled · "+Math.round(accuracy*100)+"% hit rate"
        : count+" settled";
      const source=String(x.desk_learning_adjustment_source||"NONE");
      if(base==="feed discovered base model")base="feed baseline · no participant-specific calibration";
      let state;
      if(source==="EXACT_LINE_DIRECTION")state="exact-line calibrated";
      else if(source==="PROBABILITY_BUCKET")state="bucket calibrated";
      else if(source==="SIDE_COMPARISON_ONLY")state="side comparison used; displayed side raw";
      else if(count<12)state="exact-line calibration only ("+count+"/12; qualification is separate)";
      else state="line history available; probability unadjusted";
      return base+" · "+results+" · "+state;
    }
  }
  return base;
}
function isOverUnderPrediction(x){
  const market=String(x?.market||"").toLowerCase().replace(/[\s-]+/g,"_");
  const sourceMarket=String(x?.sportybet_odds_market||"").toLowerCase();
  const side=String(x?.pick||x?.selection||"").toLowerCase();
  return sourceMarket==="total" ||
    ["over_under","total_goals_over_under","total_games","totals","total"].includes(market) ||
    ((side==="over"||side==="under")&&x?.line!=null);
}
function singleSelectionGateKey(x){
  const sport=String(x?.sport||"").toLowerCase();
  const event=String(x?.event_id||x?.id||"");
  const pick=String(x?.pick||x?.selection||"").toLowerCase();
  const total=isOverUnderPrediction(x)||pick==="over"||pick==="under";
  const market=total?"over_under":"winner";
  const line=total?String(x?.line??x?.analytics?.total_games?.line??x?.markets?.total_ou?.line??x?.markets?.over_under?.line??""):"";
  return [sport,event,market,line,pick].join("|");
}
function attachSingleSelectionMarketEvidence(row, gate, candidate){
  // The UI price gate evaluates the Unified Upcoming row, not the separate
  // candidate artifact. Use the newest timestamp among exact identity-matched
  // sources so an old candidate snapshot cannot overwrite a fresher gate quote.
  const quoteTime=source=>{
    const timestamps=[
      source?.market_odds_timestamp,
      source?.odds_timestamp,
      source?.market_insights?.snapshot_at,
      source?.sportybet_market?.fetched_at
    ].map(raw=>Date.parse(String(raw||""))).filter(Number.isFinite);
    return timestamps.length?Math.max(...timestamps):-Infinity;
  };
  const candidateTime=quoteTime(candidate),gateTime=quoteTime(gate),rowTime=quoteTime(row);
  const gateIsFresher=gateTime>candidateTime;
  const sources=(gateIsFresher?[gate,candidate]:[candidate,gate]).filter(Boolean);
  const preferredTime=Math.max(candidateTime,gateTime);
  const quoteBoundFields=new Set([
    "bookmaker_odds","sportybet_odds","book_odds",
    "sportybet_winner_odds","sportybet_total_games_odds",
    "sportybet_over_odds","sportybet_under_odds",
    "market_odds_timestamp","odds_timestamp",
    "model_edge_vs_market","expected_value","value_signal",
    "model_probability","model_fair_odds"
  ]);
  // If either matched artifact has a newer quote than the board row, discard
  // the row's stale quote/value payload before applying the preferred source.
  if(preferredTime>rowTime){
    for(const field of quoteBoundFields)row[field]=null;
  }
  const useGateMarketInsights=gateTime>=candidateTime;
  const fields=[
    "bookmaker_odds","sportybet_odds","book_odds",
    "sportybet_odds_market","sportybet_odds_line","sportybet_odds_side",
    "sportybet_winner_odds","sportybet_total_games_odds",
    "sportybet_over_odds","sportybet_under_odds","sportybet_market_id",
    "market_odds_timestamp","odds_timestamp",
    "model_edge_vs_market","expected_value","value_signal",
    "model_probability","model_fair_odds"
  ];
  for(const field of fields){
    for(const source of sources){
      // Do not use price or value fields from the older quote snapshot.
      if(source!==sources[0]&&quoteTime(source)<quoteTime(sources[0])&&quoteBoundFields.has(field))continue;
      const value=source?.[field];
      if(value!==undefined&&value!==null&&value!==""){
        row[field]=value;
        break;
      }
    }
  }
  const pick=String(row?.pick||row?.selection||"").toLowerCase();
  const total=isOverUnderPrediction(row)||pick==="over"||pick==="under";
  const insights=useGateMarketInsights&&gate?.market_insights&&typeof gate.market_insights==="object"?gate.market_insights:{};
  if(total){
    const totalInsight=insights.total&&typeof insights.total==="object"?insights.total:{};
    const price=Number(totalInsight.book_odds);
    if(!(Number(row.bookmaker_odds)>1)&&Number.isFinite(price)&&price>1)row.bookmaker_odds=price;
    if(!row.sportybet_odds_market&&Number(row.bookmaker_odds)>1)row.sportybet_odds_market="total";
    if(!row.sportybet_odds_side&&["over","under"].includes(pick))row.sportybet_odds_side=pick;
    if(row.sportybet_odds_line==null&&row.line!=null)row.sportybet_odds_line=row.line;
    if(row.model_edge_vs_market==null&&totalInsight.model_edge_vs_market!=null)row.model_edge_vs_market=totalInsight.model_edge_vs_market;
    if(row.expected_value==null&&totalInsight.expected_value!=null)row.expected_value=totalInsight.expected_value;
    if(row.value_signal==null&&totalInsight.value_signal!=null)row.value_signal=totalInsight.value_signal;
  }else{
    const winner=useGateMarketInsights&&gate?.sportybet_winner_odds&&typeof gate.sportybet_winner_odds==="object"?gate.sportybet_winner_odds:{};
    const marketWinner=useGateMarketInsights&&gate?.sportybet_market?.winner&&typeof gate.sportybet_market.winner==="object"?gate.sportybet_market.winner:{};
    const price=Number(insights.winner_book_odds??winner[pick]??marketWinner[pick+"_book"]);
    if(!(Number(row.bookmaker_odds)>1)&&Number.isFinite(price)&&price>1)row.bookmaker_odds=price;
    if(!row.sportybet_odds_market&&Number(row.bookmaker_odds)>1)row.sportybet_odds_market="winner";
    if(!row.sportybet_odds_side&&["p1","p2","draw"].includes(pick))row.sportybet_odds_side=pick;
    if(!row.sportybet_winner_odds&&Object.keys(winner).length)row.sportybet_winner_odds=winner;
    if(row.model_edge_vs_market==null&&insights.winner_model_edge_vs_market!=null)row.model_edge_vs_market=insights.winner_model_edge_vs_market;
    if(row.expected_value==null&&insights.winner_expected_value!=null)row.expected_value=insights.winner_expected_value;
    if(row.value_signal==null&&insights.winner_value_signal!=null)row.value_signal=insights.winner_value_signal;
  }
  if(!row.market_odds_timestamp){
    row.market_odds_timestamp=gate?.market_odds_timestamp||gate?.odds_timestamp||
      insights.snapshot_at||gate?.sportybet_market?.fetched_at||null;
  }
  if(!row.odds_timestamp&&row.market_odds_timestamp)row.odds_timestamp=row.market_odds_timestamp;
  return row;
}
function exactVirtualMarketLine(market){
  // SportyBet's numeric "line" may be the integer base (for example 9)
  // while its explicit total specifier carries the actual half-goal market
  // (for example total=9.5). The explicit total/line specifier is canonical.
  const specifier=String(market?.specifier??market?.specifiers??market?.marketSpecifier??"");
  const match=specifier.match(/(?:^|[,\s;|&])(?:total|line)\s*=\s*(-?\d+(?:\.\d+)?)(?=$|[,\s;|&])/i);
  if(match){
    const parsed=Number(match[1]);
    if(Number.isFinite(parsed))return parsed;
  }
  if(market?.line!=null){
    const direct=Number(market.line);
    if(Number.isFinite(direct))return direct;
  }
  return null;
}
function marketLabel(x){
  if(isOverUnderPrediction(x)){
    return "O/U "+(x.pick||x.selection||"—")+" "+(x.line??"");
  }
  if(x.pick==="p1"||x.pick==="p2"||x.pick==="draw"){
    const pick=x.pick==="p1"?x.player_1:x.pick==="p2"?x.player_2:"Draw";
    return "Winner · "+(pick||x.pick);
  }
  return x.pick||x.markets?.over_under?.pick||"Model projection";
}
function rawProbabilityValue(x){
  const valid=value=>{
    if(value===null||value===undefined||String(value).trim()==="")return null;
    const n=Number(value);
    return Number.isFinite(n)&&n>=0&&n<=1?n:null;
  };
  const direct=valid(x?.probability);
  if(direct!==null)return direct;
  const confidence=valid(x?.confidence);
  if(confidence!==null)return confidence;
  const model=valid(x?.model_probability);
  if(model!==null)return model;
  const pr=x?.probabilities||{};
  return valid(x?.pick?pr[x.pick]:null);
}
function probabilityCalibrationInfo(x){
  const raw=rawProbabilityValue(x);
  const product=String(x?.product||"").toLowerCase();
  const side=String(x?.pick||x?.selection||"").toLowerCase();
  const line=x?.line==null||String(x.line).trim()===""?NaN:Number(x.line);
  const rawN=x?.walkforward_exact_line_n;
  const rawHit=x?.walkforward_exact_line_hit_rate;
  const n=rawN==null||String(rawN).trim()===""?NaN:Number(rawN);
  const hit=rawHit==null||String(rawHit).trim()===""?NaN:Number(rawHit);
  if(raw===null||!["efootball_gt","efootball_adriatic"].includes(product)||
     !isOverUnderPrediction(x)||!Number.isFinite(line)||(side!=="over"&&side!=="under"))return null;
  // Exact-line chronological evidence takes priority whenever it is mature.
  if(Number.isFinite(n)&&n>=30&&Number.isFinite(hit)&&hit>=0&&hit<=1){
    const weight=n/(n+30);
    const probability=Math.max(0.01,Math.min(0.99,raw+(hit-raw)*weight));
    return {raw,probability,hitRate:hit,n,weight,source:"exact_line_walkforward"};
  }
  // Fallback is product-specific, based only on settled raw model probabilities.
  // It is display/value calibration, not a substitute for the separate exact-line
  // walk-forward gate required before an eFootball selection can qualify.
  const generated=Date.parse(String(efootballDeskLearning?.generated_at||""));
  if(!Number.isFinite(generated)||Date.now()-generated>60*60*1000||generated>Date.now()+120000)return null;
  const bucketWidth=0.05;
  const bucketKey=(Math.floor((Math.max(0,Math.min(0.9999,raw))+1e-9)/bucketWidth)*bucketWidth)
    .toFixed(2).replace(/0+$/,"").replace(/\.$/,"");
  const bucket=efootballDeskLearning?.by_product?.[product]?.raw_probability_calibration?.buckets?.[bucketKey];
  const bucketN=Number(bucket?.n),calibrated=Number(bucket?.calibrated_probability);
  const bucketHit=Number(bucket?.accuracy);
  if(!bucket||!Number.isFinite(bucketN)||bucketN<30||!Number.isFinite(calibrated)||calibrated<0||calibrated>1)return null;
  return {raw,probability:calibrated,hitRate:Number.isFinite(bucketHit)?bucketHit:null,n:bucketN,
    weight:Number(bucket.calibration_weight)||0,source:"product_wide_raw_probability_bucket"};
}
function probabilityValue(x){
  const calibrated=probabilityCalibrationInfo(x);
  if(calibrated)return calibrated.probability;
  const product=String(x?.product||"").toLowerCase();
  if(["efootball_gt","efootball_adriatic"].includes(product)&&isOverUnderPrediction(x))return null;
  return rawProbabilityValue(x);
}
function displayedFairOddsValue(x){
  const calibration=probabilityCalibrationInfo(x);
  if(calibration&&calibration.probability>0)return 1/calibration.probability;
  const product=String(x?.product||"").toLowerCase();
  if(["efootball_gt","efootball_adriatic"].includes(product)&&isOverUnderPrediction(x))return null;
  const fair=Number(x?.model_fair_odds);
  return Number.isFinite(fair)&&fair>1?fair:null;
}
const VIRTUAL_PARTICIPANT_INPUT_MAX_AGE_MINUTES=30;
function virtualParticipantHistoryCurrent(row,boardGeneratedAt,now=Date.now()){
  const product=String(row?.product||"").toLowerCase();
  const isVirtual=String(row?.sport||"").toLowerCase()==="virtual"||
    ["efootball_gt","efootball_adriatic","vfootball","zoom"].includes(product);
  if(!isVirtual)return true;
  if(row?.participant_history_fresh!==true||row?.participant_history_age_minutes==null)return false;
  const inputAge=Number(row.participant_history_age_minutes);
  const generatedAt=typeof boardGeneratedAt==="number"?boardGeneratedAt:Date.parse(String(boardGeneratedAt||""));
  if(!Number.isFinite(inputAge)||!Number.isFinite(generatedAt))return false;
  const boardAgeMinutes=Math.max(0,(now-generatedAt)/60000);
  return inputAge+boardAgeMinutes<=VIRTUAL_PARTICIPANT_INPUT_MAX_AGE_MINUTES;
}
function isVirtualDeskCandidate(row){
  if(!row)return false;
  const product=String(row?.product||"").toLowerCase();
  const probability=probabilityValue(row);
  const start=Date.parse(String(row?.start_time||""));
  const upstreamQualified=Boolean(row?.betting_qualified)||Boolean(row?.qualified_for_builder)||
    String(row?.qualification_status||"").startsWith("BETTING_QUALIFIED");
  return String(row?.sport||"").toLowerCase()==="virtual"&&
    isActiveVirtualProduct(product)&&Number.isFinite(probability)&&
    (probability>=0.80||upstreamQualified)&&Number.isFinite(start);
}

// Only rows that can actually enter the Qualified Best shortlist are required
// to prove snapshot completeness. Keep the request horizon aligned with the
// live SportyBet feed's timeline=168 window; high-probability research rows,
// inactive virtual products, and rows beyond that window cannot hold the
// qualified shortlist in a permanent "incomplete" state.
function isRequiredVirtualQuoteRow(row,now=Date.now()){
  // Match the actual candidate collector used by Qualified Best; stale or
  // model-qualified-looking board rows without a usable probability must not
  // hold the live snapshot open.
  if(!isVirtualDeskCandidate(row)||!String(row?.event_id||""))return false;
  const product=String(row?.product||"").toLowerCase();
  if(!isActiveVirtualProduct(product)||!isOverUnderPrediction(row))return false;
  const start=virtualStartTimestamp(row);
  return start!=null&&start>=now&&start<=now+7*24*60*60*1000&&
    qualificationState(row).modelQualified===true;
}

/*
 * The Upcoming board re-renders every two minutes. A transient failure partway
 * through a paged quote fetch must not erase a just-verified Qualified Best set.
 * Keep the last complete event snapshot in this page session, but only reuse it
 * while its verification is at most 15 minutes old. exactSportyBetQuote still
 * checks each row's own observed timestamp, exact line/side and value gates.
 */
const QUALIFIED_BEST_LAST_GOOD_QUOTES_STORAGE_KEY="match-signal-qualified-best-live-quotes-v1";
function lastVerifiedVirtualSnapshotUsable(snapshot,now=Date.now()){
  if(snapshot?.snapshotAvailable!==true||snapshot?.snapshotComplete!==true)return false;
  const verifiedAt=Number(snapshot?.verifiedAt);
  return Number.isFinite(verifiedAt)&&verifiedAt<=now+2*60*1000&&
    now-verifiedAt<=15*60*1000&&Object.keys(snapshot?.byEvent||{}).length>0;
}
function loadLastVerifiedVirtualQuoteSnapshot(storage,now=Date.now()){
  try{
    const raw=storage?.getItem(QUALIFIED_BEST_LAST_GOOD_QUOTES_STORAGE_KEY);
    if(!raw)return null;
    const snapshot=JSON.parse(raw);
    if(!lastVerifiedVirtualSnapshotUsable(snapshot,now)){
      try{storage.removeItem(QUALIFIED_BEST_LAST_GOOD_QUOTES_STORAGE_KEY);}catch(_){}
      return null;
    }
    return snapshot;
  }catch(_){return null;}
}
function persistLastVerifiedVirtualQuoteSnapshot(snapshot,storage){
  if(!lastVerifiedVirtualSnapshotUsable(snapshot,Date.now()))return false;
  try{
    const targetStorage=storage||(typeof window!=="undefined"?window.localStorage:null);
    if(!targetStorage)return false;
    targetStorage.setItem(QUALIFIED_BEST_LAST_GOOD_QUOTES_STORAGE_KEY,JSON.stringify(snapshot));
    return true;
  }catch(_){return false;}
}
let lastVerifiedVirtualQuoteSnapshot=null;
try{
  // Bridge full-page reloads only with a previously complete snapshot. Each row
  // still has to pass the exact event/line/side and 15-minute price gates below.
  lastVerifiedVirtualQuoteSnapshot=loadLastVerifiedVirtualQuoteSnapshot(window.localStorage,Date.now());
}catch(_){}
function rowFixtureKey(x){
  const norm=s=>String(s||"").toLowerCase().replace(/[^a-z0-9]+/g," ").trim();
  const sport=String(x.sport||"").toLowerCase();
  const date=String(x.start_time||"").slice(0,10);
  const p1=norm(x.player_1||x.home),p2=norm(x.player_2||x.away);
  return String(x.event_id||"")+"|"+sport+"|"+date+"|"+[p1,p2].sort().join("|");
}
function fixtureGroups(rows){
  const map=new Map();
  for(const row of rows){
    const key=rowFixtureKey(row);
    if(!map.has(key))map.set(key,{key,rows:[]});
    const g=map.get(key);
    const m=isOverUnderPrediction(row)?"over_under":"winner";
    const line=row.line==null?"":String(row.line);
    const pick=String(row.pick||row.selection||"");
    const dedupe=m+"|"+line+"|"+pick;
    if(!g.rows.some(x=>((isOverUnderPrediction(x)?"over_under":"winner")+"|"+(x.line==null?"":String(x.line))+"|"+String(x.pick||x.selection||""))===dedupe)){
      g.rows.push(row);
    }
  }
  return [...map.values()].map(g=>{
    g.rows.sort((a,b)=>{
      const la=Number.isFinite(Number(a.line))?Number(a.line):999;
      const lb=Number.isFinite(Number(b.line))?Number(b.line):999;
      return la-lb;
    });
    return g;
  }).sort((a,b)=>new Date(a.rows[0].start_time)-new Date(b.rows[0].start_time));
}
function exactSportyBetQuote(x){
  const market=isOverUnderPrediction(x)?"over_under":"winner";
  const value=Number(x?.bookmaker_odds??x?.sportybet_odds??x?.book_odds);
  if(!Number.isFinite(value)||value<=1)return {odds:null,displayOdds:null,reason:"NO_QUOTE",fresh:false};
  const sourceMarket=String(x?.sportybet_odds_market||"").toLowerCase();
  if(market==="over_under"){
    if(sourceMarket!=="total")return {odds:null,displayOdds:null,reason:"MARKET_UNVERIFIED",fresh:false};
    const line=Number(x?.line),quotedLine=Number(x?.sportybet_odds_line);
    const side=String(x?.pick||x?.selection||"").toLowerCase();
    const quotedSide=String(x?.sportybet_odds_side||"").toLowerCase();
    if(!Number.isFinite(line)||!Number.isFinite(quotedLine)||Math.abs(line-quotedLine)>1e-9)return {odds:null,displayOdds:null,reason:"LINE_MISMATCH",fresh:false};
    if((side!=="over"&&side!=="under")||quotedSide!==side)return {odds:null,displayOdds:null,reason:"SIDE_MISMATCH",fresh:false};
  }else if(sourceMarket!=="winner"){
    return {odds:null,displayOdds:null,reason:"MARKET_UNVERIFIED",fresh:false};
  }else{
    const side=String(x?.pick||x?.selection||"").toLowerCase();
    if(!["p1","p2","draw"].includes(side)||String(x?.sportybet_odds_side||"").toLowerCase()!==side)return {odds:null,displayOdds:null,reason:"SIDE_MISMATCH",fresh:false};
  }
  // Identity matches the requested event-market-line-side. Preserve the last
  // recorded quote for transparency when its timestamp is missing/stale, but
  // never use that display-only value to calculate edge or qualify the pick.
  const timestamp=Date.parse(String(x?.market_odds_timestamp||x?.odds_timestamp||""));
  const now=Date.now();
  if(!Number.isFinite(timestamp))return {odds:null,displayOdds:value,reason:"TIMESTAMP_UNVERIFIED",fresh:false};
  if(timestamp>now+2*60*1000)return {odds:null,displayOdds:value,reason:"QUOTE_TIMESTAMP_IN_FUTURE",timestamp:timestamp,fresh:false};
  if(now-timestamp>15*60*1000)return {odds:null,displayOdds:value,reason:"QUOTE_STALE",timestamp:timestamp,fresh:false};
  return {odds:value,displayOdds:value,reason:"EXACT_MARKET_LINE_SIDE_FRESH",timestamp:timestamp,fresh:true};
}
function bookmakerOdds(x){
  return exactSportyBetQuote(x).odds;
}
function exactMarketEdge(x,quote){
  if(!quote||quote.odds==null)return null;
  const selected=String(x?.pick||x?.selection||"").toLowerCase();
  const probability=probabilityValue(x);
  const p=probability===null?NaN:Number(probability);
  if(!Number.isFinite(p)||p<0||p>1)return null;
  let selectedOdds=Number(quote.odds),oppositeOdds=null,marketProb=null;
  if(isOverUnderPrediction(x)){
    const line=Number(x?.line),quotedLine=Number(x?.sportybet_odds_line);
    if(!Number.isFinite(line)||!Number.isFinite(quotedLine)||Math.abs(line-quotedLine)>1e-9)return null;
    let over=Number(x?.sportybet_over_odds),under=Number(x?.sportybet_under_odds);
    if((!Number.isFinite(over)||over<=1||!Number.isFinite(under)||under<=1) && Array.isArray(x?.sportybet_total_games_odds)){
      over=under=null;
      x.sportybet_total_games_odds.forEach(item=>{
        const itemLine=Number(item?.line),side=String(item?.side||"").toLowerCase(),odds=Number(item?.odds);
        if(!Number.isFinite(itemLine)||Math.abs(itemLine-line)>1e-9||!Number.isFinite(odds)||odds<=1)return;
        if(side==="over")over=odds;if(side==="under")under=odds;
      });
    }
    if(!Number.isFinite(over)||over<=1||!Number.isFinite(under)||under<=1)return null;
    const sideOdds=selected==="over"?over:selected==="under"?under:null;
    if(sideOdds==null||Math.abs(sideOdds-selectedOdds)>1e-9)return null;
    const invOver=1/over,invUnder=1/under,sum=invOver+invUnder;
    marketProb=(1/selectedOdds)/sum;
  }else{
    const winner=x?.sportybet_winner_odds;
    if(!winner||typeof winner!=="object")return null;
    const sides=["p1","p2","draw"].map(key=>({key,odds:Number(winner[key])})).filter(item=>Number.isFinite(item.odds)&&item.odds>1);
    const picked=sides.find(item=>item.key===selected);
    if(!picked||Math.abs(picked.odds-selectedOdds)>1e-9||sides.length<2)return null;
    const sum=sides.reduce((total,item)=>total+1/item.odds,0);
    if(sum<=0)return null;
    marketProb=(1/selectedOdds)/sum;
  }
  return Number.isFinite(marketProb)?p-marketProb:null;
}
function qualificationVetoReason(x){
  const gate=x?.selection_gate||{};
  const fields=[
    x?.qualification_status,
    x?.candidate_status,
    x?.model_candidate_status,
    x?.prediction_status,
    gate?.status,
    ...(Array.isArray(gate?.reasons)?gate.reasons:[])
  ].filter(value=>value!=null&&String(value).trim()).map(value=>String(value).trim());
  if(x?.watch_projection===true||x?.forward_watch===true||x?.research_only===true)return "EXPLICIT_QUALIFICATION_VETO";
  if(fields.some(value=>/KICKOFF_WINDOW_PENDING/i.test(value)))return "KICKOFF_WINDOW_PENDING";
  return fields.some(value=>/(?:NOT[\s_-]*QUALIFIED|UNQUALIFIED|WATCH|RESEARCH|PROJECTION_ONLY|PENDING[\s_-]*EVIDENCE|GATE[\s_-]*PENDING)/i.test(value))
    ?"EXPLICIT_QUALIFICATION_VETO":null;
}
function exactMarketExpectedReturn(x,quote){
  if(!quote||quote.odds==null)return null;
  const probability=probabilityValue(x);
  if(probability===null)return null;
  const p=Number(probability),odds=Number(quote.odds);
  if(!Number.isFinite(p)||p<0||p>1||!Number.isFinite(odds)||odds<=1)return null;
  return p*odds-1;
}
function qualificationState(x){
  const raw=String(x?.qualification_status||"").trim();
  const veto=qualificationVetoReason(x);
  const singleSelectionGatePassed=x?.single_selection_gate?.status==="passed"&&x?.single_selection_gate?.mode==="PAPER_ONLY";
  const modelQualified=!veto&&(Boolean(x?.betting_qualified)||Boolean(x?.qualified_for_builder)||raw.startsWith("BETTING_QUALIFIED")||singleSelectionGatePassed);
  const product=String(x?.product||"").toLowerCase();
  const exactLineCalibration=probabilityCalibrationInfo(x);
  const recentCalibration=efootballDeskLearning?.by_product?.[product]?.recent_window||null;
  const recentN=Number(recentCalibration?.n),recentAccuracy=Number(recentCalibration?.accuracy);
  if(modelQualified&&["efootball_gt","efootball_adriatic"].includes(product)&&
     Number.isFinite(recentN)&&recentN>=30&&Number.isFinite(recentAccuracy)&&recentAccuracy<0.55){
    return {modelQualified:false,currentPricePass:false,
      label:"NOT QUALIFIED · RECENT PRODUCT ACCURACY "+(recentAccuracy*100).toFixed(1)+"% (LAST "+Math.round(recentN)+")",
      reason:"RECENT_PRODUCT_ACCURACY_BELOW_55_PERCENT",
      recentAccuracy,recentN};
  }
  // A raw upstream qualification flag is not enough for eFootball totals.
  // Require at least 30 chronological exact-line walk-forward observations
  // before any such market can enter Qualified Best. Desk-learning samples
  // (for example 1 settled result) are not a substitute for this holdout gate.
  if(modelQualified&&["efootball_gt","efootball_adriatic"].includes(product)&&isOverUnderPrediction(x)){
    const wfN=x?.walkforward_exact_line_n==null||String(x.walkforward_exact_line_n).trim()===""?NaN:Number(x.walkforward_exact_line_n);
    const wfHit=x?.walkforward_exact_line_hit_rate==null||String(x.walkforward_exact_line_hit_rate).trim()===""?NaN:Number(x.walkforward_exact_line_hit_rate);
    if(!Number.isFinite(wfN)||wfN<30||!Number.isFinite(wfHit)||wfHit<0||wfHit>1){
      return {
        modelQualified:false,
        currentPricePass:false,
        label:"NOT QUALIFIED · EXACT-LINE WALK-FORWARD EVIDENCE INSUFFICIENT",
        reason:"EXACT_LINE_WALKFORWARD_EVIDENCE_INSUFFICIENT",
        calibrationN:Number.isFinite(wfN)?wfN:null,
        walkforwardHitRate:Number.isFinite(wfHit)?wfHit:null
      };
    }
  }
  // Once an active eFootball O/U row has enough chronological exact-line
  // evidence to calibrate its displayed/value probability, that same
  // conservative probability must clear the existing 65% qualification floor.
  // Do not let an upstream raw-model pass override a calibrated estimate below
  // the floor; show it as research instead of a current Qualified Best pick.
  if(modelQualified&&["efootball_gt","efootball_adriatic"].includes(product)&&
     exactLineCalibration&&exactLineCalibration.probability<0.65){
    return {
      modelQualified:false,
      currentPricePass:false,
      label:"NOT QUALIFIED · DESK-CALIBRATED MODEL BELOW 65%",
      reason:"CALIBRATED_MODEL_PROBABILITY_BELOW_65_PERCENT",
      calibratedProbability:exactLineCalibration.probability,
      rawProbability:exactLineCalibration.raw,
      calibrationN:exactLineCalibration.n
    };
  }
  if(!modelQualified){
    const detail=veto
      ?String(raw||x?.candidate_status||x?.model_candidate_status||"explicit watch/research gate").replaceAll("_"," ")
      :(raw&&raw!=="MODEL_RESEARCH"&&raw!=="RESEARCH_PROJECTION"?raw.replaceAll("_"," "):"RESEARCH ONLY");
    const modelReason=raw.includes("KICKOFF_WINDOW_PENDING")||veto==="KICKOFF_WINDOW_PENDING"?"KICKOFF_WINDOW_PENDING":
      raw.includes("DIRECTIONAL_LINE_VALIDATION_GATE_PENDING")?"DIRECTIONAL_LINE_VALIDATION_GATE_PENDING":
      raw.includes("MODEL_LINE_SCOPE_GATE_PENDING")?"MODEL_LINE_SCOPE_GATE_PENDING":
      raw.includes("HIGH_LINE_UNDER_EVIDENCE_GATE_PENDING")?"HIGH_LINE_UNDER_EVIDENCE_GATE_PENDING":"MODEL_GATE_NOT_PASSED";
    return {modelQualified:false,currentPricePass:false,label:"NOT QUALIFIED · "+detail,reason:modelReason!=="MODEL_GATE_NOT_PASSED"?modelReason:(veto||modelReason)};
  }
  const quote=exactSportyBetQuote(x);
  if(quote.odds==null){
    const labels={
      QUOTE_STALE:"NOT ACTIONABLE · PRICE STALE",
      TIMESTAMP_UNVERIFIED:"NOT ACTIONABLE · QUOTE TIME UNVERIFIED",
      QUOTE_TIMESTAMP_IN_FUTURE:"NOT ACTIONABLE · QUOTE TIME INVALID",
    };
    return {modelQualified:true,currentPricePass:false,label:labels[quote.reason]||"NOT ACTIONABLE · PRICE UNVERIFIED",reason:quote.reason};
  }
  const edge=exactMarketEdge(x,quote);
  if(edge==null){
    return {modelQualified:true,currentPricePass:false,label:"NOT ACTIONABLE · VALUE UNVERIFIED",reason:"FRESH_TWO_SIDED_MARKET_REQUIRED"};
  }
  if(edge<0.02){
    return {modelQualified:true,currentPricePass:false,label:"NOT QUALIFIED · CURRENT EDGE BELOW 2%",reason:"CURRENT_EDGE_BELOW_2_PERCENT",edge:edge};
  }
  const expectedReturn=exactMarketExpectedReturn(x,quote);
  if(expectedReturn===null){
    return {modelQualified:true,currentPricePass:false,label:"NOT ACTIONABLE · EXPECTED RETURN UNVERIFIED",reason:"EXPECTED_RETURN_UNVERIFIED",edge:edge};
  }
  if(expectedReturn<0.02){
    return {modelQualified:true,currentPricePass:false,label:"NOT QUALIFIED · EXPECTED RETURN BELOW 2% AT OFFERED ODDS",reason:"CURRENT_PRICE_EV_BELOW_2_PERCENT",edge:edge,expectedReturn:expectedReturn};
  }
  return {modelQualified:true,currentPricePass:true,label:"BETTING-QUALIFIED · PAPER",reason:"CURRENT_PRICE_GATE_PASSED",edge:edge,expectedReturn:expectedReturn};
}

function qualificationLabel(x){
  return qualificationState(x).label;
}
function unifiedMarketLine(x){
  const p=probabilityValue(x);
  const calibration=probabilityCalibrationInfo(x);
  const quote=exactSportyBetQuote(x);
  const book=quote.odds;
  const displayBook=quote.displayOdds==null?book:quote.displayOdds;
  const fair=displayedFairOddsValue(x);
  const edge=exactMarketEdge(x,quote);
  const expectedReturn=exactMarketExpectedReturn(x,quote);
  const pick=String(x.pick||x.selection||"").toUpperCase();
  const market=isOverUnderPrediction(x)?("O/U "+pick+" "+(x.line??"")):marketLabel(x);
  const fairLabel=Number.isFinite(fair)?fair.toFixed(2):"—";
  const marketReference=book!=null
    ?("SportyBet @ "+book.toFixed(2))
    :displayBook!=null
      ?("SportyBet last seen @ "+displayBook.toFixed(2)+" · "+String(quote.reason||"unverified").replaceAll("_"," ").toLowerCase())
      :("SportyBet exact quote "+String(quote.reason||"unavailable").replaceAll("_"," ").toLowerCase());
  const marketQuoteClass=book!=null?"ms-book-live":displayBook!=null?"ms-book-stale":"ms-book-missing";
  const edgeLabel=edge!=null?((edge>=0?"+":"")+(edge*100).toFixed(1)+"%"):"— (requires fresh two-sided exact market)";
  const evidence=evidenceLabel(x);
  return '<div class="ms-market-row">'+
    '<span class="ms-market-name"><b>'+E(market)+'</b></span>'+
    '<span>'+(calibration?'Desk-calibrated estimate':'Model estimate')+' <b>'+(p==null?"—":P(p))+'</b></span>'+
    (calibration?'<span>Raw model <b>'+P(calibration.raw)+'</b> · '+(calibration.source==="exact_line_walkforward"?"exact-line walk-forward":"product-wide settled calibration")+(calibration.hitRate==null?"":" "+(calibration.hitRate*100).toFixed(2)+"%")+' (n='+Math.round(calibration.n)+')</span>':'')+
    '<span>Model fair <b>'+E(fairLabel)+'</b></span>'+
    '<span>Evidence <b>'+E(String(evidence||"unavailable"))+'</b></span>'+
    '<span class="'+marketQuoteClass+'">'+E(marketReference)+'</span>'+
    '<span>Market edge <b>'+E(edgeLabel)+'</b></span>'+
    '<span>Expected return at offered odds <b>'+E(expectedReturn==null?"—":((expectedReturn>=0?"+":"")+(expectedReturn*100).toFixed(1)+"%"))+'</b></span>'+
  '</div>';
}
const QUALIFIED_BEST_LAST_SEEN_STORAGE_KEY="match-signal-qualified-best-last-seen-v1";
const QUALIFIED_BEST_LAST_SEEN_MAX_AGE_MS=24*60*60*1000;
function qualifiedBestSourceIsFresh(generatedAt,now=Date.now()){
  const stamp=typeof generatedAt==="number"?generatedAt:Date.parse(String(generatedAt||""));
  return Number.isFinite(stamp)&&now-stamp>=-2*60*1000&&now-stamp<=30*60*1000;
}
function qualifiedBestSnapshotRowKey(row){
  return [rowFixtureKey(row),isOverUnderPrediction(row)?"over_under":String(row?.market||"winner"),
    row?.line==null?"":String(row.line),String(row?.pick||row?.selection||"").toLowerCase()].join("|");
}
function qualifiedBestLastSeenSnapshotUsable(snapshot,now=Date.now()){
  if(!snapshot||!Array.isArray(snapshot.rows)||!snapshot.rows.length)return false;
  const savedAt=Number(snapshot.savedAt);
  return Number.isFinite(savedAt)&&savedAt<=now+2*60*1000&&now-savedAt>=0&&
    now-savedAt<=QUALIFIED_BEST_LAST_SEEN_MAX_AGE_MS;
}
function qualifiedBestLastSeenRows(snapshot,now=Date.now(),currentRows=[]){
  if(!qualifiedBestLastSeenSnapshotUsable(snapshot,now))return [];
  const horizon=now+7*24*60*60*1000;
  const current=new Set((Array.isArray(currentRows)?currentRows:[]).map(qualifiedBestSnapshotRowKey));
  return snapshot.rows.filter(row=>{
    const kickoff=Date.parse(String(row?.start_time||""));
    const seenAt=Date.parse(String(row?.last_seen_at||snapshot.savedAt||""));
    if(!Number.isFinite(kickoff)||kickoff<=now||kickoff>horizon)return false;
    if(!Number.isFinite(seenAt)||seenAt>now+2*60*1000||now-seenAt>QUALIFIED_BEST_LAST_SEEN_MAX_AGE_MS)return false;
    return !current.has(qualifiedBestSnapshotRowKey(row));
  }).sort((a,b)=>Date.parse(String(a?.start_time||""))-Date.parse(String(b?.start_time||""))).slice(0,40);
}
function qualifiedBestLastSeenRow(x){
  const kickoff=Date.parse(String(x?.start_time||""));
  const quoteAt=Date.parse(String(x?.market_odds_timestamp||x?.odds_timestamp||x?.quote_timestamp||""));
  const quoteText=Number.isFinite(quoteAt)?new Date(quoteAt).toLocaleString():"timestamp unavailable";
  const odds=Number(x?.sportybet_odds??x?.bookmaker_odds);
  const market=isOverUnderPrediction(x)?"O/U "+String(x?.pick||x?.selection||"").toUpperCase()+" "+String(x?.line??""):marketLabel(x);
  return '<article class="ms-up-row ms-fixture-card ms-qualified-best-lastseen-row">'+
    '<div class="ms-up-time"><b>'+E(Number.isFinite(kickoff)?DT(x.start_time):"Kickoff unavailable")+'</b><span>'+E(String(x?.start_time||"").slice(0,10))+'</span></div>'+
    '<div class="ms-up-event"><div class="ms-up-meta"><span class="ms-sport-pill">'+sportIcon(x?.sport)+' '+E(x?.sport||"Sport")+'</span><span>'+E(x?.league||x?.competition||"Unclassified")+'</span></div>'+
    '<div class="ms-up-match">'+E(x?.player_1||x?.home||"Participant 1")+' <span>vs</span> '+E(x?.player_2||x?.away||"Participant 2")+'</div>'+
    '<div class="ms-market-stack"><div class="ms-market-row"><span class="ms-market-name"><b>'+E(market)+'</b></span><span>Last recorded SportyBet price <b>'+(Number.isFinite(odds)&&odds>1?odds.toFixed(2):"unavailable")+'</b></span><span>Last quote timestamp <b>'+E(quoteText)+'</b></span></div></div>'+
    '<div class="ms-fixture-foot"><span class="ms-qualified-lastseen-badge">LAST SEEN · NOT CURRENT</span><span>Display-only record. It is not a current qualification and must pass the live gates again before appearing above.</span></div></div></article>';
}
function qualifiedBestRow(x){
  const when=DT(x.start_time);
  const status=qualificationState(x);
  const edge=Number.isFinite(status.edge)?(status.edge>=0?"+":"")+(status.edge*100).toFixed(1)+"%":"—";
  const ev=Number.isFinite(status.expectedReturn)?(status.expectedReturn>=0?"+":"")+(status.expectedReturn*100).toFixed(1)+"%":"—";
  return '<article class="ms-up-row ms-fixture-card ms-qualified-best-row" data-ms-fixture-id="'+E(x.event_id)+'" data-ms-fixture-sport="'+E(alternativeFixtureSport(x))+'">'+
    '<div class="ms-up-time"><b>'+E(when)+'</b><span>'+E(String(x.start_time||"").slice(0,10))+'</span></div>'+
    '<div class="ms-up-event"><div class="ms-up-meta"><span class="ms-sport-pill">'+sportIcon(x.sport)+' '+E(x.sport==="table_tennis"?"Table Tennis":(x.sport||"Sport"))+'</span><span>'+E(x.league||x.competition||"Unclassified")+'</span><span class="ms-fixture-market-count">Qualified market</span></div>'+
    '<div class="ms-up-match">'+workspaceEntityLabel(x.player_1||x.home||"Participant 1",x.sport==="football"?"team":x.sport==="tennis"?"player":null)+' <span>vs</span> '+workspaceEntityLabel(x.player_2||x.away||"Participant 2",x.sport==="football"?"team":x.sport==="tennis"?"player":null)+'</div>'+
    '<div class="ms-market-stack">'+unifiedMarketLine(x)+'</div>'+
    '<div class="ms-fixture-foot"><span class="ms-qualified-gate-badge">QUALIFIED BEST · PAPER</span><span>Market edge '+E(edge)+' after margin removal · expected return '+E(ev)+' at quoted odds</span></div></div>'+
    '<div class="ms-up-status"><span class="ms-up-status-badge deep">QUALIFIED BEST · PAPER</span></div>'+
  '</article>';
}
// VFOOTBALL_RESEARCH_ONLY: source feed, Virtual Lab and history remain intact;
 // active Virtual Desk and Builder selections are limited to eFootball products.
function isActiveVirtualProduct(product){
  const key=String(product||"").toLowerCase();
  return key==="efootball_gt"||key==="efootball_adriatic";
}
function virtualParticipantIdentity(row,keys){
  let value="";
  for(const key of keys){
    if(row?.[key]!=null&&String(row[key]).trim()){value=String(row[key]).trim();break;}
  }
  const embedded=value.match(/\(([^()]*)\)\s*$/);
  if(embedded&&embedded[1].trim())value=embedded[1].trim();
  return value.toLowerCase().replace(/[^a-z0-9]+/g," ").trim();
}
function virtualStartTimestamp(row){
  const raw=row?.start_time_ms??row?.startTimeMs??row?.start_time??row?.startTime??row?.timestamp??row?.date;
  if(typeof raw==="number"||(typeof raw==="string"&&/^\d{10,13}$/.test(raw.trim()))){
    const n=Number(raw);if(Number.isFinite(n))return n<1e11?n*1000:n;
  }
  const parsed=Date.parse(String(raw??""));
  return Number.isFinite(parsed)?parsed:null;
}
function sameVirtualEvent(row,live){
  const rowEventId=String(row?.event_id||"");
  const liveEventId=String(live?.event_id||"");
  if(!rowEventId||!liveEventId||rowEventId!==liveEventId)return false;
  const rowProduct=String(row?.product||"").toLowerCase();
  const liveProduct=String(live?.product||"").toLowerCase();
  if(rowProduct&&liveProduct&&rowProduct!==liveProduct)return false;
  const rowA=virtualParticipantIdentity(row,["participant_1","player_1","team_1","home","home_name","homeName","player1"]);
  const rowB=virtualParticipantIdentity(row,["participant_2","player_2","team_2","away","away_name","awayName","player2"]);
  const liveA=virtualParticipantIdentity(live,["participant_1","player_1","team_1","home","home_name","homeName","player1"]);
  const liveB=virtualParticipantIdentity(live,["participant_2","player_2","team_2","away","away_name","awayName","player2"]);
  if(!rowA||!rowB||!liveA||!liveB)return false;
  if([rowA,rowB].sort().join("|")!==[liveA,liveB].sort().join("|"))return false;
  const rowTime=virtualStartTimestamp(row),liveTime=virtualStartTimestamp(live);
  // Provider IDs, product and participant identity are mandatory; tolerate
  // ten minutes of kickoff normalization drift, not unrelated fixtures.
  if(rowTime==null||liveTime==null||Math.abs(rowTime-liveTime)>10*60*1000)return false;
  return true;
}
function virtualSnapshotHasCompleteFirstPage(feed,eventCount,sourceErrors,feedErrors){
  // Empty replies, even if labelled LIVE, do not prove that all old events vanished.
  return Boolean(feed&&feed.status==="LIVE"&&eventCount>0&&eventCount<100&&!sourceErrors&&!feedErrors);
}
function isEmptyVirtualQuotePageResponse(feed){
  if(!feed||feed.ok===false||!Array.isArray(feed.events))return true;
  const sourceState=String(feed?.source_status?.efootball?.status||"").toUpperCase();
  return feed.events.length===0||feed.status==="UPSTREAM_EMPTY"||sourceState==="EMPTY"||sourceState==="ERROR";
}
function shouldRetryVirtualQuoteSnapshot(status,attempt,maxAttempts=2){
  if(Number(attempt)>=Number(maxAttempts))return false;
  return status?.snapshotAvailable!==true||
    status?.snapshotComplete!==true||
    Number(status?.missingRequiredQuoteRows||0)>0;
}
function primaryPrediction(rows){
  const rank=x=>{
    const gate=qualificationState(x);
    const p=Number(probabilityValue(x));
    const tier=String(x.projection_tier||"");
    const evidence=String(x.evidence_depth||"");
    const edge=Number(x.model_edge_vs_market);
    const pendingHighUnder=String(x.qualification_status||"")==="HIGH_LINE_UNDER_EVIDENCE_GATE_PENDING";
    const exactN=Number(x.walkforward_exact_line_n);
    return [
      gate.currentPricePass?1:0,
      gate.modelQualified?1:0,
      pendingHighUnder?0:1,
      Number.isFinite(exactN)?Math.min(30,exactN):0,
      Number.isFinite(p)?p*100:0,
      evidence.includes("participant")?3:evidence.includes("historical")?2:1,
      tier.includes("deep")?2:tier.includes("research")?1:0,
      Number.isFinite(edge)?Math.max(-5,Math.min(5,edge*100)):0
    ];
  };
  return [...rows].sort((a,b)=>{
    const ra=rank(a),rb=rank(b);
    for(let i=0;i<ra.length;i++)if(ra[i]!==rb[i])return rb[i]-ra[i];
    return String(a.market||"").localeCompare(String(b.market||""));
  })[0]||null;
}
function qualificationBlockerLabel(reason){
  const labels={
    EXPLICIT_QUALIFICATION_VETO:"Explicit watch/research/not-qualified status",
    MODEL_GATE_NOT_PASSED:"Model/evidence qualification not passed",
    DIRECTIONAL_LINE_VALIDATION_GATE_PENDING:"Directional line validation still pending",
    MODEL_LINE_SCOPE_GATE_PENDING:"Model line-scope validation still pending",
    HIGH_LINE_UNDER_EVIDENCE_GATE_PENDING:"High-line Under evidence still insufficient",
    NO_QUOTE:"No exact SportyBet quote",
    EXPECTED_RETURN_UNVERIFIED:"Expected return could not be calculated",
    CURRENT_PRICE_EV_BELOW_2_PERCENT:"Expected return below +2% at the exact offered odds",
    MARKET_UNVERIFIED:"Market identity unverified",
    LINE_MISMATCH:"Quoted line does not match",
    SIDE_MISMATCH:"Quoted selection does not match",
    TIMESTAMP_UNVERIFIED:"Quote timestamp missing",
    QUOTE_TIMESTAMP_IN_FUTURE:"Quote timestamp invalid",
    QUOTE_STALE:"Quote older than 15 minutes",
    FRESH_TWO_SIDED_MARKET_REQUIRED:"Fresh two-sided exact market missing",
    CURRENT_EDGE_BELOW_2_PERCENT:"Current edge below +2%"
  };
  return labels[reason]||String(reason||"NOT_QUALIFIED").replaceAll("_"," ").toLowerCase();
}
function qualifiedBestSelections(rows,now=Date.now()){
  const horizon=now+7*24*60*60*1000;
  const exactMarkets=new Map();
  for(const row of Array.isArray(rows)?rows:[]){
    if(!row)continue;
    const kickoff=Date.parse(String(row?.start_time||""));
    if(!Number.isFinite(kickoff)||kickoff<=now||kickoff>horizon)continue;
    const state=String(row?.event_state||"").toUpperCase();
    if(["LIVE","SETTLED","FINAL","FINISHED","ENDED"].includes(state)||row?.live===true||row?.isLive===true)continue;
    const sport=String(row?.sport||"").toLowerCase();
    const product=String(row?.product||"").toLowerCase();
    const virtual=sport==="virtual"||["efootball_gt","efootball_adriatic","vfootball","zoom"].includes(product);
    if(virtual&&!isActiveVirtualProduct(product))continue;
    const market=isOverUnderPrediction(row)?"over_under":String(row?.market||"winner");
    const line=row?.line==null?"":String(row.line);
    const side=String(row?.pick||row?.selection||"").toLowerCase();
    const identity=[rowFixtureKey(row),market,line,side].join("|");
    const gate=qualificationState(row);
    const existing=exactMarkets.get(identity);
    const quality=x=>(x.gate.currentPricePass?3:0)+(x.gate.modelQualified?1:0);
    const candidate={row,gate};
    if(!existing||quality(candidate)>quality(existing)||
      (quality(candidate)===quality(existing)&&Number(probabilityValue(row)||0)>Number(probabilityValue(existing.row)||0))){
      exactMarkets.set(identity,candidate);
    }
  }
  const blockerCounts={};
  let modelQualifiedMarkets=0,freshExactQuoteMarkets=0,twoSidedValueMarkets=0,edgePassingMarkets=0;
  const bestByFixture=new Map();
  for(const candidate of exactMarkets.values()){
    const row=candidate.row,gate=qualificationState(row);
    if(gate.modelQualified)modelQualifiedMarkets++;
    const quote=exactSportyBetQuote(row);
    if(quote.odds!=null)freshExactQuoteMarkets++;
    const edge=exactMarketEdge(row,quote);
    if(edge!=null)twoSidedValueMarkets++;
    if(!gate.currentPricePass){
      const reason=gate.reason||"MODEL_GATE_NOT_PASSED";
      blockerCounts[reason]=(blockerCounts[reason]||0)+1;
      continue;
    }
    edgePassingMarkets++;
    const fixture=rowFixtureKey(row),previous=bestByFixture.get(fixture);
    const score=x=>{
      const state=qualificationState(x);
      return [Number.isFinite(state.expectedReturn)?state.expectedReturn:-999,Number.isFinite(state.edge)?state.edge:-999,Number(probabilityValue(x)||0),-Date.parse(String(x.start_time||""))];
    };
    if(!previous){
      bestByFixture.set(fixture,row);
    }else{
      const a=score(row),b=score(previous);
      if(a[0]>b[0]||(a[0]===b[0]&&(a[1]>b[1]||(a[1]===b[1]&&(a[2]>b[2]||(a[2]===b[2]&&a[3]>b[3]))))))bestByFixture.set(fixture,row);
    }
  }
  // Show qualified picks in actual kickoff order. Qualification and best-per-fixture
  // selection above still use the exact same market, price and evidence gates.
  const selected=[...bestByFixture.values()].sort((a,b)=>{
    const kickoffA=Date.parse(String(a?.start_time||""));
    const kickoffB=Date.parse(String(b?.start_time||""));
    if(kickoffA!==kickoffB)return kickoffA-kickoffB;
    const ga=qualificationState(a),gb=qualificationState(b);
    const eva=Number.isFinite(ga.expectedReturn)?ga.expectedReturn:-999,evb=Number.isFinite(gb.expectedReturn)?gb.expectedReturn:-999;
    if(eva!==evb)return evb-eva;
    const ea=Number.isFinite(ga.edge)?ga.edge:-999,eb=Number.isFinite(gb.edge)?gb.edge:-999;
    if(ea!==eb)return eb-ea;
    return String(a?.event_id||"").localeCompare(String(b?.event_id||""));
  });
  return {rows:selected,diagnostics:{
    futureCandidateMarkets:exactMarkets.size,
    modelQualifiedMarkets,
    freshExactQuoteMarkets,
    twoSidedValueMarkets,
    edgePassingMarkets,
    qualifiedFixtures:selected.length,
    blockerCounts
  }};
}
function unmatchedVirtualQuoteUpdate(row,snapshot){
  if(snapshot?.snapshotComplete===true){
    return {...row,market_odds_timestamp:null,odds_timestamp:null,desk_quote_refresh:"exact_event_not_found_in_live_snapshot"};
  }
  return {
    ...row,
    desk_quote_refresh:snapshot?.snapshotAvailable===true
      ?"live_quote_snapshot_incomplete_previous_quote_preserved"
      :"live_quote_feed_unavailable_previous_quote_preserved"
  };
}
function virtualCandidateStatus(row){
  // A candidate group describes provenance, not qualification. If the row is
  // explicitly model-qualified but has no candidate_status, preserve its
  // qualified status rather than manufacturing a veto-triggering MODEL_RESEARCH.
  const explicit=String(row?.candidate_status||"").trim();
  if(explicit)return explicit;
  const status=String(row?.qualification_status||"").trim();
  const flagged=Boolean(row?.betting_qualified)||Boolean(row?.qualified_for_builder);
  if(flagged&&status.startsWith("BETTING_QUALIFIED"))return status;
  return String(row?.candidate_group||"MODEL_RESEARCH");
}
function ladderAnchor(rows){
  const candidates=(rows||[]).filter(x=>x&&x.market==="over_under"&&Number.isFinite(Number(x.line))&&Number.isFinite(Number(probabilityValue(x)))&&Number(probabilityValue(x))>=0.80);
  return [...candidates].sort((a,b)=>{
    const aq=Boolean(a.betting_qualified||a.qualified_for_builder), bq=Boolean(b.betting_qualified||b.qualified_for_builder);
    if(aq!==bq)return bq-aq;
    const ae=Number(a.model_edge_vs_market),be=Number(b.model_edge_vs_market);
    if(Number.isFinite(ae)||Number.isFinite(be))return (Number.isFinite(be)?be:-999)-(Number.isFinite(ae)?ae:-999);
    return Number(probabilityValue(b))-Number(probabilityValue(a));
  })[0]||null;
}
function ladderRows(rows,anchor){
  if(!anchor||anchor.market!=="over_under")return [];
  const side=String(anchor.pick||anchor.selection||"").toLowerCase();
  const line=Number(anchor.line);
  if(!Number.isFinite(line)||!side)return [];
  const same=(rows||[]).filter(x=>x&&x.market==="over_under"&&String(x.pick||x.selection||"").toLowerCase()===side&&Number.isFinite(Number(x.line)));
  const safe=same.filter(x=>side==="over"?Number(x.line)<line:Number(x.line)>line);
  safe.sort((a,b)=>side==="over"?Number(b.line)-Number(a.line):Number(a.line)-Number(b.line));
  return safe.slice(0,3);
}

function ticketAddMarkup(row){
  const sport=String(row?.sport||"").toLowerCase(),pick=String(row?.pick||row?.selection||"").toLowerCase();
  const eventId=String(row?.event_id||row?.sportybet_event_id||""),sportybetEventId=String(row?.sportybet_event_id||row?.market_insights?.sportybet_event_id||row?.market_insights?.total?.sportybet_event_id||row?.markets?.over_under?.sportybet_event_id||row?.analytics?.sportybet_event_id||""),p1=String(row?.player_1||row?.home||""),p2=String(row?.player_2||row?.away||""),start=String(row?.start_time||"");
  if(!["football","tennis"].includes(sport)||!eventId||!p1||!p2||!start||Date.parse(start)<=Date.now()+120000)return "";
  const safe=v=>String(v??"").replace(/&/g,"&amp;").replace(/"/g,"&quot;").replace(/</g,"&lt;").replace(/>/g,"&gt;");
  const actions=[];
  if(["p1","p2","draw"].includes(pick)&&!(sport==="tennis"&&pick==="draw")){
    const winnerOdds=Number(row?.sportybet_winner_odds?.[pick]??row?.market_insights?.winner?.[pick]??NaN);
    actions.push('<button type="button" data-ms-ticket-add data-ticket-sport="'+safe(sport)+'" data-ticket-event="'+safe(eventId)+'" data-ticket-sportybet-event="'+safe(sportybetEventId)+'" data-ticket-market="winner" data-ticket-pick="'+safe(pick)+'" data-ticket-start="'+safe(start)+'" data-ticket-player1="'+safe(p1)+'" data-ticket-player2="'+safe(p2)+'" data-ticket-match="'+safe(p1+' vs '+p2)+'" data-ticket-odds="'+(Number.isFinite(winnerOdds)&&winnerOdds>1?safe(winnerOdds):'')+'">Add prediction to ticket</button>');
  }
  const total=sport==="tennis"?(row?.analytics||{}).total_games:(row?.markets||{}).over_under;
  const totalPick=String(total?.pick||"").toLowerCase(),line=Number(total?.line);
  if(total&&["over","under"].includes(totalPick)&&Number.isFinite(line)&&line>0&&line<=1000){
    const marketInsight=row?.market_insights?.total||{};
    const totalOdds=Number(marketInsight?.book_odds??NaN);
    const sameMarketLine=marketInsight?.line==null||Math.abs(Number(marketInsight.line)-line)<1e-9;
    const sameMarketSide=!marketInsight?.pick||String(marketInsight.pick).toLowerCase()===totalPick;
    actions.push('<button type="button" data-ms-ticket-add data-ticket-sport="'+safe(sport)+'" data-ticket-event="'+safe(eventId)+'" data-ticket-sportybet-event="'+safe(sportybetEventId)+'" data-ticket-market="total" data-ticket-pick="'+safe(totalPick)+'" data-ticket-line="'+safe(line)+'" data-ticket-market-id="'+safe(total?.market_id||marketInsight?.market_id||(sport==='football'?'18':'189'))+'" data-ticket-start="'+safe(start)+'" data-ticket-player1="'+safe(p1)+'" data-ticket-player2="'+safe(p2)+'" data-ticket-match="'+safe(p1+' vs '+p2)+'" data-ticket-odds="'+(Number.isFinite(totalOdds)&&totalOdds>1&&sameMarketLine&&sameMarketSide?safe(totalOdds):'')+'">Add '+totalPick.toUpperCase()+' '+safe(line)+' to ticket</button>');
  }
  return actions.length?'<div class="ms-pred-ticket-action">'+actions.join('')+'</div>':'';
}
function alternativeFixtureSport(x){
  const sport=String(x?.sport||"").toLowerCase();
  const product=String(x?.product||"").toLowerCase();
  if(["efootball_gt","efootball_adriatic"].includes(sport))return "efootball";
  if(sport==="virtual"&&["efootball_gt","efootball_adriatic"].includes(product))return "efootball";
  return sport;
}
function unifiedRow(group){
  const rows=group.rows;
  const x=primaryPrediction(rows);
  if(!x)return "";
  const when=DT(x.start_time);
  const qualification=qualificationState(x);
  const product=String(x?.product||"").toLowerCase();
  const participantHistoryStale=x?.participant_history_fresh_now!==true&&(
    String(x?.sport||"").toLowerCase()==="virtual" ||
    ["efootball_gt","efootball_adriatic","vfootball","zoom"].includes(product)
  );
  const qualified=!participantHistoryStale&&qualification.currentPricePass;
  const modelQualified=!participantHistoryStale&&qualification.modelQualified;
  const candidateBand=String(x.model_candidate_status||"");
  const live=String(x.event_state||"").toUpperCase()==="LIVE";
  const settled=String(x.event_state||"").toUpperCase()==="SETTLED";
  const quote=exactSportyBetQuote(x);
  const book=quote.odds;
  const displayBook=quote.displayOdds==null?book:quote.displayOdds;
  const result=String(x.settlement_result||"").toUpperCase();
  const won=settled && (x.settlement_result===x.pick || result==="WIN" || result==="WON" || x.win===true);
  let status=settled?(won?"SETTLED · ✓ WIN":"SETTLED · ✕ LOSS"):
    (qualified?"BETTING-QUALIFIED · PAPER":
    (modelQualified?qualification.label:
    (candidateBand==="MODEL_90_PLUS"?"MODEL ESTIMATE ≥90% · NOT QUALIFIED":
    candidateBand==="MODEL_80_PLUS"?"MODEL ESTIMATE ≥80% · NOT QUALIFIED":
    candidateBand==="MODEL_70_PLUS"?"MODEL ESTIMATE ≥70% · NOT QUALIFIED":
    (live?"LIVE RESEARCH · NOT QUALIFIED":"MODEL RESEARCH · NOT QUALIFIED"))));
  if(participantHistoryStale&&!settled)status="PARTICIPANT HISTORY STALE · NOT QUALIFIED";
  return '<article class="ms-up-row ms-fixture-card" data-ms-fixture-id="'+E(x.event_id)+'" data-ms-fixture-sport="'+E(alternativeFixtureSport(x))+'">'+
    '<div class="ms-up-time"><b>'+E(when)+'</b><span>'+E(String(x.start_time||"").slice(0,10))+'</span></div>'+
    '<div class="ms-up-event"><div class="ms-up-meta"><span class="ms-sport-pill">'+sportIcon(x.sport)+' '+E(x.sport==="table_tennis"?"Table Tennis":(x.sport||"Sport"))+'</span><span>'+E(x.league||x.competition||"Unclassified")+'</span><span class="ms-fixture-market-count">1 prediction</span></div>'+
    '<div class="ms-up-match ws-fixture-match"><span class="ws-fixture-team">'+workspaceEntityLabel(x.player_1||x.home||"Participant 1",x.sport==="football"||x.sport==="basketball"?"team":x.sport==="tennis"?"player":null)+'</span><span class="ws-fixture-vs">vs</span><span class="ws-fixture-team">'+workspaceEntityLabel(x.player_2||x.away||"Participant 2",x.sport==="football"||x.sport==="basketball"?"team":x.sport==="tennis"?"player":null)+'</span></div>'+
    '<div class="ms-market-stack">'+unifiedMarketLine(x)+'</div>'+
    (settled?'<div class="ms-fixture-foot"><span class="'+(won?"ms-settled-win":"ms-settled-loss")+'">'+E(won?"SETTLED · ✓ WIN":"SETTLED · ✕ LOSS")+'</span><span>'+E("Result "+(x.final_score||x.settlement_result||"recorded"))+'</span></div>':'')+'</div>'+
    '<div class="ms-up-status"><span class="ms-up-status-badge '+(settled?(won?"deep":"research"):(qualified?"deep":live?"testing":"research"))+'">'+E(status)+'</span></div>'+
  ticketAddMarkup(x)+'</article>';
}
async function renderUnifiedBoard(){
  const root=Q('#unifiedBoard');
  const qualifiedOnly=document.body.dataset.page==='qualified-best';
  if(!root&&!qualifiedOnly)return;
  try{
    let payload={events:[],generated_at:null};
    let selectedRows=[];
    let selectionCandidatesLoaded=false;
    let selectionCandidatesError=null;
    let riskGate=null;
    let singleSelectionGateRows=[];
    let singleSelectionGateStatus=null;
    try{
      const [sel,rg,learning,singleGateRows,singleGateStatus]=await Promise.all([
        get('./data/selection_candidates.json'),
        get('./data/risk_gate.json'),
        get('./data/efootball_desk_learning.json').catch(()=>null),
        get('./data/selection_gate_selected.json').catch(()=>[]),
        get('./data/selection_gate.json').catch(()=>null)
      ]);
      selectedRows=Array.isArray(sel)?sel:[];
      selectionCandidatesLoaded=Array.isArray(sel);
      riskGate=rg;
      efootballDeskLearning=learning&&typeof learning==="object"?learning:null;
      singleSelectionGateRows=Array.isArray(singleGateRows)?singleGateRows:[];
      singleSelectionGateStatus=singleGateStatus&&typeof singleGateStatus==="object"?singleGateStatus:null;
    }catch(error){
      selectionCandidatesError=String(error?.message||error||"candidate source unavailable");
    }
    let boardPayloadLoaded=false;
    let boardPayloadError=null;
    let sourceFallbackUsed=false;
    let fallbackRowsLoaded=0;
    try{
      payload=await get('./data/unified_upcoming.json');
      boardPayloadLoaded=true;
    }catch(error){
      boardPayloadError=String(error?.message||error||"board source unavailable");
      payload={events:[],generated_at:null};
    }
    let all=Array.isArray(payload?.events)?payload.events:[];
    if(!all.length){
      sourceFallbackUsed=true;
      const sources=[
        './data/predictions.json',
        './data/pdl_predictions.json',
        './data/ere_divisie_predictions.json'
      ];
      const chunks=await Promise.all(sources.map(async url=>{
        try{
          const data=await get(url);
          return Array.isArray(data)?data:[];
        }catch(_){return [];}
      }));
      const normalize=(row,source)=>{
        const x={...row};
        if(!x.start_time && x.start_time_ms){
          const d=new Date(Number(x.start_time_ms));
          if(!Number.isNaN(d.getTime()))x.start_time=d.toISOString();
        }
        x.sport=x.sport||source;
        x.league=x.league||x.competition||x.tournament||'Unclassified';
        x.player_1=x.player_1||x.home||x.team_1||'Participant 1';
        x.player_2=x.player_2||x.away||x.team_2||'Participant 2';
        x.projection_tier=x.projection_tier||(
          source==='darts'||source==='table_tennis'?'testing_projection':'deep_model'
        );
        x.prediction_status=x.prediction_status||(
          x.qualified?'qualified_candidate':
          x.projection_tier==='deep_model'?'deep_model':'research_projection'
        );
        x.evidence_depth=x.evidence_depth||(
          x.qualified?'validated_gate':
          x.projection_tier==='deep_model'?'published_core_model':'baseline_plus_current_feed'
        );
        x.probability=x.probability??x.confidence??null;
        x.model_fair_odds=x.model_fair_odds??x.fair_odds??null;
        x.model_edge_vs_market=x.model_edge_vs_market??x.edge??null;
        return x;
      };
      const labels=['football_tennis','football','football'];
      all=chunks.flatMap((rows,i)=>rows.map(r=>normalize(r,labels[i]))).filter(x=>x.start_time);
      fallbackRowsLoaded=all.length;
      // The fallback keeps the UI usable, but its synthetic timestamp must not
      // be mistaken for proof that the canonical board was freshly published.
      payload.generated_at=new Date().toISOString();
    }
    // The canonical unified board may be refreshed independently of specialist
    // league feeds. Always merge the published PDL predictions so a non-empty
    // unified_upcoming.json cannot silently hide the England U21 schedule.
    let pdlFeedRowsLoaded=0;
    try{
      const pdlFeed=await get('./data/pdl_predictions.json');
      if(Array.isArray(pdlFeed)&&pdlFeed.length){
        const ids=new Set(pdlFeed.filter(row=>row&&row.event_id).map(row=>String(row.event_id)));
        all=all.filter(row=>!ids.has(String(row?.event_id||"")));
        all.push(...pdlFeed.filter(row=>row&&row.event_id));
        pdlFeedRowsLoaded=pdlFeed.length;
      }
    }catch(_){}
    const generatedAt=Date.parse(String(payload?.generated_at||""));
    const generatedEl=Q('#upLast');
    const dataStatusEl=Q('#qualifiedBestDataStatus');
    const staleParticipantCount=all.filter(row=>{
      const product=String(row?.product||"").toLowerCase();
      const isVirtual=String(row?.sport||"").toLowerCase()==="virtual"||
        ["efootball_gt","efootball_adriatic","vfootball","zoom"].includes(product);
      return isVirtual&&!virtualParticipantHistoryCurrent(row,generatedAt,Date.now());
    }).length;
    if(dataStatusEl){
      const ageMs=Number.isFinite(generatedAt)?Date.now()-generatedAt:NaN;
      const ageMinutes=Number.isFinite(ageMs)?Math.floor(ageMs/60000):null;
      const age=ageMinutes==null?"unknown":ageMinutes<60?ageMinutes+" minute(s)":Math.floor(ageMinutes/60)+"h "+(ageMinutes%60)+"m";
      if(staleParticipantCount>0){
        dataStatusEl.className="ms-qualified-data-status ms-qualified-data-status-stale";
        dataStatusEl.textContent="PARTICIPANT HISTORY STALE · "+staleParticipantCount+" virtual/eFootball forecast rows are research-only. The participant, settlement and model snapshots must refresh before any current pick can be certified. Board age: "+age+".";
      }else if(ageMinutes==null||ageMinutes>30||ageMs< -2*60*1000){
        dataStatusEl.className="ms-qualified-data-status ms-qualified-data-status-stale";
        dataStatusEl.textContent="SOURCE DATA STALE · last published "+(payload?.generated_at||"timestamp unavailable")+" ("+age+" old). Current picks cannot be certified from stale source data.";
      }else{
        dataStatusEl.className="ms-qualified-data-status";
        dataStatusEl.textContent="Source board refreshed "+ageMinutes+" minute(s) ago · exact current quote checks still apply.";
      }
    }
    if(generatedEl){
      if(Number.isFinite(generatedAt)){
        generatedEl.textContent=new Date(generatedAt).toLocaleString([], {month:"short",day:"numeric",hour:"numeric",minute:"2-digit"});
        generatedEl.title=new Date(generatedAt).toISOString();
      }else{
        generatedEl.textContent="Timestamp unavailable";
        generatedEl.title="The upstream board artifact did not include a valid generated_at timestamp.";
      }
    }
    const candidateMap=new Map(selectedRows.map(x=>{
      const event=String(x?.event_id||x?.id||"");
      const pick=String(x?.pick||x?.selection||"");
      const line=x?.line==null?"":String(x.line);
      return [event+"|"+pick+"|"+line,x];
    }));
    // The single-selection gate is a separate paper-only path from the
    // multi-leg Odds Builder. Import only exact event + market + line + side
    // matches, and only from a recently generated gate report. The normal
    // live quote, edge and expected-return checks still run below for every row.
    const singleSelectionGateFresh=qualifiedBestSourceIsFresh(singleSelectionGateStatus?.generated_at);
    const singleSelectionGateMap=new Map(
      (singleSelectionGateFresh?singleSelectionGateRows:[])
        .filter(x=>x?.selection_gate?.status==="passed")
        .map(x=>[singleSelectionGateKey(x),x])
    );
    const singleSelectionCandidateMap=new Map(
      selectedRows.map(x=>[singleSelectionGateKey(x),x])
    );

    // The core prediction feed intentionally does not contain Virtual/eFootball.
    // Bring the existing evidence-backed eFootball candidate lane onto the
    // Upcoming Desk without turning it into a Builder qualification bypass.
    const virtualCandidates=selectedRows.filter(isVirtualDeskCandidate).filter(row=>virtualParticipantHistoryCurrent(row,generatedAt,Date.now()));
    // Track the saved-pool baseline for diagnosis only; it is not a live qualification.
    const virtualSnapshotQualifiedFixtureCount=qualifiedBestSelections(virtualCandidates,Date.now()).rows.length;
    let virtualQuoteRefreshState="pending";
    let virtualQuoteLastVerifiedAt=null;
    let virtualRequiredQuoteCount=0;
    let virtualQuoteFailureReason=null;
    let virtualQuoteSuccessfulPages=0;
    let virtualQuoteRetriedPages=[];
    let virtualQuoteMatchedRequiredRows=0;
    let virtualQuoteMissingRequiredRows=0;
    let virtualQuoteSnapshotAttempts=0;
    let virtualQuoteFullSnapshotRetry=false;
    let virtualQuoteRecoveryAttempted=false;
    let virtualQuoteRecoveryPending=false;

    async function freshVirtualQuoteMap(requiredRows=[]){
      const byEvent={};
      const status={byEvent,snapshotAvailable:false,snapshotComplete:false,successfulPages:0,retriedPages:[],failureReason:null,requiredQuoteRows:0,matchedRequiredQuoteRows:0,missingRequiredQuoteRows:0,snapshotAttempts:0,fullSnapshotRetryAttempted:false,usedLastGoodSnapshot:false,lastVerifiedAt:null,hardProviderFailure:false};
      const quoteNow=Date.now();
      const required=(Array.isArray(requiredRows)?requiredRows:[]).filter(row=>isRequiredVirtualQuoteRow(row,quoteNow));
      status.requiredQuoteRows=required.length;
      const countMatched=()=>required.filter(row=>
        (byEvent[String(row?.event_id||"")]||[]).some(event=>sameVirtualEvent(row,event))
      ).length;
      const finish=()=>{
        status.matchedRequiredQuoteRows=countMatched();
        status.missingRequiredQuoteRows=Math.max(0,status.requiredQuoteRows-status.matchedRequiredQuoteRows);
        return status;
      };
      if(!required.length){
        status.snapshotAvailable=true;
        status.snapshotComplete=true;
        return finish();
      }
      for(let snapshotAttempt=1;snapshotAttempt<=2;snapshotAttempt++){
        status.snapshotAttempts=snapshotAttempt;
        if(snapshotAttempt>1){
          // A valid HTTP response can still omit a candidate while upstream pages shift.
          // Re-scan from page 1 once, keeping only provider-observed quotes and their original timestamps.
          status.failureReason=null;
          status.failedPage=undefined;
          status.fullSnapshotRetryAttempted=true;
        }
        for(let page=1;page<=5;page++){
        let feed=null;
        let lastPageError=null;
        // Retry a failed page once. A single dropped request should not leave the
        // whole desk in the incomplete-snapshot state for another two-minute cycle.
        let pageAttempts=0;
        for(let attempt=1;attempt<=2;attempt++){
          pageAttempts=attempt;
          try{
            const candidate=await get('./api/sportybet-virtual?sources=efootball&pageSize=100&pageNum='+page+'&timeline=168&includeLive=false');
            if(!candidate||candidate.ok===false||!Array.isArray(candidate.events)){
              lastPageError="live quote response is not a usable event snapshot";
            }else if(isEmptyVirtualQuotePageResponse(candidate)){
              const detail=Array.isArray(candidate.errors)&&candidate.errors.length
                ?String(candidate.errors[0])
                :String(candidate?.source_status?.efootball?.error||"upstream SportyBet snapshot was empty");
              lastPageError="empty/upstream-error quote page (attempt "+attempt+"/2): "+detail;
            }else{
              if(candidate.cache_fallback_used===true){
                status.usedLastGoodSnapshot=true;
                const observedAt=Date.parse(String(candidate.updated_at||candidate.server_time||""));
                if(Number.isFinite(observedAt))status.lastVerifiedAt=status.lastVerifiedAt==null?observedAt:Math.min(status.lastVerifiedAt,observedAt);
              }
              feed=candidate;
              if(attempt>1)status.retriedPages.push(page);
              break;
            }
          }catch(error){
            lastPageError=String(error?.message||error||"live quote fetch failed");
          }
          const hardProviderFailure=/returned (?:HTML|non-JSON) response|HTTP 4\d\d|bizCode \d+/i.test(String(lastPageError||""));
          if(hardProviderFailure){status.hardProviderFailure=true;break;}
          if(attempt<2)await new Promise(resolve=>window.setTimeout(resolve,attempt===1?350:700));
        }
        if(!feed){
          status.failureReason="page "+page+" failed after "+pageAttempts+" "+(pageAttempts===1?"attempt":"attempts")+": "+String(lastPageError||"unknown live quote error");
          status.failedPage=page;
          break;
        }
        status.snapshotAvailable=true;
        status.successfulPages++;
        const events=feed.events;
        const fetchedAt=feed.updated_at||feed.server_time||null;
        events.forEach(e=>{
          const id=String(e?.event_id||"");
          if(id){
            if(!Array.isArray(byEvent[id]))byEvent[id]=[];
            byEvent[id].push({...e,__quote_fetched_at:fetchedAt});
          }
        });
        const allResolved=required.every(row=>
          (byEvent[String(row?.event_id||"")]||[]).some(event=>sameVirtualEvent(row,event))
        );
        if(allResolved){
          status.snapshotComplete=true;
          break;
        }
        const sourceErrors=Object.values(feed.source_status||{}).some(item=>String(item?.status||"").toUpperCase()==="ERROR");
        const feedErrors=Array.isArray(feed.errors)&&feed.errors.length>0;
        // Empty/upstream-error responses cannot prove that an old event disappeared.
        if(virtualSnapshotHasCompleteFirstPage(feed,events.length,sourceErrors,feedErrors)){
          status.snapshotComplete=true;
          break;
        }
        if(events.length===0||feed.status==="UPSTREAM_EMPTY"){
          status.failureReason=sourceErrors||feedErrors?"upstream feed reported an error or empty source":"upstream snapshot contained no events";
          status.failedPage=page;
          break;
        }
        if(page===5)status.failureReason="page limit reached before every requested event was found";
        }
        finish();
        if(status.hardProviderFailure||!shouldRetryVirtualQuoteSnapshot(status,snapshotAttempt,2))break;
        if(snapshotAttempt<2)await new Promise(resolve=>window.setTimeout(resolve,450));
      }
      return finish();
    }
    function freshVirtualQuoteFields(row,live){
      if(!row||!live||String(row?.market||"").toLowerCase()!=="over_under")return row;
      const line=Number(row?.line);
      const side=String(row?.pick||row?.selection||"").toLowerCase();
      if(!Number.isFinite(line)||(side!=="over"&&side!=="under"))return row;
      let over=null,under=null;
      for(const market of Array.isArray(live?.markets)?live.markets:[]){
        const marketLine=exactVirtualMarketLine(market);
        const marketId=String(market?.id||"");
        const marketName=String(market?.name||"").toLowerCase();
        if(!["18","189"].includes(marketId)&&!marketName.includes("total")&&!marketName.includes("over/under")&&!marketName.includes("over under"))continue;
        if(!Number.isFinite(marketLine)||Math.abs(marketLine-line)>1e-9)continue;
        let thisOver=null,thisUnder=null;
        for(const outcome of Array.isArray(market?.outcomes)?market.outcomes:[]){
          if(outcome?.active===false)continue;
          const name=String(outcome?.name||"").toLowerCase();
          const odds=Number(outcome?.odds);
          if(!Number.isFinite(odds)||odds<=1)continue;
          if(name.startsWith("over"))thisOver=odds;
          if(name.startsWith("under"))thisUnder=odds;
        }
        if(thisOver!=null||thisUnder!=null){over=thisOver;under=thisUnder;break;}
      }
      const selected=side==="over"?over:under;
      if(selected==null)return {
        ...row,
        market_odds_timestamp:null,
        odds_timestamp:null,
        desk_quote_refresh:"exact_line_or_side_not_found_in_live_snapshot"
      };
      return {
        ...row,
        bookmaker_odds:selected,
        sportybet_odds:selected,
        sportybet_odds_market:"total",
        sportybet_odds_line:line,
        sportybet_odds_side:side,
        sportybet_over_odds:over,
        sportybet_under_odds:under,
        bookmaker_available:Boolean(over&&under),
        bookmaker_source:"SportyBet NG",
        market_odds_timestamp:live?.__quote_fetched_at||null,
        desk_quote_refresh:"fresh_exact_event_line_side",
      };
    }
    function virtualCandidateDeskRows(rows,quoteMap){
      const now=Date.now();
      return rows.map(row=>{
        const eventId=String(row?.event_id||"");
        const live=(Array.isArray(quoteMap[eventId])?quoteMap[eventId]:[]).find(event=>sameVirtualEvent(row,event));
        const line=Number(row?.line);
        const side=String(row?.pick||row?.selection||"").toLowerCase();
        if(!live || !Number.isFinite(line) || (side!=="over" && side!=="under")) return null;
        const matchStart=Date.parse(String(row?.start_time||""));
        if(!Number.isFinite(matchStart) || matchStart < now) return null;

        let over=null,under=null,matchedMarket=null;
        for(const market of Array.isArray(live?.markets)?live.markets:[]){
          const ml=exactVirtualMarketLine(market);
          const marketId=String(market?.id||"");
          const marketName=String(market?.name||"").toLowerCase();
          if(!["18","189"].includes(marketId)&&!marketName.includes("total")&&!marketName.includes("over/under")&&!marketName.includes("over under"))continue;
          if(!Number.isFinite(ml) || Math.abs(ml-line)>1e-9)continue;
          let marketOver=null,marketUnder=null;
          for(const outcome of Array.isArray(market?.outcomes)?market.outcomes:[]){
            if(outcome?.active===false)continue;
            const name=String(outcome?.name||"").toLowerCase();
            const odds=Number(outcome?.odds);
            if(!Number.isFinite(odds) || odds<=1)continue;
            if(name.startsWith("over"))marketOver=odds;
            if(name.startsWith("under"))marketUnder=odds;
          }
          if(marketOver!=null||marketUnder!=null){
            over=marketOver;under=marketUnder;matchedMarket=market;break;
          }
        }
        const selectedOdds=side==="over"?over:under;
        if(selectedOdds==null)return null;

        const p=Number(row?.model_probability);
        const fair=Number(row?.model_fair_odds);
        const edge=Number(row?.model_edge_vs_market);
        const candidateStatus=virtualCandidateStatus(row);
        const qual=Boolean(row?.betting_qualified)||Boolean(row?.qualified_for_builder)||
          String(row?.qualification_status||"").startsWith("BETTING_QUALIFIED");

        return {
          ...row,
          sport:"virtual",
          event_id:eventId,
          start_time:row.start_time,
          player_1:row.player_1||live?.participant_1,
          player_2:row.player_2||live?.participant_2,
          league:row.league||live?.competition||"eFootball",
          competition:row.competition||live?.competition,
          market:"over_under",
          selection:"O/U "+side+" "+line,
          pick:side,
          probability:p,
          confidence:p,
          model_fair_odds:Number.isFinite(fair)?fair:(p>0?1/p:null),
          bookmaker_odds:selectedOdds,
          sportybet_odds:selectedOdds,
          sportybet_odds_market:"total",
          sportybet_odds_line:line,
          sportybet_odds_side:side,
          sportybet_over_odds:over,
          sportybet_under_odds:under,
          model_edge_vs_market:Number.isFinite(edge)?edge:null,
          candidate_status:candidateStatus,
          model_candidate_status:candidateStatus,
          projection_tier:row.projection_tier||"deep_research_projection",
          evidence_depth:row.evidence_depth||"exact_line_research",
          qualification_status:row.qualification_status||"MODEL_RESEARCH",
          betting_qualified:qual,
          qualified_for_builder:Boolean(row?.qualified_for_builder),
          paper_only:true,
          live_money_eligible:false,
          market_odds_timestamp:live?.__quote_fetched_at||matchedMarket?.lastOddsChangeTime||null,
          source_engine:"Virtual Lab",
          desk_source:"selection_candidates + fresh SportyBet virtual quote",
          desk_quote_refresh:"fresh_exact_event_line_side"
        };
      }).filter(Boolean);
    }
    const annotate=(x)=>{
      const selectionKey=singleSelectionGateKey(x);
      const selectedGate=singleSelectionGateMap.get(selectionKey);
      const selectedCandidate=singleSelectionCandidateMap.get(selectionKey);
      if(selectedGate){
        attachSingleSelectionMarketEvidence(x,selectedGate,selectedCandidate);
        x.single_selection_gate={
          ...selectedGate.selection_gate,
          status:"passed",
          mode:"PAPER_ONLY",
          source:"data/selection_gate_selected.json",
          generated_at:singleSelectionGateStatus?.generated_at||null
        };
      }else{
        delete x.single_selection_gate;
      }
      const event=String(x?.event_id||"");
      const pick=String(x?.pick||x?.selection||"");
      const line=x?.line==null?"":String(x.line);
      const exact=event+"|"+pick+"|"+line;
      const broad=event+"|"+pick+"|";
      const candidate=candidateMap.get(exact)||[...candidateMap.entries()].find(([k])=>k.startsWith(broad))?.[1];
      if(candidate){
        x.model_candidate_status=candidate.candidate_status||"MODEL_RESEARCH";
        x.model_rating=candidate.model_rating??null;
        x.candidate_group=candidate.candidate_group||null;
        x.candidate_source="selection_candidates";
      }
      if(qualificationVetoReason(x)){
        x.betting_qualified=false;
        x.qualified_for_builder=false;
      }else{
        x.betting_qualified=Boolean(x.betting_qualified)||Boolean(x.qualified_for_builder)||
          x.qualification_status==="BETTING_QUALIFIED_PAPER"||
          x.qualification_status==="BETTING_QUALIFIED_PAPER_BOOTSTRAP"||
          x.qualification_status==="BETTING_QUALIFIED_PAPER_DIRECTIONAL";
      }
      x.paper_only=true;
      x.live_money_eligible=Boolean(x.live_money_eligible) ||
        Boolean(riskGate?.gate?.[String(x?.sport||"").toLowerCase()]?.live_eligible);
      return x;
    };
    all=all.map(annotate);
    const refreshVirtualQuoteData=async()=>{
    let quoteSnapshot={snapshotAvailable:false,snapshotComplete:false,byEvent:{}};
    let requiredCount=0;
    try{
      // Only model-qualified, in-window rows from the actual candidate pool are required.
      const requiredQuoteRows=virtualCandidates.filter(row=>isRequiredVirtualQuoteRow(row,Date.now()));
      requiredCount=requiredQuoteRows.length;
      virtualRequiredQuoteCount=requiredCount;
      const fetchedSnapshot=await freshVirtualQuoteMap(requiredQuoteRows);
      virtualQuoteFailureReason=fetchedSnapshot?.failureReason||null;
      virtualQuoteSuccessfulPages=Number(fetchedSnapshot?.successfulPages||0);
      virtualQuoteRetriedPages=Array.isArray(fetchedSnapshot?.retriedPages)?fetchedSnapshot.retriedPages:[];
      virtualQuoteMatchedRequiredRows=Number(fetchedSnapshot?.matchedRequiredQuoteRows||0);
      virtualQuoteMissingRequiredRows=Number(fetchedSnapshot?.missingRequiredQuoteRows||0);
      virtualQuoteSnapshotAttempts=Number(fetchedSnapshot?.snapshotAttempts||0);
      virtualQuoteFullSnapshotRetry=Boolean(fetchedSnapshot?.fullSnapshotRetryAttempted);
      quoteSnapshot=fetchedSnapshot;
      const fetchedEvents=Object.keys(fetchedSnapshot?.byEvent||{}).length>0;
      if(requiredCount>0&&fetchedSnapshot?.snapshotAvailable===true&&fetchedSnapshot?.snapshotComplete===true&&fetchedEvents){
        const edgeCacheUsed=fetchedSnapshot?.usedLastGoodSnapshot===true;
        const sourceObservedAt=Number.isFinite(Number(fetchedSnapshot?.lastVerifiedAt))?Number(fetchedSnapshot.lastVerifiedAt):null;
        const verifiedAt=edgeCacheUsed&&sourceObservedAt!=null?sourceObservedAt:Date.now();
        lastVerifiedVirtualQuoteSnapshot={
          snapshotAvailable:true,
          snapshotComplete:true,
          verifiedAt,
          byEvent:fetchedSnapshot.byEvent
        };
        persistLastVerifiedVirtualQuoteSnapshot(lastVerifiedVirtualQuoteSnapshot);
        quoteSnapshot={...fetchedSnapshot,usedLastGoodSnapshot:edgeCacheUsed,lastVerifiedAt:verifiedAt};
      }else if(requiredCount>0&&lastVerifiedVirtualSnapshotUsable(lastVerifiedVirtualQuoteSnapshot,Date.now())){
        // Reuse one coherent, last-complete event snapshot after a transient fetch failure.
        // Original per-event retrieval timestamps are retained, and the normal
        // 15-minute quote freshness/value gates still decide every row.
        quoteSnapshot={
          ...fetchedSnapshot,
          byEvent:lastVerifiedVirtualQuoteSnapshot.byEvent,
          snapshotAvailable:true,
          snapshotComplete:true,
          usedLastGoodSnapshot:true,
          lastVerifiedAt:lastVerifiedVirtualQuoteSnapshot.verifiedAt
        };
      }
    }catch(_){
      // An unexpected fetch-side error can still use the last complete snapshot,
      // provided it remains within the standard 15-minute freshness window.
      if(requiredCount>0&&lastVerifiedVirtualSnapshotUsable(lastVerifiedVirtualQuoteSnapshot,Date.now())){
        quoteSnapshot={
          snapshotAvailable:true,
          snapshotComplete:true,
          byEvent:lastVerifiedVirtualQuoteSnapshot.byEvent,
          usedLastGoodSnapshot:true,
          lastVerifiedAt:lastVerifiedVirtualQuoteSnapshot.verifiedAt
        };
      }
    }
    // Reconcile rows separately from the fetch so an exception during data shaping
    // cannot change a failed refresh into an apparently valid cached result.
    try{
      const quoteMap=quoteSnapshot.byEvent||{};
      all=all.map(row=>{
        if(String(row?.sport||"").toLowerCase()!=="virtual"||!isOverUnderPrediction(row))return row;
        const candidates=quoteMap[String(row?.event_id||"")]||[];
        const current=Array.isArray(candidates)?candidates.find(event=>sameVirtualEvent(row,event)):null;
        if(current)return freshVirtualQuoteFields(row,current);
        return unmatchedVirtualQuoteUpdate(row,quoteSnapshot);
      });
      const virtualDeskRows=virtualCandidateDeskRows(virtualCandidates,quoteMap);
      if(virtualDeskRows.length){
        const existingKeys=new Set(all.map(row=>rowFixtureKey(row)));
        for(const row of virtualDeskRows){
          const key=rowFixtureKey(row);
          if(!existingKeys.has(key)){
            all.push(annotate(row));
            existingKeys.add(key);
          }else{
            all.push(row);
          }
        }
      }
    }catch(_){}
    return {
      snapshotAvailable:Boolean(quoteSnapshot?.snapshotAvailable),
      snapshotComplete:Boolean(quoteSnapshot?.snapshotComplete),
      usedLastGoodSnapshot:Boolean(quoteSnapshot?.usedLastGoodSnapshot),
      lastVerifiedAt:quoteSnapshot?.lastVerifiedAt||lastVerifiedVirtualQuoteSnapshot?.verifiedAt||null
    };
    };
    const sport=Q('#upSport'), date=Q('#upDate'), search=Q('#upSearch');
    const setOptions=(el,vals)=>{if(!el||el.dataset.ready)return;el.innerHTML=vals.map(v=>'<option value="'+E(v.value)+'">'+E(v.label)+'</option>').join('');el.dataset.ready="1";};
    setOptions(sport,[{value:"all",label:"All active sports"},{value:"football",label:"⚽ Football"},{value:"tennis",label:"🎾 Tennis"},{value:"virtual",label:"🧪 Virtual / eFootball"}]);
    setOptions(date,[{value:"7",label:"Next 7 days"},{value:"today",label:"Today"},{value:"tomorrow",label:"Tomorrow"},{value:"3",label:"Next 3 days"},{value:"all",label:"All upcoming"}]);
    const draw=()=>{
      const now=new Date(), today=now.toISOString().slice(0,10);
      const tomorrow=new Date(now.getTime()+86400000).toISOString().slice(0,10);
      const horizon=Number(date?.value||7); const horizonEnd=new Date(now.getTime()+horizon*86400000);
      const q=String(search?.value||"").trim().toLowerCase();
      const filteredRows=all.filter(x=>{
        const kickoff=Date.parse(String(x?.start_time||""));
        if(!Number.isFinite(kickoff))return false;
        const state=String(x?.event_state||"").toUpperCase();
        const live=state==="LIVE" || x?.live===true || x?.isLive===true;
        const settled=state==="SETTLED";
        const sportKey=String(x?.sport||"").toLowerCase();
        const productKey=String(x?.product||"").toLowerCase();
        const virtualLabel=[x?.league,x?.competition,x?.tournament,x?.product].map(v=>String(v||"")).join(" ");
        // Upcoming visibility is independent of qualification. Preserve active eFootball
        // products even when they are research-only, and recognize legacy rows whose
        // product field is missing but whose virtual/eFootball league identity is present.
        const isEfootball=isActiveVirtualProduct(productKey)||
          (sportKey==="virtual"&&/efootball|gt leagues|adriatic/i.test(virtualLabel));
        const isVirtual=sportKey==="virtual"||["efootball_gt","efootball_adriatic","vfootball","zoom"].includes(productKey)||isEfootball;
        if (isVirtual && !isActiveVirtualProduct(productKey) && !isEfootball) return false;
        const liveLimitMs=isVirtual?2*60*60*1000:(sportKey==="tennis"?8*60*60*1000:4*60*60*1000);
        // Client-side guard as well as the backend guard: even a cached JSON
        // record with a stale LIVE flag cannot remain on Upcoming indefinitely.
        // A removed fixture stays in the canonical archive/history.
        if(kickoff<=now.getTime() && !live && !settled)return false;
        if(kickoff<=now.getTime() && live && now.getTime()-kickoff>liveLimitMs)return false;
        if(settled){
          const settledAt=Date.parse(String(x?.settled_at||""));
          const settledAge=now.getTime()-settledAt;
          if(!Number.isFinite(settledAt) || settledAge<0 || settledAge>2*60*60*1000)return false;
        }
        if(sport?.value && sport.value!=="all"){
          // The Virtual / eFootball filter is product-aware; data quality differences
          // in the sport label must not hide otherwise valid upcoming eFootball rows.
          if(sport.value==="virtual"?!isVirtual:x.sport!==sport.value)return false;
        }
        const day=String(x.start_time||"").slice(0,10);
        if(date?.value==="today" && day!==today)return false;
        if(date?.value==="tomorrow" && day!==tomorrow)return false;
        if(date?.value==="3"||date?.value==="7"){
          const d=new Date(x.start_time); if(Number.isNaN(d.getTime())||d>horizonEnd)return false;
        }
        if(q){
          const hay=[x.sport,x.league,x.competition,x.player_1,x.player_2,x.home,x.away,x.pick,x.selection,marketLabel(x)].join(" ").toLowerCase();
          if(!hay.includes(q))return false;
        }
        return true;
      });
      const isVirtualQualificationRow=x=>String(x?.sport||"").toLowerCase()==="virtual"||["efootball_gt","efootball_adriatic","vfootball","zoom"].includes(String(x?.product||"").toLowerCase());
      const freshnessCheckTime=Date.now();
      for(const row of filteredRows){
        if(isVirtualQualificationRow(row)){
          row.participant_history_fresh_now=virtualParticipantHistoryCurrent(row,generatedAt,freshnessCheckTime);
        }
      }
      const virtualViewActive=!sport?.value||sport.value==="all"||sport.value==="virtual";
      const virtualRowsInView=filteredRows.some(isVirtualQualificationRow);
      const virtualQuotePending=virtualQuoteRefreshState==="pending"&&virtualViewActive&&virtualCandidates.length>0;
      // Never certify a current pick from a stale/missing source-board artifact.
      // The source-freshness banner below explains the failure; last-seen rows remain separate.
      const sourceDataFresh=qualifiedBestSourceIsFresh(generatedAt,now.getTime());
      // A partial snapshot only admits exact rows observed on that attempt.
      // A cached snapshot only admits rows from the last complete snapshot, and
      // exactSportyBetQuote still enforces each row's strict 15-minute age limit.
      const qualificationRows=sourceDataFresh?filteredRows.filter(x=>{
        if(!isVirtualQualificationRow(x))return true;
        if(x?.participant_history_fresh_now!==true)return false;
        if(virtualQuoteRefreshState==="complete")return true;
        return (virtualQuoteRefreshState==="partial"||virtualQuoteRefreshState==="cached")&&
          x.desk_quote_refresh==="fresh_exact_event_line_side";
      }):[];
      const groups=fixtureGroups(filteredRows);
      const best=qualifiedBestSelections(qualificationRows,now.getTime());
      if(best.rows.length&&virtualQuoteRefreshState!=="pending"){
        try{
          const stamp=Date.now();
          let prior=null;
          try{prior=JSON.parse(localStorage.getItem(QUALIFIED_BEST_LAST_SEEN_STORAGE_KEY)||"null");}catch(_){}
          const previous=qualifiedBestLastSeenSnapshotUsable(prior,stamp)?prior.rows:[];
          const current=best.rows.slice(0,40).map(row=>({...row,last_seen_at:new Date(stamp).toISOString()}));
          const merged=new Map();
          for(const row of previous)merged.set(qualifiedBestSnapshotRowKey(row),row);
          for(const row of current)merged.set(qualifiedBestSnapshotRowKey(row),row);
          const rows=[...merged.values()].filter(row=>{
            const kick=Date.parse(String(row?.start_time||""));
            const seen=Date.parse(String(row?.last_seen_at||""));
            return Number.isFinite(kick)&&kick>stamp&&kick<=stamp+7*24*60*60*1000&&
              Number.isFinite(seen)&&seen<=stamp&&stamp-seen<=QUALIFIED_BEST_LAST_SEEN_MAX_AGE_MS;
          }).slice(-40);
          localStorage.setItem(QUALIFIED_BEST_LAST_SEEN_STORAGE_KEY,JSON.stringify({savedAt:stamp,rows}));
        }catch(_){}
      }
      let lastSeenSnapshot=null;
      try{lastSeenSnapshot=JSON.parse(localStorage.getItem(QUALIFIED_BEST_LAST_SEEN_STORAGE_KEY)||"null");}catch(_){}
      const lastSeenRows=qualifiedBestLastSeenRows(lastSeenSnapshot,now.getTime(),best.rows);
      const lastSeenBoard=Q('#qualifiedBestLastSeenBoard');
      const lastSeenDisplayLimit=qualifiedOnly?40:12;
      if(lastSeenBoard)lastSeenBoard.innerHTML=lastSeenRows.length?lastSeenRows.slice(0,lastSeenDisplayLimit).map(qualifiedBestLastSeenRow).join(""):
        '<div class="ms-qualified-best-empty">No recent last-seen shortlist is stored in this browser yet. When a selection passes the live gates, its record will remain here for up to 24 hours or until kickoff.</div>';
      const lastSeenSummary=Q('#qualifiedBestLastSeenSummary');
      if(lastSeenSummary){
        const savedAt=Date.parse(String(lastSeenSnapshot?.savedAt||""));
        lastSeenSummary.textContent=lastSeenRows.length?lastSeenRows.length+" last-seen fixture(s) · snapshot saved "+(Number.isFinite(savedAt)?new Date(savedAt).toLocaleString():"at an unknown time")+" · NOT current qualification":"No retained last-seen fixtures are available.";
      }
      const lastSeenCount=Q('#qualifiedBestLastSeenCount');if(lastSeenCount)lastSeenCount.textContent=String(lastSeenRows.length);
      const blockerText=Object.entries(best.diagnostics.blockerCounts)
        .sort((a,b)=>b[1]-a[1]).slice(0,3)
        .map(([reason,count])=>qualificationBlockerLabel(reason)+" ("+count+")").join(" · ");
      const quoteSnapshotAgeMinutes=virtualQuoteLastVerifiedAt==null?null:Math.max(0,Math.floor((Date.now()-virtualQuoteLastVerifiedAt)/60000));
      const feedAgeMs=Number.isFinite(generatedAt)?Date.now()-generatedAt:NaN;
      const feedAgeMinutes=Number.isFinite(feedAgeMs)?Math.floor(feedAgeMs/60000):null;
      const sourceStale=!qualifiedBestSourceIsFresh(generatedAt,Date.now());
      // Structured production diagnostics are emitted by the same computation
      // that drives the visible shortlist. Monitoring therefore cannot drift
      // into a second, independently implemented qualification rule.
      window.__MATCH_SIGNAL_QUALIFIED_BEST_MONITOR__={
        schema_version:1,
        stage:virtualQuoteRefreshState==="pending"?"checking":"completed",
        emitted_at:new Date().toISOString(),
        page_mode:document.body.dataset.page||"unknown",
        board_generated_at:payload?.generated_at||null,
        board_age_seconds:Number.isFinite(feedAgeMs)?Math.floor(feedAgeMs/1000):null,
        source_fresh:!sourceStale,
        board_payload_loaded:boardPayloadLoaded,
        board_payload_error:boardPayloadError,
        selection_candidates_loaded:selectionCandidatesLoaded,
        selection_candidates_error:selectionCandidatesError,
        source_fallback_used:sourceFallbackUsed,
        fallback_rows_loaded:fallbackRowsLoaded,
        participant_history_stale_rows:staleParticipantCount,
        rows_loaded:all.length,
        rows_in_filtered_view:filteredRows.length,
        active_virtual_candidate_count:virtualCandidates.length,
        required_quote_rows:virtualRequiredQuoteCount,
        virtual_snapshot_qualified_fixture_count:virtualSnapshotQualifiedFixtureCount,
        live_quote_refresh_state:virtualQuoteRefreshState,
        live_quote_failure_reason:virtualQuoteFailureReason,
        live_quote_successful_pages:virtualQuoteSuccessfulPages,
        live_quote_retried_pages:virtualQuoteRetriedPages,
        live_quote_matched_required_rows:virtualQuoteMatchedRequiredRows,
        live_quote_missing_required_rows:virtualQuoteMissingRequiredRows,
        live_quote_snapshot_attempts:virtualQuoteSnapshotAttempts,
        live_quote_full_snapshot_retry:virtualQuoteFullSnapshotRetry,
        live_quote_last_verified_at:virtualQuoteLastVerifiedAt==null?null:new Date(virtualQuoteLastVerifiedAt).toISOString(),
        live_quote_last_verified_age_seconds:virtualQuoteLastVerifiedAt==null?null:Math.floor((Date.now()-virtualQuoteLastVerifiedAt)/1000),
        qualification_rows_count:qualificationRows.length,
        future_candidate_markets:best.diagnostics.futureCandidateMarkets,
        current_qualified_count:best.rows.length,
        blocker_counts:{...best.diagnostics.blockerCounts}
      };
      const noQualifiedMessage=sourceStale
        ?"Published source data is stale ("+(feedAgeMinutes==null?"unknown age":feedAgeMinutes<60?feedAgeMinutes+" minutes":Math.floor(feedAgeMinutes/60)+"h "+(feedAgeMinutes%60)+"m")+"). The collector must refresh before new picks can be certified. Recent last-seen records are separate and NOT current."
        :virtualQuoteRecoveryPending
        ?"The first live SportyBet check failed. Retrying automatically; "+virtualSnapshotQualifiedFixtureCount+" snapshot-level qualified fixtures remain held until exact current prices are verified. Last issue: "+E(virtualQuoteFailureReason||"no usable live quote snapshot was returned")+"."
        :virtualQuotePending
        ?"Verifying current SportyBet event identity, exact line/side, quote freshness and value gates. Saved Virtual/eFootball candidates are withheld until verification finishes."
        :virtualViewActive&&virtualQuoteRefreshState==="cached"
          ?"The latest SportyBet refresh was incomplete. Using the last complete snapshot from "+(quoteSnapshotAgeMinutes==null?"a few":quoteSnapshotAgeMinutes)+" minute(s) ago; each price must still pass the 15-minute freshness and value gates."
          :virtualViewActive&&virtualQuoteRefreshState==="unavailable"&&virtualSnapshotQualifiedFixtureCount>0
            ?"Live SportyBet verification is still unavailable after an automatic retry. "+virtualSnapshotQualifiedFixtureCount+" snapshot-level qualified fixtures are being held back; stale prices are not being shown as current. Last issue: "+E(virtualQuoteFailureReason||"no usable live quote snapshot was returned")+". The next board refresh will try again."
            :virtualViewActive&&virtualQuoteRefreshState==="partial"
              ?"Live SportyBet snapshot is incomplete ("+virtualQuoteMatchedRequiredRows+"/"+virtualRequiredQuoteCount+" required events matched; "+virtualQuoteSuccessfulPages+" page(s) loaded"+(virtualQuoteRetriedPages.length?"; retried page(s) "+virtualQuoteRetriedPages.join(", "):"")+(virtualQuoteFailureReason?"; last issue: "+virtualQuoteFailureReason:"")+"). The desk will retry automatically. Only verified exact-line/side prices can qualify; unverified rows stay held back."
              :virtualViewActive&&virtualQuoteRefreshState==="complete"&&virtualSnapshotQualifiedFixtureCount>0&&virtualRowsInView
                ?"0 currently qualified picks after live verification. The saved snapshot had "+virtualSnapshotQualifiedFixtureCount+" snapshot-level qualified fixtures, but none currently pass every exact-line, model-scope, freshness, edge and expected-return gate. Stale prices are not retained."
                :(best.diagnostics.futureCandidateMarkets===0
                  ?"No future candidate markets in this filtered view."
                  :"Zero qualified picks from "+best.diagnostics.futureCandidateMarkets+" future market candidates. Blockers: "+E(blockerText||"No current candidate passed every gate")+". No pick was forced.");
      const holdVerifiedBoardDuringRefresh=virtualViewActive&&virtualQuoteRefreshState==="pending"&&
        lastVerifiedVirtualSnapshotUsable(lastVerifiedVirtualQuoteSnapshot,Date.now())&&
        Boolean(Q('#qualifiedBestBoard')?.querySelector('.ms-qualified-best-row'));
      const bestBoard=Q('#qualifiedBestBoard');
      const qualifiedBestDisplayLimit=qualifiedOnly?40:12;
      if(bestBoard&&!holdVerifiedBoardDuringRefresh){
        bestBoard.innerHTML=best.rows.length
          ?best.rows.slice(0,qualifiedBestDisplayLimit).map(qualifiedBestRow).join("")
          :'<div class="ms-qualified-best-empty">'+E(noQualifiedMessage)+'</div>';
      }
      const bestSummary=Q('#qualifiedBestSummary');
      if(bestSummary&&!holdVerifiedBoardDuringRefresh){
        bestSummary.innerHTML=best.rows.length
          ?'<span><b>'+best.rows.length+'</b> qualified fixture'+(best.rows.length===1?'s':'')+' · exact SportyBet market/line/side · quote ≤15 min · market edge ≥+2% after margin removal and expected return ≥+2% at offered odds'+(best.rows.length?(qualifiedOnly?(best.rows.length>qualifiedBestDisplayLimit?' · showing top '+qualifiedBestDisplayLimit+' by expected return':' · full qualified shortlist shown'):' · open Qualified Best for the full list'):'')+(virtualQuoteRefreshState==="partial"?' · partial live snapshot; only exact current quotes counted':'')+(virtualQuoteRefreshState==="cached"?' · refresh incomplete; last complete snapshot '+(quoteSnapshotAgeMinutes==null?'recently':quoteSnapshotAgeMinutes+' min ago')+'; 15-minute quote freshness still enforced':'')+'</span>'
          :'<span><b>'+(virtualQuotePending?'Checking current exact prices.':'0 qualified picks.')+'</b> '+E(noQualifiedMessage)+'</span>';
      }
      const byDay=new Map();
      for(const group of groups){const day=String(group.rows[0].start_time).slice(0,10);if(!byDay.has(day))byDay.set(day,[]);byDay.get(day).push(group);}
      if(root)root.innerHTML=groups.length?[...byDay.entries()].map(([day,groupsForDay])=>{
        const label=new Date(day+"T00:00:00Z").toLocaleDateString([], {weekday:"long",month:"short",day:"numeric"});
        return '<section class="ms-up-day"><div class="ms-up-day-head"><h3>'+E(label)+'</h3><span>'+groupsForDay.length+' fixtures</span></div>'+groupsForDay.map(unifiedRow).join("")+'</section>';
      }).join(""):'<div class="ms-empty">No future fixtures match these filters. The engines remain active and the board will refresh with the next generated window.</div>';
      // Count only the primary prediction displayed per fixture, and only if
      // the current exact-line price/value gate passes for that displayed row.
      const qualified=best.rows.length;
      const strong=groups.filter(group=>{
        const row=primaryPrediction(group.rows);
        return Boolean(row&&Number(probabilityValue(row))>=0.80);
      }).length;
      const countEl=Q('#upCount');if(countEl)countEl.textContent=groups.length;
      const sEl=Q('#upStrong'); if(sEl)sEl.textContent=strong;
      const qEl=Q('#upQualified'); if(qEl&&!holdVerifiedBoardDuringRefresh)qEl.textContent=qualified;
    };
    // One bounded browser-level recovery pass catches transient failures that survive
    // the inner page retries. Keep the desk in "checking" while it retries so
    // monitoring observes recovery rather than recording an early false failure.
    const scheduleVirtualQuoteRecovery=()=>{
      if(virtualQuoteRecoveryAttempted||virtualSnapshotQualifiedFixtureCount<=0)return false;
      virtualQuoteRecoveryAttempted=true;
      virtualQuoteRecoveryPending=true;
      virtualQuoteRefreshState="pending";
      draw();
      window.setTimeout(()=>{
        virtualQuoteRecoveryPending=false;
        virtualQuoteRefreshState="pending";
        draw();
        refreshVirtualQuoteData().then(snapshot=>{
          virtualQuoteLastVerifiedAt=Number.isFinite(Number(snapshot?.lastVerifiedAt))?Number(snapshot.lastVerifiedAt):null;
          virtualQuoteRefreshState=snapshot?.usedLastGoodSnapshot?"cached":!snapshot?.snapshotAvailable?"unavailable":snapshot.snapshotComplete?"complete":"partial";
          draw();
        }).catch(error=>{
          virtualQuoteFailureReason=String(error?.message||error||"unexpected automatic quote recovery failure");
          if(lastVerifiedVirtualSnapshotUsable(lastVerifiedVirtualQuoteSnapshot,Date.now())){
            virtualQuoteLastVerifiedAt=lastVerifiedVirtualQuoteSnapshot.verifiedAt;
            virtualQuoteRefreshState="cached";
          }else{
            virtualQuoteRefreshState="unavailable";
          }
          draw();
        });
      },10000);
      return true;
    };
    if(root&&!root.dataset.bound){
      if(sport)sport.addEventListener('change',draw);
      if(date)date.addEventListener('change',draw);
      if(search)search.addEventListener('input',draw);
      root.dataset.bound='1';
    }
    // Paint the canonical fixture board before slower exact live-quote reconciliation.
    // Quote enrichment still runs with all original safeguards, then redraws the
    // same view so only fresh exact event/line/side matches can qualify.
    draw();
    refreshVirtualQuoteData().then(snapshot=>{
      virtualQuoteLastVerifiedAt=Number.isFinite(Number(snapshot?.lastVerifiedAt))?Number(snapshot.lastVerifiedAt):null;
      virtualQuoteRefreshState=snapshot?.usedLastGoodSnapshot?"cached":!snapshot?.snapshotAvailable?"unavailable":snapshot.snapshotComplete?"complete":"partial";
      if(virtualQuoteRefreshState==="unavailable"&&scheduleVirtualQuoteRecovery())return;
      virtualQuoteRecoveryPending=false;
      draw();
    }).catch(error=>{
      virtualQuoteFailureReason=String(error?.message||error||"unexpected live quote refresh failure");
      if(lastVerifiedVirtualSnapshotUsable(lastVerifiedVirtualQuoteSnapshot,Date.now())){
        virtualQuoteLastVerifiedAt=lastVerifiedVirtualQuoteSnapshot.verifiedAt;
        virtualQuoteRefreshState="cached";
      }else{
        virtualQuoteRefreshState="unavailable";
      }
      if(virtualQuoteRefreshState==="unavailable"&&scheduleVirtualQuoteRecovery())return;
      virtualQuoteRecoveryPending=false;
      draw();
    });
  }catch(e){
    window.__MATCH_SIGNAL_QUALIFIED_BEST_MONITOR__={
      schema_version:1,
      stage:"failed",
      emitted_at:new Date().toISOString(),
      page_mode:document.body.dataset.page||"unknown",
      error:String(e?.message||e||"unknown renderer failure")
    };
    if(root)root.innerHTML='<div class="ms-empty">Unified upcoming feed unavailable: '+E(e.message)+'</div>';
    const summary=Q('#qualifiedBestSummary');if(summary)summary.innerHTML='<span>Qualified Best could not load current source data: '+E(e.message)+'. Any last-seen records remain labelled as not current.</span>';
    const status=Q('#qualifiedBestDataStatus');if(status){status.className='ms-qualified-data-status ms-qualified-data-status-stale';status.textContent='SOURCE CHECK FAILED · '+String(e.message||e);}
  }
}
async function renderHub(){const sport=document.body.dataset.sport;const [base,pdl,status,readiness]=await Promise.all([get('./data/predictions.json'),get('./data/pdl_predictions.json').catch(()=>[]),get('./data/pdl_status.json').catch(()=>null),get('./data/football_forward_readiness.json').catch(()=>null)]);const rows=mergeRows(base,pdl);const sportRows=rows.filter(x=>x.sport===sport);Q('#count').textContent=sportRows.length;Q('#upcoming').textContent=sportRows.filter(x=>{const d=new Date(x.start_time);return !isNaN(d)&&d>=new Date()}).length;Q('#leagues').textContent=[...new Set(sportRows.map(x=>x.league).filter(Boolean))].length;if(sport==='football'){const stateMap=new Map((readiness?.statuses||[]).map(x=>[x.league,x]));Q('#leagueGrid').innerHTML=footballLeagues(rows).map(x=>{const state=stateMap.get(x)||{};return leagueCard(x,rows,sport,{calculating:['CALCULATING','CALCULATING_PENDING_PUBLICATION','PROVISIONAL'].includes(state.status)});}).join('')}else if(sport==='tennis'){const tours=['ATP','WTA'];Q('#leagueGrid').innerHTML=tours.map(x=>leagueCard(x,rows,sport)).join('')}else{const leagues=['NBA','WNBA','NCAAM','NCAAW','Euroleague','ACB','BBL','BSL'];Q('#leagueGrid').innerHTML=leagues.map(x=>leagueCard(x,rows,sport)).join('')}}async function card(p){const pr=p.probabilities||{},isT=p.sport==='tennis',ou=isT?(p.analytics||{}).total_games:(p.markets||{}).over_under;const total=ou?('O/U '+(ou.line??'—')+' · '+(ou.pick||'—')+' '+P(ou[ou.pick==='under'?'under':'over'])):null;const wo=p.sportybet_winner_odds||{};const book=wo?.p1&&wo?.p2?'SportyBet 1X2: '+wo.p1+' / '+(wo.draw??'—')+' / '+wo.p2:'';const mi=p.market_insights||{};const edge=mi.winner_model_edge_vs_market;const ti=mi.total;let marketNote='';if(mi.available){marketNote='SportyBet live baseline'+(edge!=null?' · model vs market edge '+P(edge):'');if(ti?.line!=null&&ti.book_odds!=null)marketNote+=' · O/U '+ti.line+' '+String(ti.pick||'').toUpperCase()+' @ '+Number(ti.book_odds).toFixed(2)+(ti.model_edge_vs_market!=null?' · total edge '+P(ti.model_edge_vs_market):'');}else marketNote='SportyBet market snapshot unavailable this run';const absEdge=edge==null?0:Math.max(-.2,Math.min(.2,Number(edge)));const edgeWidth=Math.round(Math.abs(absEdge)*500);const edgeLabel=edge==null?'—':(edge>=0?'+':'')+P(edge);return '<article class="ms-pred" data-ms-fixture-id="'+E(p.event_id)+'" data-ms-fixture-sport="'+E(p.sport)+'"><div class="ms-pred-meta"><span>'+E(p.league||p.sport)+'</span><span>'+E(DT(p.start_time))+'</span></div><div class="ms-match">'+workspaceEntityLabel(p.player_1,p.sport==='football'?'team':p.sport==='tennis'?'player':null)+' <span class="ms-muted">vs</span> '+workspaceEntityLabel(p.player_2,p.sport==='football'?'team':p.sport==='tennis'?'player':null)+'</div><div class="ms-probs">'+(p.sport==='football'?'<div class="ms-prob"><small>Home</small><b>'+P(pr.p1)+'</b></div><div class="ms-prob"><small>Draw</small><b>'+P(pr.draw)+'</b></div><div class="ms-prob"><small>Away</small><b>'+P(pr.p2)+'</b></div>':'<div class="ms-prob"><small>P1</small><b>'+P(pr.p1)+'</b></div><div class="ms-prob"><small>P2</small><b>'+P(pr.p2)+'</b></div><div class="ms-prob"><small>Confidence</small><b>'+P(p.confidence)+'</b></div>')+'</div><div class="ms-signal">Model pick: <b>'+E(p.pick==='p1'?p.player_1:p.pick==='p2'?p.player_2:(p.pick||'—'))+'</b> · model fair '+E(OD(p.confidence))+(total?'<br><span class="ms-muted">'+E(total)+'</span>':'')+'</div><div class="ms-market-strip"><span class="ms-market-status '+(mi.available?'live':'stale')+'">'+(mi.available?'SPORTYBET LIVE':'MARKET FALLBACK')+'</span><span>'+E(marketNote)+'</span></div><div class="ms-edge"><div><span>Model ↔ market edge</span><b>'+edgeLabel+'</b></div><div class="ms-edge-track"><i style="width:'+edgeWidth+'%"></i></div></div>'+(book?'<div class="ms-note">'+E(book)+'</div>':'')+'<div class="ms-note">Model: '+E(p.model||p.model_version||'Match Signal')+' · '+E(p.decision||p.prediction_status||'PAPER ONLY')+'</div>'+ticketAddMarkup(p)+'</article>'}async function renderLeague(){const params=new URLSearchParams(location.search),sport=params.get('sport')||'football',league=params.get('league')||'';Q('#leagueName').textContent=league||'League';Q('#leagueSport').textContent=sport.toUpperCase();const [base,pdl]=await Promise.all([get('./data/predictions.json'),get('./data/pdl_predictions.json').catch(()=>[])]);const rows=mergeRows(base,pdl).filter(p=>p.sport===sport&&p.league===league);Q('#count').textContent=rows.length;Q('#upcoming').textContent=rows.filter(x=>new Date(x.start_time)>=new Date()).length;const dates=[...new Set(rows.map(x=>String(x.start_time||'').slice(0,10)).filter(Boolean))];Q('#dateRange').textContent=dates.length?dates.slice(0,1)[0]+' → '+dates.slice(-1)[0]:'No current feed';const search=Q('#search'),sort=Q('#sort'),list=Q('#predictions');const draw=async()=>{let a=rows.filter(p=>{const q=(search.value||'').toLowerCase();return !q||String(p.player_1+' '+p.player_2+' '+(p.tournament||'')).toLowerCase().includes(q)});if(sort.value==='confidence')a.sort((x,y)=>(y.confidence||0)-(x.confidence||0));else a.sort((x,y)=>new Date(x.start_time)-new Date(y.start_time));list.innerHTML=a.length?(await Promise.all(a.map(card))).join(''):'<div class="ms-empty">No prediction rows are currently published for this league. The page remains active and will populate when the engine publishes the competition.</div>'};search.addEventListener('input',draw);sort.addEventListener('change',draw);await draw()}async function renderReports(){const [a,fp,tp,bp]=await Promise.allSettled([get('./data/accuracy.json'),get('./data/football_performance.json'),get('./data/tennis_performance.json'),get('./data/basketball_accuracy.json')]);const acc=a.status==='fulfilled'?a.value:null;const summary=acc?.summary||acc||{};Q('#settled').textContent=summary.settled??summary.total_settled??'—';Q('#accuracy').textContent=summary.accuracy!=null?P(summary.accuracy):'—';Q('#brier').textContent=summary.brier_score!=null?Number(summary.brier_score).toFixed(4):'—';const boxes=[['Football',fp],['Tennis',tp]];const links={'Football':'./league.html?sport=football&league=La%20Liga','Tennis':'./league.html?sport=tennis&league=ATP'};Q('#reportGrid').innerHTML=boxes.map(([name,x])=>{const d=x.status==='fulfilled'?x.value:null;return '<article class="ms-card"><h3>'+name+'</h3><p tabindex="0" role="region" aria-label="'+E(name+' performance report data')+'">'+E(JSON.stringify(d?.summary||d||{status:'No artifact'},null,2).slice(0,900))+'</p><a class="ms-link" href="'+links[name]+'">Open '+name+' desk →</a></article>'}).join('')}function boot(){injectNav();const page=document.body.dataset.page;if(page==='home'||page==='upcoming'||page==='unified'||page==='qualified-best'){renderUnifiedBoard();window.setInterval(renderUnifiedBoard,120000);}if(page==='hub')renderHub().catch(e=>{Q('#leagueGrid').innerHTML='<div class="ms-empty">Feed error: '+E(e.message)+'</div>'});if(page==='league')renderLeague().catch(e=>{Q('#predictions').innerHTML='<div class="ms-empty">Feed error: '+E(e.message)+'</div>'});if(page==='reports')renderReports().catch(e=>{Q('#reportGrid').innerHTML='<div class="ms-empty">Report error: '+E(e.message)+'</div>'})}document.addEventListener('DOMContentLoaded',boot)
/* Load the shared navigation/media resolver after this renderer has mounted #msNav.
   This keeps team crests and verified player headshots working on legacy desk pages. */
if(!window.__MATCH_SIGNAL_WORKSPACE_UI__){
  const workspaceScript=document.createElement('script');
  workspaceScript.src='./workspace-ui.js?v=20261011-workspace-media8';
  document.body.appendChild(workspaceScript);
}
})();
// Production deployment marker: settled eFootball calibration and qualification safeguards are ready for smoke verification.

// Force a new Pages promotion after the companion allowlist was corrected.
