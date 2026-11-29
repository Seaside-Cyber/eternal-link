'use strict';
const $ = id => document.getElementById(id);
let csrf = '', connected = false, polling = false;
let activeRoom='#lobby', joinedRooms=['#lobby'], roomLogs=new Map(), twoRooms=false;
const symbols = {heart:'♥',smile:'☺',star:'★',music:'♪',check:'✓',block:'█',shade:'▒',spark:'∙'};
function styled(node,text) {
  // Build only text nodes and known color spans. Hub text never becomes HTML.
  let color='', at=0;
  const pattern=/\{\{|\{(red|green|yellow|blue|magenta|cyan|white|reset)\}|:(heart|smile|star|music|check|block|shade|spark):/g;
  const add = value => {const span=document.createElement('span');if(color)span.className='color-'+color;span.textContent=value;node.append(span);};
  for(const match of text.matchAll(pattern)) {add(text.slice(at,match.index));if(match[0]==='{{')add('{');else if(match[1])color=match[1]==='reset'?'':match[1];else add(symbols[match[2]]);at=match.index+match[0].length;}
  add(text.slice(at));
}
function appendLine(log,line) {
  const node=document.createElement('p');node.className='line';
  if(/^(PROFILE |USER DIRECTORY |ONLINE |ROOM ROSTER |ROOM CANVAS |CATCH-UP |TABLE |MENTIONS |ETERNAL LINK)/.test(line))node.classList.add('heading');
  else if(line.startsWith('[PM '))node.classList.add('pm');else if(line.startsWith('[MENTION]'))node.classList.add('mention');else if(!line.startsWith('<'))node.classList.add('system');
  styled(node,line);const nearBottom=log.scrollHeight-log.scrollTop-log.clientHeight<80;log.append(node);
  if(line.startsWith('Next: /')){const command=line.slice(6).split(' | ')[0];const button=document.createElement('button');button.className='next-page';button.textContent='Next page';button.addEventListener('click',()=>send(command));log.append(button);}
  while(log.childElementCount>240)log.firstChild.remove();if(nearBottom)log.scrollTop=log.scrollHeight;
}
function renderRooms() {
 $('room-name').textContent=activeRoom;
 $('joined').replaceChildren();
 joinedRooms.forEach(room=>{const button=document.createElement('button');button.textContent=room;button.classList.toggle('focused',room===activeRoom);button.addEventListener('click',()=>send('/switch '+room.slice(1)));$('joined').append(button);});
 document.querySelectorAll('.room').forEach(button=>button.classList.toggle('active',button.dataset.command==='/join '+activeRoom.slice(1)));
 const previous=$('second-room').value;$('second-room').replaceChildren();
 joinedRooms.filter(room=>room!==activeRoom).forEach(room=>{const option=document.createElement('option');option.textContent=room;option.value=room;$('second-room').append(option);});
 if(joinedRooms.includes(previous)&&previous!==activeRoom)$('second-room').value=previous;
 $('secondary').hidden=!twoRooms||joinedRooms.length<2;
 $('messages').replaceChildren();(roomLogs.get(activeRoom)||[]).forEach(line=>appendLine($('messages'),line));
 $('second-messages').replaceChildren();(roomLogs.get($('second-room').value)||[]).forEach(line=>appendLine($('second-messages'),line));
}
function showLine(line) {
 if(line.startsWith('CHANNELS | ')){const parts=line.split(' | ');activeRoom=parts[1].slice(6);joinedRooms=parts[2].split(' ');roomLogs=new Map([...roomLogs].filter(([room])=>joinedRooms.includes(room)));renderRooms();return;}
 if(line.startsWith('TYPE | ')){activeRoom=line.split(' | ')[1];renderRooms();return;}
 let room=activeRoom;const match=line.match(/^\[ROOM (#[a-z0-9-]+)\] (.*)$/);if(match){room=match[1];line=match[2];}
 const lines=roomLogs.get(room)||[];lines.push(line);while(lines.length>200)lines.shift();roomLogs.set(room,lines);
 if(room===activeRoom)appendLine($('messages'),line);
 if(twoRooms&&room===$('second-room').value)appendLine($('second-messages'),line);
}
$('windows').addEventListener('click',()=>{twoRooms=!twoRooms;$('windows').setAttribute('aria-pressed',String(twoRooms));renderRooms();});
$('second-room').addEventListener('change',renderRooms);
async function api(path,data) {
 const options={credentials:'same-origin',cache:'no-store'};
 if(data!==undefined){options.method='POST';options.headers={'Content-Type':'application/json'};options.body=JSON.stringify({...data,csrf});}
 const response=await fetch(path,options);const result=await response.json();if(!response.ok)throw Error(result.error||'Request failed.');return result;
}
function state(active) {connected=active;$('connection').textContent=active?'Connected · lab network':'Offline';$('signin').hidden=active;$('lounge').hidden=!active;}
async function poll() {
 if(polling||!connected)return;polling=true;
 try {const result=await api('/api/poll');csrf=result.csrf;result.lines.forEach(showLine);if(result.ended){connected=false;$('connection').textContent='Session ended';$('notice').textContent='Session ended. Sign out, then request a new sign-in code to return.';}}
 catch(error){connected=false;$('connection').textContent='Disconnected';$('notice').textContent=error.message;}
 finally {polling=false;if(connected)setTimeout(poll,750);}
}
async function send(line) {if(!connected)return;try{await api('/api/send',{line});$('notice').textContent='';}catch(error){$('notice').textContent=error.message;}}
$('login').addEventListener('submit',async event=>{event.preventDefault();const button=event.submitter;button.disabled=true;$('login-error').textContent='';try{const result=await api('/api/login',{code:$('code').value.trim()});csrf=result.csrf;$('code').value='';roomLogs=new Map();joinedRooms=['#lobby'];activeRoom='#lobby';renderRooms();state(true);poll();$('message').focus();}catch(error){$('login-error').textContent=error.message;}finally{button.disabled=false;}});
$('compose').addEventListener('submit',event=>{event.preventDefault();send($('message').value);$('message').value='';});
$('logout').addEventListener('click',async()=>{try{await api('/api/logout',{});}catch{}state(false);csrf='';});
document.querySelectorAll('[data-command]').forEach(button=>button.addEventListener('click',()=>send(button.dataset.command)));
$('lookup').addEventListener('submit',event=>{event.preventDefault();send('/profile '+$('query').value.trim());});
$('search').addEventListener('click',()=>send('/users '+$('query').value.trim()));
$('public-profile').addEventListener('submit',async event=>{event.preventDefault();await send('/profile bio '+($('bio').value.trim()||'-'));await new Promise(resolve=>setTimeout(resolve,700));await send('/status '+($('status').value.trim()||'-'));});
// A refresh restores an existing cookie session without storing secrets in JS storage.
api('/api/poll').then(result=>{csrf=result.csrf;if(!result.ended){state(true);result.lines.forEach(showLine);poll();}}).catch(()=>{});
