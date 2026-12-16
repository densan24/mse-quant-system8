import { useEffect, useMemo, useState } from "react";
import { Link, NavLink, Route, Routes, useLocation } from "react-router-dom";
import { Activity, ArrowDownRight, ArrowUpRight, BarChart3, BriefcaseBusiness, ChevronRight, CircleHelp, Database, FileChartColumnIncreasing, Gauge, Landmark, LayoutDashboard, Menu, RefreshCw, Search, ShieldCheck, TrendingUp, X } from "lucide-react";
import { Bar, BarChart, CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { api, Quote, Summary } from "./api";

const nav = [
  { to: "/", label: "Overview", icon: LayoutDashboard },
  { to: "/market", label: "Market data", icon: BarChart3 },
  { to: "/securities", label: "Securities", icon: Landmark },
  { to: "/analytics", label: "Index analytics", icon: TrendingUp },
  { to: "/rankings", label: "Quantitative rankings", icon: FileChartColumnIncreasing },
  { to: "/portfolio-construction", label: "Portfolio construction", icon: BriefcaseBusiness },
  { to: "/order-blotter", label: "Order blotter", icon: Activity },
  { to: "/backtests", label: "Backtest analytics", icon: Gauge },
  { to: "/research", label: "Research readiness", icon: ShieldCheck },
  { to: "/data-health", label: "Data & model health", icon: Database },
  { to: "/exports", label: "Exports", icon: Search },
];
function useLoad<T>(path: string) {
  const [data, setData] = useState<T | null>(null); const [error, setError] = useState(""); const [loading, setLoading] = useState(true);
  const reload = () => { setLoading(true); setError(""); api<T>(path).then(setData).catch(e => setError(e.message)).finally(() => setLoading(false)); };
  useEffect(reload, [path]); return { data, error, loading, reload };
}
function money(v?: number | null) { return v == null ? "—" : v.toLocaleString("en-US", { maximumFractionDigits: 2 }); }
function num(v?: number | null) { return v == null ? "—" : v.toLocaleString("en-US", { maximumFractionDigits: 0 }); }
function Empty({ title, copy }: { title: string; copy: string }) { return <div className="empty"><div className="empty-mark"><Database size={20}/></div><b>{title}</b><p>{copy}</p></div>; }
function Loading() { return <div className="loading"><span/> Loading verified market data…</div>; }
function Stat({ label, value, note, icon: Icon }: any) { return <div className="stat"><div className="stat-top"><span>{label}</span><span className="stat-icon"><Icon size={16}/></span></div><strong>{value}</strong><small>{note}</small></div>; }
function Header({ title, sub }: { title: string; sub: string }) { return <div className="page-head"><div><div className="eyebrow">MALAWI STOCK EXCHANGE · RESEARCH TERMINAL</div><h1>{title}</h1><p>{sub}</p></div><div className="live-pill"><span/> Production data</div></div>; }

function Overview() {
  const { data, error, loading, reload } = useLoad<Summary>("/api/summary");
  const q = useLoad<{items: Quote[]}>("/api/quotes?limit=8");
  if (loading) return <Loading/>; if (error) return <Empty title="Market summary unavailable" copy={error}/>;
  const d = data!;
  return <><Header title="Market overview" sub="A grounded view of Malawi's listed equity market, built from verified exchange records."/>
    <div className="action-row"><span className="muted">Latest market date: <b>{d.latest || "No recorded session"}</b></span><button className="btn ghost" onClick={reload}><RefreshCw size={15}/> Refresh</button></div>
    <div className="stats-grid">
      <Stat label="Quote records" value={num(d.rows)} note="Stored daily observations" icon={Database}/>
      <Stat label="Trading sessions" value={num(d.sessions)} note={d.earliest && d.latest ? `${d.earliest} — ${d.latest}` : "No date range yet"} icon={Activity}/>
      <Stat label="Listed counters" value={num(d.counters)} note="Counters with stored prices" icon={Landmark}/>
      <Stat label="MASI" value={money(d.latest_index?.masi)} note={d.latest_index?.date || "No index observation"} icon={Gauge}/>
      <Stat label="Paper trading" value={`${d.paper_trading.days_recorded} / ${d.paper_trading.calendar_days}`} note={d.paper_trading.complete ? "Minimum window complete" : "Recorded / calendar days"} icon={BriefcaseBusiness}/>
    </div>
    <div className="two-col">
      <section className="panel"><div className="panel-head"><div><h2>Latest closing prices</h2><p>Most recent records available in the database</p></div><Link to="/market" className="text-link">All market data <ChevronRight size={15}/></Link></div>
        {q.loading ? <Loading/> : q.data?.items.length ? <QuoteTable rows={q.data.items}/> : <Empty title="No price observations yet" copy="The dashboard will display verified exchange data as soon as a session is ingested."/>}
      </section>
      <section className="panel"><div className="panel-head"><div><h2>Research readiness</h2><p>Model availability is separate from market-data availability</p></div><ShieldCheck size={18}/></div>
        <div className="readiness"><div className="readiness-ring">{d.sessions}<small>/ {d.model.minimum_sessions}</small></div><div><b>{d.model.ready ? "History threshold met" : "Historical coverage required"}</b><p>{d.model.ready ? "The minimum session count is available for model validation." : `Models remain gated until ${d.model.minimum_sessions} genuine sessions are loaded. Market data remains viewable.`}</p><Link to="/research" className="text-link">Research workspace <ChevronRight size={15}/></Link></div></div>
      </section>
    </div>
  </>;
}
function QuoteTable({ rows }: { rows: Quote[] }) { return <div className="table-wrap"><table><thead><tr><th>Date</th><th>Counter</th><th>Open</th><th>Close</th><th>Volume</th><th>Turnover (MWK)</th></tr></thead><tbody>{rows.map((r,i)=><tr key={r.trade_date+r.ticker+i}><td>{r.trade_date}</td><td><b>{r.ticker}</b></td><td>{money(r.open)}</td><td className="price">{money(r.close)}</td><td>{num(r.volume)}</td><td>{money(r.turnover_mwk)}</td></tr>)}</tbody></table></div>; }
function Market() {
  const [ticker,setTicker] = useState(""); const [page,setPage] = useState(0);
  const path = `/api/quotes?limit=50&offset=${page*50}${ticker ? `&ticker=${encodeURIComponent(ticker)}` : ""}`;
  const {data,error,loading} = useLoad<{items:Quote[];total:number}>(path);
  const sessionData=useLoad<{items:{date:string;counters:number;volume:number;turnover_mwk:number}[]}>("/api/sessions?year=2026&limit=300");
  const macroData=useLoad<{items:any[]}>("/api/macro");
  const seriesTicker=ticker || data?.items[0]?.ticker || "NBM";
  const series=useLoad<{items:{date:string;close:number;volume:number}[]}>("/api/series?ticker="+encodeURIComponent(seriesTicker)+"&limit=252");
  const seriesItems=series.data?.items || [];
  return <><Header title="Market data" sub="Daily equity prices, volumes and trading-session history recorded from official MSE reports."/>
    <div className="filters"><div className="search"><Search size={16}/><input value={ticker} onChange={e=>{setTicker(e.target.value.toUpperCase());setPage(0)}} placeholder="Filter by counter (e.g. NBM)"/></div><span>{data?.total ?? "—"} records</span></div>
    <section className="panel">{loading ? <Loading/> : error ? <Empty title="Unable to load market data" copy={error}/> : data?.items.length ? <><QuoteTable rows={data.items}/><div className="pager"><button className="btn ghost" disabled={page===0} onClick={()=>setPage(p=>p-1)}>Previous</button><span>Page {page+1}</span><button className="btn ghost" disabled={(page+1)*50>=data.total} onClick={()=>setPage(p=>p+1)}>Next</button></div></> : <Empty title="No matching records" copy="No observations match this filter. Try another counter or clear the filter."/>}</section>
    <section className="panel chart-panel"><div className="panel-head"><div><h2>{seriesTicker} historical price and volume</h2><p>Only stored observations are plotted; gaps are not interpolated.</p></div></div>
      {series.loading?<Loading/>:series.error?<Empty title="Series unavailable" copy={series.error}/>:seriesItems.length>1?<div className="chart-pair"><div><b>Closing price (MWK)</b><ResponsiveContainer width="100%" height={250}><LineChart data={seriesItems}><CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#e6e2d5"/><XAxis dataKey="date" tick={{fontSize:10}} minTickGap={35}/><YAxis tick={{fontSize:10}} domain={["auto","auto"]}/><Tooltip/><Line type="monotone" dataKey="close" stroke="#145b3b" strokeWidth={2.5} dot={false}/></LineChart></ResponsiveContainer></div><div><b>Daily volume</b><ResponsiveContainer width="100%" height={250}><BarChart data={seriesItems}><CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#e6e2d5"/><XAxis dataKey="date" tick={{fontSize:10}} minTickGap={35}/><YAxis tick={{fontSize:10}}/><Tooltip/><Bar dataKey="volume" fill="#78966d"/></BarChart></ResponsiveContainer></div></div>:<Empty title="More history needed for charts" copy="At least two genuine sessions for this counter are needed. No interpolated points are shown."/>}
    </section>
    <section className="panel"><div className="panel-head"><div><h2>2026 trading sessions</h2><p>Dates and counters from actual stored records, not inferred weekdays.</p></div><span>{sessionData.data?.items.length ?? "—"} sessions</span></div>
      {sessionData.loading?<Loading/>:sessionData.error?<Empty title="Session coverage unavailable" copy={sessionData.error}/>:sessionData.data?.items.length?<div className="table-wrap"><table><thead><tr><th>Trading date</th><th>Counters</th><th>Volume</th><th>Turnover (MWK)</th></tr></thead><tbody>{sessionData.data.items.map(x=><tr key={x.date}><td>{x.date}</td><td>{x.counters}</td><td>{num(x.volume)}</td><td>{money(x.turnover_mwk)}</td></tr>)}</tbody></table></div>:<Empty title="No 2026 sessions loaded" copy="The session list will populate as verified reports are imported."/>}
    </section>
    <section className="panel"><div className="panel-head"><div><h2>Macroeconomic indicators</h2><p>Only observations already stored from source records are shown.</p></div></div>{macroData.loading?<Loading/>:macroData.error?<Empty title="Macro data unavailable" copy={macroData.error}/>:macroData.data?.items.length?<GenericTable rows={macroData.data.items}/>:<Empty title="No macro observations stored" copy="No verified macroeconomic observations are currently loaded. No synthetic values are substituted."/>}</section>
  </>;
}
function Securities() {
 const {data,error,loading}=useLoad<{items:{ticker:string;date:string;close:number;volume:number;turnover_mwk:number}[]}>("/api/securities");
 return <><Header title="Securities" sub="Listed counters with their latest stored market observations."/><section className="panel">{loading?<Loading/>:error?<Empty title="Securities unavailable" copy={error}/>:data?.items.length?<div className="security-grid">{data.items.map(x=><div className="security" key={x.ticker}><div className="ticker">{x.ticker}</div><strong>{money(x.close)}</strong><small>MWK · {x.date}</small><div className="security-foot"><span>Volume</span><b>{num(x.volume)}</b></div></div>)}</div>:<Empty title="No securities loaded" copy="Securities will appear after the first verified market session."/>}</section></>;
}
function Analytics() {
 const {data,error,loading}=useLoad<{items:{date:string;masi:number;dsi:number;fsi:number}[]}>("/api/indices?limit=252");
 return <><Header title="Market analytics" sub="Index history and market breadth based on recorded MSE observations."/><section className="panel"><div className="panel-head"><div><h2>MASI history</h2><p>Malawi All Share Index · reported values only</p></div></div>{loading?<Loading/>:error?<Empty title="Analytics unavailable" copy={error}/>:data?.items.length?<div className="chart"><ResponsiveContainer width="100%" height={320}><LineChart data={data.items}><CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#e6e2d5"/><XAxis dataKey="date" tick={{fontSize:11,fill:"#697264"}} minTickGap={35}/><YAxis tick={{fontSize:11,fill:"#697264"}} domain={["auto","auto"]}/><Tooltip/><Line type="monotone" dataKey="masi" stroke="#145b3b" strokeWidth={2.5} dot={false} connectNulls={false}/></LineChart></ResponsiveContainer></div>:<Empty title="Index history not available" copy="No index observations are stored yet. The chart will appear when official reports provide index values."/>}</section></>;
}
function Portfolio() {
 const {data,error,loading}=useLoad<{items:string[];note:string}>("/api/portfolio");
 return <><Header title="Portfolio workspace" sub="Portfolio holdings and research outputs are shown only when saved in the system."/><section className="panel">{loading?<Loading/>:error?<Empty title="Portfolio unavailable" copy={error}/>:data?.items.length?<div>{data.items.map(x=><div className="list-row" key={x}><BriefcaseBusiness size={18}/><b>{x}</b></div>)}</div>:<Empty title="No saved portfolios yet" copy="There are no saved portfolio holdings in the production database. No sample portfolio is substituted."/>}</section></>;
}
function Research() {
 const {data,error,loading}=useLoad<Summary>("/api/summary");
 return <><Header title="Quant research" sub="Model readiness, evidence requirements and research status."/><section className="panel">{loading?<Loading/>:error?<Empty title="Research status unavailable" copy={error}/>:<><div className="research-banner"><div className="stat-icon"><ShieldCheck/></div><div><b>{data?.model.ready?"Training history threshold met":"Model training is gated"}</b><p>{data?.sessions ?? 0} genuine sessions recorded; {data?.model.minimum_sessions ?? 252} required before training and validation.</p></div></div><p className="muted">The system will not generate predictions from fabricated, forward-filled or insufficient market history. Historical prices and volumes remain accessible independently.</p></>}</section></>;
}
function Health() {
 const {data,error,loading}=useLoad<{items:{source:string;url:string;fetched_at:string;status:string;rows:number;message:string}[]}>("/api/ingestion?limit=100");
 const backfill=useLoad<any>("/api/backfill-status?year=2026");
 const diagnostics=useLoad<any>("/api/health-details");
 const schedule=useLoad<any>("/api/schedule");
 return <><Header title="Data & model health" sub="Database integrity, model diagnostics, historical coverage and source retrieval outcomes."/>
 <section className="panel schedule-panel"><div className="panel-head"><div><h2>Daily retrieval schedule</h2><p>Post-close MSE source retrieval, Malawi local time.</p></div><span className={`status ${schedule.data?.enabled?"ok":"failed"}`}>{schedule.data?.enabled?"enabled":"not active"}</span></div><div className="schedule-meta"><b>{schedule.data?.schedule || "Checking schedule…"}</b><span>{schedule.data?.timezone || "Africa/Blantyre"}</span><small>Next run: {schedule.data?.next_run || "Not scheduled"}</small></div></section>
 <section className="panel backfill-panel"><div className="panel-head"><div><h2>2026 historical import</h2><p>Official daily reports, validated against their published trading dates.</p></div><span className={`status ${backfill.data?.status==="complete"?"ok":backfill.data?.status==="running"?"partial":"failed"}`}>{backfill.data?.status || "checking"}</span></div>
 {backfill.loading?<Loading/>:<><div className="backfill-stats"><div><b>{backfill.data?.candidate_sessions ?? 0}</b><small>Candidate reports</small></div><div><b>{backfill.data?.processed_sessions ?? 0}</b><small>Processed</small></div><div><b>{backfill.data?.written_count ?? backfill.data?.written_sessions?.length ?? 0}</b><small>Imported sessions</small></div><div><b>{backfill.data?.failed_count ?? backfill.data?.failed_sessions?.length ?? 0}</b><small>Failed reports</small></div></div><p className="muted">{backfill.data?.updated_at ? `Last progress update: ${backfill.data.updated_at}` : "Historical import has not started on this database."}</p></>}</section>
 <section className="panel"><div className="panel-head"><div><h2>System diagnostics</h2><p>Live database, freshness, source registry and model status.</p></div></div>{diagnostics.loading?<Loading/>:diagnostics.error?<Empty title="Diagnostics unavailable" copy={diagnostics.error}/>:<div className="diagnostic-grid">{Object.entries(diagnostics.data||{}).filter(([k])=>k!=="retrieval").map(([key,value])=><div className="diagnostic" key={key}><b>{key.replace(/_/g," ")}</b><pre>{JSON.stringify(value,null,2)}</pre></div>)}</div>}</section>
 <section className="panel"><div className="panel-head"><div><h2>Retrieval audit</h2><p>Source timestamps and validation outcomes</p></div></div>{loading?<Loading/>:error?<Empty title="Ingestion history unavailable" copy={error}/>:data?.items.length?<div className="table-wrap"><table><thead><tr><th>Source</th><th>Fetched</th><th>Status</th><th>Rows</th><th>Details</th></tr></thead><tbody>{data.items.map((x,i)=><tr key={x.source+x.fetched_at+i}><td><b>{x.source}</b></td><td>{x.fetched_at}</td><td><span className={`status ${x.status}`}>{x.status}</span></td><td>{x.rows}</td><td className="message">{x.message}</td></tr>)}</tbody></table></div>:<Empty title="No retrieval history" copy="Retrieval attempts will be listed here with timestamps and source provenance."/>}</section></>;
}

function GenericTable({rows}: {rows:any[]}) {
 if(!rows.length) return <Empty title="No stored results" copy="There are no records available for this view yet."/>;
 const columns=Object.keys(rows[0]);
 return <div className="table-wrap"><table><thead><tr>{columns.map(k=><th key={k}>{k.replace(/_/g," ")}</th>)}</tr></thead><tbody>{rows.map((row,i)=><tr key={i}>{columns.map(k=><td key={k}>{row[k] == null ? "—" : typeof row[k] === "object" ? JSON.stringify(row[k]) : String(row[k])}</td>)}</tr>)}</tbody></table></div>;
}
function Rankings() {
 const {data,error,loading}=useLoad<{items:any[]}>("/api/rankings");
 return <><Header title="Quantitative rankings" sub="Latest stored model-generated expected excess-return ranking. No ranking is invented when predictions are absent."/><section className="panel">{loading?<Loading/>:error?<Empty title="Rankings unavailable" copy={error}/>:data?.items.length?<GenericTable rows={data.items}/>:<Empty title="No model rankings stored" copy="Rankings appear after genuine market history reaches the training threshold and a validated model run has been stored."/>}</section></>;
}
function PortfolioConstruction() {
 const cfg=useLoad<any>("/api/portfolio/config");
 const [profile,setProfile]=useState("moderate"),[capital,setCapital]=useState("5000000"),[cash,setCash]=useState("5000000"),[adv,setAdv]=useState("0.20"),[alpha,setAlpha]=useState("0.02"),[holdings,setHoldings]=useState("{}");
 const [brokerage,setBrokerage]=useState(""),[mseLevy,setMseLevy]=useState(""),[stampDuty,setStampDuty]=useState(""),[otherFees,setOtherFees]=useState("0"),[feeSource,setFeeSource]=useState(""),[feeDate,setFeeDate]=useState(""),[feeConfirmed,setFeeConfirmed]=useState(false);
 const [result,setResult]=useState<any>(null),[error,setError]=useState(""),[busy,setBusy]=useState(false);
 const customCostsReady=[brokerage,mseLevy,stampDuty,otherFees].every(v=>v.trim()!=="" && Number.isFinite(Number(v)) && Number(v)>=0) && feeSource.trim().length>=8 && !!feeDate && feeConfirmed;
 const useSavedCosts=!!cfg.data?.costs?.available;
 async function construct() {
  setBusy(true);setError("");setResult(null);
  try {
   const parsed=JSON.parse(holdings || "{}");
   const cost_schedule=useSavedCosts?undefined:{brokerage_rate:Number(brokerage)/100,mse_levy_rate:Number(mseLevy)/100,stamp_duty_rate:Number(stampDuty)/100,other_rate:Number(otherFees)/100,source:feeSource.trim(),effective_date:feeDate,user_confirmed:feeConfirmed};
   const response=await fetch("/api/portfolio/construct",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({profile,capital_mwk:Number(capital),cash_mwk:Number(cash),adv_fraction:Number(adv),alpha_scale:Number(alpha),holdings:parsed,cost_schedule})});
   const body=await response.json(); if(!response.ok) throw new Error(body.detail || "Portfolio construction failed"); setResult(body);
  } catch(e) { setError(e instanceof Error ? e.message : "Invalid input"); } finally { setBusy(false); }
 }
 return <><Header title="Portfolio construction" sub="Risk-aware allocation using stored predictions, genuine market panels and disclosed transaction-cost assumptions."/>
 <section className="panel"><div className="panel-head"><div><h2>Construction parameters</h2><p>Uses stored predictions and genuine market panels. Supply your broker fee schedule when no saved schedule is configured.</p></div></div>
 {cfg.loading?<Loading/>:cfg.error?<Empty title="Portfolio configuration unavailable" copy={cfg.error}/>:<><div className="form-grid">
 <label>Risk profile<select value={profile} onChange={e=>setProfile(e.target.value)}>{Object.keys(cfg.data?.profiles||{}).map(k=><option key={k} value={k}>{k}</option>)}</select></label>
 <label>Investable capital (MWK)<input type="number" min="500000" max="500000000" step="100000" value={capital} onChange={e=>setCapital(e.target.value)}/></label>
 <label>Cash on hand (MWK)<input type="number" min="0" value={cash} onChange={e=>setCash(e.target.value)}/></label>
 <label>Max ADV per position<input type="number" min="0.05" max="0.5" step="0.01" value={adv} onChange={e=>setAdv(e.target.value)}/></label>
 <label>Alpha scale<input type="number" min="0.001" max="0.2" step="0.001" value={alpha} onChange={e=>setAlpha(e.target.value)}/></label>
 <label className="span-two">Existing holdings JSON (ticker: shares)<textarea value={holdings} onChange={e=>setHoldings(e.target.value)} rows={2}/></label>
 </div>
 {!useSavedCosts?<><div className="notice warning">No saved transaction-cost schedule is configured. Enter the rates exactly as published by your broker / MSE notices. Enter percentages (for example, 1.25 means 1.25%). These values will be treated as user-supplied and will not be labelled independently verified.</div><div className="form-grid cost-grid">
 <label>Brokerage (%)<input type="number" min="0" max="100" step="0.001" value={brokerage} onChange={e=>setBrokerage(e.target.value)} placeholder="From broker schedule"/></label>
 <label>MSE levy (%)<input type="number" min="0" max="100" step="0.001" value={mseLevy} onChange={e=>setMseLevy(e.target.value)} placeholder="From official notice"/></label>
 <label>Stamp duty (%)<input type="number" min="0" max="100" step="0.001" value={stampDuty} onChange={e=>setStampDuty(e.target.value)} placeholder="From official notice"/></label>
 <label>Other charges (%)<input type="number" min="0" max="100" step="0.001" value={otherFees} onChange={e=>setOtherFees(e.target.value)}/></label>
 <label>Fee schedule source<input value={feeSource} onChange={e=>setFeeSource(e.target.value)} placeholder="Broker name + document / notice reference"/></label>
 <label>Effective date<input type="date" value={feeDate} onChange={e=>setFeeDate(e.target.value)}/></label>
 <label className="span-two"><span><input type="checkbox" checked={feeConfirmed} onChange={e=>setFeeConfirmed(e.target.checked)}/> I have checked these rates against the cited schedule and confirm they apply to my account / intended trades.</span></label>
 </div></>:<div className="notice">Configured transaction-cost schedule loaded. Source: {cfg.data?.costs?.schedule?.source || "configuration"}.</div>}
 <button className="btn primary" onClick={construct} disabled={busy || (!useSavedCosts && !customCostsReady)}>{busy?"Constructing…":"Construct portfolio"}</button>
 {error&&<div className="notice warning">{error}</div>}
 {result&&<div className="result-block"><div className="stats-grid compact"><Stat label="T-Bill target weight" value={`${(result.tbill_cash_weight*100).toFixed(1)}%`} note="Cash allocation" icon={Gauge}/><Stat label="Residual cash" value={money(result.residual_cash_mwk)} note="MWK" icon={Database}/><Stat label="Estimated costs" value={money(result.estimated_costs_mwk)} note="MWK" icon={Activity}/></div><h3>Target allocation</h3><GenericTable rows={result.allocation}/><h3>Order blotter</h3><GenericTable rows={result.orders}/>{result.warnings?.length>0&&<div className="notice warning">{result.warnings.join(" · ")}</div>}</div>}
 </>}
 </section></>;
}
function OrderBlotter() {
 const {data,error,loading}=useLoad<{item:any}>("/api/portfolio/latest");
 return <><Header title="Order blotter" sub="Latest generated order instructions. These are research outputs only and are not submitted to a broker."/><section className="panel">{loading?<Loading/>:error?<Empty title="Blotter unavailable" copy={error}/>:data?.item?<><div className="action-row"><span className="muted">Constructed {data.item.as_of} · {data.item.profile} · MWK {money(data.item.capital_mwk)}</span><a className="text-link" href="/api/export/quotes">Download market data</a></div><GenericTable rows={data.item.orders||[]}/><div className="stats-grid compact"><Stat label="Residual cash" value={money(data.item.residual_cash_mwk)} note="MWK" icon={Database}/><Stat label="T-Bill target" value={money(data.item.tbill_target_mwk)} note="MWK" icon={Gauge}/><Stat label="Estimated costs" value={money(data.item.estimated_costs_mwk)} note="MWK" icon={Activity}/></div></>:<Empty title="No order blotter generated" copy="Construct a portfolio first. The blotter will then be stored and displayed here."/>}</section></>;
}
function Backtests() {
 const {data,error,loading}=useLoad<{items:any[]}>("/api/backtests");
 return <><Header title="Backtest analytics" sub="Stored historical strategy evaluations. Only real stored runs are displayed."/><section className="panel">{loading?<Loading/>:error?<Empty title="Backtest results unavailable" copy={error}/>:data?.items.length?<GenericTable rows={data.items}/>:<Empty title="No backtests recorded" copy="No real-data backtest has been stored yet. Backtest metrics will appear here after an evaluation run."/>}</section></>;
}
function Exports() {
 return <><Header title="Exports" sub="Download datasets currently stored in the production database."/><div className="export-grid">{[{name:"Daily quotes",url:"/api/export/quotes",note:"All stored daily counter observations."},{name:"Model rankings",url:"/api/export/rankings",note:"Stored model predictions and risk ranks."},{name:"Backtest results",url:"/api/export/backtests",note:"Stored historical evaluation results."}].map(x=><div className="panel export-card" key={x.url}><div className="stat-icon"><Database size={17}/></div><h2>{x.name}</h2><p>{x.note}</p><div className="export-actions"><a className="btn" href={x.url+"?format=csv"}>Download CSV</a><a className="btn ghost" href={x.url+"?format=pdf"}>Download PDF</a></div></div>)}</div></>;
}

function Shell() {
 const [open,setOpen]=useState(false); const loc=useLocation(); useEffect(()=>setOpen(false),[loc.pathname]);
 return <div className="shell"><aside className={open?"sidebar open":"sidebar"}><Link to="/" className="brand"><div className="brand-mark">M</div><div><b>MSE QUANT</b><small>MARKET INTELLIGENCE</small></div></Link><div className="nav-label">WORKSPACE</div><nav>{nav.map(n=><NavLink end={n.to==="/"} key={n.to} to={n.to} className={({isActive})=>isActive?"nav-item active":"nav-item"}><n.icon size={17}/><span>{n.label}</span><ChevronRight className="nav-chevron" size={14}/></NavLink>)}</nav><div className="side-bottom"><div className="side-status"><span/> API workspace</div><small>Market data sourced from official MSE publications.</small></div></aside><main className="main"><header className="mobile-head"><button onClick={()=>setOpen(!open)}>{open?<X/>:<Menu/>}</button><b>MSE QUANT</b><span className="live-pill"><span/> Live</span></header><div className="content"><Routes><Route path="/" element={<Overview/>}/><Route path="/market" element={<Market/>}/><Route path="/securities" element={<Securities/>}/><Route path="/analytics" element={<Analytics/>}/><Route path="/rankings" element={<Rankings/>}/><Route path="/portfolio" element={<Portfolio/>}/><Route path="/portfolio-construction" element={<PortfolioConstruction/>}/><Route path="/order-blotter" element={<OrderBlotter/>}/><Route path="/backtests" element={<Backtests/>}/><Route path="/research" element={<Research/>}/><Route path="/data-health" element={<Health/>}/><Route path="/exports" element={<Exports/>}/><Route path="*" element={<Overview/>}/></Routes><footer>© {new Date().getFullYear()} MSE Quant <span>Research and decision support · Not investment advice</span></footer></div></main></div>;
}
export default function App(){return <Shell/>;}
