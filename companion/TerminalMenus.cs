// Modal caller settings and standard 16-color ANSI presentation; no authority here.
using System;
using System.Collections;
using System.Collections.Generic;
using System.Linq;
using System.Text;
using System.Text.RegularExpressions;

public sealed partial class TerminalUI {
 sealed class Theme {
  public string Border,Bar,Accent,Handle,Clock,Action,Notice,PM="\x1b[1;35m",Mention;
  public Theme(string border,string bar,string accent,string handle,string clock,string action,string notice,string mention){Border=border;Bar=bar;Accent=accent;Handle=handle;Clock=clock;Action=action;Notice=notice;Mention=mention;}
 }
 static string LayoutName(string value){return value=="corner-booth"?"Corner Booth":value=="night-shift"?"Night Shift":"Switchboard";}
 const string Reset="\x1b[0m",Body="\x1b[1;37m";
 static Theme Colors(string layout){
  if(layout=="night-shift")return new Theme("\x1b[0;33m","\x1b[0;41;1;33m","\x1b[1;33m","\x1b[1;33m","\x1b[0;37m","\x1b[1;31m","\x1b[0;33m","\x1b[0;41;1;37m");
  if(layout=="corner-booth")return new Theme("\x1b[0;36m","\x1b[0;46;30m","\x1b[1;33m","\x1b[1;36m","\x1b[0;37m","\x1b[1;33m","\x1b[0;36m","\x1b[0;41;1;37m");
  return new Theme("\x1b[1;34m","\x1b[0;44;1;37m","\x1b[1;36m","\x1b[1;36m","\x1b[0;37m","\x1b[1;32m","\x1b[0;36m","\x1b[1;33m");
 }
 public bool AsciiBorders=false;
 string menuReturn="#lobby",menuStage="switchboard",menuError="",menuInput="",reviewView="";
 string lastChat="#lobby";List<string> lastChatSource;
 int menuSelection=0,rosterPage=1,rosterPages=1;
 bool menuSidebar=true,menuSaving=false,menuShortcut=false,swallowEnter=false,rosterCapture=false,rosterVisible=false;
 DateTime escapeAt,saveAt,exitGuard;
 List<string> menuSource,reviewSource;
 readonly List<string> rosterLines=new List<string>();
 List<string> Source(string view){List<string> result;if(reviewView==view&&reviewSource!=null)return reviewSource;return logs.TryGetValue(view,out result)?result:new List<string>();}
 void Live(){reviewSource=null;reviewView="";unread[View]=0;}
 void OpenSettings(){
  if(!Screen){commands.Add("/settings");Notice("Scrolling settings: /settings layout switchboard|corner-booth|night-shift; /settings reset");return;}
  if(View=="Settings")return;drafts[View]=Draft;menuReturn=View=="PMs"?lastChat:View;menuSource=new List<string>(View=="PMs"&&lastChatSource!=null?lastChatSource:Source(menuReturn));
  menuStage=Layout;menuSidebar=Sidebar;menuSelection=Array.IndexOf(layouts,Layout);menuSaving=false;menuError="";menuInput="";rosterVisible=false;
  View="Settings";Draft="";Dirty=true;
 }
 void FinishSettings(){
  string target=menuReturn;if(target.StartsWith("#")&&!Joined.Contains(target))target=Room;
  View=target;Draft=drafts.ContainsKey(target)?drafts[target]:"";
  if(target==menuReturn&&Count(target)>0){reviewView=target;reviewSource=menuSource;}else Live();
  menuSource=null;menuInput="";menuSaving=false;if(menuShortcut){swallowEnter=true;exitGuard=DateTime.UtcNow.AddMilliseconds(200);}menuShortcut=false;Dirty=true;
  if(target=="PMNew"&&pmDeferred!=null){var result=pmDeferred;pmDeferred=null;NavEvent(result);}
 }
 void SaveSettings(bool shortcut){if(menuSaving)return;menuSaving=true;menuShortcut=shortcut;saveAt=DateTime.UtcNow;menuError="";commands.Add("/settings layout "+menuStage+" sidebar "+(menuSidebar?"show":"hide"));Dirty=true;}
 void ActivateSettings(){if(menuSelection<3)menuStage=layouts[menuSelection];else if(menuSelection==3)menuSidebar=!menuSidebar;else if(menuSelection==4)SaveSettings(false);else if(menuSelection==5)FinishSettings();else{menuStage="switchboard";menuSidebar=true;}Dirty=true;}
 void SettingsKey(int c){
  if(menuSaving)return;
  if(menuInput!=""||c=='/'){
   if(c==13||c==10){string input=menuInput;menuInput="";if(input=="/save")SaveSettings(false);else if(input=="/cancel")FinishSettings();else if(input=="/settings reset"){menuStage="switchboard";menuSidebar=true;}else if(input.StartsWith("/settings layout ")&&layouts.Contains(input.Substring(17)))menuStage=input.Substring(17);}
   else if(c==8||c==127){if(menuInput.Length>0)menuInput=menuInput.Substring(0,menuInput.Length-1);}
   else if(c>=32&&c<=126&&menuInput.Length<64)menuInput+=(char)c;
   Dirty=true;return;
  }
  char key=Char.ToLowerInvariant((char)c);
  if(key>='1'&&key<='3'){menuSelection=key-'1';menuStage=layouts[menuSelection];}
  else if(key=='h'){menuSidebar=!menuSidebar;menuSelection=3;}else if(key=='r'){menuStage="switchboard";menuSidebar=true;menuSelection=6;}
  else if(key=='c'){menuShortcut=true;FinishSettings();}
  else if(key=='s')SaveSettings(true);
  else if(c==10||c==13)ActivateSettings();
  Dirty=true;
 }
 public void FlushEscape(){lock(Gate){
  if(escape!=""&&(DateTime.UtcNow-escapeAt).TotalMilliseconds>150){bool lone=escape=="\x1b";escape="";if(lone){if(View=="Settings"){if(!menuSaving)FinishSettings();}else if(rosterVisible){rosterVisible=false;Live();Dirty=true;}else if(!Back(false)){Live();Dirty=true;}}}
  if(menuSaving&&(DateTime.UtcNow-saveAt).TotalSeconds>8){menuSaving=false;menuError="Save unconfirmed. Retry or cancel.";Dirty=true;}
 }}
 void Navigate(string key){
  if(View=="Settings"){if(!menuSaving){menuSelection=(menuSelection+(key=="\x1b[A"||key=="\x1b[Z"?-1:1)+7)%7;Dirty=true;}return;}
  if(NavPage(key))return;
  if(rosterVisible){if((key=="\x1b[6~"||key=="\x1b[C")&&rosterPage<rosterPages)commands.Add("/here "+(rosterPage+1));else if((key=="\x1b[5~"||key=="\x1b[D")&&rosterPage>1)commands.Add("/here "+(rosterPage-1));return;}
  if(key=="\x1b[6~"||key=="\x1b[F"||key=="\x1b[4~"){Live();Dirty=true;}
 }
 string Glyphs(){return AsciiBorders?"+-+|+-+":"┌─┐│└─┘";}
 void Box(Action<int,int,string> put,int top,int left,int bottom,int right,string color){
  string g=Glyphs();put(top,left,color+g[0]+new String(g[1],right-left-1)+g[2]);put(bottom,left,color+g[4]+new String(g[5],right-left-1)+g[6]);
  for(int y=top+1;y<bottom;y++){put(y,left,color+g[3]);put(y,right,color+g[3]);}
 }
 void PaintSettings(Action<int,int,string> put,Theme p){
  Box(put,4,4,21,76,p.Border);PaintTitle(put,p);
  put(2,4,p.Accent+"CALLER SETTINGS / Nothing changes until Save & Return.");put(5,7,p.Accent+"LAYOUT");put(6,7,Body+"Saved: "+LayoutName(Layout));
  string[] labels={"1  Switchboard     Cobalt / ice blue","2  Corner Booth    Teal / warm accents","3  Night Shift     Amber / burgundy","H  Sidebar         "+(menuSidebar?"Shown":"Hidden"),"S  Save & Return","C  Cancel","R  Reset to Default"};int[] ys={8,9,10,11,16,17,18};
  for(int i=0;i<7;i++){string radio=i<3?(layouts[i]==menuStage?"[*] ":"[ ] "):"    ";put(ys[i],7,(i==menuSelection?p.Bar:Body)+((i==menuSelection?"> ":"  ")+radio+labels[i]).PadRight(64));}
  Theme preview=Colors(menuStage);put(13,7,p.Accent+"COLOR PREVIEW  "+Body+LayoutName(menuStage));put(14,7,preview.Bar+" ROOM "+Reset+" "+preview.Clock+"21:45 "+preview.Handle+"Nova "+Body+"Good company. "+preview.Action+"* waves");
  put(15,7,p.Accent+"Staged: "+LayoutName(menuStage)+(menuStage!=Layout?"  (unsaved)":""));
  int roomCount=unread.Where(x=>x.Key.StartsWith("#")).Sum(x=>x.Value),pmCount=peers.Keys.Sum(k=>Count("pm:"+k))+Count("PMs");
  string status=menuSaving?"Saving to your authenticated account...":menuError!=""?menuError:"Waiting: "+roomCount+" room messages | "+pmCount+" private messages";
  put(20,7,(pmCount>0?p.PM:Body)+Clip(status,66));if(menuInput!="")put(22,7,Body+"Command: "+menuInput);
  put(Rows-2,3,p.Accent+"Up/Down, Tab: select  Enter: choose  1-3: layout  S: save  C: cancel");put(Rows-1,3,Body+"H: sidebar  R: reset for next save  Esc: cancel");put(Rows,3,p.Border+Clip("Return to "+menuReturn+" with its draft",75));
 }
 void PaintRoster(Action<int,int,string> put,Theme p){
  Box(put,3,2,22,79,p.Border);put(1,1,p.Bar+(" ETERNAL LINK / ROOM ROSTER / "+Room).PadRight(80));
  var rows=new List<string>();foreach(string line in rosterLines)rows.AddRange(Wrap(line,73));for(int i=0;i<Math.Min(17,rows.Count);i++)put(4+i,4,(Plain(rows[i]).Contains("(")?p.Handle:Body)+Plain(rows[i]));
  put(Rows-1,2,p.Accent+"Enter: refresh  Left/Right or PgUp/PgDn: page  Esc/Tab: back to chat");put(Rows,2,Body+"Temporary view. The room transcript is unchanged.");
 }
 public string Paint(){lock(Gate){Dirty=false;
  if(!Screen&&View!="Settings"){string output=String.Join("\r\n",scroll);scroll.Clear();return "\r\x1b[2K"+(output==""?"":Program.Style(output,true,Encoding)+"\r\n")+Prompt()+Draft;}
  Theme p=Colors(Layout);bool amber=Layout=="night-shift";int width=Sidebar?(Layout=="switchboard"?55:58):80,side=width+2,end=Rows-(amber&&Sidebar?5:3);
  var b=new StringBuilder("\x1b[0m\x1b[?7l");Action<int,int,string> put=(y,x,value)=>b.Append("\x1b[").Append(y).Append(';').Append(x).Append('H').Append(value).Append(Reset);
  for(int y=1;y<=Rows;y++)put(y,1,"\x1b[2K");
  if(View=="Settings"){PaintSettings(put,p);return b.ToString();}if(rosterVisible){PaintRoster(put,p);return b.ToString();}
  PaintTitle(put,p);
  if(PaintNavigation(put,p)){string prefix=Prompt();Footer(put,Hint());if(new[]{"Help","LinkStatus","Roster","Profile"}.Contains(View)){if(panelCommand!="")put(Rows,1,Body+Clip("Shortcut: "+panelCommand,79));return b.ToString();}put(Rows,1,p.PM+Clip(prefix,60)+Body+Draft.Substring(Math.Max(0,Draft.Length-Math.Max(1,79-Math.Min(prefix.Length,60)))));b.Append("\x1b["+Rows+";"+Math.Min(80,Math.Min(prefix.Length,60)+Draft.Length+1)+"H");return b.ToString();}
  Dictionary<string,object> meta;if(!rooms.TryGetValue(Room,out meta))meta=new Dictionary<string,object>();string memo=Get(meta,"memo");int alerts=peers.Keys.Sum(k=>Count("pm:"+k))+Count("PMs");int roomAlerts=Joined.Where(v=>v!=View).Sum(v=>Count(v));string suffix=(reviewSource!=null&&Count(View)>0?" | New +"+Count(View):"")+(roomAlerts>0?" | Rooms +"+roomAlerts:"")+(alerts>0?" | PMs +"+alerts:""),header="["+Room+"]: "+(Get(meta,"topic")==""?"No topic set":Get(meta,"topic"));int limit=79-suffix.Length;put(2,1,p.Accent+(header.Length<=limit?header:Clip(header,limit-3)+"...")+p.PM+suffix);
  if(Windowed&&Sidebar&&View.StartsWith("#")){PaintWindows(put,p.Accent,memo);}
  else {
   put(3,1,navError!=""?p.PM+Clip(navError,width):p.Border+"TIME  CALLER    MESSAGE");var rows=Transcript(width);
   if(View=="PMs"){rows=new List<string>{p.PM+"PRIVATE MESSAGES - session only",Body+"Type a conversation number.",""};int n=0;foreach(string k in peers.Keys)rows.Add(Body+(++n)+" "+peers[k]+" +"+Count("pm:"+k));rows.AddRange(Transcript(width,"PMs"));}
   int top=Math.Max(0,rows.Count-(end-3));for(int i=top;i<rows.Count;i++)put(4+i-top,1,rows[i]);
   if(Sidebar){
   Box(put,3,side,end,79,p.Border);int inner=78-side;var members=new List<Dictionary<string,object>>();object items;if(meta.TryGetValue("members",out items))foreach(object item in (IEnumerable)items)members.Add((Dictionary<string,object>)item);
   put(4,side+1,p.Bar+Clip((" IN ROOM "+Get(meta,"count",members.Count.ToString())).PadRight(inner),inner));
   PaintNicks(put,p,meta,members,side,inner);
   if(amber){put(Rows-4,1,p.Bar+" PINNED MEMO".PadRight(80));var pins=Wrap(memo,78);for(int i=0;i<Math.Min(2,pins.Count);i++)put(Rows-3+i,2,Body+pins[i]);}
   else{put(15,side+1,p.Bar+Clip(" PINNED MEMO".PadRight(inner),inner));var pins=Wrap(memo,inner);for(int i=0;i<Math.Min(Math.Max(0,end-17),pins.Count);i++)put(17+i,side+1,Body+pins[i]);}
   }
   Footer(put,Hint());
  }
  string prompt=Prompt();put(Rows,1,(View.StartsWith("pm:")?p.PM:p.Accent)+prompt+Body+Draft.Substring(Math.Max(0,Draft.Length-Math.Max(1,79-prompt.Length))));b.Append("\x1b["+Rows+";"+Math.Min(80,prompt.Length+Draft.Length+1)+"H");return b.ToString();
 }}
 void PaintTitle(Action<int,int,string> put,Theme p){string middle=(SelfAway?"[AFK] ":"")+(SelfStatus!=""?"STATUS: "+SelfStatus:"");if(middle.Length>41)middle=Clip(middle,38)+"...";if(middle.Length>38)middle=Clip(middle,35)+"...";put(1,1,p.Bar+" ETERNAL LINK | "+middle.PadRight(38)+"  "+Layout.ToUpperInvariant().Replace('-',' ').PadLeft(24));}
 void Footer(Action<int,int,string> put,string text){put(Rows-1,1,(Layout=="switchboard"?"\x1b[0;44;1;37m":Layout=="corner-booth"?"\x1b[0;41;1;37m":"\x1b[0;41;1;33m")+Clip(text,80).PadRight(80));}
 void Section(Action<int,int,string> put,Theme p,int row,string label){put(row,1,p.Bar+Clip(" "+label,80).PadRight(80));}
 void PaintNicks(Action<int,int,string> put,Theme p,Dictionary<string,object> meta,List<Dictionary<string,object>> members,int side,int inner){
  int total=Int32.Parse(Get(meta,"count",members.Count.ToString())),limit=total>16?14:16,width=(inner-1)/2;
  for(int i=0;i<Math.Min(limit,members.Count);i++){var m=members[i];string marker=Get(m,"ghost")=="True"?"~":Get(m,"away")=="True"?"~":Get(m,"role");string name=marker+Get(m,"name").Split('@')[0];if(name.Length>width)name=Clip(name,width-1)+"~";put(6+i/2,side+1+(i%2)*(width+1),(Get(m,"ghost")=="True"?p.Clock:p.Handle)+name.PadRight(width));}
  if(total>16)put(13,side+1,p.Accent+Clip("+"+(total-Math.Min(limit,members.Count))+" more",inner));
 }
 void PaintProfile(Action<int,int,string> put,Theme p){
  var card=(Dictionary<string,object>)menus["Profile"]["profile"];Section(put,p,2,"PROFILE / "+Get(card,"name").Split('@')[0]+" / "+Get(card,"board"));Section(put,p,4,"STATUS (public)"+(Get(card,"away")=="True"?"  [AFK]":""));put(5,2,p.Accent+Clip(Get(card,"status")==""?"Not set":Get(card,"status"),76));Section(put,p,6,"BIO (public)");
  var bio=Wrap(Get(card,"bio")==""?"No bio yet.":Get(card,"bio"),76);for(int i=0;i<Math.Min(4,bio.Count);i++)put(7+i,2,Body+Plain(bio[i]));if(Get(card,"away")=="True"&&Get(card,"away_note")!="")put(11,2,p.Clock+Clip("AFK note (public): "+Get(card,"away_note"),76));int row=12;string[] labels={"City","State/Province","Country","Website or social link"},keys={"city","region","country","url"};for(int i=0;i<keys.Length;i++)if(Get(card,keys[i])!=""){var lines=Wrap(labels[i]+": "+Get(card,keys[i]),76);foreach(string line in lines.Take(3)){put(row,2,Body+line);row++;}}
  if(Get(card,"legacy_location")!=""&&new[]{"city","region","country"}.All(k=>Get(card,k)=="")){put(row++,2,Body+Clip("Previous location: "+Get(card,"legacy_location"),76));}
  if(row<=20)put(row++,2,p.Clock+Clip("Current session: "+Get(card,"session")+" | Cumulative: unavailable",76));if(row<=21)put(row,2,p.Accent+Clip("Verified: "+Get(card,"roles"),76));if(Get(card,"own")=="True"&&Get(card,"choose_link")=="True")put(22,2,p.Accent+"E Edit: choose which previous website/social link to display.");if(navError!="")put(Rows-2,1,p.PM+Clip(navError,79));
 }
 void PaintHelp(Action<int,int,string> put,Theme p){
  var menu=menus["Help"];Section(put,p,2,Get(menu,"title","HELP")+"  ["+Get(menu,"page","1")+"/"+Get(menu,"pages","1")+"]");
  put(3,2,p.Accent+"1 Quick Start  2 Rooms  3 PMs  4 Actions  5 Appearance  6 Sysop");int i=0;
  foreach(object item in (IEnumerable)menu["lines"]){if(i>=15)break;string line=item.ToString();var split=Regex.Split(line," {2,}");if(split.Length>1){string label=split[0],body=String.Join(" ",split.Skip(1));put(5+i,2,p.Accent+label+Body+Clip(new String(' ',Math.Max(1,12-label.Length))+body,Math.Max(0,77-label.Length)));}else put(5+i,2,(line.StartsWith("/")?p.Accent:Body)+Clip(line,77));i++;}
  if(navError!="")put(Rows-2,1,p.PM+Clip(navError,79));
 }
 void PaintDashboard(Action<int,int,string> put,Theme p){
  var menu=menus["LinkStatus"];var d=(Dictionary<string,object>)menu["dashboard"];string page=Get(menu,"page","1")+"/"+Get(menu,"pages","1");Section(put,p,2,"SYSOP DASHBOARD / "+page);
  string[] labels={"BOARDS WITH CALLER LINKS","NETWORK CALLER SESSIONS","YOUR BOARD SESSIONS"},keys={"linked","active","own"};
  for(int i=0;i<3;i++){int x=1+27*i;put(3,x,p.Bar+labels[i].PadRight(26));put(4,x,p.Accent+Get(d,keys[i]).PadRight(26));}
  put(5,2,p.Accent+Clip("CLIENT VERSION: "+Get(d,"client","Unknown"),77));put(21,2,Body+"Ghost sessions: "+Get(d,"ghosts")+" network / "+Get(d,"own_ghosts")+" your board");Section(put,p,6,"HUB");put(7,2,Body+Clip("Uptime "+Get(d,"uptime")+" | IRC relay: "+Get(d,"relay"),77));
  Section(put,p,8,"BOARDS / "+page);put(9,2,p.Accent+"Board".PadRight(22)+" "+"Platform".PadRight(13)+" "+"Link".PadRight(9)+"Active".PadLeft(5)+" "+"Ghosts".PadLeft(6));int row=10;
  foreach(object item in (IEnumerable)d["boards"]){if(row>14)break;var board=(Dictionary<string,object>)item;put(row,2,Body+Clip(Get(board,"name"),21).PadRight(22)+" "+Clip(Get(board,"platform"),12).PadRight(13)+" "+(Get(board,"active")!="0"?p.Action:p.Clock)+Get(board,"state").PadRight(9)+Body+Get(board,"active").PadLeft(5)+" "+Get(board,"ghosts").PadLeft(6));put(row+1,3,p.Clock+Clip("Last caller entry UTC: "+Get(board,"last_entry"),76));row+=2;}
  put(16,2,p.Clock+"No board heartbeat: zero callers = Unknown. Active = caller sessions.");Section(put,p,17,"ACTIVITY / "+Get(d,"window")+" / "+Get(d,"scope"));
  put(18,2,p.Accent+"Entries "+Body+Get(d,"entries")+p.Accent+"  |  Unique callers "+Body+Get(d,"unique"));put(19,2,p.Accent+"Room messages "+Body+Get(d,"messages")+p.Accent+"  |  Actions "+Body+Get(d,"actions"));put(20,2,p.Clock+"UTC calendar day. Entries include reconnects; PMs are excluded.");
  if(navError!="")put(Rows-2,1,p.PM+Clip(navError,79));
 }
 static void TestLounge(){
  foreach(int height in new[]{24,25})foreach(string layout in layouts){var ui=new TerminalUI();ui.Rows=height;ui.Layout=layout;ui.Draft="public draft";for(int n=0;n<35;n++)ui.Feed("<Amy@lab> "+new String('x',200));string frame=ui.Paint();if(!ReviewRow(frame,height-1).Contains("Tab PMs | Enter Roster")||!Regex.IsMatch(frame,@"\x1b\[0;4[14];1;3[37]m")||!ReviewRow(frame,height).Contains("#lobby > public draft")||frame.Contains("\x1b["+(height+1)+";"))throw new Exception("lounge footer geometry");}
  var grid=new TerminalUI();var people=new List<Dictionary<string,object>>();for(int i=0;i<20;i++)people.Add(new Dictionary<string,object>{{"name","Nick"+i.ToString("00")+"@remote"},{"platform","Synchronet"}});grid.rooms["#lobby"]=new Dictionary<string,object>{{"members",people.ToArray()},{"count",20}};string painted=grid.Paint();if(!ReviewRow(painted,6).Contains("Nick00")||!ReviewRow(painted,6).Contains("Nick01")||painted.Contains("Synchronet")||!painted.Contains("+6 more"))throw new Exception("nickname grid/overflow");
  for(int page=1;page<=6;page++){var ui=new TerminalUI();ui.Draft="public draft";ui.Key(9);ui.Submit("/pm lab/2");ui.Draft="private draft";ui.Feed("UI | {\"type\":\"menu\",\"view\":\"Help\",\"title\":\"HELP\",\"lines\":[],\"choices\":[],\"page\":"+page+",\"pages\":6}");if(ui.Paint().Contains("Help >"))throw new Exception("read-only prompt");var commands=ui.Key(13);ui.Key(10);if(ui.View!="#lobby"||ui.Draft!="public draft"||commands.Contains("")||ui.rosterVisible||ui.reviewSource==null)throw new Exception("read-only Enter consumed/anchor");ui.Key(9);if(ui.Draft!="private draft")throw new Exception("private draft after panel Enter");}
  Console.WriteLine("PASS: full-width controls, nickname grid/overflow, read-only Enter/CRLF on all Help pages and independent drafts.");
 }
 static void TestPresenceAppearance(){
  var ui=new TerminalUI();ui.Feed("UI | {\"type\":\"self\",\"id\":\"lab/1\",\"status\":\"Playing LORD\",\"away\":true}");if(!ui.Paint().Contains("[AFK] STATUS: Playing LORD"))throw new Exception("AFK/status top bar");if(ui.Key(13).Contains("/active"))throw new Exception("empty Enter cleared AFK");ui.Key('/');ui.Key('a');ui.Key('f');ui.Key('k');if(ui.commands.Contains("/active"))throw new Exception("explicit AFK auto-return");ui.Key(21);if(!ui.Key('h').Contains("/active")||ui.Key('i').Contains("/active"))throw new Exception("printable AFK return once");
  foreach(string layout in layouts){ui=new TerminalUI();ui.Layout=layout;ui.Feed("<Amy@lab> "+new String('x',200));ui.reviewView="#lobby";ui.reviewSource=new List<string>(ui.Source("#lobby"));var anchor=ui.reviewSource;ui.Draft="keep draft";ui.commands.Clear();ui.Submit("/sidebar");if(!ui.commands.Contains("/sidebar"))throw new Exception("sidebar command");ui.Feed("UI | {\"type\":\"preference\",\"layout\":\""+layout+"\",\"sidebar\":false}");string frame=ui.Paint();if(frame.Contains("IN ROOM")||frame.Contains("PINNED MEMO")||!frame.Contains(new String('x',64))||ui.Draft!="keep draft"||!Object.ReferenceEquals(anchor,ui.reviewSource))throw new Exception("sidebar rewrap/draft/anchor");ui.Feed("UI | {\"type\":\"preference\",\"layout\":\""+layout+"\",\"sidebar\":true}");if(!ui.Paint().Contains("IN ROOM"))throw new Exception("sidebar restore");}
  Console.WriteLine("PASS: authenticated AFK/status top bar, printable/explicit AFK behavior, sidebar full-width rewrap and retained drafts/anchors.");
 }
 static string ReviewRow(string frame,int row){
  var result=new StringBuilder();foreach(Match match in Regex.Matches(frame,@"\x1b\[(\d+);(\d+)H([\s\S]*?)(?=\x1b\[\d+;\d+H|$)"))if(Int32.Parse(match.Groups[1].Value)==row)result.Append(Plain(match.Groups[3].Value));return result.ToString();
 }
 static void TestReviewPolish(){
  foreach(int height in new[]{24,25}){
   var ui=new TerminalUI();ui.Rows=height;ui.Layout="night-shift";ui.Draft="keep draft";
   ui.Feed("UI | {\"type\":\"room\",\"room\":\"#lobby\",\"memo\":\""+new String('A',78)+" Second memo line.\"}");
   for(int i=0;i<30;i++)ui.Feed("<Amy@lab> chat-"+i);string frame=ui.Paint();
   if(!ReviewRow(frame,height-5).Contains("chat-29")||!ReviewRow(frame,height-4).Contains("PINNED MEMO")||!ReviewRow(frame,height-2).Contains("Second memo line.")||!ReviewRow(frame,height-1).Contains("/help")||!ReviewRow(frame,height).Contains("#lobby > keep draft"))throw new Exception("memo/chat/input geometry");
  }
  var room=new TerminalUI();room.Feed("UI | {\"type\":\"menu\",\"view\":\"Room\",\"title\":\"CONTROLS\",\"lines\":[],\"choices\":[]}");
  room.Feed("UI | {\"type\":\"room\",\"room\":\"#lobby\",\"owner\":\"lab/1\",\"operator\":false}");room.navError="Old permission denial";
  room.Feed("UI | {\"type\":\"room\",\"room\":\"#lobby\",\"owner\":\"lab/1\",\"operator\":true}");if(room.navError!="")throw new Exception("stale authority notice");
  room.Switch("pm:lab/2");room.navError="Recipient unavailable";room.Feed("UI | {\"type\":\"room\",\"room\":\"#lobby\",\"owner\":\"lab/2\",\"operator\":false}");if(room.navError!="Recipient unavailable")throw new Exception("private notice cleared by room update");
  var notices=new TerminalUI();notices.Feed("* Nova@lab transferred ownership to Amy@lab.");notices.Feed("* Nova@lab set Amy@lab +o.");notices.Feed("* Nova@lab waves hello.");var rows=notices.Transcript(78).Select(Plain).ToArray();if(!rows.Any(row=>row.StartsWith("! * Nova@lab transferred"))||!rows.Any(row=>row.StartsWith("! * Nova@lab set"))||!rows.Any(row=>Regex.IsMatch(row,@"^\d{2}:\d{2} \* Nova waves")))throw new Exception("moderation/action distinction");
  Console.WriteLine("PASS: final review memo geometry, permission feedback and moderation/action distinction.");
 }
 static void TestMenus(){
  var tabs=new TerminalUI();tabs.Draft="tab draft";tabs.Key(9);tabs.Key(9);tabs.OpenSettings();tabs.FinishSettings();if(tabs.View!="#lobby"||tabs.Draft!="tab draft")throw new Exception("Settings tab primary return");
  var ui=new TerminalUI();ui.Feed("<Ada@lab> old view anchor");ui.Draft="room draft";ui.Switch("Settings");ui.Key('2');
  if(ui.Layout!="switchboard"||ui.menuStage!="corner-booth")throw new Exception("staging changed saved preference");
  ui.Feed("<Ada@lab> incoming during menu");ui.Feed("UI | {\"type\":\"pm\",\"peer\":\"lab/2\",\"name\":\"Bea@lab\",\"text\":\"private menu proof\",\"direction\":\"in\"}");
  if(ui.Paint().Contains("incoming during menu")||ui.Paint().Contains("private menu proof")||ui.Count("#lobby")!=1||ui.Count("pm:lab/2")!=1)throw new Exception("modal display or unread routing");
  string[] save=ui.Key('s');if(save.Length!=1||save[0]!="/settings layout corner-booth sidebar show"||ui.View!="Settings")throw new Exception("settings save request");
  ui.Feed("UI | {\"type\":\"preference\",\"layout\":\"corner-booth\"}");
  if(ui.View!="#lobby"||ui.Draft!="room draft"||ui.Paint().Contains("incoming during menu"))throw new Exception("settings return anchor");
  ui.Navigate("\x1b[6~");if(!ui.Paint().Contains("incoming during menu"))throw new Exception("live review");
  ui.Switch("pm:lab/2");ui.Draft="private draft";ui.OpenSettings();ui.menuStage="night-shift";ui.FinishSettings();
  if(ui.View!="pm:lab/2"||ui.Draft!="private draft"||ui.Layout!="corner-booth")throw new Exception("cancel crossed PM draft boundary");
  ui.OpenSettings();ui.menuStage="switchboard";ui.SaveSettings(false);ui.Feed("UI | {\"type\":\"preference\",\"layout\":\"switchboard\"}");
  if(ui.Layout!="switchboard"||ui.View!="pm:lab/2")throw new Exception("reset and PM return");
  ui.Switch("#lobby");int before=ui.Source("#lobby").Count;
  for(int i=0;i<3;i++){ui.Feed("ROOM ROSTER | #lobby | 1 here | page 1/1");ui.Feed("  Ada@lab (lab/1)");ui.Feed("  Online | idle 00m 01s");ui.Feed("TYPE | #lobby | Message");}
  if(!ui.rosterVisible||ui.Source("#lobby").Count!=before||!ui.Paint().Contains("idle 00m 01s"))throw new Exception("roster transcript spam");
  ui.OpenSettings();ui.Key(27);ui.escapeAt=DateTime.UtcNow.AddSeconds(-1);ui.FlushEscape();if(ui.View=="Settings")throw new Exception("standalone Escape");
  ui.Feed("CHANNELS | focus #secret | #lobby #secret");ui.Draft="secret draft";ui.OpenSettings();ui.Feed("CHANNELS | focus #lobby | #lobby");ui.FinishSettings();
  if(ui.View!="#lobby"||ui.Draft=="secret draft"||ui.menuSource!=null)throw new Exception("revoked menu source");
  var legacyPm=new TerminalUI();legacyPm.Feed("[PM from Old@lab] legacy-private-proof");if(legacyPm.Paint().Contains("legacy-private-proof"))throw new Exception("legacy PM in public pane");legacyPm.Switch("PMs");if(!legacyPm.Paint().Contains("legacy-private-proof"))throw new Exception("legacy PM unavailable");
  var fallback=new TerminalUI();fallback.Screen=false;string[] legacy=new string[0];foreach(char c in "/settings\r")legacy=fallback.Key(c);if(fallback.View=="Settings"||!legacy.Contains("/settings"))throw new Exception("scrolling settings fallback");
  int streamBefore=fallback.Source("#lobby").Count;fallback.Feed("ROOM ROSTER | #lobby | 1 here | page 1/1");fallback.Feed("  Online | idle 00m 01s");fallback.Feed("TYPE | #lobby | Message");if(fallback.Source("#lobby").Count!=streamBefore||!fallback.Paint().Contains("idle 00m 01s"))throw new Exception("scrolling roster fallback");
  Console.WriteLine("PASS: staged settings Save/Cancel/Reset, pending traffic, PM drafts, transcript anchor, Escape and temporary roster.");
 }

}
