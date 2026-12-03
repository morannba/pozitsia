(()=>{const EP="",LEAD="https://check.growthwithmoran.com/api/car-lead",box=document.querySelector('[data-chat]');if(!box)return;
const log=box.querySelector('.log'),form=box.querySelector('form.ask'),inp=form.querySelector('input'),btn=form.querySelector('button'),H=[];let answers=0,busy=0,offered=0;
const dl=o=>(window.dataLayer=window.dataLayer||[]).push(o);
function add(cls,text){const d=document.createElement('div');d.className='m '+cls;
 text.split(/(https:\/\/tikrehev\.co\.il\/[\w\-\/.]*[\w\/])/).forEach((t,i)=>{if(i%2){const a=document.createElement('a');a.href=t.replace('https://tikrehev.co.il',location.origin);a.textContent='לעמוד באתר';d.appendChild(a)}else d.appendChild(document.createTextNode(t))});
 log.appendChild(d);log.scrollTop=log.scrollHeight;return d}
function offer(){if(offered||!LEAD)return;offered=1;const o=document.createElement('div');o.className='offer';
 o.innerHTML='<b>רוצים לדעת כמה יעלה לבטח את הרכב?</b><span>משאירים שם וטלפון וסוכן ביטוח חוזר עם הצעה. בלי התחייבות.</span><form><input name="name" placeholder="שם" autocomplete="name" required><input name="phone" type="tel" placeholder="טלפון" autocomplete="tel" required><input name="company_fax" class="hp" tabindex="-1" autocomplete="off" aria-hidden="true"><button>לקבל הצעה</button></form><small>השארת פרטים מהווה הסכמה להעברתם לסוכן ביטוח ולפנייה טלפונית ממנו.</small>';
 log.appendChild(o);log.scrollTop=log.scrollHeight;dl({event:'chat_offer',car:box.dataset.car});
 o.querySelector('form').addEventListener('submit',async ev=>{ev.preventDefault();const f=ev.target,b=f.querySelector('button'),d=Object.fromEntries(new FormData(f));
  Object.assign(d,{type:'insurance',car:box.dataset.car,coverage:'הגיע מהצ׳אט',page:location.pathname});b.disabled=true;let ok=false,msg='משהו השתבש. אפשר לנסות שוב.';
  try{const r=await fetch(LEAD,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(d)});const j=await r.json();ok=!!j.ok;if(j.error)msg=j.error}catch(e){}
  if(!ok){b.disabled=false;let er=f.querySelector('.err');if(!er){er=document.createElement('p');er.className='err';f.appendChild(er)}er.textContent=msg;return}
  dl({event:'generate_lead',lead_type:'insurance',car:box.dataset.car,page_path:location.pathname,source:'chat'});o.innerHTML='<b>תודה! הפרטים התקבלו ונחזור בהקדם.</b>'})}
async function ask(q){q=q.trim();if(!q||busy)return;busy=1;btn.disabled=true;add('u',q);H.push({role:'user',content:q});const w=add('a w','רגע, מחפשים בנתונים…');
 dl({event:'chat_question',car:box.dataset.car,turn:H.filter(h=>h.role=='user').length});let txt='משהו השתבש. אפשר לנסות שוב בעוד רגע.',ok=false;
 try{const r=await fetch(EP,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({slug:box.dataset.slug,year:box.dataset.year,page:location.pathname,messages:H.slice(-8)})});
  const j=await r.json();if(j.ok){txt=j.answer;ok=true}else if(j.error)txt=j.error}catch(e){}
 w.remove();add('a',txt);if(ok){H.push({role:'assistant',content:txt});answers++}else H.pop();busy=0;btn.disabled=false;if(answers>=2)offer()}
box.querySelectorAll('.qs button').forEach(b=>b.addEventListener('click',()=>{ask(b.textContent);b.remove()}));
form.addEventListener('submit',ev=>{ev.preventDefault();const q=inp.value;inp.value='';ask(q)})})();
