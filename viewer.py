"""Writes a self-contained HTML season report. AI text is untrusted, so the page only uses textContent."""
import json
import math

from engine import CALENDAR, JUNIOR_MAX_AGE, NATIONAL_PLACES, STANDARD, week_info

PAGE = r"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Kayak Club League</title>
<style>
:root{--bg:#eef4f5;--card:#fff;--ink:#10262d;--dim:#58717a;--line:#d5e2e5;--claude:#b34a17;--codex:#08756b;--gemini:#2b5fc7;--ctl:#2a78d6;--atl:#eb6834;--tsb:#1baf7a;--meet:#9aaeb4}
@media(prefers-color-scheme:dark){:root{--bg:#0c171b;--card:#13242a;--ink:#e6f1f3;--dim:#93abb2;--line:#243b43;--claude:#f08a55;--codex:#3fc4b5;--gemini:#7fa8ff;--ctl:#3987e5;--atl:#d95926;--tsb:#199e70;--meet:#4f6870}}
*{box-sizing:border-box}body{margin:0;padding:16px;background:var(--bg);color:var(--ink);font:15px/1.5 system-ui,sans-serif}
main{max-width:1050px;margin:auto}h1{margin:0}h2{margin:0 0 10px;font-size:17px}h3{font-size:15px}.dim{color:var(--dim)}
section{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:16px;margin-top:16px;overflow-x:auto}
table{width:100%;border-collapse:collapse}td,th{padding:5px 8px;border-bottom:1px solid var(--line);text-align:left;white-space:nowrap}
.claude{color:var(--claude);font-weight:700}.codex{color:var(--codex);font-weight:700}.gemini{color:var(--gemini);font-weight:700}
.two{display:grid;grid-template-columns:repeat(auto-fit,minmax(300px,1fr));gap:16px;margin-top:16px}.two section{margin:0}
svg{width:100%;height:auto}select,button{font:inherit;padding:4px 8px;background:var(--card);color:var(--ink);border:1px solid var(--line);border-radius:6px}
.scroll{overflow-x:auto;max-width:100%}td.wrap{white-space:normal;min-width:280px}
.key{display:inline-block;width:18px;height:3px;vertical-align:middle;margin:0 6px 0 14px}.key:first-child{margin-left:0}
ul{padding-left:18px;margin:6px 0}.err{color:#d33}summary{cursor:pointer;font-weight:600;padding:4px 0}
label{margin-left:12px;white-space:nowrap}#weekinfo{margin-top:8px}
</style></head><body><main>
<h1>Kayak Club League</h1><div id="sub" class="dim"></div>
<section><h2>Standings</h2><table id="table"></table></section>
<section><h2>National teams</h2><div id="natrules" class="dim"></div><div id="national"></div></section>
<section><h2>Championship points over time</h2><div id="chart"></div>
<div class="dim"><span class="claude">&#9632; Claude</span> &nbsp; <span class="codex">&#9632; Codex</span> &nbsp; <span class="gemini">&#9632; Gemini</span> &nbsp; grey: code-run clubs &nbsp; dashed: meet weeks</div></section>
<section><h2>AI squad training load by week</h2>
<div class="dim">Squad averages after each week's turn. CTL is fitness, ATL is recent load, TSB (CTL &minus; ATL) is form. Dashed lines mark meets.</div>
<div id="legend"></div><div id="loadcharts"></div></section>
<section><h2>Week by week</h2><button id="prev">&larr;</button> <select id="pick"></select> <button id="next">&rarr;</button>
<label><input type="checkbox" id="meetsonly"> Meet weeks only</label><div id="weekinfo"></div></section>
<div class="two" id="coaches"></div>
<div id="training"></div>
<section id="racebox"><h2 id="racetitle">Meet</h2><div id="raceinfo" class="dim"></div><div id="races"></div></section>
<section><h2>Current AI squads</h2><div id="squads"></div></section>
</main>
<script id="data" type="application/json">__DATA__</script>
<script>
const D=JSON.parse(document.getElementById('data').textContent);
const $=id=>document.getElementById(id);
function el(tag,text,cls){const e=document.createElement(tag);if(text!==undefined&&text!==null)e.textContent=text;if(cls)e.className=cls;return e}
function row(t,cells,tag='td',cls){const r=el('tr',undefined,cls);cells.forEach(c=>r.append(el(tag,c==null?'-':c)));t.append(r)}
const fix=(v,n)=>typeof v==='number'?v.toFixed(n):'-';
const eventName=ev=>{const [g,c,d]=ev.split('_');return `${g==='M'?"Men's":"Women's"} ${c} ${d} m`};
const clock=s=>typeof s!=='number'?'-':s<60?s.toFixed(2):`${Math.floor(s/60)}:${(s%60).toFixed(2).padStart(5,'0')}`;
// Training snapshots are stored as rows to keep the file small; unpack them into objects once.
D.log.forEach(e=>{for(const id in e.training||{}){const s=e.training[id];s.athletes=s.rows.map(r=>Object.fromEntries(D.ath_cols.map((k,j)=>[k,r[j]])));s.library=(D.libraries[id]||[])[s.lib]||{}}});
// Dates: each season starts on its own first Monday of October (sent by Python as season_starts).
const MON=['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'];
const MONTH=['January','February','March','April','May','June','July','August','September','October','November','December'];
const DAYS=['Mon','Tue','Wed','Thu','Fri','Sat','Sun'],WEEKDAY=['Sunday','Monday','Tuesday','Wednesday','Thursday','Friday','Saturday'];
const STARTS=D.season_starts.map(t=>(([y,m,d])=>Date.UTC(y,m-1,d))(t.split('-').map(Number)));
const monday=(season,week)=>new Date(STARTS[Math.min(season,STARTS.length)-1]+(week-1)*7*864e5);
const dm=t=>`${String(t.getUTCDate()).padStart(2,'0')} ${MON[t.getUTCMonth()]}`;
const cal=turn=>D.calendar[turn]||[`week ${turn}`,'',null,null];
const weekLabel=(season,turn)=>`week ${turn} (${dm(monday(season,turn))})`;
const when=(season,turn)=>`Season ${season}, ${weekLabel(season,turn)}`;
function longDate(iso){const [y,m,d]=String(iso).split('-').map(Number);if(!y||!m||!d)return String(iso);const t=new Date(Date.UTC(y,m-1,d));return `${WEEKDAY[t.getUTCDay()]} ${d} ${MONTH[m-1]} ${y}`}
const clsFor=id=>D.ai[id]?id:'';
$('sub').textContent=(D.demo?'DEMO (no AI: stand-in rules played both AI seats). ':'')+`Seed ${D.seed}. ${D.finished?'Final result.':'Match in progress.'} `+D.champions.map(c=>`Season ${c.season} champion: ${c.club}.`).join(' ');
row($('table'),['#','Club','Run by','Points','Titles','Gold / Silver / Bronze','National places','Reputation','Money'],'th');
D.standings.forEach((c,i)=>row($('table'),[i+1,c.name,D.ai[c.id]?'AI':'Code',c.points,c.titles,c.medals.join(' / '),c.national_places,Math.round(c.reputation),c.money.toLocaleString()],'td',clsFor(c.id)));
// ---- national teams
(function(){const R=D.rules,sel=Object.entries(D.calendar).filter(([,c])=>c[3]==='selection').map(([w,c])=>`${c[2]} (week ${w})`);
$('natrules').textContent=`Chosen at ${sel.join(' and ')||'the selection meets'}. In each selecting final, the first ${R.places} boats within ${Math.round(R.standard.senior*100)}% of the elite time win senior places; the first ${R.places} boats whose whole crew is aged ${R.junior_max_age} or under, within ${Math.round(R.standard.junior*100)}%, win junior places.`;
if(!D.national_teams.length){$('national').append(el('p','No selection races have been held yet.','dim'));return}
D.national_teams.slice().reverse().forEach((n,k)=>{const box=el('details');box.open=k===0;
const count=sq=>Object.values(n.events).reduce((s,e)=>s+((e[sq]||[]).length),0);
box.append(el('summary',`Season ${n.season}: ${count('senior')} senior and ${count('junior')} junior places`));
const places=Math.max(1,R.places,...Object.values(n.events).flatMap(e=>['senior','junior'].map(sq=>(e[sq]||[]).length)));
const wrap=el('div',undefined,'scroll'),t=el('table');const idx=[...Array(places).keys()];
row(t,['Race',...idx.map(i=>`Senior ${i+1}`),...idx.map(i=>`Junior ${i+1}`)],'th');
for(const ev in n.events){const tr=el('tr');tr.append(el('td',eventName(ev)));
['senior','junior'].forEach(sq=>idx.forEach(i=>{const p=(n.events[ev][sq]||[])[i];tr.append(el('td',p?`${p.crew.join(', ')} (${p.club}) ${clock(p.time)}`:'-',p?clsFor(p.club_id):''))}));t.append(tr)}
wrap.append(t);box.append(wrap);$('national').append(box)})})();
// ---- shared chart pieces: month ticks along the bottom and dashed lines at meet weeks
function svgFor(W,H,label){const s=document.createElementNS('http://www.w3.org/2000/svg','svg');s.setAttribute('viewBox',`0 0 ${W} ${H}`);s.setAttribute('role','img');s.setAttribute('aria-label',label);
s.add=(tag,a,text)=>{const e=document.createElementNS('http://www.w3.org/2000/svg',tag);for(const k in a)e.setAttribute(k,a[k]);if(text!==undefined)e.textContent=text;s.append(e);return e};return s}
function tip(node,text){const t=document.createElementNS('http://www.w3.org/2000/svg','title');t.textContent=text;node.append(t)}
function timeAxis(s,points,x,top,bottom){let last=null;const ticks=[];
points.forEach((p,i)=>{const m=monday(p.season,p.turn).getUTCMonth(),key=`${p.season}-${m}`;if(key!==last){ticks.push({i,m,season:p.season,first:!last||last.split('-')[0]!=String(p.season)});last=key}});
const step=Math.max(1,Math.ceil(ticks.length/12)),multi=points.length&&points[0].season!==points[points.length-1].season;
ticks.forEach((t,k)=>{if(k%step)return;s.add('text',{x:x(t.i),y:bottom+17,fill:'var(--dim)','font-size':12,'text-anchor':t.i?'middle':'start'},(multi&&t.first?`S${t.season} `:'')+MON[t.m])});
points.forEach((p,i)=>{const meet=cal(p.turn)[2];if(!meet)return;const ln=s.add('line',{x1:x(i),x2:x(i),y1:top,y2:bottom,stroke:'var(--meet)','stroke-dasharray':'3 3'});tip(ln,`${when(p.season,p.turn)}: ${meet}`)})}
(function(){const W=900,H=300,L=40,TOP=10,BOT=H-24,h=D.history;if(!h.length)return;
const s=svgFor(W,H,'Championship points by week for every club');
const max=Math.max(10,...h.flatMap(t=>Object.values(t.clubs).map(c=>c.points)));
const x=i=>L+i*(W-L-10)/Math.max(1,h.length-1),y=v=>BOT-v*(BOT-TOP)/max;
[0,.5,1].forEach(f=>{s.add('line',{x1:L,x2:W-10,y1:y(max*f),y2:y(max*f),stroke:'var(--line)'});s.add('text',{x:0,y:y(max*f)+4,fill:'var(--dim)','font-size':12},Math.round(max*f))});
timeAxis(s,h,x,TOP,BOT);
Object.keys(h[0].clubs).sort((a,b)=>!!D.ai[a]-!!D.ai[b]).forEach(id=>{const p=s.add('polyline',{points:h.map((t,i)=>t.clubs[id]?`${x(i)},${y(t.clubs[id].points)}`:'').filter(Boolean).join(' '),fill:'none',stroke:D.ai[id]?`var(--${id})`:'var(--dim)','stroke-width':D.ai[id]?3.5:1,opacity:D.ai[id]?1:.45});tip(p,D.names[id])});
$('chart').append(s)})();
// ---- week picker
const meetOf=e=>cal(e.turn)[2];
function fillPicker(){const sel=$('pick'),only=$('meetsonly').checked;sel.replaceChildren();let grp=null,key=null;
D.log.forEach((e,i)=>{const meet=meetOf(e);if(only&&!meet)return;const k=`Season ${e.season}, ${MONTH[monday(e.season,e.turn).getUTCMonth()]}`;
if(k!==key){grp=document.createElement('optgroup');grp.label=k;sel.append(grp);key=k}
const o=el('option',weekLabel(e.season,e.turn)+(meet?` - ${meet}`:''));o.value=String(i);grp.append(o)})}
const visible=()=>[...$('pick').options].map(o=>+o.value);
const num=v=>String(Math.round(v*100)/100);
function describe(w){const parts=[];if(w.warmup_min)parts.push(`${num(w.warmup_min)}' warm-up`);
(w.sets||[]).forEach(s=>parts.push((s.reps>1?`${s.reps} x `:'')+`${num(s.work_min)}' Z${s.zone}`+(s.reps>1&&s.rest_min?` / ${num(s.rest_min)}' rest`:'')));
if(w.cooldown_min)parts.push(`${num(w.cooldown_min)}' cool-down`);return `${w.mode}: ${parts.join(', ')}`}
function table(box,title,head){box.append(el('h3',title));const wrap=el('div',undefined,'scroll'),t=el('table');row(t,head,'th');wrap.append(t);box.append(wrap);return t}
function showTraining(e){$('training').replaceChildren();
for(const id in D.ai){const box=el('section'),title=el('h2',`Training, ${when(e.season,e.turn)}: `);title.append(el('span',D.ai[id],id));box.append(title);$('training').append(box);
const snap=(e.training||{})[id];if(!snap){box.append(el('p','No training snapshot was saved for this week.','dim'));continue}
const who=a=>[a.name,a.gender==='M'?'Men':'Women'];
const note=a=>a.source==='out'?'Injured or ill: rested':a.source==='default'?'Default plan':'-';
let t=table(box,'Week plan',['Athlete','Squad',...DAYS,'Load factor','Note']);
snap.athletes.forEach(a=>row(t,[...who(a),...(a.week||[]).map(d=>String(d).split('+').join(' + ')),fix(a.load,2),note(a)]));
box.append(el('div','The plan actually trained. The load factor scales every session in the week.','dim'));
t=table(box,'Load and form after this week',['Athlete','Squad',...DAYS.map(d=>`TRIMP ${d}`),'Week TRIMP','Minutes','Sessions missed','Load ratio','Monotony','CTL','ATL','TSB','Fatigue']);
snap.athletes.forEach(a=>row(t,[...who(a),...(a.trimp_by_day||[]).map(v=>fix(v,0)),fix(a.weekly_trimp,0),fix(a.minutes,0),a.missed||'-',fix(a.ratio,2),fix(a.monotony,1),fix(a.ctl,1),fix(a.atl,1),fix(a.tsb,1),fix(a.fatigue,0)]));
box.append(el('div',"TRIMP and minutes are training only; CTL, ATL and fatigue also include any racing. Sessions missed counts planned sessions not done (illness or injury). Load ratio is this week's TRIMP against the average of the 3 weeks before it; monotony is the daily mean over its spread.",'dim'));
const lib=el('details');lib.append(el('summary','Workout library'));box.append(lib);t=table(lib,'Workouts',['Workout','Structure','Minutes','TRIMP men','TRIMP women']);
Object.entries(snap.library).forEach(([name,w])=>{row(t,[name,describe(w),w.minutes,w.trimp_men,w.trimp_women]);t.lastChild.children[1].className='wrap'})}}
// ---- weekly load charts
(function(){const W=900,H=250,L=40,R=50,TOP=12,BOT=H-24,series=[['ctl','CTL'],['atl','ATL'],['tsb','TSB']];
const mean=(snap,k)=>{const v=snap.athletes.map(a=>a[k]).filter(n=>typeof n==='number');return v.length?v.reduce((s,n)=>s+n,0)/v.length:null};
const avg={};for(const id in D.ai)avg[id]=D.log.map(e=>{const snap=(e.training||{})[id];return snap&&snap.athletes.length?Object.fromEntries(series.map(([k])=>[k,mean(snap,k)])):null});
const all=Object.values(avg).flat().filter(Boolean).flatMap(p=>series.map(([k])=>p[k])).filter(v=>v!==null);
if(!all.length){$('loadcharts').append(el('p','No training data yet.','dim'));return}
series.forEach(([k,label])=>{const key=el('span',undefined,'key');key.style.background=`var(--${k})`;$('legend').append(key,el('span',label))});
// Both clubs share one scale so the two charts can be compared directly.
const lo=Math.floor(Math.min(0,...all)/10)*10,hi=Math.ceil(Math.max(10,...all)/10)*10;
const x=i=>L+i*(W-L-R)/Math.max(1,D.log.length-1),y=v=>BOT-(v-lo)*(BOT-TOP)/(hi-lo);
const r=D.log.length>60?1.8:2.6;
for(const id in D.ai){$('loadcharts').append(el('h3',D.ai[id],id));const s=svgFor(W,H,`${D.ai[id]}: squad average CTL, ATL and TSB by week`);
[...new Set([lo,0,hi/2,hi])].forEach(v=>{s.add('line',{x1:L,x2:W-R,y1:y(v),y2:y(v),stroke:v===0?'var(--dim)':'var(--line)'});s.add('text',{x:0,y:y(v)+4,fill:'var(--dim)','font-size':12},Math.round(v))});
timeAxis(s,D.log,x,TOP,BOT);
const ends=[];
series.forEach(([k,label])=>{const pts=avg[id].map((p,i)=>p&&p[k]!==null&&{i,v:p[k]}).filter(Boolean);if(!pts.length)return;
s.add('polyline',{points:pts.map(p=>`${x(p.i)},${y(p.v)}`).join(' '),fill:'none',stroke:`var(--${k})`,'stroke-width':2});
pts.forEach(p=>{const dot=s.add('circle',{cx:x(p.i),cy:y(p.v),r,fill:`var(--${k})`,stroke:'var(--card)','stroke-width':1});tip(dot,`${when(D.log[p.i].season,D.log[p.i].turn)}: ${label} ${p.v.toFixed(1)}`)});
ends.push({label,x:x(pts[pts.length-1].i),y:y(pts[pts.length-1].v)})});
// Push the end labels apart so close lines stay readable.
ends.sort((a,b)=>a.y-b.y).forEach((p,i)=>{if(i)p.y=Math.max(p.y,ends[i-1].y+13);s.add('text',{x:p.x+9,y:p.y+4,fill:'var(--ink)','font-size':12},p.label)});
$('loadcharts').append(s)}
const box=el('details'),wrap=el('div',undefined,'scroll'),t=el('table');box.append(el('summary','Table of weekly squad averages'));
row(t,['Week',...Object.keys(D.ai).flatMap(id=>series.map(([,label])=>`${D.ai[id]} ${label}`))],'th');
D.log.forEach((e,i)=>row(t,[when(e.season,e.turn),...Object.keys(D.ai).flatMap(id=>series.map(([k])=>avg[id][i]?fix(avg[id][i][k],1):'-'))]));
wrap.append(t);box.append(wrap);$('loadcharts').append(box)})();
function list(box,label,items){if(!items.length)return;box.append(el('b',label));const u=el('ul');items.forEach(t=>u.append(el('li',String(t))));box.append(u)}
let current=0;
function show(i){const e=D.log[i];if(!e)return;current=i;
if(!visible().includes(i)){$('meetsonly').checked=false;fillPicker()}$('pick').value=String(i);
const [,phase,meet,kind]=cal(e.turn),mon=monday(e.season,e.turn),sun=new Date(mon.getTime()+6*864e5);
const r=D.results.find(r=>r.season===e.season&&r.turn===e.turn);
let info=`${when(e.season,e.turn)} to ${dm(sun)}: ${phase||'unknown'} phase. `;
if(r)info+=`Meet on ${longDate(r.date)}: ${r.name}, ${r.conditions}.`;
else if(meet)info+=`${meet} (${kind}) is this week.`;
else{const next=D.log.length&&Object.keys(D.calendar).map(Number).filter(w=>w>e.turn&&cal(w)[2]).sort((a,b)=>a-b)[0];
info+=next?`No racing. Next meet: ${cal(next)[2]} in ${next-e.turn} week(s).`:'No racing; no more meets this season.'}
$('weekinfo').textContent=info;
$('coaches').replaceChildren();
for(const id in D.ai){const b=el('section');b.append(el('h2',D.ai[id],id));
if((e.errors||{})[id])b.append(el('p',String(e.errors[id]),'err'));
b.append(el('p',String((e.reasoning||{})[id]||(D.demo?'Demo stand-in: no reasoning.':''))));list(b,'What happened',(e.news||{})[id]||[]);$('coaches').append(b)}
showTraining(e);
$('racebox').hidden=!r;$('races').replaceChildren();
if(r){$('racetitle').textContent=`${r.name} - ${longDate(r.date)}`;
$('raceinfo').textContent=`Conditions: ${r.conditions}.`+(r.points_multiplier>1?` Points count ${r.points_multiplier} times (championships).`:'')+(r.type==='selection'?' Selection races: places in the selecting races earn no league points, but national team places do (shown in Points).':'');
for(const ev in r.events){const box=el('details');const lanes=r.events[ev];box.append(el('summary',eventName(ev)+(lanes.length?(!lanes[0].status?` - won by ${lanes[0].crew.join(', ')} (${lanes[0].club}) in ${clock(lanes[0].time)}`:''):' - no entries')));
if(lanes.length){const wrap=el('div',undefined,'scroll'),t=el('table');row(t,['Place','Club','Crew','Ages','Result','Last round','Points'],'th');
lanes.forEach(l=>row(t,[l.place,l.club,l.crew.join(', '),(l.ages||[]).join(', ')||'-',l.status||clock(l.time),l.reached,l.points],'td',clsFor(l.club_id)));wrap.append(t);box.append(wrap)}
$('races').append(box)}}}
$('pick').onchange=()=>show(+$('pick').value);
function step(d){const v=visible(),k=v.indexOf(current);const n=k<0?v.find(i=>d>0?i>current:false)??v.filter(i=>i<current).pop():v[Math.min(v.length-1,Math.max(0,k+d))];if(n!==undefined)show(n)}
$('prev').onclick=()=>step(-1);$('next').onclick=()=>step(1);
$('meetsonly').onchange=()=>{if($('meetsonly').checked&&!D.log.some(meetOf)){$('meetsonly').checked=false;return}fillPicker();const v=visible();
if(!v.includes(current)){const n=v.filter(i=>i<=current).pop()??v[0];if(n!==undefined)show(n)}else $('pick').value=String(current)};
const NAT={senior:'Senior',junior:'Junior'};
for(const id in D.ai){$('squads').append(el('h3',D.ai[id],id));const wrap=el('div',undefined,'scroll'),t=el('table');row(t,['Athlete','Squad','Age','Aerobic power CP (W)','Anaerobic capacity (J)','Peak power (W)','Efficiency','Mass (kg)','Fatigue','Max HR','Rest HR','Weeks out','National team'],'th');
(D.squads[id]||[]).forEach(a=>row(t,[a.name,a.gender==='M'?'Men':'Women',a.age,fix(a.cp,0),fix(a.wprime,0),fix(a.fmax,0),fix(a.eff,3),fix(a.mass_kg,1),a.fatigue,a.max_hr,a.rest_hr,a.injured?`${a.injured}${a.injury?` (${a.injury})`:''}`:'-',NAT[a.national]||'-']));wrap.append(t);$('squads').append(wrap)}
fillPicker();
if(D.log.length)show(D.log.length-1);else $('racebox').hidden=true;
</script></body></html>"""

# Per-athlete training fields, stored as rows (the page unpacks them) so 52 weeks stay small.
ATH_COLS = ("id", "name", "gender", "source", "week", "load", "trimp_by_day", "weekly_trimp", "minutes",
            "missed", "ratio", "monotony", "ctl", "atl", "tsb", "fatigue")
SQUAD_KEYS = ("name", "gender", "age", "cp", "wprime", "fmax", "eff", "mass_kg", "fatigue", "max_hr", "rest_hr", "injured", "injury", "national")


def _finite(value):
    """A browser cannot read NaN or Infinity, so they become null."""
    if isinstance(value, float) and not math.isfinite(value):
        return None
    if isinstance(value, dict):
        return {k: _finite(x) for k, x in value.items()}
    if isinstance(value, (list, tuple)):
        return [_finite(x) for x in value]
    return value


def _round(value):
    """Whole numbers for the report, but small values (efficiency 0.85-1.0) keep 3 decimals."""
    if not (isinstance(value, float) and math.isfinite(value)):
        return value
    return round(value, 3) if abs(value) < 10 else round(value)


def _compact_log(log, ai_clubs):
    """Keep only what the page shows. Decisions repeat the whole plan and library every week, and
    the library rarely changes, so each club's distinct libraries are stored once and referenced."""
    libraries = {cid: [] for cid in ai_clubs}
    seen = {cid: {} for cid in ai_clubs}
    out = []
    for e in log:
        decisions = e.get("decisions") or {}
        entry = {"season": e["season"], "turn": e["turn"], "errors": e.get("errors") or {},
                 "news": e.get("news") or {},
                 "reasoning": {cid: str(d["reasoning"]) for cid, d in decisions.items()
                               if isinstance(d, dict) and d.get("reasoning")}}
        if e.get("training"):
            entry["training"] = {}
            for cid, snap in e["training"].items():
                key = json.dumps(_finite(snap.get("library", {})), sort_keys=True)
                store, index = libraries.setdefault(cid, []), seen.setdefault(cid, {})
                if key not in index:
                    index[key] = len(store)
                    store.append(snap.get("library", {}))
                entry["training"][cid] = {"lib": index[key],
                                          "rows": [[a.get(k) for k in ATH_COLS] for a in snap.get("athletes", [])]}
        out.append(entry)
    return out, libraries


def write_report(world, record, ai_clubs, path):
    keys = ("id", "name", "points", "titles", "medals", "national_places", "reputation", "money")
    log, libraries = _compact_log(record["log"], ai_clubs)
    results = [{**r, "events": {ev: [{k: v for k, v in lane.items() if k != "crew_ids"} for lane in lanes]
                                for ev, lanes in r["events"].items()}} for r in world.results]
    data = {
        "seed": record["seed"], "demo": record["demo"], "finished": world.finished, "ai": ai_clubs,
        "calendar": CALENDAR,
        "season_starts": [week_info(s, 1)[0].isoformat() for s in range(1, world.seasons + 1)],
        "rules": {"places": NATIONAL_PLACES, "junior_max_age": JUNIOR_MAX_AGE, "standard": STANDARD},
        "names": {cid: c["name"] for cid, c in world.clubs.items()},
        "standings": [{k: c[k] for k in keys} for c in world.standings()],
        "champions": world.champions, "national_teams": world.national_teams,
        "history": world.history, "results": results,
        "log": log, "ath_cols": ATH_COLS, "libraries": libraries,
        "squads": {cid: [{k: _round(a.get(k)) for k in SQUAD_KEYS} for a in world.clubs[cid]["athletes"]]
                   for cid in ai_clubs},
    }
    # Escaping "<" keeps any text inside the data from closing the script tag.
    data = _finite(data)
    path.write_text(PAGE.replace("__DATA__", json.dumps(data, separators=(",", ":")).replace("<", "\\u003c")),
                    encoding="utf-8")
