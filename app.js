const $=i=>document.getElementById(i),names=['Maya','Chris']
function fit(){document.querySelector('main').style.zoom=Math.min(innerWidth/1600,innerHeight/900)}
window.onresize=fit;fit()
let state,picks=[false,false],pending=[false,false],res=[null,null],monitor=false,timer,again=false
async function api(url,data){let r=await fetch('/'+url,data?{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data)}:{});return {...await r.json(),status:r.status}}
function view(i){monitor=i;$('s').className=i?'':'on';$('m').className=i?'on':'';$('cards').style.display=i?'none':'grid';$('monitor').hidden=!i;render()}
function row(...a){return '<div class="line">'+a.map(x=>'<span>'+x+'</span>').join('')+'</div>'}
function escapeText(v){return String(v).replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;')}
function render(){
 if(!state)return
 let finished=res.filter(Boolean).length,busy=pending.some(Boolean)
 // A fresh tab has no in-memory responses. The committed seats still exist.
 const sold=state.tickets.length>0
 const restored=sold && !finished && !busy
 $('over').textContent=monitor?'PostgreSQL 16   /   public.tickets':'DAWN    /    MAIN FLOOR'
 $('title').textContent=monitor?'Sales in the database':busy?'Issuing tickets':restored?'Seat sold':finished?'Purchase results':'Last seat'
 $('flag').innerHTML='<i class="dot"></i> '+(state.count==1?'Server A':'Servers A + B')
 $('cards').innerHTML=names.map((name,i)=>{
 let r=res[i],b='<div class="buyer"><b><span class="avatar">'+name[0]+'</span>'+name+'</b><span class="mono dim">'+(r?'Server '+r.node:'Buyer 0'+(i+1))+'</span></div>'
 if(!r&&!pending[i]&&sold){
    const owned=state.tickets.find(t=>t[1]===name)
    b+='<div class="center"><b>'+(owned?'Ticket #'+String(owned[0]).padStart(4,'0'):'Seat taken')+'</b><span class="dim">B12 · Start a new run to reset</span></div>'
 }
 if(!r&&!pending[i]&&!sold)b+='<div class="map"><div class="screen">STAGE</div><div class="seats">'+Array.from({length:21},(_,j)=>j==10?'<button onclick="selectSeat('+i+')" class="free '+(picks[i]?'chosen':'')+'" id="seat'+i+'">12</button>':'<div class="chair"></div>').join('')+'</div></div><div class="seat"><b>'+(picks[i]?'Row B &nbsp; / &nbsp; Seat 12':'Select a seat')+'</b><span>PLN 149</span></div><button id="buy'+i+'" class="buy" '+(picks[i]?'':'disabled')+' onclick="send('+i+')">Buy ticket</button>'
 if(pending[i])b+='<div class="center"><div class="spin"></div><b>Saving…</b><span class="dim">Row B &nbsp; / &nbsp; Seat 12</span></div>'
 if(r&&!r.ticket)b+='<div class="center flash"><span class="tag red">HTTP '+r.status+'</span><b>Seat taken</b><span class="dim">No ticket issued.</span></div>'
 if(r&&r.ticket)b='<div class="ticket"><div class="row"><strong>'+name+'</strong><span class="tag">DAWN &nbsp; / &nbsp; SEP 18</span></div><div class="cut"></div><div class="row"><div><div class="tag">Seat</div><div class="big">B12</div></div><div style="text-align:right"><div class="tag">Ticket</div><strong>#'+String(r.ticket).padStart(4,'0')+'</strong></div></div><div class="cut"></div><div class="barcode">'+Array.from({length:72},(_,k)=>'<i style="width:'+(1+((k*13+r.ticket*7+k*k)%8))+'px"></i>').join('')+'</div><div class="row mono" style="margin-top:11px">Server '+r.node+' <b>201 &nbsp; ✓</b></div></div>'
 return '<div class="card '+(i?'chris':'maya')+'">'+b+'</div>'
 }).join('')
 let rows=state.tickets||[],wait=state.waiting||[]
 $('monitor').innerHTML='<div class="table">'+row('Ticket ID','Buyer','Seat','Event')+(rows.length?rows.slice(0,2).map(([id,name,seat])=>row('#'+id,escapeText(name),seat,'#'+state.event)).join(''):'<p class="dim">No tickets yet</p>')+'</div><p class="tag dim">pg_stat_activity &nbsp; / &nbsp; Waiting to write</p><div class="table">'+row('Server','DB PID','Query','Lock')+(wait.length?wait.slice(0,2).map(([id,pid,w])=>row(id,pid,'INSERT',w)).join(''):'<p class="dim">No pending writes</p>')+'</div>'
 $('status').textContent=state.paused?'Paused   /   waiting to INSERT: '+wait.length:(sold||finished)?'Tickets saved: '+rows.length:'B12   /   1 seat available'
 $('caption').textContent='Run #'+state.event+'   ·   '+(state.mode=='local'?'Process-local lock':'Unique seat per event')+'   ·   No payments   ·   Local lab'
 let release=state.paused&&(busy||state.active>0)
 let reset=sold||finished===2
 $('go').textContent=release?'Release lock →':reset?'New run ↻':'Buy both at once →'
 $('go').disabled=!release&&(busy||(!reset&&(finished===1||!picks.every(Boolean))))
 $('go').onclick=release?unpause:reset?start:both
 $('start').disabled=busy
 if(state.mode==='replay'){
   $('status').textContent='Click New run to return to sales'
   for(let b of document.querySelectorAll('#cards button,#go'))b.disabled=true
 }
}
function selectSeat(i){picks[i]=!picks[i];render()}
async function sync(){let s=await api('state');if(!state||s.event>=state.event){state=s;render()}}
async function start(){
 clearInterval(timer);timer=null;let r=await api('start',{count:+$('count').value,mode:$('mode').value,paused:$('pause').checked})
 if(r.status!==200)return
 picks=[false,false];res=[null,null];pending=[false,false];again=false;await sync();view(0)
}
async function send(i){
 if(pending[i]||res[i]||state.tickets.length)return
 pending[i]=true;render()
 if(state.paused&&!timer)timer=setInterval(async()=>{let s=await api('state');if(s.event===state.event&&s.paused&&s.waiting.length!==state.waiting.length){state=s;render()}},220)
 let r=await api('buy',{buyer:names[i],event:state.event})
 pending[i]=false;res[i]=r
 if(!pending.some(Boolean)){clearInterval(timer);timer=null;await sync()}
 else if(!state.paused)render()
}
function both(){send(0);send(1)}
async function unpause(){clearInterval(timer);timer=null;await api('release',{});await sync()
 for(let n=0;state.active>0 && n<100;n++){
   await new Promise(resolve=>setTimeout(resolve,80))
   await sync()
 }}
async function init(){await sync();$('count').value=state.count;$('mode').value=state.mode==='replay'?'unique':state.mode;$('pause').checked=state.paused;if(state.paused){$('go').disabled=false;$('go').onclick=unpause;$('go').textContent='Release lock →'}}
init()
const ctx=document.querySelector('canvas').getContext('2d')
function wave(t){
 t/=1350
 let grad=ctx.createLinearGradient(0,60,0,500);grad.addColorStop(0,'#ffb55c');grad.addColorStop(.55,'#ff5826');grad.addColorStop(1,'#271224');ctx.fillStyle=grad;ctx.fillRect(0,0,420,625)
 ctx.fillStyle='#ffde9a';ctx.beginPath();ctx.arc(218,303,95,0,Math.PI*2);ctx.fill()
 for(let n=0;n<47;n++){
  ctx.beginPath();for(let x=-3;x<=425;x+=3){let y=291+n*5.5+Math.cos(x/73+t+n*.098)*37+Math.sin(x/39-t*.52+n*.13)*19-Math.exp(-(((x-80-n*6)/64)**2))*74+Math.cos(x/10+t)*2
  ctx.lineTo(x,y)}
  ctx.lineTo(425,630);ctx.lineTo(-3,630);ctx.closePath();ctx.fillStyle='#1b1220';ctx.fill();ctx.strokeStyle='rgba(255,131,75,'+(.98-n/48)+')';ctx.lineWidth=1.6;ctx.stroke()
 }
 requestAnimationFrame(wave)
}wave(0)