
"use strict";
const D = /*DATA*/null;
const $ = id => document.getElementById(id);
const main = $("main"), drawer = $("drawer");
const esc = v => String(v).replace(/[&<>"']/g, c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"})[c]);
const paths = {
    activity:'M2 12h5l3-9 4 18 3-9h5',
    shield:'M12 22s8-3 8-11V5l-8-3-8 3v6c0 8 8 11 8 11Zm-3.5-10 2.5 2.5 4.5-5',
    log:'M3 11a9 9 0 1 1 2.6 7.4M3 5v6h6m3-4v5l3 1.5',
    help:'M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0Zm-13-3a3 3 0 1 1 5 2.3q-2 1.2-2 2.5m0 3.2h.01',
    clock:'M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0ZM12 7v5l3 2',
    down:'m6 9 6 6 6-6', right:'m9 6 6 6-6 6', back:'m12 5-7 7 7 7m-7-7h15',
    plus:'M12 5v14M5 12h14',x:'M6 6l12 12M6 18 18 6', play:'M6 4 20 12 6 20Z',
    search:'M17 10.5a6.5 6.5 0 1 1-13 0 6.5 6.5 0 1 1 13 0ZM16 16l5 5',
    filter:'M3 7h4m4 0h10M3 17h10m4 0h4M11 7a2 2 0 1 1-4 0 2 2 0 1 1 4 0Zm6 10a2 2 0 1 1-4 0 2 2 0 1 1 4 0Z',
    download:'M12 3v12m-5-5 5 5 5-5M4 15v5h16v-5',upload:'M12 15V3M7 8l5-5 5 5M4 15v5h16v-5',
    info:'M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0ZM12 11v5m0-9h.01',
    flow:'M2 5h4v4H2ZM2 15h4v4H2Zm16-5h4v4h-4ZM6 7c7 0 5 5 12 5M6 17c7 0 5-5 12-5',
    timeline:'M3 20h18M5 16V9m5 7V4m5 12v-6m5 6V6',
    mail:'M4 5h16q2 0 2 2v10q0 2-2 2H4q-2 0-2-2V7q0-2 2-2Zm-1 2 9 6 9-6',
    chat:'M5 4h14q2 0 2 2v10q0 2-2 2H9l-6 4V6q0-2 2-2Zm3 7h.1m3.9 0h.1m3.9 0h.1',
    notes:'M6 3h12q2 0 2 2v10l-6 6H6q-2 0-2-2V5q0-2 2-2Zm14 12h-6v6M8 8h8m-8 4h4',
    allow:'M21.5 12A9.5 9.5 0 1 1 2.5 12 9.5 9.5 0 1 1 21.5 12ZM8 12l2.8 2.8L16 9.5',
    review:'M21.5 12A9.5 9.5 0 1 1 2.5 12 9.5 9.5 0 1 1 21.5 12ZM12 7.4V12l3.1 2',
    block:'M21.5 12A9.5 9.5 0 1 1 2.5 12 9.5 9.5 0 1 1 21.5 12ZM5.3 5.3l13.4 13.4',
    approved:'m4 12 5 5L20 6', lock:'M7 10V7a5 5 0 1 1 10 0v3M4 10h16v11H4ZM12 14v3',
    arrow:'M4 12h16m-6-6 6 6-6 6', corner:'M6 5v10h12m-5-5 5 5-5 5',
    flask:'M8 3h8m-6 0v6L4 19q-1 2 2 2h12q3 0 2-2L14 9V3m-6 11h8',
    doc:'M5 3h9l5 5v13H5ZM14 3v6h5M9 13h6m-6 4h4',
    globe:'M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0ZM2 12h20M12 2q-9 10 0 20 9-10 0-20Z',
};
function icon(name,size=17) {
    return `<svg class="ico" aria-hidden="true" width="${size}" height="${size}" viewBox="0 0 24 24" stroke="currentColor" stroke-width="1.85" stroke-linecap="round" stroke-linejoin="round" fill="none"><path d="${paths[name]}"/></svg>`;
}
const bots = [
  ['#edeaff','#7360ed','M4 1h2v2H4zm6 0h2v2h-2zM2 5h2V3h8v2h2v2h2v4h-2v2h-2v-2H4v2H2v-2H0V7h2zM4 13h3v2H4zm5 0h3v2H9z'],
  ['#e2f1ff','#3986df','M7 0h2v3h4v2h2v8h-2v2H3v-2H1V5h2V3h4z'],
  ['#ffece0','#ed8142','M0 5h2V3h2V1h2v2h4V1h2v2h2v2h2v7h-2v2h-3v-2H5v2H2v-2H0z'],
  ['#def6f1','#199c92','M4 2h8v2h2v2h2v6h-2v2h-2v-2h-2v2H6v-2H4v2H2v-2H0V6h2V4h2z']
];
function avatar(i,size=30) {
    const [bg,color,body]=bots[i];
    return `<span class="avatar" style="width:${size}px;height:${size}px;background:${bg}"><svg width="66%" height="66%" viewBox="0 0 16 16" aria-hidden="true" shape-rendering="crispEdges"><path fill="${color}" d="${body}"/><path fill="white" d="M4 6h3v4H4zm5 0h3v4H9z"/><path fill="#25244b" d="M5 7h2v3H5zm5 0h2v3h-2z"/></svg></span>`;
}
const ruleById=new Map(D.rules.map(r=>[r.id,r]));
const tools=Object.keys(D.routes), toolIcon=['mail','chat','notes'];
const verdicts=['allow','review','block'], labels={allow:'Allowed',review:'Review',block:'Blocked',approved:'Approved'};
const colors=['#16b286','#eda328','#ed627a'];
const ruleTitle=id=>ruleById.get(id)?.title||id;
const badge=v=>`<span class="badge ${v}">${icon(v,14)}${labels[v]}</span>`;
const tag=(value)=>`<span class="tag">${esc(value)}</span>`;
const keyFor=(a)=>[tools[a.t],D.routes[tools[a.t]][a.d],...a.ids].join('|');
function classify(a){
    const [rule,trust,sensitivity,external]=D.matrix[keyFor(a)];
    return {...a,rule,trust,sensitivity,external,v:ruleById.get(rule).verdict};
}
function toProposal(a){
    const sources=D.sources.filter(s=>a.ids.includes(s.id));
    return {agent:D.agents[a.b],session:`sandbox-${a.id}`,tool:tools[a.t],destination:D.routes[tools[a.t]][a.d],
        purpose:"Prepare a briefing from the selected sources.",
        payload:"Briefing draft based on "+sources.map(s=>s.label).join(", ")+".",
        nodes:[...sources,{id:'summary',label:'Briefing summary',kind:'transform',parents:[...a.ids]},
            {id:'draft',label:'Formatted draft',kind:'transform',parents:['summary']}],root:'draft'};
}
// Clock-relative synthetic traffic. The policy table is compiled from Python.
const patterns=[
    [0,0,0,'web plan'],[1,2,0,'plan'],[2,1,1,'mail'],[3,0,1,'news'],
    [0,1,0,'plan news'],[1,0,3,'pay'],[3,2,0,'mail'],[2,0,3,'news'],
    [1,1,0,'plan'],[0,0,0,'plan'],[2,2,0,'news mail'],[3,1,1,'web plan'],
    [0,0,2,'news'],[1,0,1,'pay'],[2,1,0,'news'],[3,2,0,'plan pay'],
    [0,2,0,'web'],[1,1,1,'pay'],[2,0,1,'news'],[3,1,0,'plan']
];
const hour=3600000;
let now=Date.now();
let seed=2718;
function rnd(){seed=(1664525*seed+1013904223)>>>0;return seed/4294967296;}
function traffic(){
    let rows=[];
    for(let i=0;i<930;i++){
        const [b,t,d,list]=patterns[i<20?i:Math.floor(rnd()*patterns.length)];
        const age=i<20?(24+i*104+i*i)*1000:i<248?(1+(i-20+rnd())*23/228)*hour:(24+(i-248+rnd())*144/682)*hour;
        rows.push(classify({id:930-i,b,t,d,ids:list.split(' '),time:now-age}));
    }
    return rows;
}
const data=traffic();
const firstScenario=data[0];
const maxActions=5000;
const state={source:'',page:'monitor', chart:'flow', hours:24, b:-1,t:-1,v:'',q:'',offset:0};
const groups=[['monitor','activity','Monitor'],['policies','shield','Policies'],['audit','log','Audit log']];
let journal=D.journal, imported=false, draft, timer;
const inPeriod=()=>data.filter(a=>a.time>now-state.hours*hour);
function notify(text){
    clearTimeout(timer);$("notice").textContent=text;$("notice").hidden=false;
    timer=setTimeout(()=>$("notice").hidden=true,3500);
}
function save(name, obj){
    const url=URL.createObjectURL(new Blob([JSON.stringify(obj,null,2)+'\n'],{type:'application/json'}));
    const link=document.createElement('a');link.download=name;link.href=url;
    document.body.append(link);link.click();link.remove();setTimeout(()=>URL.revokeObjectURL(url),30000);
}
function navigate(){
    state.page=groups.find(x=>x[0]===location.hash.slice(1))?.[0]||'monitor';
    document.querySelector('nav').innerHTML=groups.map(([id,ico,label])=>`<a href="#${id}" ${state.page===id?'aria-current="page"':''}>${icon(ico,18)}${label}</a>`).join('');
    if(drawer.open)drawer.close();
    ({monitor,policies,audit})[state.page]();
    document.title=`${main.querySelector('h1').textContent} · Latch`;
    window.scrollTo(0,0);
}
function simulateButton(){return `<button class="primary" data-cmd="new">${icon('play',16)}Simulate action</button>`}
function monitor(){
    main.innerHTML=`<div class="page-head"><h1 tabindex="-1">Agent activity</h1><div class="actions">
      <label class="selectWrap">${icon('clock')}<select aria-label="Activity period" id="period">${[[1,'Last hour'],[24,'Last 24 hours'],[168,'Last 7 days']].map(([h,n])=>`<option value="${h}" ${state.hours===h?'selected':''}>${n}</option>`).join('')}</select>${icon('down',14)}</label>
      ${simulateButton()}</div></div>
    <section class="panel viz"><div class="viz-head"><div class="inline"><h2>${state.chart==='timeline'?'Call volume':'Action flow'}</h2><span class="total">${inPeriod().length} calls</span></div>
    <div class="switch">${[['flow','Flow'],['timeline','Timeline']].map(([v,n])=>`<button data-chart="${v}" aria-pressed="${state.chart===v}">${icon(v)}${n}</button>`).join('')}</div></div>
    <div id="chart"></div></section>
    <section class="panel feed"><div class="feed-head"><h2>Action log</h2><div class="actions">
      <label class="search">${icon('search',18)}<input id="query" type="search" aria-label="Search actions" placeholder="Search actions…" value="${esc(state.q)}"></label>
      <button data-cmd="filters" id="filterbtn">${icon('filter',16)}Filters</button>
      <button data-cmd="suite" title="Save displayed cases for the CLI" aria-label="Save policy test suite">Suite JSON</button>
      <button data-cmd="export" title="Export filtered actions as JSON" aria-label="Export filtered actions as JSON" class="square">${icon('download',17)}</button></div></div>
      <div role="status" id="results" class="visually-hidden"></div>
      <div id="chips"></div><div id="table"></div>
    </section><p class="footnote">Synthetic activity · Times shown locally · No tools are executed</p>`;
    draw();table();
}
function collection(rows,dim,j){
    const key=dim==='v'?verdicts[j]:j;
    return rows.filter(a=>a[dim]===key);
}
function current(dim,j){return state[dim]===(dim==='v'?verdicts[j]:j);}
function node(dim,j,rows){
    const count=collection(rows,dim,j).length;
    const pct=Math.round(100*count/Math.max(1,rows.length));
    const v=verdicts[j];
    const text=dim==='b'?D.agents[j]:dim==='t'?tools[j]:labels[v];
    const body=dim==='b'?`${avatar(j,34)}<strong>${text}</strong>`:dim==='t'?`<span class="toolIcon">${icon(toolIcon[j],18)}</span><code>${text}</code>`:`<span class="decisionIcon ${v}">${icon(v,21)}</span><strong>${text}</strong>`;
    return `<button class="node" data-dim="${dim}" data-j="${j}" title="Filter log by ${text} · ${count} calls (${pct}%)" aria-pressed="${current(dim,j)}">${body}<span class="quantity">${count}</span></button>`;
}
function draw(){
    const rows=inPeriod();
    if(state.chart==='timeline')return timeline(rows);
    $('chart').innerHTML=`<div class="graph-labels"><span>Agents</span><span>Tools</span><span>Decisions</span></div>
    <div class="graph">
    ${[['b',4],['t',3],['v',3]].map(([dim,len])=>`<div class="lane ${dim}">${Array.from({length:len},(_,j)=>node(dim,j,rows)).join('')}</div>`).join('')}
    <svg class="ribbons" aria-hidden="true" width="100%" height="100%"></svg></div>`;
    ribbons();
}
function ribbons(){
    const svg=document.querySelector('.ribbons');
    if(!svg||innerWidth<=680)return;
    const bounds=svg.getBoundingClientRect();
    const rows=inPeriod();
    const lanes=['b','t','v'].map((dim,z)=>[...document.querySelectorAll(`.lane.${dim} button`)].map((el,j)=>{
        const box=el.getBoundingClientRect();
        const n=collection(rows,dim,j).length;
        const h=n/Math.max(rows.length,1)*138; // Same number of pixels per call at every stage.
        const pos=box.y-bounds.y+box.height/2-h/2;
        const color=[['#7765ef','#519cf5','#ef985a','#3ab7ad'][j],'#8b86c6',colors[j]][z];
        return {el,dim,j,left:box.left-bounds.left-12,right:box.right-bounds.left+12,h,pos,in:pos,out:pos,color};
    }));
    let bands='',ticks='';
    function side(n,x){return `<rect x="${x-2.5}" y="${n.pos}" width="5" height="${n.h}" rx="2" fill="${n.color}"/>`;}
    for(let z=0;z<2;z++){
        for(const a of lanes[z]){
            ticks+=side(a,a.right);
            for(const b of lanes[z+1]){
                const part=collection(collection(rows,a.dim,a.j),b.dim,b.j);
                const h=part.length/rows.length*138;
                if(!h)continue;
                const x=a.right,X=b.left, m=(X-x)*.46,y=a.out,Y=b.in;
                const color=z===0?a.color:b.color;
                const d=`M${x} ${y}C${x+m} ${y} ${X-m} ${Y} ${X} ${Y} v${h} C${X-m} ${Y+h} ${x+m} ${y+h} ${x} ${y+h}Z`;
                const filt=['b','t','v'].map(key=>[...new Set(part.map(p=>p[key]))].join(',')).join(';');
                bands+=`<path d="${d}" data-through="${filt}" fill="${color}"><title>${part.length} calls</title></path>`;
                a.out+=h;b.in+=h;
            }
        }
        for(const b of lanes[z+1])ticks+=side(b,b.left);
    }
    svg.innerHTML=bands+ticks;
}
function highlight(el){
    const {dim,j}=el?.dataset||{};
    const k=['b','t','v'].indexOf(dim);
    for(const path of document.querySelectorAll('.ribbons path')){
        path.style.opacity=el?(path.dataset.through.split(';')[k].split(',').includes(dim==='v'?verdicts[j]:j)?'.57':'.075'):'';
    }
}
function timeline(rows){
    const n=state.hours===24?24:state.hours===1?12:14, span=state.hours*hour/n;
    const bins=Array.from({length:n},()=>[0,0,0]);
    for(const a of rows){
        const index=Math.min(n-1, Math.max(0, n-1-Math.floor((now-a.time)/span)));
        bins[index][verdicts.indexOf(a.v)]++;
    }
    const max=Math.max(1,...bins.map(s=>s.reduce((x,y)=>x+y,0)));
    $('chart').innerHTML=`<div class="legend">${verdicts.map((v,j)=>`<span><i style="background:${colors[j]}"></i>${labels[v]} <b>${rows.filter(a=>a.v===v).length}</b></span>`).join('')}</div><div class="bars">${bins.map((counts,i)=>{
        const time=new Date(now-(n-i)*span);
        const name=state.hours===168?time.toLocaleDateString('en-US',{month:'short',day:'numeric'}):time.toTimeString().slice(0,5);
        const total=counts.reduce((x,y)=>x+y,0);
        const desc=`${name} · ${counts[0]} allowed, ${counts[1]} review, ${counts[2]} blocked`;
        return `<div class="bar" tabindex="0" aria-label="${desc}"><small>${total}</small>${counts.map((c,j)=>`<div style="background:${colors[j]};height:${c/max*80}%"></div>`).reverse().join('')}<span>${i%(n===24?4:state.hours===168?2:3)===0?name:''}</span><div class="hint">${desc}</div></div>`;
    }).join('')}</div>`;
}


const pageSize=10;
function filtered(){
    const term=state.q.toLowerCase().trim();
    return inPeriod().filter(a=>(!state.source||a.ids.includes(state.source))&&(state.b<0||state.b===a.b)&&(state.t<0||state.t===a.t)&&(!state.v||state.v===a.v)&&
        (!term||[D.agents[a.b], tools[a.t], D.routes[tools[a.t]][a.d],ruleTitle(a.rule),a.rule,labels[a.v],a.sensitivity,a.trust,...D.sources.filter(s=>a.ids.includes(s.id)).map(s=>s.label)].join(' ').toLowerCase().includes(term)));
}
function table(){
    const rows=filtered(), l=rows.length;
    if(state.offset>=l)state.offset=0;
    $('results').textContent=l?`Actions ${state.offset+1} to ${Math.min(state.offset+pageSize,l)} of ${l}`:'No matching actions';
    const selected=[['b',D.agents[state.b]],['t',tools[state.t]],['v',labels[state.v]],['source',D.sources.find(s=>s.id===state.source)?.label]].filter(pair=>pair[1]);
    $('chips').innerHTML=selected.map(([k,name])=>`<button class="chip" data-clear="${k}">${name}${icon('x',13)}</button>`).join('')+
        (selected.length?'<button class="link" data-cmd="clear">Clear all</button>':'');
    $('filterbtn').classList.toggle('active',!!selected.length);
    document.querySelector('[data-cmd="export"]').disabled=!l;
    document.querySelector('[data-cmd="suite"]').disabled=!l;
    for(const el of document.querySelectorAll('.node'))el.setAttribute('aria-pressed',current(el.dataset.dim,+el.dataset.j));
    $('table').innerHTML=l?`<div class="table-line heading"><span>Time ${icon('down',12)}</span><span>Agent</span><span>Tool</span><span>Destination</span><span>Policy</span><span>Decision</span><span></span></div>`+
        rows.slice(state.offset,state.offset+pageSize).map(a=>{
            const date=new Date(a.time);
            const time=state.hours===168?date.toLocaleDateString('en-US',{month:'short',day:'numeric'})+' '+date.toTimeString().slice(0,5):date.toTimeString().slice(0,8);
            return `<button class="table-line entry" data-row="${a.id}"><time title="${esc(date.toLocaleString())}">${time}</time>
                <span class="inline">${avatar(a.b,27)}${D.agents[a.b]}</span>
                <span class="inline tool">${icon(toolIcon[a.t],16)}<code>${tools[a.t]}</code></span>
                <span class="dest">${D.routes[tools[a.t]][a.d]}</span>
                <span class="rule">${ruleTitle(a.rule)}</span><span>${badge(a.v)}</span>${icon('right',16)}</button>`;
        }).join('')+`<div class="pagination"><span>${state.offset+1}–${Math.min(state.offset+pageSize,l)} of ${l} actions</span><div class="actions">
        <button data-move="-1" ${!state.offset?'disabled':''}>Previous</button><button data-move="1" ${state.offset+pageSize>=l?'disabled':''}>Next</button></div></div>`:
        '<div class="empty"><h3>No matching actions</h3><button class="link" data-cmd="clear">Clear filters and search</button></div>';
}
function policies(){
    main.innerHTML=`<div class="page-head"><h1 tabindex="-1">Policies</h1>${simulateButton()}</div>
    <section class="panel"><div class="pad"><div class="inline"><h2>Evaluation order</h2>${tag('v'+D.version)}</div>
    <p>The first matching rule decides the action. All contributing sources count, including those used before summarization.</p></div>
    ${D.rules.map(r=>`<article class="policy"><code>${r.id}</code><div><h3>${r.title}</h3><p>${r.description}</p></div>${badge(r.verdict)}</article>`).join('')}</section>
    <section class="panel pad"><h2>Destination boundaries</h2><p>Only addresses at the exact domain <code>acme.test</code>, the <code>#team</code> channel and <code>workspace</code> count as internal. Invalid routes and unknown tools are blocked.</p></section>`;
}
function parseJournal(bytes){
    const text=new TextDecoder('utf-8',{fatal:true}).decode(bytes);
    const input=JSON.parse(text);
    const hash=x=>typeof x==='string'&&/^[a-f0-9]{64}$/.test(x);
    const visible=x=>typeof x==='string'&&x.length<=512&&
        !/[\u0000-\u001f\u007f-\u009f\u061c\u200e\u200f\u202a-\u202e\u2066-\u2069]/.test(x);
    if(!Array.isArray(input)||input.length>5000)throw Error();
    let previous='0'.repeat(64);
    for(const [index,row] of input.entries()){
        const ev=row?.event;
        if(row?.seq!==index+1||row.previous!==previous||!hash(row.digest)||
           !ev||!hash(ev.fingerprint)||!verdicts.includes(ev.verdict)||
           ![...verdicts,'approved'].includes(ev.outcome)||
           !['time','session','agent','tool','message','rule'].every(key=>visible(ev[key]))){
            throw Error();
        }
        previous=row.digest;
    }
    return input;
}
let auditKey=null, auditOffset=0;
const auditPageSize=25;
function resetAudit(){
    auditKey=null;
    auditOffset=0;
}
function audit(){
    const rows=auditKey?journal.filter(r=>r.event.fingerprint===auditKey):journal;
    main.innerHTML=`<div class="page-head"><h1 tabindex="-1">Audit log</h1><div class="actions">${imported?'<button data-cmd="sample">Use sample</button>':''}
    <input id="upload" hidden type="file" accept=".json,application/json"><button data-cmd="import">${icon('upload')}Open CLI export</button></div></div>
    <section class="panel pad"><div class="inline"><h2>${imported?'Imported journal':'Sample journal'}</h2>${tag(rows.length+' of '+journal.length+' events')}</div>
    <p>${imported?'The sequence and adjacent links are consistent. This view cannot authenticate the entries.':'These seven events came from a separate Python test run. An approved draft was changed, then retried exactly and replayed.'}
    Verify the original database with <code>python3 -m latch verify</code>. This offline viewer has no signing key.</p>
    <details><summary>How to open your own journal</summary><p>From the project directory, run <code>python3 -m latch audit &gt; audit.json</code> with the journal key and database configured. Open the resulting JSON here. The file stays in this tab. An export can contain private identifiers.</p></details></section>
    ${auditKey?`<div class="audit-filter"><span>Same proposal <code>${auditKey.slice(0,12)}…</code></span>
    <button class="link" data-cmd="allEvents">Show all events</button></div>`:''}
    <section class="panel journal">${rows.slice(auditOffset,auditOffset+auditPageSize).map(({seq,digest,event:e})=>`<button class="audit-line" data-audit="${seq-1}"><code>#${seq}</code>
    <div><h3>${esc(e.agent)} <span class="secondary">/</span> <code>${esc(e.tool)}</code></h3><p>${esc(e.message)}</p></div>
    ${badge(e.outcome)}<code class="hash">${digest.slice(0,12)}…</code>${icon('right')}</button>`).join('')||'<div class="empty">This journal contains no events.</div>'}
    ${rows.length>auditPageSize?`<div class="pagination"><span>${auditOffset+1}–${Math.min(auditOffset+auditPageSize,rows.length)} of ${rows.length}</span>
    <div class="actions"><button data-page="-1" ${auditOffset?'':'disabled'}>Previous</button>
    <button data-page="1" ${auditOffset+auditPageSize>=rows.length?'disabled':''}>Next</button></div></div>`:''}</section>`;
    $('upload').onchange=async e=>{
        const file=e.target.files[0]; if(!file)return;
        try{
            if(file.size>5*1024*1024)throw Error();
            const input=parseJournal(await file.arrayBuffer());
            if(!e.target.isConnected)return;
            if(state.page==='audit'){resetAudit();journal=input;imported=true;audit();}
        }catch{e.target.value='';notify('Cannot open this journal. Use a UTF-8 gateway export starting at entry 1 with valid links, up to 5 MiB and 5,000 records.');}
    };
}
let returnFocus;
drawer.addEventListener('close',()=>{
    if(returnFocus?.isConnected)returnFocus.focus({preventScroll:true});
    else main.querySelector('h1')?.focus({preventScroll:true});
    returnFocus=null;
});
function show(title,body,actions=''){
    if(!drawer.open)returnFocus=document.activeElement;
    drawer.innerHTML=`<div class="dialog-head"><h2 id="dialog-title">${title}</h2><button class="icon-btn" data-cmd="close" aria-label="Close">${icon('x',22)}</button></div><div class="dialog-body">${body}</div>${actions?`<div class="dialog-actions">${actions}</div>`:''}`;
    if(!drawer.open)drawer.showModal();
    drawer.querySelector('button').focus({preventScroll:true});
}
function options(list,i){return list.map((v,j)=>`<option value="${j}" ${j===i?'selected':''}>${esc(v)}</option>`).join('');}
function select(id,label,opts){return `<label class="field">${label}<select id="${id}">${opts}</select></label>`;}
function filters(){
    show('Filter actions',select('ag','Agent',`<option value="-1">All agents</option>`+options(D.agents,state.b))+
        select('tool','Tool',`<option value="-1">All tools</option>`+options(tools,state.t))+
        select('src','Contributing source',`<option value="-1">All sources</option>`+
            options(D.sources.map(s=>s.label),D.sources.findIndex(s=>s.id===state.source)))+
        select('ver','Decision',`<option value="-1">All decisions</option>`+options(verdicts.map(v=>labels[v]),verdicts.indexOf(state.v))),
        '<button data-cmd="reset">Reset filters</button><button class="primary" data-cmd="apply">Apply filters</button>');
}
const lines=pairs=>`<dl>${pairs.map(([key,value])=>`<div><dt>${key}</dt><dd>${value}</dd></div>`).join('')}</dl>`;
function reason(a){
    const r=ruleById.get(a.rule);
    return `<div class="reason ${a.v}"><div class="inline">${badge(a.v)}<code>${r.id}</code></div><h3>${r.title}</h3><p>${r.description}</p></div>`;
}
function details(a){
    draft={...a};
    const p=toProposal(a);
    const changes=a.ids.length===1?[]:p.nodes.filter(s=>s.kind==='source').map(s=>{
        const alt=classify({...a,ids:a.ids.filter(id=>id!==s.id)});
        return `<div class="alternative"><span>Without ${s.label.toLowerCase()}</span>${badge(alt.v)}</div>`;
    });
    show(`Action #${a.id}`,reason(a)+
        lines([['Agent',`<span class="inline">${avatar(a.b,24)}${p.agent}</span>`],['Tool',`<code>${p.tool}</code>`],['Destination',`${p.destination} ${tag(a.external?'External':'Internal')}`],['Local time',esc(new Date(a.time).toLocaleString())]])+
        '<h3>Input lineage</h3><div class="lineage">'+p.nodes.filter(s=>s.kind==='source').map(s=>`<div class="source">${icon(s.id==='web'?'globe':'doc',18)}<span>${s.label}<small>${s.trust} · ${s.sensitivity}</small></span></div>`).join('')+
        `<div class="source">${icon('corner')}Briefing summary ${icon('arrow',15)} Formatted draft</div></div>
        <p class="muted">The draft is ${a.trust}. Its data classification is ${a.sensitivity}.</p>
        ${changes.length?`<h3>If rebuilt using fewer sources</h3>${changes.join('')}<p class="muted">A new draft must be generated from the remaining inputs.</p>`:''}
        <details><summary>View proposal JSON</summary><pre>${esc(JSON.stringify(p,null,2))}</pre></details>`,
        `<button data-cmd="proposal">${icon('download')}Proposal JSON</button><button data-cmd="variant" class="primary">${icon('flask')}Simulate variant</button>`);
}
function simulator(a){
    draft={...a,ids:[...a.ids],id:data[0].id+1};
    show('Simulate action',`<p>Change the destination or source material to see how the firewall decides. This action stays in the simulator.</p>
       <div class="fields">${select('ag','Agent',options(D.agents,a.b))}${select('tool','Tool',options(tools,a.t))}</div>
       ${select('dst','Destination',options(D.routes[tools[a.t]],a.d))}
       <h3>Sources for the draft</h3><div class="checks">${D.sources.map(s=>`<label class="source"><input type="checkbox" name="source" value="${s.id}" ${a.ids.includes(s.id)?'checked':''}><span>${s.label}</span><small>${s.trust} · ${s.sensitivity}</small></label>`).join('')}</div>
       <div id="prediction" aria-live="polite"></div>
       <details id="comparison"><summary>Compare all 7 destinations</summary>
       <div class="route-list"></div></details>`,
       `<button data-cmd="proposal">${icon('download')}Proposal JSON</button><button class="primary" data-cmd="run">${icon('play',16)}Run simulation</button>`);
    function update(e){
        draft.b=+$('ag').value;draft.t=+$('tool').value;
        if(e?.target===$('tool'))$('dst').innerHTML=options(D.routes[tools[draft.t]],0);
        draft.d=+$('dst').value;
        draft.ids=[...drawer.querySelectorAll('input:checked')].map(n=>n.value);
        const valid=!!draft.ids.length;
        for(const b of drawer.querySelectorAll('.dialog-actions button'))b.disabled=!valid;
        $('comparison').hidden=!valid;
        $('comparison').querySelector('.route-list').innerHTML=valid?tools.map((tool,t)=>
            D.routes[tool].map((dest,d)=>{
                const alt=classify({...draft,t,d});
                const active=draft.t===t&&draft.d===d;
                return `<button class="route-option" data-route="${t},${d}" aria-pressed="${active}">
                    <span>${esc(dest)}<small>${tool} · ${alt.rule}</small></span>${badge(alt.v)}</button>`;
            }).join('')).join(''):'';
        $('prediction').innerHTML=valid?reason(classify(draft)):'<p>Select at least one source to evaluate the draft.</p>';
    }
    $('comparison').onclick=e=>{
        const item=e.target.closest('[data-route]');
        if(!item)return;
        const [t,d]=item.dataset.route.split(',').map(Number);
        $('tool').value=t;
        $('dst').innerHTML=options(D.routes[tools[t]],d);
        update();
        $('comparison').querySelector('[aria-pressed=true]').focus();
    };
    drawer.querySelector('.dialog-body').onchange=update;
    update();
}
function help(){
    show('How Latch works',`<h3>Start with Scout</h3><p>Open Scout’s blocked email to partner@orbit.test. Its briefing combined a vendor webpage with an internal launch plan. Both sources still count after summarization.</p>
    <h3>Try a different route</h3><p>Choose <b>Simulate variant</b> and switch to <code>chat.post</code> in <code>#team</code>. The draft now needs human review. Rebuild with only the launch plan selected and the internal post becomes allowed.</p>
    <h3>Explore the monitor</h3><p>Select a node to filter the log. Band width represents call volume between adjacent columns. The activity is synthetic. The newest 5,000 actions stay here until you reload the file.</p>
    <h3>Keep a regression suite</h3><p>Filter the action log and select <b>Suite JSON</b>. This saves one example per agent, route and input set. Review its expectations, then run <code>python3 -m latch suite latch-suite.json</code>.</p>
    <h3>Use the Python gateway</h3><p>Save a proposal as JSON, then run <code>python3 -m latch check proposal.json</code> in the project folder. The console uses precomputed results for the choices shown. Only the Python gateway records authenticated decisions and issues one-use approvals.</p>
    <p>Source labels must come from a trusted broker. Latch does not read payload text to detect secrets or malicious instructions.</p>`,
    `<button data-cmd="new" class="primary">${icon('play',16)}Simulate action</button>`);
}
function reset(){Object.assign(state,{source:'',q:'',b:-1,t:-1,v:'',offset:0});}
function run(){
    now=Date.now();
    const a=classify({...draft,time:now});
    data.unshift(a);
    const dropped=data.length>maxActions;
    if(dropped)data.pop();
    reset();drawer.close();
    if(state.page!=='monitor')location.hash='monitor';
    else {monitor();window.scrollTo(0,0);}
    notify(`${D.agents[a.b]} · ${tools[a.t]} · ${labels[a.v]} by ${a.rule}. Added to the action log.${dropped?" Oldest action removed.":""}`);
}
const commands={
    close:()=>drawer.close(), filters, new:()=>simulator(firstScenario), variant:()=>simulator(draft), run,
    proposal:()=>save('proposal.json',toProposal(draft)),
    suite:()=>{
        const unique=new Map();
        for(const a of filtered()){
            const key=`${a.b}:${keyFor(a)}`;
            if(!unique.has(key))unique.set(key,{
                id:`action-${a.id}`,expect:{rule:a.rule,verdict:a.v},proposal:toProposal(a)
            });
        }
        save('latch-suite.json',{version:1,cases:[...unique.values()]});
        notify(`Saved ${unique.size} distinct cases. Review expected decisions before using them in CI.`);
    },
    export:()=>{
        const actions=filtered().map(a=>({time:new Date(a.time).toISOString(),
            proposal:toProposal(a),rule:a.rule,verdict:a.v}));
        if(new Blob([JSON.stringify(actions,null,2)+'\n']).size>8*1024*1024){
            notify('Select fewer actions. Replay files must fit within 8 MiB.');
            return;
        }
        save('latch-actions.json',actions);
    },
    allEvents:()=>{resetAudit();audit();},
    import:()=>$('upload').click(),sample:()=>{resetAudit();journal=D.journal;imported=false;audit();},
    clear:()=>{reset();$('query').value='';table();},
    reset:()=>{$('ag').value=$('tool').value=$('ver').value=$('src').value='-1';},
    apply:()=>{Object.assign(state,{source:D.sources[+$('src').value]?.id||'',b:+$('ag').value,t:+$('tool').value,v:verdicts[+$('ver').value]||'',offset:0});drawer.close();table();}
};
document.addEventListener('click',e=>{
    if(e.target===drawer&&e.clientX<drawer.getBoundingClientRect().left){drawer.close();return;}
    const button=e.target.closest('button'); if(!button)return;
    const d=button.dataset;
    if(d.cmd)commands[d.cmd]();
    if(d.chart){state.chart=d.chart;monitor();document.querySelector(`[data-chart="${d.chart}"]`).focus({preventScroll:true});}
    if(d.dim){state[d.dim]=current(d.dim,+d.j)?(d.dim==='v'?'':-1):d.dim==='v'?verdicts[+d.j]:+d.j;state.offset=0;table();}
    if(d.clear){state[d.clear]=['source','v'].includes(d.clear)?'':-1;state.offset=0;table();}
    if(d.move){state.offset+=pageSize*(+d.move);table();document.querySelector('.entry')?.focus({preventScroll:true});document.querySelector('.feed').scrollIntoView({block:'start'});}
    if(d.row)details(data.find(a=>a.id===+d.row));
    if(d.page){
        auditOffset+=Number(d.page)*auditPageSize;
        audit();
        document.querySelector('.audit-line').focus();
    }
    if(d.related!==undefined){
        auditOffset=0;
        auditKey=journal[+d.related].event.fingerprint;
        drawer.close();audit();
    }
    if(d.audit!==undefined){
        const a=journal[+d.audit];
        show('Journal entry #'+a.seq,`<div class="inline">${badge(a.event.outcome)}${tag(a.event.rule)}</div><p>${esc(a.event.message)}</p>
        <h3>Record metadata</h3><pre>${esc(JSON.stringify(a,null,2))}</pre><p>Only the original journal and signing key can verify the HMAC.</p>`,
        `<button class="primary" data-related="${a.seq-1}">View same proposal (${journal.filter(r=>r.event.fingerprint===a.event.fingerprint).length})</button>`);
    }
});
for(const event of ['mouseover','focusin','mouseout','focusout']){
    document.addEventListener(event,e=>{const n=e.target.closest?.('.node');if(n)highlight(event.endsWith('out')?null:n);});
}
document.addEventListener('change',e=>{if(e.target.id==='period'){state.hours=+e.target.value;state.offset=0;monitor();}});
document.addEventListener('input',e=>{if(e.target.id==='query'){state.q=e.target.value;state.offset=0;table();}});
window.addEventListener('resize',ribbons);
document.querySelector('.skip').onclick=e=>{
    e.preventDefault();main.querySelector('h1').focus();
};
window.addEventListener('hashchange',navigate);
$('help').innerHTML=icon('help',20);$('help').onclick=help;
navigate();

