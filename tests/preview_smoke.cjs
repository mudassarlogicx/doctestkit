// Node DOM-stub smoke: exercise actual recorded-preview JS, not a layout-engine test.
// Usage: node tests/preview_smoke.cjs /path/to/generated-preview.html
const fs=require("node:fs"),vm=require("node:vm"),assert=require("node:assert/strict");
const file=process.argv[2];if(!file)throw Error("preview HTML path required");
const html=fs.readFileSync(file,"utf8");
const data=html.match(/<script type="application\/json" id="recorded-preview">([\s\S]*?)<\/script>/)[1];
const script=html.match(/<\/script><script>([\s\S]*?)<\/script><\/body>/)[1];
const nodes=new Map();
function node(id){if(!nodes.has(id))nodes.set(id,{innerHTML:"",textContent:"",hidden:false,classList:{toggle(){}},setAttribute(){}});return nodes.get(id);}
const context=vm.createContext({
 document:{getElementById(id){return id==="recorded-preview"?{textContent:data}:node("#"+id);},
 querySelector:node,querySelectorAll(){return[];},addEventListener(){}},
 window:{scrollTo(){}},URL,Blob,Uint8Array,atob,setTimeout,clearTimeout,console,
 fetch(){throw Error("Preview must not request the network");}
});
vm.runInContext(script,context);
(async()=>{
 await new Promise(r=>setImmediate(r));
 assert.match(node("#main").innerHTML,/Recorded Workbench/);
 assert.match(node("#main").innerHTML,/Mutation detection/);
 vm.runInContext('navigate("cases"); state.query="scanned_invoice"; renderCaseGrid()',context);
 assert.match(node("#case-grid").innerHTML,/scanned invoice/);
 assert.match(node("#case-grid").innerHTML,/blob:/);
 assert.equal(node("#case-matches").textContent,"1 case");
 vm.runInContext('navigate("history")',context);
 assert.match(node("#main").innerHTML,/Reference evaluation/);
 const entries=JSON.parse(data).state.history;
 for(const kind of ["run","comparison","mutation","regression"]){
   const record=entries.find(r=>r.kind===kind);
   await vm.runInContext(`inspect(${JSON.stringify(record.id)})`,context);
   const main=node("#main").innerHTML;
   assert.match(main,/CSV/);
   if(kind==="mutation")assert.match(main,/273/);
   if(kind==="regression")assert.match(main,/No new failures/);
 }
 console.log("Recorded preview smoke passed: no network, case search, PDF blob links, history, four result types");
})().catch(error=>{console.error(error);process.exitCode=1;});
