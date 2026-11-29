// Shared hub menus and explicit private-navigation destinations. No permission decisions.
using System;
using System.Collections;
using System.Collections.Generic;
using System.Linq;
using System.Text.RegularExpressions;

public sealed partial class TerminalUI {
 public int Rows=25;
 readonly Dictionary<string,List<string>> publicAnchors=new Dictionary<string,List<string>>();string panelCommand="",profileReturn="",sidebarAnchor="";DateTime readonlyEnterUntil;List<string> profileSource;
 string lastPublic="#lobby",lastPM="PMs",overlayReturn="";List<string> overlaySource;int overlayPage=1;
 string pmReturn="#lobby",pmQuery="",pmPending=null,navError="";
 bool roomRefreshPending=false;
 Dictionary<string,object> pmDeferred;
 int pmPage=1,pmPages=1;
 readonly List<Dictionary<string,object>> pmChoices=new List<Dictionary<string,object>>();
 readonly Dictionary<string,Dictionary<string,object>> menus=new Dictionary<string,Dictionary<string,object>>();
 readonly Dictionary<string,string> pendingOut=new Dictionary<string,string>();
 readonly List<string> createValues=new List<string>();
 readonly Queue<string> deferred=new Queue<string>();
 public string[] TakePendingCommands(){var result=deferred.ToArray();deferred.Clear();return result;}
 bool IsMenu(){return menus.ContainsKey(View)||View=="PMs"||View=="PMNew"||View=="RoomCreate";}
 bool Back(bool direct){
  if((View=="Help"||View=="LinkStatus")&&overlayReturn!=""){string target=overlayReturn;var source=overlaySource;int count=Count(target);if(target.StartsWith("#")&&!Joined.Contains(target)){target=Room;source=new List<string>(Source(target));count=0;}int page=overlayPage;overlayReturn="";Switch(target);if(target.StartsWith("#")||target.StartsWith("pm:")){reviewView=target;reviewSource=source;unread[target]=count;}if(target=="PMs")pmPage=page;Dirty=true;return true;}
  if(View=="Profile"&&menus.ContainsKey("Profile")&&menus["Profile"].ContainsKey("profile")&&Get((Dictionary<string,object>)menus["Profile"]["profile"],"preview")=="True"){commands.Add("/profile edit");return true;}if(View=="ProfileEdit"){commands.Add("/profile cancel");return true;}if((View=="Profile"||View=="ProfileChoose")&&profileReturn!=""){BackProfile();return true;}
  if(View=="Roster"||View=="Profile"){string target=Joined.Contains(lastPublic)?lastPublic:Room;List<string> anchor;publicAnchors.TryGetValue(target,out anchor);int count=Count(target);Switch(target);if(anchor!=null){reviewView=target;reviewSource=anchor;unread[target]=count;}return true;}
  if(View.StartsWith("pm:")&&!direct)Switch("PMs");
  else if(View=="PMs"||View=="PMNew"||View.StartsWith("pm:"))Switch(Joined.Contains(pmReturn)?pmReturn:Room);
  else if(IsMenu())Switch(Room);else return false;return true;
 }
 void BackProfile(){string target=profileReturn!=""?profileReturn:lastPublic;profileReturn="";var source=profileSource;profileSource=null;int count=Count(target);Switch(target.StartsWith("#")&&!Joined.Contains(target)?Room:target);if(source!=null&&View==target&&(target.StartsWith("#")||target.StartsWith("pm:"))){reviewView=target;reviewSource=source;unread[target]=count;}}
 void BeginPM(string query,string message=null){pmQuery=query;pmPending=message;navError="Looking up "+query+"...";Switch("PMNew");commands.Add("/pmopen "+query);}
 void NewPM(){pmQuery="";pmPending=null;pmChoices.Clear();navError="";Switch("PMNew");commands.Add("/pmfind");}
 bool NavSubmit(string text){
  if(text=="/back"&&(IsMenu()||View.StartsWith("pm:"))){Back(true);return true;}
  if(text=="/height 24"||text=="/height 25"){Rows=Int32.Parse(text.Substring(8));Dirty=true;return true;}
  if(text.StartsWith("/pm ")){string[] parts=text.Substring(4).Split(new[]{' '},2);if(Regex.IsMatch(parts[0],@"^[a-z0-9-]{1,20}/[a-z0-9_-]{1,24}$")){string id=parts[0];if(!peers.ContainsKey(id))peers[id]=id;Switch("pm:"+id);if(parts.Length>1){pendingOut[id]=parts[1];return false;}pmQuery=id;commands.Add("/pmopen "+id);return true;}BeginPM(parts[0],parts.Length>1?parts[1]:null);return true;}
  if(View=="PMNew"&&!text.StartsWith("/")){int n;if(Int32.TryParse(text,out n)&&n>=1&&n<=pmChoices.Count)BeginPM(Get(pmChoices[n-1],"id"),pmPending);else if(text!="")BeginPM(text,pmPending);return true;}
  if(View=="PMs"&&!text.StartsWith("/")){int n;var keys=peers.Keys.ToList();if(text.Equals("n",StringComparison.OrdinalIgnoreCase))NewPM();else if(text.Equals("b",StringComparison.OrdinalIgnoreCase)||text=="0")Back(true);else if(Int32.TryParse(text,out n)&&n>=1&&n<=keys.Count)Switch("pm:"+keys[n-1]);return true;}
  if(View=="RoomCreate"&&!text.StartsWith("/")){
   string value=text.Trim();bool valid=createValues.Count==0?(value=="public"||value=="invite"):createValues.Count!=1||Regex.IsMatch(value,"^[a-z0-9-]{1,24}$");
   if(!valid){navError=createValues.Count==0?"Choose public or invite.":"Name: 1-24 letters, numbers or hyphens.";return true;}
   if(createValues.Count>=2)value=Clip(value,96);createValues.Add(value.Replace('|','/'));navError="";
   if(createValues.Count==4){commands.Add("/create "+createValues[0]+" "+createValues[1]+" | "+createValues[2]+" | "+createValues[3]);navError="Creating room...";}return true;
  }
  if(menus.ContainsKey(View)&&!text.StartsWith("/")){MenuChoice(text);return true;}
  return false;
 }
 IEnumerable<Dictionary<string,object>> Choices(Dictionary<string,object> menu){object items;if(menu.TryGetValue("choices",out items))foreach(object item in (IEnumerable)items)yield return (Dictionary<string,object>)item;}
 void MenuChoice(string key){
  if((key=="0"||key.Equals("b",StringComparison.OrdinalIgnoreCase))&&View!="Room"){Back(true);return;}
  Dictionary<string,object> menu;if(!menus.TryGetValue(View,out menu))return;Dictionary<string,object> permission;if(View=="Room"&&rooms.TryGetValue(Room,out permission)&&permission.ContainsKey("operator")&&Get(permission,"operator")=="False"){navError="Only a room operator may change room controls.";Dirty=true;return;}
  var choice=Choices(menu).FirstOrDefault(c=>Get(c,"key").Equals(key,StringComparison.OrdinalIgnoreCase));Dictionary<string,object> authority;if(View=="Room"&&key.Equals("x",StringComparison.OrdinalIgnoreCase)&&rooms.TryGetValue(Room,out authority)&&authority.ContainsKey("you_owner")){if(Get(authority,"you_owner")!="True"){navError="Only the current owner may transfer ownership.";Dirty=true;return;}choice=new Dictionary<string,object>{{"command","/owner "},{"edit",true}};}if(choice==null)return;
  string cmd=Get(choice,"command");navError="";Dictionary<string,object> current;if(View=="Room"&&key.Equals("m",StringComparison.OrdinalIgnoreCase)&&rooms.TryGetValue(Room,out current))cmd=Get(current,"moderated")=="True"?"/mode -m":"/mode +m";
  if(cmd=="@create"){createValues.Clear();Switch("RoomCreate");}else if(Get(choice,"edit")=="True")Draft=cmd;else commands.Add(cmd);Dirty=true;
 }
 bool NavKey(int c){
  if(new[]{"Help","LinkStatus","Roster","Profile"}.Contains(View)){
   if(c==13||c==10){readonlyEnterUntil=DateTime.UtcNow.AddMilliseconds(250);string cmd=panelCommand;panelCommand="";if(cmd=="")Back(true);else if(cmd=="/back")Back(true);else if(Regex.IsMatch(cmd,@"^(/help [1-6]|/linkstatus( [1-9][0-9]*)?|/profile [a-z0-9-]+/[a-z0-9_-]+( --page [1-9][0-9]*)?|/here( (all|room))?( [1-9][0-9]*)?)$"))commands.Add(cmd);return true;}
   if(panelCommand!=""||c==47){if(c==8||c==127)panelCommand=panelCommand.Length>0?panelCommand.Substring(0,panelCommand.Length-1):"";else if(c>=32&&c<=126&&panelCommand.Length<100)panelCommand+=(char)c;Dirty=true;return true;}
   if(c>=32&&c<=126){if(c=='b'||c=='B'){Back(true);swallowEnter=true;exitGuard=DateTime.UtcNow.AddMilliseconds(200);}else MenuChoice(((char)c).ToString());return true;}
  }
  if(c==2&&View.StartsWith("pm:")){Back(false);return true;}
  if(Draft!=""||c<32||c>126)return false;string key=((char)c).ToString();
  if(View=="PMs"&&(key.Equals("n",StringComparison.OrdinalIgnoreCase)||key.Equals("b",StringComparison.OrdinalIgnoreCase)||key=="0")){if(key.Equals("n",StringComparison.OrdinalIgnoreCase))NewPM();else Back(true);}
  else if(menus.ContainsKey(View)&&View!="Room"&&key.Equals("b",StringComparison.OrdinalIgnoreCase))Back(true);
  else if(View=="Room"&&key.Equals("x",StringComparison.OrdinalIgnoreCase)&&rooms.ContainsKey(Room)&&Get(rooms[Room],"you_owner")=="True")MenuChoice(key);
  else if(menus.ContainsKey(View)&&Choices(menus[View]).Any(x=>Get(x,"key").Equals(key,StringComparison.OrdinalIgnoreCase)))MenuChoice(key);else return false;
  if(View.StartsWith("#")||View.StartsWith("pm:")){swallowEnter=true;exitGuard=DateTime.UtcNow.AddMilliseconds(200);}return true;
 }
 bool NavEvent(Dictionary<string,object> d){
  string type=Get(d,"type");
  if(type=="profile_done"){readonlyEnterUntil=DateTime.UtcNow.AddMilliseconds(250);Draft="";BackProfile();return true;}
  if(type=="menu"){bool refresh=Get(d,"view")=="Room"&&roomRefreshPending;if(Get(d,"view")=="Room")roomRefreshPending=false;menus[Get(d,"view")]=d;if(refresh&&View!="Room")return true;string target=Get(d,"view");if((target=="Help"||target=="LinkStatus")&&View!="Help"&&View!="LinkStatus"){overlayReturn=Joined.Contains(lastPublic)?lastPublic:Room;List<string> anchor;overlaySource=new List<string>(View==overlayReturn?Source(overlayReturn):publicAnchors.TryGetValue(overlayReturn,out anchor)?anchor:Source(overlayReturn));overlayPage=1;}if(new[]{"Profile","ProfileEdit","ProfileChoose"}.Contains(target)&&!new[]{"Profile","ProfileEdit","ProfileChoose"}.Contains(View)){profileReturn=View;profileSource=new List<string>(Source(View));}panelCommand="";navError="";if(View!=target)Switch(target);if(!Screen){scroll.Enqueue(Get(d,"title"));foreach(object line in (IEnumerable)d["lines"])scroll.Enqueue(line.ToString());foreach(var choice in Choices(d))scroll.Enqueue(Get(choice,"key")+" "+Get(choice,"label")+" | "+Get(choice,"command"));scroll.Enqueue("Enter Back to chat | /back | /help PAGE for more");}return true;}
  if(type=="pm_candidates"){pmChoices.Clear();foreach(object item in (IEnumerable)d["matches"])pmChoices.Add((Dictionary<string,object>)item);pmPage=Int32.Parse(Get(d,"page","1"));pmPages=Int32.Parse(Get(d,"pages","1"));if(!Screen){scroll.Enqueue("PM RECIPIENTS / choose a number or board/account ID");for(int i=0;i<pmChoices.Count;i++)scroll.Enqueue((i+1)+" "+Get(pmChoices[i],"name")+" ("+Get(pmChoices[i],"id")+")");}return true;}
  if(type=="pm_open"){
   if(Get(d,"query")!=pmQuery)return true;if(View!="PMNew"&&Get(d,"query")==Get(d,"peer")&&peers.ContainsKey(Get(d,"peer"))){peers[Get(d,"peer")]=Get(d,"name");pmQuery="";return true;}if(View=="Settings"&&menuReturn=="PMNew"){pmDeferred=d;return true;}if(View!="PMNew")return true;string id=Get(d,"peer"),content=pmPending;peers[id]=Get(d,"name",id);pmQuery="";pmPending=null;navError="";
   if(!String.IsNullOrEmpty(content))drafts["pm:"+id]=content;Switch("pm:"+id);
   if(!String.IsNullOrEmpty(content)){pendingOut[id]=content;Draft="";deferred.Enqueue("/pm "+id+" "+content);}return true;
  }
  if(type=="pm_error"){navError=Get(d,"error");string query=Get(d,"query"),content;if(View=="PMNew")deferred.Enqueue("/pmfind "+query);if(pendingOut.TryGetValue(query,out content)){pendingOut.Remove(query);drafts["pm:"+query]=content;if(View=="pm:"+query)Draft=content;}return true;}
  return false;
 }
 void ScrollPrivateView(){
  if(View=="PMs"){scroll.Enqueue("PRIVATE MESSAGES / session only | N New message | B Back to "+pmReturn);int n=0;foreach(var pair in peers.Take(10))scroll.Enqueue((++n)+" "+pair.Value+" unread "+Count("pm:"+pair.Key));foreach(string entry in Source("PMs").Take(4))scroll.Enqueue(entry.Substring(entry.IndexOf('\t')+1));}
  else if(View=="PMNew")scroll.Enqueue("Find an online caller by handle or board/account ID. /back returns to "+pmReturn);
  else if(View.StartsWith("pm:")){scroll.Enqueue("PRIVATE / "+Prompt()+" | Esc: list /back: "+pmReturn);foreach(string row in Transcript(78).Skip(Math.Max(0,Transcript(78).Count-10)))scroll.Enqueue(row);}
 }
 bool NavPage(string key){
  if(key!="\x1b[D"&&key!="\x1b[C")return false;int direction=key=="\x1b[D"?-1:1;
  if(menus.ContainsKey(View)){var m=menus[View];int page=Math.Max(1,Math.Min(Int32.Parse(Get(m,"pages","1")),Int32.Parse(Get(m,"page","1"))+direction));string cmd=Get(m,"page_command",View=="Rooms"?"/rooms ":View=="Room"?"/ops ":View=="LinkStatus"?"/linkstatus ":"/help ");commands.Add(cmd+page);return true;}
  if(View=="PMs"||View=="PMNew"){pmPage=Math.Max(1,Math.Min(pmPages,pmPage+direction));if(View=="PMNew")commands.Add("/pmfind "+pmQuery+" --page "+pmPage);Dirty=true;return true;}return false;
 }
 string Hint(){
  if(View.StartsWith("pm:"))return "Tab or /back: "+pmReturn+" | Esc: PM list | /pms /help";
  if(View=="PMs"||View=="PMNew")return "Tab/Esc or /back: "+pmReturn+" | N: New message | /help";
  if(View=="Help"||View=="LinkStatus")return "Enter  Back to chat | "+(View=="LinkStatus"?"R Refresh | ":"")+"Left/Right Pages | "+(View=="Help"?"1-6 Jump | ":"")+"Esc/B Back";
  if(View=="Roster")return "Enter Chat | 1-3 Profile | A All online | O Room | Left/Right Pages";
  if(View=="Profile"&&Get((Dictionary<string,object>)menus["Profile"]["profile"],"preview")=="True")return "Enter  Back to editor | E Edit | Preview only; S saves in editor";
  if(View=="Profile")return "Enter  Back to chat | "+(menus[View].ContainsKey("profile")&&Get((Dictionary<string,object>)menus[View]["profile"],"own")=="True"?"E Edit profile | ":"")+"Esc/B Back";
  if(View=="ProfileEdit")return "1-6 Edit | - Clear | P Preview | S Save | C/Esc Cancel";
  if(menus.ContainsKey(View))return "Esc or /back: "+Room+" | Left/Right: page "+Get(menus[View],"page","1")+"/"+Get(menus[View],"pages","1")+" | /help";
  if(View=="RoomCreate")return "Esc: return to "+Room+" | Enter: next field | /back: cancel";
  if(reviewSource!=null)return "PgDn Live | "+(Sidebar?"/sidebar":"/sidebar Show roster + memo")+" | Tab PMs | Enter Roster | /help";
  return Sidebar?"Tab PMs | Enter Roster | /sidebar | /switch | /settings | /help":"/sidebar Show roster + memo | Tab PMs | Enter Roster | /help";
 }
 bool PaintNavigation(Action<int,int,string> put,Theme p){
  if(!IsMenu()&&!View.StartsWith("pm:"))return false;
  if(View=="Profile"&&menus[View].ContainsKey("profile")){PaintProfile(put,p);return true;}
  if(View=="Help"){PaintHelp(put,p);return true;}if(View=="LinkStatus"&&menus[View].ContainsKey("dashboard")){PaintDashboard(put,p);return true;}
  bool pm=View=="PMs"||View=="PMNew"||View.StartsWith("pm:");string title=pm?"PRIVATE / SESSION ONLY":menus.ContainsKey(View)?Get(menus[View],"title"):"CREATE A ROOM";
  put(2,1,(pm?p.PM:p.Accent)+title);put(3,1,p.Accent+(View.StartsWith("pm:")?"[Back to PM list: Esc or Ctrl+B]":(View=="Room"||View=="RoomCreate"||View=="PMNew")?"[Esc: Back to "+(View=="PMNew"?pmReturn:Room)+"]":"[B: Back to "+(pm?pmReturn:Room)+"]"));
  if(View=="Help"||View=="LinkStatus")put(3,1,p.Accent+"[B / Esc - Back to chat]  Page "+Get(menus[View],"page","1")+"/"+Get(menus[View],"pages","1"));
  var lines=new List<string>();
  if(View=="PMs"){
   lines.AddRange(new[]{"N - New message","Choose a conversation number (page with Left/Right).",""});var keys=peers.Keys.ToList();pmPages=Math.Max(1,(keys.Count+9)/10);pmPage=Math.Min(pmPage,pmPages);
   for(int i=(pmPage-1)*10;i<Math.Min(keys.Count,pmPage*10);i++)lines.Add((i+1)+" "+peers[keys[i]]+"  unread "+Count("pm:"+keys[i]));if(keys.Count==0)lines.Add("No conversations yet. Press N to find someone.");var legacy=Transcript(77,"PMs");for(int i=Math.Max(0,legacy.Count-4);i<legacy.Count;i++)put(18+i-Math.Max(0,legacy.Count-4),2,legacy[i]);
  }else if(View=="PMNew"){
   put(6,2,Body+"Enter a handle or board/account ID. Collisions need a board choice.");for(int i=0;i<Math.Min(6,pmChoices.Count);i++)put(9+i,2,p.Handle+Clip((i+1)+" "+Get(pmChoices[i],"name")+" ("+Get(pmChoices[i],"id")+")",77));put(17,2,Body+"Choose a number or type Amy@board. /pmfind QUERY --page N");if(pmPending!=null)put(19,2,p.PM+"Private draft retained; it will never be sent to a room.");
  }else if(View=="RoomCreate"){
   lines.AddRange(new[]{"Create a persistent public or invite-only room.","Owner, operators, bans and invitations survive hub restart.","Invite-only names and contents are hidden from nonmembers.","","Enter each field below. Use - for an empty topic or memo."});string[] labels={"Visibility","Name","Topic","Memo"};for(int i=0;i<createValues.Count;i++)lines.Add(labels[i]+": "+createValues[i]);
  }else if(View.StartsWith("pm:")){
   var rows=Transcript(78);int start=Math.Max(0,rows.Count-(Rows-8));for(int i=start;i<rows.Count;i++)put(6+i-start,1,rows[i]);
  }else {foreach(object line in (IEnumerable)menus[View]["lines"])lines.Add(line.ToString());Dictionary<string,object> current;if(View=="Room"&&lines.Count>0&&rooms.TryGetValue(Room,out current)&&current.ContainsKey("moderated"))lines[0]=Regex.Split(lines[0],@" \| [-+]m")[0]+(Get(current,"moderated")=="True"?" | +m (voice required)":" | -m (open chat)");}
  if(View=="Room"&&rooms.ContainsKey(Room)&&Get(rooms[Room],"operator")=="True"&&!Choices(menus[View]).Any()&&!roomRefreshPending){roomRefreshPending=true;deferred.Enqueue("/room");}
  Dictionary<string,object> live;if(View=="Room"&&lines.Count>=3&&rooms.TryGetValue(Room,out live)&&live.ContainsKey("owner")){
   lines[1]="Owner: "+(Get(live,"owner")==""?"Network administration":Get(live,"owner"));
   if(Get(menus[View],"page","1")=="1"){int stop=3;while(stop<lines.Count&&lines[stop].StartsWith("  "))stop++;var operators=new List<string>();object items;if(live.TryGetValue("operators",out items))foreach(object account in (IEnumerable)items)operators.Add("  "+account);if(operators.Count==0)operators.Add("  Owner only; none assigned.");lines.RemoveRange(3,stop-3);lines.InsertRange(3,operators);}
   lines.RemoveAll(x=>x.StartsWith("X Transfer owner"));if(Get(live,"you_owner")=="True")lines.Insert(Math.Max(0,lines.Count-1),"X Transfer owner (owner only)");if(Get(live,"operator")=="False"){int stop=3;while(stop<lines.Count&&lines[stop].StartsWith("  "))stop++;lines=lines.Take(stop).Concat(new[]{"Member: ask a room operator for changes.","Safety: /ignore HANDLE | /report ID REASON"}).ToList();}
  }
  for(int i=0;i<Math.Min(15,lines.Count);i++)put(5+i,2,(new[]{"/","Owner:","T Topic","V Voice","X Transfer"}.Any(prefix=>lines[i].StartsWith(prefix))?p.Accent:Body)+Clip(lines[i],77));
  if(navError!="")put(Rows-2,1,p.PM+Clip(navError,79));return true;
 }
 static void TestNavigation(){
  var ui=new TerminalUI();ui.Draft="public draft";ui.Submit("/pms");ui.Submit("n");ui.pmPending="private pending";ui.Submit("Amy");
  ui.Feed("UI | {\"type\":\"pm_error\",\"query\":\"Amy\",\"error\":\"Ambiguous handle\"}");
  if(ui.pmPending!="private pending"||ui.View!="PMNew")throw new Exception("failed lookup lost draft");
  ui.Feed("UI | {\"type\":\"pm_open\",\"query\":\"Amy\",\"peer\":\"lab/2\",\"name\":\"Amy@lab\"}");
  if(!ui.TakePendingCommands().Contains("/pm lab/2 private pending")||!ui.Prompt().StartsWith("To Amy@lab"))throw new Exception("resolved PM routing");
  ui.Draft="private draft";ui.Back(false);if(ui.View!="PMs")throw new Exception("PM list back");ui.Submit("/back");if(ui.View!="#lobby"||ui.Draft!="public draft")throw new Exception("public draft restoration");
  string painted=ui.Paint();if(painted.LastIndexOf("\x1b[25;1H")<painted.LastIndexOf("\x1b[24;1H"))throw new Exception("bottom prompt");
  ui.Feed("UI | {\"type\":\"menu\",\"view\":\"Help\",\"title\":\"HELP\",\"lines\":[\"/rooms Browse rooms\"],\"choices\":[],\"page\":1,\"pages\":4}");
  ui.Notice("Hub disconnected test notice");if(!ui.Paint().Contains("Hub disconnected test notice"))throw new Exception("menu connection notice hidden");
  ui.Feed("<Ada@lab> incoming help proof");ui.Key('b');if(ui.Draft!="public draft"||ui.Paint().Contains("incoming help proof")||ui.Count("#lobby")!=1)throw new Exception("menu chat anchor");ui.Navigate("\x1b[6~");if(!ui.Paint().Contains("incoming help proof"))throw new Exception("menu incoming retained");
  ui.Feed("CHANNELS | focus #retro | #lobby #retro");ui.Submit("/pm lab/2");ui.Back(true);if(ui.View!="#retro")throw new Exception("direct PM previous channel");
  var fallback=new TerminalUI();fallback.Screen=false;fallback.Feed("UI | {\"type\":\"pm\",\"peer\":\"lab/2\",\"name\":\"Amy@lab\",\"text\":\"scroll-private-proof\",\"direction\":\"in\"}");if(fallback.Paint().Contains("scroll-private-proof"))throw new Exception("scroll PM exposed while in public view");fallback.Submit("/pms");if(!fallback.Paint().Contains("N New message"))throw new Exception("scroll PM list controls");fallback.Submit("1");if(!fallback.Paint().Contains("scroll-private-proof"))throw new Exception("scroll PM conversation missing");
  var pending=new TerminalUI();pending.Draft="public pending draft";pending.BeginPM("Amy");pending.Back(true);pending.Feed("UI | {\"type\":\"pm_open\",\"query\":\"Amy\",\"peer\":\"lab/2\",\"name\":\"Amy@lab\"}");if(pending.View!="#lobby"||pending.Draft!="public pending draft")throw new Exception("late PM lookup overrode Back");pending.BeginPM("Amy");pending.OpenSettings();pending.Feed("UI | {\"type\":\"pm_open\",\"query\":\"Amy\",\"peer\":\"lab/2\",\"name\":\"Amy@lab\"}");if(pending.View!="Settings")throw new Exception("late PM lookup overrode Settings");pending.FinishSettings();if(pending.View!="pm:lab/2")throw new Exception("deferred lookup not restored");
  var unauthorized=new TerminalUI();unauthorized.Draft="keep public draft";unauthorized.Switch("#unknown-private");if(unauthorized.View!="#lobby"||unauthorized.Draft!="keep public draft")throw new Exception("unjoined switch changed draft destination");unauthorized.Feed("CHANNELS | focus #secret | #lobby #secret");unauthorized.Submit("/pms");unauthorized.Feed("CHANNELS | focus #lobby | #lobby");if(unauthorized.pmReturn!="#lobby"||unauthorized.Paint().Contains("#secret"))throw new Exception("revoked room in PM navigation");
  ui.Rows=24;if(ui.Paint().Contains("\x1b[25;"))throw new Exception("24-row statusbar compatibility");
  var preview=new TerminalUI();preview.Feed("UI | {\"type\":\"menu\",\"view\":\"Profile\",\"title\":\"Preview\",\"lines\":[],\"choices\":[],\"profile\":{\"id\":\"a/1\",\"preview\":true,\"status\":\"Staged status\"}}");preview.Feed("UI | {\"type\":\"self\",\"id\":\"a/1\",\"status\":\"Saved status\",\"away\":false}");if(Get((Dictionary<string,object>)preview.menus["Profile"]["profile"],"status")!="Staged status")throw new Exception("presence overwrote staged profile preview");
  Console.WriteLine("PASS: PM lookup failures/drafts, explicit back destinations, hub help menus and bottom-row controls.");
 }

}
