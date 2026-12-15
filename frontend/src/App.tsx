import { useEffect, useMemo, useState } from "react";
import { Link, NavLink, Route, Routes, useLocation } from "react-router-dom";
import { Activity, ArrowDownRight, ArrowUpRight, BarChart3, BriefcaseBusiness, ChevronRight, CircleHelp, Database, FileChartColumnIncreasing, Gauge, Landmark, LayoutDashboard, Menu, RefreshCw, Search, ShieldCheck, TrendingUp, X } from "lucide-react";
import { CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { api, Quote, Summary } from "./api";

const nav = [
  { to: "/", label: "Overview", icon: LayoutDashboard },
  { to: "/market", label: "Market data", icon: BarChart3 },
  { to: "/securities", label: "Securities", icon: Landmark },
  { to: "/analytics", label: "Analytics", icon: TrendingUp },
  { to: "/portfolio", label: "Portfolio", icon: BriefcaseBusiness },
  { to: "/research", label: "Research", icon: FileChartColumnIncreasing },
  { to: "/data-health", label: "Data health", icon: Database },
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
  return <><Header title="Market data" sub="Daily equity prices and traded volumes recorded from official MSE reports."/>
    <div className="filters"><div className="search"><Search size={16}/><input value={ticker} onChange={e=>{setTicker(e.target.value.toUpperCase());setPage(0)}} placeholder="Filter by counter (e.g. NBM)"/></div><span>{data?.total ?? "—"} records</span></div>
    <section className="panel">{loading ? <Loading/> : error ? <Empty title="Unable to load market data" copy={error}/> : data?.items.length ? <><QuoteTable rows={data.items}/><div className="pager"><button className="btn ghost" disabled={page===0} onClick={()=>setPage(p=>p-1)}>Previous</button><span>Page {page+1}</span><button className="btn ghost" disabled={(page+1)*50>=data.total} onClick={()=>setPage(p=>p+1)}>Next</button></div></> : <Empty title="No matching records" copy="No observations match this filter. Try another counter or clear the filter."/>}</section>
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
 return <><Header title="Data health" sub="Source retrieval history, historical coverage and ingestion outcomes."/>
 <section className="panel backfill-panel"><div className="panel-head"><div><h2>2026 historical import</h2><p>Official daily reports, validated against their published trading dates.</p></div><span className={`status ${backfill.data?.status==="complete"?"ok":backfill.data?.status==="running"?"partial":"failed"}`}>{backfill.data?.status || "checking"}</span></div>
 {backfill.loading?<Loading/>:<><div className="backfill-stats"><div><b>{backfill.data?.candidate_sessions ?? 0}</b><small>Candidate reports</small></div><div><b>{backfill.data?.processed_sessions ?? 0}</b><small>Processed</small></div><div><b>{backfill.data?.written_count ?? backfill.data?.written_sessions?.length ?? 0}</b><small>Imported sessions</small></div><div><b>{backfill.data?.failed_count ?? backfill.data?.failed_sessions?.length ?? 0}</b><small>Failed reports</small></div></div><p className="muted">{backfill.data?.updated_at ? `Last progress update: ${backfill.data.updated_at}` : "Historical import has not started on this database."}</p></>}</section>
 <section className="panel"><div className="panel-head"><div><h2>Retrieval audit</h2><p>Source timestamps and validation outcomes</p></div></div>{loading?<Loading/>:error?<Empty title="Ingestion history unavailable" copy={error}/>:data?.items.length?<div className="table-wrap"><table><thead><tr><th>Source</th><th>Fetched</th><th>Status</th><th>Rows</th><th>Details</th></tr></thead><tbody>{data.items.map((x,i)=><tr key={x.source+x.fetched_at+i}><td><b>{x.source}</b></td><td>{x.fetched_at}</td><td><span className={`status ${x.status}`}>{x.status}</span></td><td>{x.rows}</td><td className="message">{x.message}</td></tr>)}</tbody></table></div>:<Empty title="No retrieval history" copy="Retrieval attempts will be listed here with timestamps and source provenance."/>}</section></>;
}
function Shell() {
 const [open,setOpen]=useState(false); const loc=useLocation(); useEffect(()=>setOpen(false),[loc.pathname]);
 return <div className="shell"><aside className={open?"sidebar open":"sidebar"}><Link to="/" className="brand"><div className="brand-mark">M</div><div><b>MSE QUANT</b><small>MARKET INTELLIGENCE</small></div></Link><div className="nav-label">WORKSPACE</div><nav>{nav.map(n=><NavLink end={n.to==="/"} key={n.to} to={n.to} className={({isActive})=>isActive?"nav-item active":"nav-item"}><n.icon size={17}/><span>{n.label}</span><ChevronRight className="nav-chevron" size={14}/></NavLink>)}</nav><div className="side-bottom"><div className="side-status"><span/> API workspace</div><small>Market data sourced from official MSE publications.</small></div></aside><main className="main"><header className="mobile-head"><button onClick={()=>setOpen(!open)}>{open?<X/>:<Menu/>}</button><b>MSE QUANT</b><span className="live-pill"><span/> Live</span></header><div className="content"><Routes><Route path="/" element={<Overview/>}/><Route path="/market" element={<Market/>}/><Route path="/securities" element={<Securities/>}/><Route path="/analytics" element={<Analytics/>}/><Route path="/portfolio" element={<Portfolio/>}/><Route path="/research" element={<Research/>}/><Route path="/data-health" element={<Health/>}/><Route path="*" element={<Overview/>}/></Routes><footer>© {new Date().getFullYear()} MSE Quant <span>Research and decision support · Not investment advice</span></footer></div></main></div>;
}
export default function App(){return <Shell/>;}
