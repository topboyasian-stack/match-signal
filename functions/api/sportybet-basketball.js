const ORIGIN='https://match-signal-sportybet-proxy.topboyasian.workers.dev';
const STANDARD_MARKET_IDS='1,18,10,29,11,26,36,14,60100,186,189,202,204,210,219';
// The default feed is NBA-only; all=true explicitly opts the research desk into youth/international competitions.
const NBA_TOURNAMENT_ID='sr:tournament:132';
function headers(){return {'Content-Type':'application/json; charset=utf-8','Cache-Control':'public, max-age=15, s-maxage=15, stale-while-revalidate=15','Access-Control-Allow-Origin':'*','Access-Control-Allow-Methods':'GET,OPTIONS'}}
function normMarket(m){
  const id=String(m?.id??m?.marketId??'');
  return {
    id, name:String(m?.desc??m?.name??m?.title??''),
    specifier:String(m?.specifier??''),
    status:String(m?.status??''),
    outcomes:(Array.isArray(m?.outcomes)?m.outcomes:[]).map(o=>({
      id:String(o?.id??o?.outcomeId??''),
      name:String(o?.desc??o?.name??o?.title??''),
      odds:Number(o?.odds),
      active:o?.isActive==null ? true : (o.isActive===true || Number(o.isActive)===1)
    })).filter(o=>Number.isFinite(o.odds)&&o.odds>1&&o.active)
  };
}
function getTournaments(payload){
  const data=payload?.data;
  // WAP configurable-upcoming responses may carry the event list directly
  // in data[], while PC upcoming groups events by tournament.
  if(Array.isArray(data)){
    return data.some(item=>Array.isArray(item?.events))?data:[{name:'',events:data}];
  }
  if(Array.isArray(data?.tournaments))return data.tournaments;
  if(Array.isArray(data?.events))return [{name:String(data?.name||''),events:data.events}];
  return [];
}
function readEventId(e){
  return String(e?.eventId??e?.eventID??e?.event_id??e?.id??e?.matchId??e?.event?.eventId??e?.event?.id??'').trim();
}
function readEventStart(e){
  const value=e?.estimateStartTime??e?.startTime??e?.start_time_ms??e?.start_time??e?.kickoffTime??e?.beginTime??e?.eventDate??e?.date??e?.event?.estimateStartTime??e?.event?.startTime;
  const numeric=typeof value==='number'?value:Number(String(value??'').trim());
  if(Number.isFinite(numeric)&&numeric>0)return numeric<100000000000?numeric*1000:numeric;
  const parsed=Date.parse(String(value??''));
  return Number.isFinite(parsed)?parsed:null;
}
function readTeamName(...values){
  for(const value of values){
    if(typeof value==='string'&&value.trim())return value.trim();
    if(value&&typeof value==='object'){
      const name=value.name??value.teamName??value.displayName??value.shortName??value.title;
      if(typeof name==='string'&&name.trim())return name.trim();
    }
  }
  return '';
}
export async function onRequestOptions(){return new Response(null,{status:204,headers:headers()})}
export async function onRequestGet(context){
  const u=new URL(context.request.url);
  const pageSize=Math.min(100,Math.max(1,Number(u.searchParams.get('pageSize')||100)));
  const pageNum=Math.max(1,Number(u.searchParams.get('pageNum')||1));
  const timeline=Math.min(168,Math.max(12,Number(u.searchParams.get('timeline')||96)));
  const allTournaments=String(u.searchParams.get('all')||'').toLowerCase()==='true';
  const tournamentId=String(u.searchParams.get('tournamentId')||NBA_TOURNAMENT_ID).trim();
  if(!allTournaments&&tournamentId!==NBA_TOURNAMENT_ID){
    return new Response(JSON.stringify({ok:false,error:'UNSUPPORTED_TOURNAMENT_ID'}),{status:400,headers:headers()});
  }
  // Cache by canonical query, ignoring browser cache-busters so repeated page loads
  // do not turn into fresh SportyBet upstream bursts.
  let feedCache=null,freshCacheKey=null,staleCacheKey=null,staleCached=null;
  try{
    feedCache=globalThis.caches&&globalThis.caches.default?globalThis.caches.default:null;
    if(feedCache){
      const keyUrl=new URL(u.toString());
      ['_t','t','timestamp','v'].forEach(k=>keyUrl.searchParams.delete(k));
      freshCacheKey=new Request(keyUrl.toString(),{method:'GET'});
      const staleUrl=new URL(keyUrl.toString());
      staleUrl.searchParams.set('__ms_feed_cache','stale');
      staleCacheKey=new Request(staleUrl.toString(),{method:'GET'});
      const fresh=await feedCache.match(freshCacheKey);
      if(fresh){
        const response=new Response(fresh.body,{status:fresh.status,headers:new Headers(fresh.headers)});
        response.headers.set('X-Match-Signal-Cache','HIT');
        return response;
      }
      staleCached=await feedCache.match(staleCacheKey);
    }
  }catch(_){feedCache=null;freshCacheKey=null;staleCacheKey=null;staleCached=null;}
  const started=Date.now();
  const requests=[
    {path:'/api/ng/factsCenter/pcUpcomingEvents',marketId:STANDARD_MARKET_IDS},
    {path:'/api/ng/factsCenter/pcUpcomingEvents',marketId:'225'},
    {path:'/api/ng/factsCenter/wapConfigurableUpcomingEvents',marketId:null},
    {path:'/api/ng/factsCenter/wapConfigurableUpcomingEvents',marketId:'225'}
  ];
  const attempts=[];
  async function fetchCatalogue(request){
    const errors=[],diagnostics=[];
    for(const origin of [ORIGIN,'https://www.sportybet.com']){
      let diagnostic=null;
      try{
        const url=new URL(origin+request.path);
        const params={sportId:'sr:sport:2',pageSize:String(pageSize),pageNum:String(pageNum),todayGames:'false',timeline:String(timeline),_t:String(Date.now())};
        if(request.marketId)params.marketId=request.marketId;
        Object.entries(params).forEach(([k,v])=>url.searchParams.set(k,v));
        const r=await fetch(url.toString(),{
          headers:{'Accept':'application/json, text/plain, */*','Current-Country':'NG','Cache-Control':'no-cache','Pragma':'no-cache'},
          signal:AbortSignal.timeout(10000)
        });
        const body=await r.text();
        if(!r.ok)throw new Error('HTTP '+r.status+' '+body.slice(0,160));
        let payload;try{payload=JSON.parse(body)}catch(_){throw new Error('returned non-JSON data')}
        const tournaments=getTournaments(payload);
        const tournamentArrayPresent=Array.isArray(payload?.data?.tournaments);
        const flatEventArrayPresent=Array.isArray(payload?.data)||Array.isArray(payload?.data?.events)||Array.isArray(payload?.events);
        const data=payload?.data&&typeof payload.data==='object'&&!Array.isArray(payload.data)?payload.data:{};
        const rawTotal=data.totalNum??data.totalEvents??data.totalCount??payload?.totalNum??null;
        const parsedTotal=rawTotal===null?null:Number(rawTotal);
        const count=tournaments.reduce((n,t)=>n+(Array.isArray(t?.events)?t.events.length:0),0);
        diagnostic={
          endpoint:request.path,market_id:request.marketId||null,page_num:pageNum,page_size:pageSize,timeline_hours:timeline,
          source_origin:origin,http_status:r.status,biz_code:payload?.bizCode??null,
          top_level_keys:Object.keys(payload||{}).slice(0,12),data_keys:Object.keys(data).slice(0,12),
          upstream_total_events:Number.isFinite(parsedTotal)?parsedTotal:null,tournament_count:tournaments.length,event_count:count,
          response_shape:tournamentArrayPresent?(tournaments.length?'TOURNAMENTS_PRESENT':'TOURNAMENTS_ARRAY_EMPTY'):flatEventArrayPresent?'FLAT_EVENT_ARRAY_PRESENT':'TOURNAMENTS_FIELD_MISSING'
        };
        const emptyPaginationPage=request.path==='/api/ng/factsCenter/pcUpcomingEvents'&&pageNum>1&&payload?.bizCode===10000&&payload?.data&&typeof payload.data==='object'&&!Array.isArray(payload.data)&&Object.keys(payload.data).length===0;
        if(emptyPaginationPage)diagnostic.response_shape='PAGINATION_END_EMPTY_DATA';
        diagnostics.push(diagnostic);
        if(payload?.bizCode!==undefined&&payload.bizCode!==10000)throw new Error('bizCode '+payload.bizCode);
        if(payload?.ok===false)throw new Error(String(payload?.detail||payload?.error||'source rejected query'));
        if(!tournamentArrayPresent&&!flatEventArrayPresent&&!emptyPaginationPage)throw new Error('response omitted both data.tournaments and supported event arrays; metadata='+JSON.stringify(diagnostic));
        const usablePayload=emptyPaginationPage?{...payload,data:{tournaments:[]}}:payload;
        return {request,payload:usablePayload,error:null,event_count:count,source_origin:origin,diagnostics};
      }catch(error){
        const message=String(error?.message||error);
        if(!diagnostic)diagnostics.push({endpoint:request.path,market_id:request.marketId||null,page_num:pageNum,page_size:pageSize,timeline_hours:timeline,source_origin:origin,request_error:message});
        errors.push(origin+': '+message);
        // Do not repeat the identical market query against the direct host after
        // SportyBet has explicitly rejected it with a business code. The next
        // catalogue endpoint (especially WAP upcoming) is the meaningful fallback.
        if(/\\bbizCode\\s+\\d+/i.test(message))break;
      }
    }
    return {request,payload:null,error:errors.join(' || '),event_count:0,diagnostics};
  }

  try{
    // Sequential calls reduce upstream rate-limit errors while retaining exact market 225.
    attempts.push(await fetchCatalogue(requests[0]));
    attempts.push(await fetchCatalogue(requests[1]));
    const exactTotalsResponse = attempts.find(a => String(a.request?.marketId || '') === '225' && a.payload);
    function payloadHasOpenFullGameTotal(payload) {
      return getTournaments(payload).some(t => (Array.isArray(t?.events) ? t.events : []).some(event =>
        (Array.isArray(event?.markets) ? event.markets : []).some(market => {
          const status = String(market?.status == null ? '' : market.status).trim().toLowerCase();
          if (String(market?.id || '') !== '225' || (status !== '' && status !== '0' && status !== 'open' && status !== 'active')) return false;
          const outcomes = Array.isArray(market?.outcomes) ? market.outcomes : [];
          const over = outcomes.some(outcome => /\bover\b/i.test(String(outcome?.desc || outcome?.name || '')) && outcome?.isActive !== 0 && Number(outcome?.odds) > 1);
          const under = outcomes.some(outcome => /\bunder\b/i.test(String(outcome?.desc || outcome?.name || '')) && outcome?.isActive !== 0 && Number(outcome?.odds) > 1);
          return over && under;
        })
      ));
    }
    if (!attempts.some(a => a.payload) || !exactTotalsResponse || !payloadHasOpenFullGameTotal(exactTotalsResponse.payload)) {
      attempts.push(await fetchCatalogue(requests[2]));
    }
    // WAP may return the fixtures and winner market while omitting the full-game
    // total line. Fetch the exact market only as a last resort, sequentially.
    if (!attempts.some(a => a.payload && payloadHasOpenFullGameTotal(a.payload))) {
      attempts.push(await fetchCatalogue(requests[3]));
    }

    const eventMap=new Map();
    let skippedNoId=0,skippedNoStart=0,normalizedSourceEvents=0;
    for(const attempt of attempts){
      if(!attempt.payload)continue;
      for(const t of getTournaments(attempt.payload))for(const e of (Array.isArray(t?.events)?t.events:[])){
        normalizedSourceEvents++;
        const nestedTournament=e?.sport?.category?.tournament||e?.tournament||e?.competition||{};
        const eventTournamentId=String(t?.id||t?.tournamentId||t?.tournament_id||e?.tournamentId||e?.tournament_id||nestedTournament?.id||nestedTournament?.tournamentId||'');
        if(!allTournaments&&eventTournamentId!==NBA_TOURNAMENT_ID)continue;
        const id=readEventId(e);
        if(!id){skippedNoId++;continue;}
        const start=readEventStart(e);
        if(!Number.isFinite(start)){skippedNoStart++;continue;}
        const tournamentName=String(t?.name||t?.tournamentName||nestedTournament?.name||nestedTournament?.tournamentName||e?.tournamentName||e?.competitionName||'');
        const home=readTeamName(e?.homeTeamName,e?.homeTeam?.name,e?.home,e?.homeTeam,e?.hostTeamName,e?.homeName,e?.competitors?.find?.(x=>x?.homeAway==='home')?.team?.name,e?.competitors?.find?.(x=>x?.homeAway==='home')?.name);
        const away=readTeamName(e?.awayTeamName,e?.awayTeam?.name,e?.away,e?.awayTeam,e?.awayName,e?.competitors?.find?.(x=>x?.homeAway==='away')?.team?.name,e?.competitors?.find?.(x=>x?.homeAway==='away')?.name);
        if(!home||!away)continue;
        const existing=eventMap.get(id)||{
          event_id:id,home,away,start_time:new Date(start).toISOString(),tournament:tournamentName,tournament_id:eventTournamentId,
          status:String(e?.matchStatus??e?.status??e?.eventStatus??'Scheduled'),
          source:'SportyBet Nigeria',source_endpoints:[],fetched_at:new Date().toISOString(),markets:[]
        };
        const rawMarkets=Array.isArray(e?.markets)?e.markets:Array.isArray(e?.marketList)?e.marketList:Array.isArray(e?.eventMarkets)?e.eventMarkets:Array.isArray(e?.event?.markets)?e.event.markets:[];
        const marketMap=new Map((existing.markets||[]).map(m=>[String(m.id)+'|'+String(m.specifier||''),m]));
        for(const market of rawMarkets){
          const normalized=normMarket(market);
          if(!normalized.id)continue;
          marketMap.set(String(normalized.id)+'|'+String(normalized.specifier||''),normalized);
        }
        existing.markets=Array.from(marketMap.values());
        existing.tournament=existing.tournament||tournamentName;
        existing.tournament_id=existing.tournament_id||eventTournamentId;
        const endpoint=(attempt.source_origin||ORIGIN)+attempt.request.path+(attempt.request.marketId?'?marketId='+attempt.request.marketId:'');
        if(!existing.source_endpoints.includes(endpoint))existing.source_endpoints.push(endpoint);
        existing.fetched_at=new Date().toISOString();
        eventMap.set(id,existing);
      }
    }
    const events=Array.from(eventMap.values()).filter(e=>{
      const start=Date.parse(e.start_time);
      return Number.isFinite(start)&&start>Date.now()-12*60*60*1000;
    }).sort((a,b)=>Date.parse(a.start_time)-Date.parse(b.start_time));
    const totalMarketEvents=events.filter(e=>e.markets.some(m=>String(m.id)==='225')).length;
    const winnerMarketEvents=events.filter(e=>e.markets.some(m=>String(m.id)==='219')).length;
    const sourceErrors=attempts.filter(a=>a.error).map(a=>a.error);
    const hasValidEventList=attempts.some(a=>a.payload&&(
      Array.isArray(a.payload?.data?.tournaments)||Array.isArray(a.payload?.data)||Array.isArray(a.payload?.data?.events)||Array.isArray(a.payload?.events)
    ));
    if(!events.length&&!hasValidEventList){
      const attemptsSummary=attempts.map(a=>a.request.path+' marketId='+(a.request.marketId||'default')+': '+(a.error||('events='+a.event_count))).join('; ');
      throw new Error('SportyBet basketball feed returned no usable event-list response. '+attemptsSummary);
    }
    const responsePayload={
      ok:true,source:'SportyBet Nigeria',all_tournaments:allTournaments,
      source_origins:Array.from(new Set(attempts.filter(a=>a.payload).map(a=>a.source_origin))),
      market_contract:{winner_including_overtime:'219',handicap_including_overtime:'223',total_including_overtime:'225',team_total_points:['227','228']},
      fetched_at:new Date().toISOString(),elapsed_ms:Date.now()-started,event_count:events.length,
      normalized_source_event_count:normalizedSourceEvents,skipped_missing_event_id:skippedNoId,skipped_missing_kickoff:skippedNoStart,
      total_market_event_count:totalMarketEvents,winner_market_event_count:winnerMarketEvents,source_errors:sourceErrors,
      catalogue_page_has_more:attempts.some(attempt=>{
        if(!attempt.payload)return false;
        const diagnostic=(attempt.diagnostics||[]).find(item=>item.source_origin===attempt.source_origin);
        const total=Number(diagnostic?.upstream_total_events);
        return Number(attempt.event_count)>=pageSize||(Number.isFinite(total)&&total>pageNum*pageSize);
      }),
      source_diagnostics:attempts.flatMap(a=>a.diagnostics||[]),events
    };
    if(events.length===0&&sourceErrors.length&&staleCached){
      try{
        const stalePayload=await staleCached.clone().json();
        if(Array.isArray(stalePayload?.events)&&stalePayload.events.length){
          stalePayload.stale=true;
          stalePayload.quote_freshness='STALE_FALLBACK';
          stalePayload.stale_fallback_reason=sourceErrors.join('; ').slice(0,220);
          stalePayload.events=stalePayload.events.map(event=>({...event,feed_stale:true}));
          return new Response(JSON.stringify(stalePayload),{status:200,headers:{...headers(),'Cache-Control':'no-store','X-Match-Signal-Cache':'STALE_FALLBACK'}});
        }
      }catch(_){}
    }
    const response=new Response(JSON.stringify(responsePayload),{status:200,headers:headers()});
    response.headers.set('X-Match-Signal-Cache','MISS');
    if(feedCache&&freshCacheKey){
      try{
        const cachedHeaders=new Headers(headers());
        cachedHeaders.set('Cache-Control','public, max-age=15, s-maxage=15, stale-while-revalidate=20');
        cachedHeaders.set('X-Match-Signal-Cache','HIT');
        await feedCache.put(freshCacheKey,new Response(JSON.stringify(responsePayload),{status:200,headers:cachedHeaders}));
        if(events.length&&staleCacheKey){
          const staleHeaders=new Headers(headers());
          staleHeaders.set('Cache-Control','public, max-age=600');
          staleHeaders.set('X-Match-Signal-Cache','STALE');
          await feedCache.put(staleCacheKey,new Response(JSON.stringify(responsePayload),{status:200,headers:staleHeaders}));
        }
      }catch(_){}
    }
    return response;
  }catch(error){
    if(staleCached){
      try{
        const stalePayload=await staleCached.clone().json();
        if(Array.isArray(stalePayload?.events)&&stalePayload.events.length){
          stalePayload.stale=true;
          stalePayload.quote_freshness='STALE_FALLBACK';
          stalePayload.stale_fallback_reason=String(error?.message||error).slice(0,220);
          stalePayload.events=stalePayload.events.map(event=>({...event,feed_stale:true}));
          return new Response(JSON.stringify(stalePayload),{status:200,headers:{...headers(),'Cache-Control':'no-store','X-Match-Signal-Cache':'STALE_FALLBACK'}});
        }
      }catch(_){}
    }
    const errorPayload={ok:false,source:'SportyBet Nigeria',all_tournaments:allTournaments,error:String(error?.message||error),fetched_at:new Date().toISOString(),event_count:0,total_market_event_count:0,catalogue_page_has_more:false,source_diagnostics:attempts.flatMap(a=>a.diagnostics||[]),events:[]};
    const errorHeaders={...headers(),'Cache-Control':'public, max-age=10, s-maxage=10','X-Match-Signal-Cache':'ERROR'};
    const errorResponse=new Response(JSON.stringify(errorPayload),{status:200,headers:errorHeaders});
    // Also cool down completely failed source bursts when no positive snapshot exists.
    // This keeps repeated dashboard reloads from amplifying a SportyBet rate limit.
    if(feedCache&&freshCacheKey){
      try{
        await feedCache.put(freshCacheKey,new Response(JSON.stringify(errorPayload),{status:200,headers:new Headers(errorHeaders)}));
      }catch(_){}
    }
    return errorResponse;
  }
}
