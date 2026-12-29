"use strict";
const $ = (selector) => document.querySelector(selector);
const PREVIEW = (()=>{const element=document.getElementById("recorded-preview");return element?JSON.parse(element.textContent):null;})();
const previewURLs = new Map();
function previewURL(key,type){
  if(!PREVIEW||!PREVIEW.assets[key])return "#";
  if(!previewURLs.has(key)){
    const bytes=Uint8Array.from(atob(PREVIEW.assets[key]),c=>c.charCodeAt(0));
    previewURLs.set(key,URL.createObjectURL(new Blob([bytes],{type})));
  }
  return previewURLs.get(key);
}
function pdfHref(caseId,docId){
  return PREVIEW?previewURL("pdf/"+caseId+"/"+docId,"application/pdf"):"/api/pdf/"+encodeURIComponent(caseId)+"/"+encodeURIComponent(docId);
}
const state = {data:null, tab:"run", mode:"run", chosen:new Set(["baseline"]), cases:new Set(),
               label:"", limit:500, busy:false, result:null, id:null, query:"", failureOnly:true,
               baseline:"", candidate:"", budget:"", requireClean:false, mutationOnly:false};
const esc = (v) => String(v ?? "").replace(/[&<>"']/g, c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const num = (n) => Number.isFinite(Number(n)) ? Number(n) : 0;
const pct = (n,d) => d ? Math.max(0,Math.min(100,Math.round(num(n)*100/num(d)))) : 0;
const fmt = (n) => num(n).toLocaleString(undefined,{maximumFractionDigits:2});
const textDate = (d) => {const t=new Date(d);return Number.isNaN(+t) ? "—" : t.toLocaleString(undefined,{month:"short",day:"numeric",hour:"numeric",minute:"2-digit"});};
const pill = (pass, yes="PASS", no="FAIL")=>`<span class="pill ${pass?"pass":"fail"}">${pass?esc(yes):esc(no)}</span>`;
const tag = (name)=>`<span class="tag">${esc(name.replaceAll("_"," "))}</span>`;
const metric = (label,value,detail="",color="")=>`<div class="metric"><div class="metric-label">${esc(label)}</div><strong class="${color}">${esc(value)}</strong><small>${esc(detail)}</small></div>`;
const bar = (label,n,d,tone="")=>`<div class="chart-row"><div class="stat-line"><span>${esc(label)}</span><strong>${fmt(n)} / ${fmt(d)}</strong></div><div class="bar ${tone}"><span style="--pct:${pct(n,d)}%"></span></div></div>`;
const heading = (title,detail,actions="")=>`<div class="heading"><div><h1>${esc(title)}</h1><p class="muted">${esc(detail)}</p></div><div class="actions">${actions}</div></div>`;
const empty = (title,detail)=>`<div class="empty"><strong>${esc(title)}</strong>${esc(detail)}</div>`;
const path = (v)=>encodeURIComponent(v);
const exportLink = (id,format,label)=>{
  const types={html:"text/html",json:"application/json",csv:"text/csv",xml:"application/xml"};
  const href=PREVIEW?previewURL("export/"+id+"/"+format,types[format]):"/api/export/"+path(id)+"/"+format;
  const attr=format==="html"?'target="_blank" rel="noopener"':PREVIEW?`download="doctestkit-report.${format}"`:"";
  return `<a class="btn small" href="${esc(href)}" ${attr}>${esc(label)}</a>`;
};
const docsTotal = () => state.data.cases.reduce((s,c)=>s+c.documents.length,0);
const fieldsTotal = () => state.data.cases.reduce((s,c)=>s+c.fields.length,0);
const lastRun = () => state.data.history.find(h=>h.kind==="run");
let toastTimer;
function toast(message){
  $("#toast").textContent=message;
  $("#toast").hidden=false;
  clearTimeout(toastTimer);
  toastTimer=setTimeout(()=>$("#toast").hidden=true,5000);
}
async function api(url, body){
  if(PREVIEW){
    if(body!==undefined)throw new Error("Recorded preview only. Install DocTestKit to execute a new run.");
    if(url==="/api/state")return PREVIEW.state;
    const id=url.split("/").pop();
    if(url.startsWith("/api/history/")&&PREVIEW.reports[id])return PREVIEW.reports[id];
    throw new Error("Recorded result unavailable.");
  }
  const options=body===undefined?{}:{method:"POST",headers:{"Content-Type":"application/json","X-DTK-Token":state.data.token},body:JSON.stringify(body)};
  const response=await fetch(url,{...options,cache:"no-store"});
  const payload=await response.json();
  if(!response.ok)throw new Error(payload.error||"Request failed.");
  return payload;
}
async function refresh(){
  state.data=await api("/api/state");
  $("#suite-name").textContent=state.data.suite;
  $("#top-settings").innerHTML=`<span class="chip ok">${PREVIEW?"Recorded preview":"● Loopback only"}</span><span class="chip ${state.data.ocr?"ok":""}">OCR ${state.data.ocr?"enabled":"off"}</span><span class="chip ${state.data.show_values?"warn":""}">${state.data.show_values?"Values included":"Values hidden"}</span>`;
}
function navigate(tab){
  if(!["run","cases","history","regression","result"].includes(tab))tab="run";
  if(tab==="result"&&!state.result)tab="run";
  state.tab=tab;
  document.querySelectorAll("[data-nav]").forEach(el=>{el.classList.toggle("active",el.dataset.nav===tab);el.setAttribute("aria-current",el.dataset.nav===tab?"page":"false");});
  $("#result-nav").hidden=!state.result;
  render();
}
function setMode(mode){
  state.mode=mode;
  if(mode==="compare"&&state.chosen.size<2){
    const names=state.data.adapters.map(a=>a.name);
    state.chosen=new Set([...(state.chosen.size?state.chosen:["baseline"]),...names.filter(n=>!state.chosen.has(n)).slice(0,2-state.chosen.size)]);
  }else if(mode!=="compare"&&state.chosen.size!==1){
    state.chosen=new Set([state.chosen.values().next().value||"baseline"]);
  }
  render();
}
function renderPreviewOverview(){
  const d=state.data,last=lastRun();
  const mutation=d.history.find(h=>h.kind==="mutation");
  return heading("Recorded Workbench","Explore verified offline results from DocTestKit v0.2.0.")+
    '<div class="notice warn">Read-only preview of actual test outputs. Install the package and run doctestkit serve to execute tests on your own documents.</div>'+
    `<div class="metrics section-gap">${metric("Test cases",d.cases.length,"Advanced synthetic suite")}${metric("Expected fields",fieldsTotal(),"Known answers")}${metric("Source PDFs",docsTotal(),"Including scanned PDF")}${metric("Mutation detection",mutation?mutation.summary.detection_percent+"%":"—","Attempted single faults")}</div>
    <div class="layout"><section class="panel"><div class="panel-header"><div><h2>Recorded evaluations</h2><p class="muted">Generated by the actual test engine</p></div></div>
    ${d.history.map(h=>`<div class="doc-row"><div class="overflow"><button data-report="${esc(h.id)}" class="btn text">${esc(h.label||h.kind)}</button><div class="muted">${esc(h.kind)} · ${esc(textDate(h.created_at))}</div></div>${pill(h.passed)}</div>`).join("")}</section>
    <section class="panel"><h2>Explore the fixture pack</h2><p class="muted">Search cases, inspect source PDFs, and view actual recorded evidence checks.</p><button class="btn primary full" data-nav="cases">Browse cases &amp; sources</button><div class="notice">The deliberately broken adapter and regression analysis are expected to fail. No results are fabricated.</div></section></div>`;
}
function renderRun(){
  if(PREVIEW)return renderPreviewOverview();
  const d=state.data,last=lastRun();
  const totalConstraints=d.cases.reduce((s,c)=>s+c.constraints,0);
  const metrics=`<div class="metrics">${metric("Test cases",d.cases.length,"Suite coverage")}${metric("Expected fields",fieldsTotal(),"Structured assertions")}${metric("Source PDFs",docsTotal(),"Document references")}${metric("Cross-field rules",totalConstraints,"Consistency checks")}</div>`;
  const modeText={run:"Run one extraction adapter.",compare:"Evaluate multiple adapters on identical fixtures.",mutate:"Inject faults into one clean adapter output and check detection."}[state.mode];
  const adapterChoices=d.adapters.map(a=>`<label class="choice"><input type="${state.mode==="compare"?"checkbox":"radio"}" name="adapter" data-adapter="${esc(a.name)}" ${state.chosen.has(a.name)?"checked":""} ${state.busy?"disabled":""}><span class="grow"><strong>${esc(a.name)}</strong><small>${a.name==="baseline"?"Fixture reference extractor":a.name==="demo-bad"?"Deliberate failure generator":a.remote?"Remote API · billable":"Registered local adapter"}</small></span>${a.remote?'<span class="chip warn">Remote</span>':""}</label>`).join("");
  const remote=[...state.chosen].some(name=>d.adapters.some(a=>a.name===name&&a.remote));
  const selectedValid=state.cases.size>0&&(state.mode==="compare"?state.chosen.size>=2:state.chosen.size===1);
  return heading("Run suite","Evaluate extraction accuracy, evidence and document integrity.",'<button class="btn" data-nav="cases">Browse source cases</button>')+metrics+
    `<div class="layout"><section class="panel"><div class="panel-header"><div><h2>Configure run</h2><p class="muted">${esc(modeText)}</p></div></div>
    <div class="segment" aria-label="Run mode">${["run","compare","mutate"].map(m=>`<button data-mode="${m}" class="${state.mode===m?"active":""}" ${state.busy?"disabled":""}>${{run:"Evaluate",compare:"Compare",mutate:"Mutation audit"}[m]}</button>`).join("")}</div>
    <span class="label">Extraction adapter${state.mode==="compare"?"s":""}</span><div class="checkbox-list">${adapterChoices}</div>
    ${remote?'<div class="notice warn">Selected remote adapter sends document text to the configured provider; API charges may apply.</div>':""}
    <label class="label" for="run-label">Run label (optional)</label><input id="run-label" class="input" value="${esc(state.label)}" placeholder="e.g. parser v2 regression" maxlength="100" ${state.busy?"disabled":""}>
    ${state.mode==="mutate"?`<label class="label" for="mutation-limit">Mutation limit</label><input id="mutation-limit" class="input" type="number" min="1" max="10000" value="${state.limit}" ${state.busy?"disabled":""}>`:""}
    <div class="split"><span class="label" id="case-count">Cases · ${state.cases.size}/${d.cases.length}</span><div class="actions"><button class="btn text small" data-select="all" ${state.busy?"disabled":""}>All</button><button class="btn text small" data-select="none" ${state.busy?"disabled":""}>Clear</button></div></div>
    <div class="checkbox-list" id="case-picker">${d.cases.map(c=>`<label class="choice"><input type="checkbox" data-case="${esc(c.id)}" ${state.cases.has(c.id)?"checked":""} ${state.busy?"disabled":""}><span class="grow"><strong>${esc(c.id.replaceAll("_"," "))}</strong><small>${c.fields.length} fields · ${c.documents.length} sources</small></span></label>`).join("")}</div>
    <button class="btn primary block section-gap" id="execute" ${state.busy||!selectedValid?"disabled":""}>${state.busy?'<span class="spinner"></span> Running…':state.mode==="mutate"?"Run mutation audit":state.mode==="compare"?"Compare adapters":"Run evaluation"}</button>
    ${state.busy?'<div class="notice">Keep this tab open. Local OCR or remote adapters can take longer.</div>':""}</section>
    <div class="stack"><section class="panel"><div class="panel-header"><div><h2>Latest evaluation</h2><p class="muted">${last?esc(last.label||last.adapter)+" · "+esc(textDate(last.created_at)):"Your test coverage will appear here."}</p></div>${last?pill(last.passed):""}</div>
    ${last?`<div class="stat-list">${bar("Cases passed",last.summary.cases_passed,last.summary.cases_total)}${bar("Fields verified",last.summary.fields_passed,last.summary.fields_total)}${bar("Citations verified",last.summary.citations_passed,last.summary.citations_total,"blue")}<div class="stat-line"><span>p95 adapter time</span><strong>${fmt(last.summary.p95_adapter_ms)} ms</strong></div></div><button class="btn full section-gap" data-report="${esc(last.id)}">Inspect latest run</button>`:empty("No saved evaluations","Run the baseline to establish a reference.")}</section>
    <section class="panel"><div class="panel-header"><div><h2>Evaluation history</h2><p class="muted">Saved locally</p></div><button class="btn small" data-nav="history">View all</button></div>
    ${d.history.length?d.history.slice(0,5).map(h=>`<div class="doc-row"><div class="overflow"><button data-report="${esc(h.id)}" class="btn text small">${esc(h.label||h.adapter||h.kind)}</button><div class="muted">${esc(h.kind)} · ${esc(textDate(h.created_at))}</div></div>${pill(h.passed)}</div>`).join(""):empty("No history yet","Reports are saved when an operation finishes.")}</section>
    <section class="panel"><h2>Source verification</h2><p class="muted">Inspect real fixture PDFs, expected fields and context rules in the cases view.</p><button class="btn full" data-nav="cases">Explore test cases</button></section>
    </div></div>`;
}
function renderCases(){
  return heading("Cases & sources","Inspect the documents and assertions that define this suite.")+
    `<div class="toolbar"><input id="case-search" class="input" placeholder="Search cases, tags or field names…" value="${esc(state.query)}"><span class="chip" id="case-matches"></span></div><div id="case-grid" class="case-grid"></div>`;
}
function renderCaseGrid(){
  const query=state.query.toLowerCase().trim();
  const cases=state.data.cases.filter(c=>[c.id,c.description,...c.tags,...c.fields].join(" ").toLowerCase().includes(query));
  $("#case-matches").textContent=`${cases.length} case${cases.length===1?"":"s"}`;
  $("#case-grid").innerHTML=cases.length?cases.map(c=>`<article class="case-card"><h3>${esc(c.id.replaceAll("_"," "))}</h3><p>${esc(c.description)}</p><div class="tags">${c.tags.map(tag).join("")}</div><div class="field-list">${c.fields.map(f=>`<code>${esc(f)}</code>`).join("")}</div>${c.constraints?`<span class="chip ok">${c.constraints} cross-field rule${c.constraints===1?"":"s"}</span>`:""}${c.documents.map(d=>`<div class="doc-row"><a href="${esc(pdfHref(c.id,d.id))}" target="_blank" rel="noopener">${esc(d.id)}.pdf ↗</a><span class="muted nowrap">${d.pages} page${d.pages===1?"":"s"}</span></div>`).join("")}</article>`).join(""):empty("No matching cases","Try another search.");
}
function renderHistory(){
 const h=state.data.history;
 return heading("Run history","Inspect and export completed evaluations and analyses.",PREVIEW?'':'<button class="btn primary" data-nav="run">New run</button>')+
 `<section class="panel">${h.length?`<div class="table-wrap"><table><thead><tr><th>Run</th><th>Type</th><th>Result</th><th>Created</th><th>Actions</th></tr></thead><tbody>${h.map(r=>`<tr><td><div class="history-name">${esc(r.label||r.adapter||r.kind)}</div><div class="muted">${esc(r.suite)}</div></td><td><span class="pill neutral">${esc(r.kind)}</span></td><td>${pill(r.passed)}</td><td class="nowrap">${esc(textDate(r.created_at))}</td><td><div class="actions"><button class="btn small" data-report="${esc(r.id)}">Inspect</button>${exportLink(r.id,"html","HTML")}</div></td></tr>`).join("")}</tbody></table></div>`:empty("No saved runs","Run a test suite to start collecting history.")}</section>`;
}
function renderRegression(){
 if(PREVIEW){
   const results=state.data.history.filter(h=>h.kind==="regression");
   return heading("Regression analysis","Recorded release-gate results.")+`<section class="panel">${results.map(h=>`<div class="doc-row"><div><strong>${esc(h.label||"Regression analysis")}</strong><div class="muted">${h.summary.regressions} new failures · ${h.summary.fixes} fixes</div></div><button class="btn small" data-report="${esc(h.id)}">Inspect</button></div>`).join("")||empty("No recorded regressions","Run the local Workbench to create a release gate.")}</section>`;
 }
 const runs=state.data.history.filter(r=>r.kind==="run");
 const options=(selected)=>'<option value="">Select a run…</option>'+runs.map(r=>`<option value="${esc(r.id)}" ${selected===r.id?"selected":""}>${esc(r.label||r.adapter)} · ${esc(textDate(r.created_at))}</option>`).join("");
 const a=runs.find(r=>r.id===state.baseline),b=runs.find(r=>r.id===state.candidate),same=a&&b&&a.suite_fingerprint===b.suite_fingerprint;
 return heading("Regression analysis","Compare saved runs on exactly the same document fixtures and field definitions.")+
 `<div class="layout"><section class="panel"><h2>Compare two saved runs</h2><label class="label" for="baseline">Baseline</label><select id="baseline" ${state.busy?"disabled":""}>${options(state.baseline)}</select>
 <label class="label" for="candidate">Candidate</label><select id="candidate" ${state.busy?"disabled":""}>${options(state.candidate)}</select>
 <label class="label" for="budget">Maximum p95 adapter latency (ms, optional)</label><input id="budget" class="input" type="number" min="0" step="any" value="${esc(state.budget)}" placeholder="No latency gate" ${state.busy?"disabled":""}>
 <label class="choice section-gap"><input id="clean" type="checkbox" ${state.requireClean?"checked":""} ${state.busy?"disabled":""}><span class="grow"><strong>Require fully clean candidate</strong><small>Fail the gate even when an existing failure is unchanged.</small></span></label>
 ${a&&b&&!same?'<div class="notice error">Inputs or case selections differ. Choose compatible run reports.</div>':""}
 <button class="btn primary block section-gap" id="regress" ${state.busy||!same||state.baseline===state.candidate?"disabled":""}>${state.busy?"Analyzing…":"Analyze regression"}</button></section>
 <section class="panel"><h2>Release gate</h2><div class="stat-list section-gap"><div class="stat-line"><span>Saved individual runs</span><strong>${runs.length}</strong></div><div class="stat-line"><span>Input fingerprint</span><strong>${same?"Matched":a&&b?"Different":"—"}</strong></div><div class="stat-line"><span>New failures</span><strong>Must be zero</strong></div></div><div class="notice">Each report fingerprints the chosen case definitions and PDF bytes. Modified fixtures require a new baseline.</div>${runs.length<2?'<button class="btn full section-gap" data-nav="run">Create another run</button>':""}</section></div>`;
}
function checkRows(c){
 const checks=state.failureOnly?c.checks.filter(x=>!x.passed):c.checks;
 if(!checks.length)return empty("No failures","All checks in this case passed.");
 return `<div class="table-wrap"><table><thead><tr><th>Status</th><th>Check</th><th>Subject</th><th>Finding</th></tr></thead><tbody>${checks.map(x=>`<tr class="${x.passed?"":"bad"}"><td>${pill(x.passed)}</td><td><code>${esc(x.code)}</code></td><td>${esc(x.field||x.document||x.constraint||"—")}</td><td>${esc(x.message)}${x.values?`<pre class="details-pre">${esc(JSON.stringify(x.values,null,2))}</pre>`:""}${x.document?`<div><a href="${esc(pdfHref(c.id,x.document))}" target="_blank" rel="noopener">Open source ↗</a></div>`:""}</td></tr>`).join("")}</tbody></table></div>`;
}
function runDetail(r){
 const s=r.summary;
 const failureCounts={};
 r.cases.forEach(c=>c.checks.forEach(x=>{if(!x.passed)failureCounts[x.code]=(failureCounts[x.code]||0)+1;}));
 const max=Math.max(1,...Object.values(failureCounts));
 return `<section class="panel result-section"><div class="panel-header"><div><h2 class="overflow">${esc(r.adapter)}</h2><p class="muted">${fmt(s.duration_ms)} ms total · ${s.ocr_pages||0} OCR pages</p></div>${pill(r.passed)}</div>
 <div class="metrics">${metric("Passed cases",`${s.cases_passed}/${s.cases_total}`,"All checks",r.passed?"positive":"negative")}${metric("Verified fields",`${s.fields_passed}/${s.fields_total}`,"Value + citation")}${metric("Citation coverage",`${s.citations_passed}/${s.citations_total}`,"Required sources")}${metric("p95 adapter",fmt(s.p95_adapter_ms)+" ms","Nearest rank")}</div>
 ${Object.keys(failureCounts).length?`<div class="section-gap"><h3>Failure categories</h3>${Object.entries(failureCounts).sort((a,b)=>b[1]-a[1]).map(([k,v])=>`<div class="chart-row"><div class="stat-line"><code>${esc(k)}</code><strong>${v}</strong></div><div class="bar red"><span style="--pct:${pct(v,max)}%"></span></div></div>`).join("")}</div>`:""}
 <div class="section-gap"><h3>Case results</h3>${r.cases.map(c=>`<details class="result-case" ${c.passed?"":"open"}><summary>${pill(c.passed)}<span class="overflow">${esc(c.id.replaceAll("_"," "))}</span><span class="spacer"></span><span class="muted">${c.fields_passed}/${c.fields_total} fields</span></summary><div class="content"><p class="muted">${esc(c.description)}</p>${checkRows(c)}</div></details>`).join("")}</div></section>`;
}
function renderResult(){
 const r=state.result,id=state.id;
 if(!r)return empty("No selected result","Choose a completed run from history.");
 const s=r.summary||{};
 const actions=exportLink(id,"html","Open HTML")+exportLink(id,"json","JSON")+exportLink(id,"csv","CSV")+(["run","comparison"].includes(r.kind)?exportLink(id,"xml","JUnit"):"");
 let out=heading(r.label||({"run":"Evaluation result","comparison":"Adapter comparison","mutation":"Mutation audit","regression":"Regression result"}[r.kind]||"Result"),r.suite+" · "+textDate(r.created_at),actions);
 if(r.kind==="run"||r.kind==="comparison"){
  if(r.kind==="comparison"){
   out+=`<section class="panel"><div class="panel-header"><div><h2>Field verification by adapter</h2><p class="muted">Identical case and source fixtures</p></div>${pill(r.passed)}</div>${r.runs.map(a=>bar(a.adapter,a.summary.fields_passed,a.summary.fields_total,a.passed?"":"red")).join("")}</section>`;
  }
  out+=`<div class="toolbar section-gap"><label class="choice"><input id="failure-only" type="checkbox" ${state.failureOnly?"checked":""}> Only failed checks</label></div>`;
  out+=(r.kind==="comparison"?r.runs:[r]).map(runDetail).join("");
 }else if(r.kind==="mutation"){
  const records=state.mutationOnly?r.mutations.filter(m=>!m.detected):r.mutations;
  out+=`<div class="metrics">${metric("Injected faults",s.mutations_total,"Single-fault variants")}${metric("Detected",s.mutations_detected,"Mutation checks","positive")}${metric("Survived",s.mutations_survived,"Undetected faults",s.mutations_survived?"negative":"positive")}${metric("Detection score",s.detection_percent+"%","Of attempted mutations")}</div>
  <section class="panel"><div class="panel-header"><div><h2>Mutation coverage</h2><p class="muted">The adapter was called once per selected case.</p></div>${pill(r.passed)}</div>${Object.entries(r.by_type).map(([k,v])=>bar(k.replaceAll("-"," "),v.detected,v.total)).join("")}${r.skipped_cases.length?`<div class="notice warn">Skipped failing baseline cases: ${esc(r.skipped_cases.join(", "))}</div>`:""}${s.truncated?'<div class="notice warn">Mutation cap reached; not every possible variant was attempted.</div>':""}</section>
  <section class="panel section-gap"><div class="panel-header"><h2>Injected mutations</h2><label class="choice"><input id="mutation-only" type="checkbox" ${state.mutationOnly?"checked":""}> Survivors only</label></div>${records.length?`<div class="table-wrap"><table><thead><tr><th>Detected</th><th>Case</th><th>Field</th><th>Fault</th><th>Failed checks</th></tr></thead><tbody>${records.map(m=>`<tr><td>${pill(m.detected,"YES","NO")}</td><td>${esc(m.case)}</td><td>${esc(m.field||"—")}</td><td>${esc(m.mutation)}</td><td><code>${esc(m.failed_checks.join(", "))}</code></td></tr>`).join("")}</tbody></table></div>`:empty("No surviving mutations","All attempted mutations were detected.")}</section>`;
 }else if(r.kind==="regression"){
  out+=`<div class="metrics">${metric("New failures",s.regressions,"Case, field and check changes",s.regressions?"negative":"positive")}${metric("Fixes",s.fixes,"Recovered checks")}${metric("Baseline p95",fmt(s.baseline_p95_ms)+" ms","Adapter latency")}${metric("Candidate p95",fmt(s.candidate_p95_ms)+" ms","Adapter latency")}</div><section class="panel"><div class="panel-header"><div><h2>Release gates</h2><p class="muted">${esc(r.baseline)} → ${esc(r.candidate)}</p></div>${pill(r.passed)}</div>${r.gates.map(g=>`<div class="doc-row"><span>${esc(g.name)}</span>${pill(g.passed)}</div>`).join("")}</section><section class="panel section-gap"><h2>Changed results</h2>${r.changes.length?`<div class="table-wrap"><table><thead><tr><th>Change</th><th>Case</th><th>Scope</th><th>Result</th><th>Subject</th></tr></thead><tbody>${r.changes.map(c=>`<tr><td>${pill(c.status==="fixed","FIXED","REGRESSED")}</td><td>${esc(c.case)}</td><td>${esc(c.scope)}</td><td>${esc(c.name)}</td><td>${esc(c.subject||"—")}</td></tr>`).join("")}</tbody></table></div>`:empty("No changed assertions","Both runs have the same case and field outcomes.")}</section>`;
 }
 return out;
}
function render(){
 if(!state.data)return;
 const views={run:renderRun,cases:renderCases,history:renderHistory,regression:renderRegression,result:renderResult};
 $("#main").innerHTML=views[state.tab]();
 if(state.tab==="cases")renderCaseGrid();
}
async function inspect(id){
 try{state.result=await api("/api/history/"+path(id));state.id=id;navigate("result");window.scrollTo({top:0});}catch(error){toast(error.message);}
}
async function perform(endpoint,body){
 if(state.busy)return;
 state.busy=true;render();
 try{
  const response=await api(endpoint,body);
  state.result=response.report;state.id=response.id;await refresh();navigate("result");window.scrollTo({top:0});
  toast(response.report.passed?"Operation complete — passed.":"Operation complete — inspect the detected failures.");
 }catch(error){toast(error.message);}
 finally{state.busy=false;render();}
}
document.addEventListener("click",e=>{
 const b=e.target.closest("button");
 if(!b||b.disabled||!state.data)return;
 if(b.dataset.nav){navigate(b.dataset.nav);return;}
 if(b.dataset.mode){setMode(b.dataset.mode);return;}
 if(b.dataset.report){inspect(b.dataset.report);return;}
 if(b.dataset.select){state.cases=new Set(b.dataset.select==="all"?state.data.cases.map(c=>c.id):[]);render();return;}
 if(b.id==="execute"){perform("/api/run",{mode:state.mode,adapters:[...state.chosen],cases:[...state.cases],label:state.label,limit:state.limit});return;}
 if(b.id==="regress"){perform("/api/regress",{baseline:state.baseline,candidate:state.candidate,max_p95_ms:state.budget===""?null:Number(state.budget),require_clean:state.requireClean});}
});
document.addEventListener("change",e=>{
 const el=e.target;
 if(el.dataset.adapter!==undefined){
  if(state.mode!=="compare")state.chosen=new Set([el.dataset.adapter]);
  else if(el.checked)state.chosen.add(el.dataset.adapter);else state.chosen.delete(el.dataset.adapter);
  render();
 }else if(el.dataset.case!==undefined){
  if(el.checked)state.cases.add(el.dataset.case);else state.cases.delete(el.dataset.case);
  $("#case-count").textContent=`Cases · ${state.cases.size}/${state.data.cases.length}`;
  $("#execute").disabled=state.busy||!state.cases.size||(state.mode==="compare"?state.chosen.size<2:state.chosen.size!==1);
 }else if(el.id==="baseline"){state.baseline=el.value;render();}
 else if(el.id==="candidate"){state.candidate=el.value;render();}
 else if(el.id==="clean")state.requireClean=el.checked;
 else if(el.id==="failure-only"){state.failureOnly=el.checked;render();}
 else if(el.id==="mutation-only"){state.mutationOnly=el.checked;render();}
});
document.addEventListener("input",e=>{
 const el=e.target;
 if(el.id==="run-label")state.label=el.value;
 if(el.id==="mutation-limit")state.limit=Number(el.value);
 if(el.id==="budget")state.budget=el.value;
 if(el.id==="case-search"){state.query=el.value;renderCaseGrid();}
});
(async()=>{
 try{await refresh();state.cases=new Set(state.data.cases.map(c=>c.id));if(PREVIEW){$("#navigation [data-nav=run]").innerHTML='<span class="nav-icon">▸</span> Overview';$(".sidebar-footer").innerHTML='<span class="status-dot"></span><div>Recorded results<small>Read-only · v0.2.0</small></div>';}navigate("run");}
 catch(error){$("#main").innerHTML=`<div class="notice error">${esc(error.message||"Could not connect to local workbench.")}</div>`;}
})();
