import React,{useState,useEffect} from "react"
import {createRoot} from "react-dom/client"
import "./style.css"

const ROOT="/api/v1/agent/sessions"
const key="harbor-local-session"
const params=new URLSearchParams(location.search)
const source={poster:"站点海报",store:"门店推荐",direct:"直接访问"}
const value=params.get("source_channel")
const channel=Object.hasOwn(source,value)?value:"direct"
const version="demo-v1"
const categories=["称呼","出生年月","意向区域","工作类型","车辆","到岗时间","配送经验"]
const today=()=>new Date().toISOString()
const safeRestore=()=>{
  try {return JSON.parse(sessionStorage.getItem(key)) || null} catch {return null}
}

async function api(session,part="",method="GET",body,id) {
  const headers={"Content-Type":"application/json"}
  if(session) headers.Authorization="Bearer "+session.token
  if(id) headers["Idempotency-Key"]=id
  const res=await fetch(ROOT+(session?"/"+session.id:"")+part,{
    method,headers,body:body?JSON.stringify(body):undefined,cache:"no-store"
  })
  if(res.status===204) return null
  const result=await res.json()
  if(!res.ok) throw new Error(result.code)
  return result
}

function Badge() {
  return <svg className="brand" viewBox="0 0 40 40" aria-hidden="true">
    <rect width="40" height="40" rx="12" fill="#164632"/>
    <path d="M6 23h27l-6 8H13zM20 6v14H9zm3 4v10h8z" fill="#d5ff7c"/>
  </svg>
}

function Pier(){
  return <svg viewBox="0 0 340 94" className="pier" aria-hidden="true">
    <circle cx="249" cy="49" r="38" fill="#d1f378"/>
    <path fill="#e5eacf" d="M3 64h34V41h26v20h26V33h35v32h25v-8h24v9h24v-8h32v14h23V47h27v24h20V59h31v24H3z"/>
    <g fill="none" stroke="#1e543e" strokeWidth="2.4" strokeLinejoin="round" strokeLinecap="round">
      <path d="M2 77h335M64 77V16h7l21 14h40M56 30h40m14 0v18M70 18v59m-6-16 6-10-6-10 6-9M22 77V56h23v21m72 0V63h27v14M285 77V37h30v40M300 66V53m-109 0-8-18h-19m39 0h15"/>
      <circle cx="174" cy="61" r="16"/><circle cx="224" cy="61" r="16"/>
      <path d="m174 61 12-18h29l-21 18h-20m20 0-9-18m29-8 10 26m-99-42 7-3 5 3m10-7 7-4 5 4"/>
    </g>
    <path d="M152 26h25v19h-25z" fill="#fab780" stroke="#1e543e" strokeWidth="2"/>
    <path d="M3 84h88m22 0h94m13 0h77m-268 6h51m197 0h57" stroke="#93ac8f" strokeWidth="2.3" strokeLinecap="round"/>
  </svg>
}

function App(){
  const [agree,setAgree]=useState(false)
  const [session,setSession]=useState(safeRestore)
  const [view,setView]=useState(null)
  const [human,setHuman]=useState(false)
  const [busy,lock]=useState(false)
  const [large,enlarge]=useState(false)
  const [message,setMessage]=useState("")
  const [details,show]=useState(false)
  function forget(){
    sessionStorage.removeItem(key)
    setView(null);setSession(null);show(false);setAgree(false);setHuman(false)
  }
  async function attempt(work){
    setMessage("");lock(true)
    try {await work()} catch(e){
      if(e.message==="GONE"){forget();setMessage("会话已结束，请重新开始。")}
      else setMessage("请求尚未确认。请检查网络，恢复后再试。")
    } finally {lock(false)}
  }
  useEffect(()=>{
    const sync=()=>{if(session)attempt(async()=>setView(await api(session)))}
    if(session&&!view) sync()
    window.addEventListener("online",sync)
    return ()=>window.removeEventListener("online",sync)
  },[session])
  useEffect(()=>{ window.scrollTo(0,0) },[view?.appointment, view?.progress.done, session])
  async function start(){
    if(!agree)return
    const first=await api(null,"","POST",{consent:true, consent_version:version,
      consent_at:today(),source_channel:channel})
    const s={id:first.session_id,token:first.token}
    sessionStorage.setItem(key,JSON.stringify(s))
    setSession(s);setView(first.view)
  }
  async function send(text){
    const next=await api(session,"/messages","POST",{text},crypto.randomUUID())
    setView(next);show(false)
  }
  async function remove(){
    await api(session,"","DELETE")
    forget()
    setMessage("演示记录已删除，当前会话已清空。")
  }
  async function download(){
    const copy=await api(session,"/copy")
    const link=document.createElement("a")
    link.href=URL.createObjectURL(new Blob([JSON.stringify(copy,null,2)],{type:"application/json"}))
    link.download="harbor-copy.json";link.click()
    setTimeout(()=>URL.revokeObjectURL(link.href),1200)
  }
  const handle=()=>session?attempt(()=>send("转人工")):setHuman(!human)
  const n=view?.progress.done||0
  const booking=view?.appointment
  const end=view?.actions.some(t=>t==="handoff"||t==="end_minor")
  return <div className={"page"+(large?" large":"")}>
    <header>
      <div className="title"><Badge/>舟达 <span>报名演示</span>
        <button className="scale" aria-pressed={large} onClick={()=>enlarge(!large)}>{large?"标准字号":"大字 150%"}</button>
      </div>
      <div className="label"><i/>本服务由 AI 提供 · 可随时转人工</div>
    </header>
    <main>
      {message&&<div role="alert">{message}</div>}
      {!session&& !human&&<>
        <small>{source[channel]}　/　体验流程</small>
        <h1>先了解，再报名</h1>
        <Pier/>
        <div className="panel">
          <h2>填写哪些信息？</h2>
          <p>从示例中选择称呼、出生年月、区域、工作类型、车辆、到岗时间和配送经验。无需证件、银行卡或照片。</p>
          <h2>用途和保存期限</h2>
          <p>只演示匹配站点与预约，记录保留 15 分钟。你可以查看、重新填写、下载副本或撤回并删除。</p>
          <label><input type="checkbox" checked={agree} onChange={e=>setAgree(e.target.checked)}/>我同意使用模拟资料体验报名</label>
        </div>
        <button className="go" disabled={!agree||busy} onClick={()=>attempt(start)}>开始报名 <span>→</span></button>
        <button className="link" onClick={handle} disabled={busy}>暂不同意，咨询人工</button>
      </>}
      {human&& !session&&<div className="panel">
        <h2>人工咨询入口</h2><p>你没有提交资料。正式接入后，这里可以致电站点。演示不拨打电话。</p>
        <button onClick={handle}>返回</button>
      </div>}
      {session&& !view&&<button onClick={()=>attempt(async()=>setView(await api(session)))}>恢复本次报名</button>}
      {session&&view&&<>
        <div className="progress"><b>{end?"本次会话":booking?"预约结果":"报名进度"}</b>
          <strong>{n} / 7</strong></div>
        <div className="bars" aria-hidden="true">{categories.map((c,i)=><i className={n>i?"filled":""} key={i}/>)}</div>
        <div aria-live="polite">
          <div className="issue"><Badge/><h1>{view.reply}</h1></div>
          {view.citation&&<div className="cite">依据　{view.citation.document} · {view.citation.version}</div>}
          {booking&&<div className="ticket"><small>2030 年 1 月 2 日</small>
            <h2>{booking}</h2><p>请提前 10 分钟抵达，向接待台出示本页。</p>
          </div>}
        </div>
        {n===7&&!booking&&!end&&<div className="station"><b>北港站</b><span>1.2 km　·　5 个名额</span></div>}
        <div className="options">{view.quick_replies.map(s=>
          <button key={s} disabled={busy} onClick={()=>attempt(()=>send(s))}>{s}</button>
        )}</div>
        {!!n&&<details open={details} onToggle={e=>show(e.currentTarget.open)}>
          <summary>已填写 {n} 项　·　查看与管理</summary>
          {view.booking_ref&&<p>预约编号　{view.booking_ref}</p>}
          <ul>{view.display.map(x=><li key={x}>{x}</li>)}</ul>
          <button disabled={busy} onClick={()=>attempt(download)}>下载信息副本</button>
          <button disabled={busy} onClick={()=>attempt(remove)}>清空本次记录，重新填写</button>
        </details>}
        <div className="tools">
          {!end&&<button className="link" disabled={busy} onClick={handle}>转人工</button>}
          <button className="link" disabled={busy} onClick={()=>attempt(remove)}>撤回并删除</button>
        </div>
      </>}
      <footer>仅使用模拟资料 · 不提交真实申请</footer>
    </main>
  </div>
}
createRoot(document.getElementById("root")).render(<App/>)
