const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const requests = [];
const context = {window:{}, AbortController, URLSearchParams,
  fetch: (url, options) => new Promise(resolve => requests.push({url, options, resolve}))};
vm.runInNewContext(fs.readFileSync('web/crop_source_comparison.js','utf8'),context);
const ui=context.window.CropSourceComparison;
function popup(){const holder={};return {holder,isOpen:()=>true,getElement:()=>({querySelector:()=>holder}),update:()=>{}};}
async function test(){
  const a=popup(), b=popup(), results=[];
  const first=ui.attach(a,{ALG_ID:'first',FSAID_BASE_YEAR:2018},'2010-06-01',x=>results.push(x));
  const second=ui.attach(b,{ALG_ID:'second',FSAID_BASE_YEAR:2023},'2024-06-01',x=>results.push(x));
  assert.equal(requests[0].options.signal.aborted,true);
  requests[1].resolve({ok:true,json:async()=>({available:false,status:'year_or_version_not_audited',year:2024})});
  await second;
  requests[0].resolve({ok:true,json:async()=>({available:false,year:2010})});await first;
  assert.equal(results.length,1);assert.equal(results[0].year,2024);
  assert.match(b.holder.innerHTML,/Missing evidence does not mean zero/);assert.equal(a.holder.innerHTML,undefined);
  const c=popup();const third=ui.attach(c,{ALG_ID:'x',FSAID_BASE_YEAR:2023},'2024-06-01',x=>results.push(x));
  ui.cancel();requests[2].resolve({ok:true,json:async()=>({available:false})});await third;
  assert.equal(results.length,1);assert.equal(c.holder.innerHTML,undefined);
  const html=ui.render({available:true,year:2024,base_year:2023,fsaid:{crop:'<img onerror=bad>',temporal_proxy:true},
    cdl:{valid_coverage:1,composition:[{label:'Corn',fraction:.5}]},csb:null,screen:{cdl_cover_supported:false},flags:[],freshness:{}});
  assert.ok(!html.includes('<img'));assert.match(html,/&lt;img/);assert.match(html,/No data for this year/);
  console.log('PASS: stale/cancelled requests cannot replace current parcel; unknown and escaped labels preserved.');
}
test().catch(e=>{console.error(e);process.exitCode=1;});
