"""Writes a self-contained HTML season report. AI text is untrusted, so the page only uses textContent."""
import json
import math

from engine import CALENDAR

PAGE = r"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Kayak Club League</title>
<style>
:root{--bg:#eef4f5;--card:#fff;--ink:#10262d;--dim:#58717a;--line:#d5e2e5;--claude:#b34a17;--codex:#08756b;--ctl:#2a78d6;--atl:#eb6834;--tsb:#1baf7a}
@media(prefers-color-scheme:dark){:root{--bg:#0c171b;--card:#13242a;--ink:#e6f1f3;--dim:#93abb2;--line:#243b43;--claude:#f08a55;--codex:#3fc4b5;--ctl:#3987e5;--atl:#d95926;--tsb:#199e70}}
*{box-sizing:border-box}body{margin:0;padding:16px;background:var(--bg);color:var(--ink);font:15px/1.5 system-ui,sans-serif}
main{max-width:1050px;margin:auto}h1{margin:0}h2{margin:0 0 10px;font-size:17px}h3{font-size:15px}.dim{color:var(--dim)}
section{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:16px;margin-top:16px;overflow-x:auto}
table{width:100%;border-collapse:collapse}td,th{padding:5px 8px;border-bottom:1px solid var(--line);text-align:left;white-space:nowrap}
.claude{color:var(--claude);font-weight:700}.codex{color:var(--codex);font-weight:700}
.two{display:grid;grid-template-columns:repeat(auto-fit,minmax(300px,1fr));gap:16px;margin-top:16px}.two section{margin:0}
svg{width:100%;height:auto}select,button{font:inherit;padding:4px 8px;background:var(--card);color:var(--ink);border:1px solid var(--line);border-radius:6px}
.scroll{overflow-x:auto;max-width:100%}td.wrap{white-space:normal;min-width:280px}
.key{display:inline-block;width:18px;height:3px;vertical-align:middle;margin:0 6px 0 14px}.key:first-child{margin-left:0}
ul{padding-left:18px;margin:6px 0}.err{color:#d33}summary{cursor:pointer;font-weight:600;padding:4px 0}
</style></head><body><main>
<h1>Kayak Club League</h1><div id="sub" class="dim"></div>
<section><h2>Standings</h2><table id="table"></table></section>
<section><h2>National team</h2><div id="national"></div></section>
<section><h2>Championship points over time</h2><div id="chart"></div>
<div class="dim"><span class="claude">&#9632; Claude</span> &nbsp; <span class="codex">&#9632; Codex</span> &nbsp; grey: code-run clubs</div></section>
<section><h2>AI squad training load over months</h2>
<div class="dim">Squad averages after each month's turn. CTL is fitness, ATL is recent load, TSB (CTL &minus; ATL) is form.</div>
<div id="legend"></div><div id="loadcharts"></div></section>
<section><h2>Month by month</h2><button id="prev">&larr;</button> <select id="pick"></select> <button id="next">&rarr;</button></section>
<div class="two" id="coaches"></div>
<div id="training"></div>
<section id="racebox"><h2 id="racetitle">Meet</h2><div id="races"></div></section>
<section><h2>Current AI squads</h2><div id="squads"></div></section>
</main>
<script id="data" type="application/json">__DATA__</script>
<script>
const D=JSON.parse(document.getElementById('data').textContent);
const $=id=>document.getElementById(id);
function el(tag,text,cls){const e=document.createElement(tag);if(text!==undefined)e.textContent=text;if(cls)e.className=cls;return e}
function row(t,cells,tag='td',cls){const r=el('tr',undefined,cls);cells.forEach(c=>r.append(el(tag,c)));t.append(r)}
const eventName=ev=>{const [g,c,d]=ev.split('_');return `${g==='M'?"Men's":"Women's"} ${c} ${d} m`};
const clock=s=>s<60?s.toFixed(2):`${Math.floor(s/60)}:${(s%60).toFixed(2).padStart(5,'0')}`;
const when=(season,turn)=>`Season ${season}, ${D.calendar[turn][0]}`;
$('sub').textContent=(D.demo?'DEMO (no AI: stand-in rules played both AI seats). ':'')+`Seed ${D.seed}. ${D.finished?'Final result.':'Match in progress.'} `+D.champions.map(c=>`Season ${c.season} champion: ${c.club}.`).join(' ');
row($('table'),['#','Club','Run by','Points','Titles','Gold / Silver / Bronze','National places','Reputation','Money'],'th');
D.standings.forEach((c,i)=>row($('table'),[i+1,c.name,D.ai[c.id]?'AI':'Code',c.points,c.titles,c.medals.join(' / '),c.national_places,Math.round(c.reputation),c.money.toLocaleString()],'td',D.ai[c.id]?c.id:''));
if(!D.national_teams.length)$('national').append(el('p','Chosen at the April trials: the first 2 boats in each final.','dim'));
D.national_teams.slice().reverse().forEach((n,k)=>{const box=el('details');box.open=k===0;box.append(el('summary',`Season ${n.season} team`));const t=el('table');row(t,['Race','Place 1','Place 2'],'th');
for(const ev in n.events){const tr=el('tr');tr.append(el('td',eventName(ev)));[0,1].forEach(i=>{const p=n.events[ev][i];tr.append(el('td',p?`${p.crew.join(', ')} (${p.club})`:'-',p&&D.ai[p.club_id]?p.club_id:''))});t.append(tr)}box.append(t);$('national').append(box)});
(function(){const NS='http://www.w3.org/2000/svg',W=900,H=300,s=document.createElementNS(NS,'svg');s.setAttribute('viewBox',`0 0 ${W} ${H}`);
const h=D.history;if(!h.length)return;const max=Math.max(10,...h.flatMap(t=>Object.values(t.clubs).map(c=>c.points)));
const x=i=>40+i*(W-50)/Math.max(1,h.length-1),y=v=>H-20-v*(H-30)/max;
function add(tag,a){const e=document.createElementNS(NS,tag);for(const k in a)e.setAttribute(k,a[k]);s.append(e);return e}
[0,.5,1].forEach(f=>{add('line',{x1:40,x2:W-10,y1:y(max*f),y2:y(max*f),stroke:'var(--line)'});add('text',{x:0,y:y(max*f)+4,fill:'var(--dim)','font-size':12}).textContent=Math.round(max*f)});
Object.keys(h[0].clubs).sort((a,b)=>!!D.ai[a]-!!D.ai[b]).forEach(id=>{const p=add('polyline',{points:h.map((t,i)=>`${x(i)},${y(t.clubs[id].points)}`).join(' '),fill:'none',stroke:D.ai[id]?`var(--${id})`:'var(--dim)','stroke-width':D.ai[id]?3.5:1,opacity:D.ai[id]?1:.45});
const t=document.createElementNS(NS,'title');t.textContent=D.names[id];p.append(t)});$('chart').append(s)})();
D.log.forEach((e,i)=>{const meet=D.calendar[e.turn][2];const o=el('option',when(e.season,e.turn)+(meet?` - ${meet}`:''));o.value=i;$('pick').append(o)});
const num=v=>String(Math.round(v*100)/100);
function describe(w){const parts=[];if(w.warmup_min)parts.push(`${num(w.warmup_min)}' warm-up`);
w.sets.forEach(s=>parts.push((s.reps>1?`${s.reps} x `:'')+`${num(s.work_min)}' Z${s.zone}`+(s.reps>1&&s.rest_min?` / ${num(s.rest_min)}' rest`:'')));
if(w.cooldown_min)parts.push(`${num(w.cooldown_min)}' cool-down`);return `${w.mode}: ${parts.join(', ')}`}
function table(box,title,head){box.append(el('h3',title));const wrap=el('div',undefined,'scroll'),t=el('table');row(t,head,'th');wrap.append(t);box.append(wrap);return t}
const WEEKS=[1,2,3,4];
function showTraining(e){$('training').replaceChildren();
for(const id in D.ai){const box=el('section'),title=el('h2',`Training, ${when(e.season,e.turn)}: `);title.append(el('span',D.ai[id],id));box.append(title);$('training').append(box);
const snap=(e.training||{})[id];if(!snap){box.append(el('p','No training snapshot was saved for this month.','dim'));continue}
const who=a=>[a.name,a.gender==='M'?'Men':'Women'];
let t=table(box,'Weekly plans',['Athlete','Squad',...[1,2,3,4,5,6,7].map(d=>`Day ${d}`),...WEEKS.map(n=>`Load wk ${n}`),'Note']);
snap.athletes.forEach(a=>row(t,[...who(a),...a.week.map(d=>d.split('+').join(' + ')),...a.load.map(f=>f.toFixed(2)),a.source==='out'?'Injured or ill: rested':a.source==='default'?'Default plan':'-']));
box.append(el('div','These are the plans actually trained. A load factor scales every session in that week.','dim'));
t=table(box,'Load and form after this month',['Athlete','Squad',...WEEKS.map(n=>`TRIMP wk ${n}`),'CTL','ATL','TSB','Fatigue','Load ratio','Monotony']);
snap.athletes.forEach(a=>row(t,[...who(a),...a.weekly_trimp,a.ctl.toFixed(1),a.atl.toFixed(1),a.tsb.toFixed(1),a.fatigue,a.ratio.toFixed(2),a.monotony.toFixed(1)]));
box.append(el('div',"Weekly TRIMP is training only; CTL, ATL and fatigue also include any racing. Load ratio compares a week with the average of the 3 weeks before it; the month's highest is shown.",'dim'));
t=table(box,'Workout library',['Workout','Structure','Minutes','TRIMP men','TRIMP women']);
Object.entries(snap.library).forEach(([name,w])=>{row(t,[name,describe(w),w.minutes,w.trimp_men,w.trimp_women]);t.lastChild.children[1].className='wrap'})}}
(function(){const NS='http://www.w3.org/2000/svg',W=900,H=240,L=40,R=50,series=[['ctl','CTL'],['atl','ATL'],['tsb','TSB']];
const mean=(snap,k)=>snap.athletes.reduce((sum,a)=>sum+a[k],0)/snap.athletes.length;
const avg={};for(const id in D.ai)avg[id]=D.log.map(e=>{const snap=(e.training||{})[id];return snap?Object.fromEntries(series.map(([k])=>[k,mean(snap,k)])):null});
const all=Object.values(avg).flat().filter(Boolean).flatMap(p=>series.map(([k])=>p[k]));
if(!all.length){$('loadcharts').append(el('p','No training data yet.','dim'));return}
series.forEach(([k,label])=>{const key=el('span',undefined,'key');key.style.background=`var(--${k})`;$('legend').append(key,el('span',label))});
// Both clubs share one scale so the two charts can be compared directly.
const lo=Math.floor(Math.min(0,...all)/10)*10,hi=Math.ceil(Math.max(10,...all)/10)*10;
const x=i=>L+i*(W-L-R)/Math.max(1,D.log.length-1),y=v=>H-22-(v-lo)*(H-34)/(hi-lo);
for(const id in D.ai){$('loadcharts').append(el('h3',D.ai[id],id));const s=document.createElementNS(NS,'svg');s.setAttribute('viewBox',`0 0 ${W} ${H}`);s.setAttribute('role','img');s.setAttribute('aria-label',`${D.ai[id]}: squad average CTL, ATL and TSB by month`);
function add(tag,a,text){const e=document.createElementNS(NS,tag);for(const k in a)e.setAttribute(k,a[k]);if(text!==undefined)e.textContent=text;s.append(e);return e}
const ticks=[lo,0,hi/2,hi];
[...new Set(ticks)].forEach(v=>{add('line',{x1:L,x2:W-R,y1:y(v),y2:y(v),stroke:v===0?'var(--dim)':'var(--line)'});add('text',{x:0,y:y(v)+4,fill:'var(--dim)','font-size':12},Math.round(v))});
const step=Math.max(1,Math.ceil(D.log.length/8));
D.log.forEach((e,i)=>{if(i%step===0)add('text',{x:x(i),y:H-5,fill:'var(--dim)','font-size':12,'text-anchor':i?'middle':'start'},`S${e.season} ${D.calendar[e.turn][0].slice(0,3)}`)});
const ends=[];
series.forEach(([k,label])=>{const pts=avg[id].map((p,i)=>p&&{i,v:p[k]}).filter(Boolean);if(!pts.length)return;
add('polyline',{points:pts.map(p=>`${x(p.i)},${y(p.v)}`).join(' '),fill:'none',stroke:`var(--${k})`,'stroke-width':2});
pts.forEach(p=>{const dot=add('circle',{cx:x(p.i),cy:y(p.v),r:4,fill:`var(--${k})`,stroke:'var(--card)','stroke-width':1.5});const tip=document.createElementNS(NS,'title');tip.textContent=`${when(D.log[p.i].season,D.log[p.i].turn)}: ${label} ${p.v.toFixed(1)}`;dot.append(tip)});
ends.push({label,x:x(pts[pts.length-1].i),y:y(pts[pts.length-1].v)})});
// Push the end labels apart so close lines stay readable.
ends.sort((a,b)=>a.y-b.y).forEach((p,i)=>{if(i)p.y=Math.max(p.y,ends[i-1].y+13);add('text',{x:p.x+9,y:p.y+4,fill:'var(--ink)','font-size':12},p.label)});
$('loadcharts').append(s)}
const box=el('details'),wrap=el('div',undefined,'scroll'),t=el('table');box.append(el('summary','Table of squad averages'));
row(t,['Month',...Object.keys(D.ai).flatMap(id=>series.map(([,label])=>`${D.ai[id]} ${label}`))],'th');
D.log.forEach((e,i)=>row(t,[when(e.season,e.turn),...Object.keys(D.ai).flatMap(id=>series.map(([k])=>avg[id][i]?avg[id][i][k].toFixed(1):'-'))]));
wrap.append(t);box.append(wrap);$('loadcharts').append(box)})();
function list(box,label,items){if(!items.length)return;box.append(el('b',label));const u=el('ul');items.forEach(t=>u.append(el('li',t)));box.append(u)}
function show(i){const e=D.log[i];if(!e)return;$('pick').value=i;$('coaches').replaceChildren();
for(const id in D.ai){const d=e.decisions[id]||{},b=el('section');b.append(el('h2',D.ai[id],id));
if(e.errors[id])b.append(el('p',e.errors[id],'err'));
b.append(el('p',String(d.reasoning||(D.demo?'Demo stand-in: no reasoning.':''))));list(b,'What happened',e.news[id]||[]);$('coaches').append(b)}
showTraining(e);
const r=D.results.find(r=>r.season===e.season&&r.turn===e.turn);$('racebox').hidden=!r;$('races').replaceChildren();
if(r){$('racetitle').textContent=`${r.name} - ${r.conditions}`+(r.points_multiplier>1?' (double points)':'');
for(const ev in r.events){const box=el('details');const lanes=r.events[ev];box.append(el('summary',eventName(ev)+(lanes.length&&!lanes[0].status?` - won by ${lanes[0].crew.join(', ')} (${lanes[0].club})`:'')));
const t=el('table');row(t,['Place','Club','Crew','Result','Last round','Points'],'th');
lanes.forEach(l=>row(t,[l.place,l.club,l.crew.join(', '),l.status||clock(l.time),l.reached,l.points],'td',D.ai[l.club_id]?l.club_id:''));box.append(t);$('races').append(box)}}}
$('pick').onchange=()=>show(+$('pick').value);
$('prev').onclick=()=>show(Math.max(0,+$('pick').value-1));$('next').onclick=()=>show(Math.min(D.log.length-1,+$('pick').value+1));
for(const id in D.ai){$('squads').append(el('h3',D.ai[id],id));const t=el('table');row(t,['Athlete','Squad','Age','Sprint','Endurance','Technique','Strength','Fatigue','Months out','National team'],'th');
D.squads[id].forEach(a=>row(t,[a.name,a.gender==='M'?'Men':'Women',a.age,...['sprint','endurance','technique','strength','fatigue'].map(k=>Math.round(a[k])),a.injured||'-',a.national?'Yes':'-']));$('squads').append(t)}
show(D.log.length-1);
</script></body></html>"""


def _finite(value):
    """A browser cannot read NaN or Infinity, so they become null."""
    if isinstance(value, float) and not math.isfinite(value):
        return None
    if isinstance(value, dict):
        return {k: _finite(x) for k, x in value.items()}
    if isinstance(value, (list, tuple)):
        return [_finite(x) for x in value]
    return value


def write_report(world, record, ai_clubs, path):
    keys = ("id", "name", "points", "titles", "medals", "national_places", "reputation", "money")
    data = {
        "seed": record["seed"], "demo": record["demo"], "finished": world.finished, "ai": ai_clubs,
        "calendar": CALENDAR, "names": {cid: c["name"] for cid, c in world.clubs.items()},
        "standings": [{k: c[k] for k in keys} for c in world.standings()],
        "champions": world.champions, "national_teams": world.national_teams,
        "history": world.history, "results": world.results,
        "log": record["log"], "squads": {cid: world.clubs[cid]["athletes"] for cid in ai_clubs},
    }
    # Escaping "<" keeps any text inside the data from closing the script tag.
    data = _finite(data)
    path.write_text(PAGE.replace("__DATA__", json.dumps(data).replace("<", "\\u003c")), encoding="utf-8")
