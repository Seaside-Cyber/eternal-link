// Native companion presentation. Hub remains the authority for identity and PMs.
using System;
using System.Collections;
using System.Collections.Generic;
using System.Linq;
using System.Text;
using System.Text.RegularExpressions;
using System.Web.Script.Serialization;

public sealed partial class TerminalUI {
 public readonly object Gate=new object();
 public bool Dirty=true,Screen=true,NetworkPending=false;
 public bool Sidebar=true,SelfAway=false,autoReturnPending=false;string SelfStatus="",SelfId="";
 public string Layout="switchboard",Room="#lobby",View="#lobby",Draft="",Encoding="cp437";
 public readonly List<string> Joined=new List<string>{"#lobby"};
 readonly Dictionary<string,List<string>> logs=new Dictionary<string,List<string>>();
 readonly Dictionary<string,string> drafts=new Dictionary<string,string>();
 readonly Dictionary<string,int> unread=new Dictionary<string,int>();
 readonly Dictionary<string,Dictionary<string,object>> rooms=new Dictionary<string,Dictionary<string,object>>();
 readonly Queue<string> scroll=new Queue<string>();
 readonly Dictionary<string,string> peers=new Dictionary<string,string>();
 readonly Dictionary<string,string[]> canvases=new Dictionary<string,string[]>(),tables=new Dictionary<string,string[]>();
 readonly Dictionary<string,string> gameDetails=new Dictionary<string,string>(),gameHands=new Dictionary<string,string>();
 readonly List<string> canvasRows=new List<string>();
 public bool Windowed=false;
 public string OtherRoom="",PanelChoice="auto";
 string escape="",canvasRoom="";int previous=-1,canvasLeft=0;bool requestedCanvas=false,displayCanvas=false;readonly List<string> commands=new List<string>();
 static readonly string[] art={"##### ##### ##### ####  #   #  ###  #", "#       #   #     #   # ##  # #   # #", "####    #   ####  ####  # # # ##### #", "#       #   #     # #   #  ## #   # #", "#####   #   ##### #  ## #   # #   # #####", "   L I N K  /  NETWORK LOUNGE"};
 static readonly string[] layouts={"switchboard","corner-booth","night-shift"};
 static readonly string[] publicRooms={"#lobby","#retro","#ansi","#doors","#irc"};
 static readonly Regex ansi=new Regex("\x1b\\[[0-?]*[ -/]*[@-~]");
 static string Get(Dictionary<string,object> d,string key,string fallback=""){object v;return d.TryGetValue(key,out v)&&v!=null?v.ToString():fallback;}
 static int Cell(char c){return Char.GetUnicodeCategory(c)==System.Globalization.UnicodeCategory.NonSpacingMark?0:1;}
 public static string Plain(string s){return ansi.Replace(s,"");}
 static string Clip(string s,int count){return s.Length<=count?s:s.Substring(0,Math.Max(0,count));}
 public int Count(string key){int n;return unread.TryGetValue(key,out n)?n:0;}
 public void Notice(string line){if(View=="Settings"&&menuSaving){menuSaving=false;menuError="Save not confirmed. Check connection; retry or cancel.";}if(IsMenu()){navError=line;if(!Screen)scroll.Enqueue(line);Dirty=true;return;}Add(View=="Settings"?Room:View,line);}
 void Add(string view,string line){List<string> list;if(!logs.TryGetValue(view,out list))logs[view]=list=new List<string>();list.Add(DateTime.Now.ToString("HH:mm")+"\t"+line);if(list.Count>80)list.RemoveAt(0);if(View!=view||reviewView==view)unread[view]=Count(view)+1;if(!Screen&&!view.StartsWith("pm:")&&(view!="PMs"||View=="PMs")){scroll.Enqueue((view!=View?"[ROOM "+view+"] ":"")+line);while(scroll.Count>80)scroll.Dequeue();}Dirty=true;}
 public void Switch(string view){int viewUnread=Count(view);if(view.StartsWith("#")&&!Joined.Contains(view)){Notice("Join that room first with /join ROOM. Current view and draft kept.");return;}if(view=="Settings"){OpenSettings();return;}if(View=="PMNew"&&view!="PMNew"){pmQuery="";pmDeferred=null;}if(View.StartsWith("#")||View.StartsWith("pm:")){lastChat=View;lastChatSource=new List<string>(Source(View));}if((view=="PMs"||view=="PMNew"||view.StartsWith("pm:"))&&View!="PMs"&&View!="PMNew"&&View!="Settings"&&!View.StartsWith("pm:"))pmReturn=lastPublic;if(view=="PMs")pmPage=1;rosterVisible=false;reviewSource=null;reviewView="";if(View==lastPublic)publicAnchors[View]=new List<string>(Source(View));drafts[View]=Draft;View=view;Dictionary<string,object> selected;if(view.StartsWith("#")&&(publicRooms.Contains(view)||(rooms.TryGetValue(view,out selected)&&Get(selected,"public")=="True")))lastPublic=view;if(view=="PMs"||view.StartsWith("pm:"))lastPM=view;if(view.StartsWith("#")||view.StartsWith("pm:")){lastChat=view;lastChatSource=null;}Draft=drafts.ContainsKey(view)?drafts[view]:"";unread[view]=0;if(view.StartsWith("#")){Room=view;if(sidebarAnchor==view){reviewView=view;List<string> anchor;reviewSource=publicAnchors.TryGetValue(view,out anchor)?anchor:new List<string>(Source(view));unread[view]=viewUnread;sidebarAnchor="";}commands.Add("/switch "+view.Substring(1));}if(!Screen)ScrollPrivateView();Dirty=true;}
 List<string> Views(){return Joined.Concat(new[]{"PMs"}).Concat(peers.Keys.Select(k=>"pm:"+k)).Concat(new[]{"Settings"}).ToList();}
 public string[] Key(int c){lock(Gate){
  commands.Clear();
  if(c==29){commands.Add("@quit");return commands.ToArray();}
  if(NetworkPending)return commands.ToArray();
  if(escape!=""||c==27){
   if(escape=="")escapeAt=DateTime.UtcNow;escape+=(char)c;
   if(escape=="\x1b[Z"){Cycle(-1);escape="";}
   else if(new[]{"\x1b[A","\x1b[B","\x1b[C","\x1b[D","\x1b[F","\x1b[4~","\x1b[5~","\x1b[6~"}.Contains(escape)){Navigate(escape);escape="";}
   else if(!new[]{"\x1b","\x1b[","\x1b[4","\x1b[5","\x1b[6"}.Contains(escape))escape="";
   return commands.ToArray();
  }
  if((c==13||c==10)&&DateTime.UtcNow<readonlyEnterUntil)return commands.ToArray();
  if(c==10&&previous==13)return commands.ToArray();
  if(swallowEnter){if(DateTime.UtcNow<exitGuard)return commands.ToArray();swallowEnter=false;if(c==10||c==13){previous=c;return commands.ToArray();}}
  if(c>=32&&c<=126&&SelfAway&&!autoReturnPending&&(View.StartsWith("#")||View.StartsWith("pm:"))&&c!=47&&!Draft.StartsWith("/")){autoReturnPending=true;commands.Add("/active");}
  if(c==9){Cycle(1);return commands.ToArray();}
  if(NavKey(c)){previous=c;return commands.ToArray();}
  if(View=="Settings"){if(c!=10||previous!=13)SettingsKey(c);previous=c;return commands.ToArray();}
  if(rosterVisible){if(c==13||c==10){if(c!=10||previous!=13)commands.Add("");previous=c;return commands.ToArray();}rosterVisible=false;}
  if((c>=32||c==13||c==10)&&c!=47&&!Draft.StartsWith("/"))Live();
  if(c==13||c==10){if(c!=10||previous!=13){string line=Draft;Draft="";drafts[View]="";Submit(line);} }
  else if(c==8||c==127){if(Draft.Length>0)Draft=Draft.Substring(0,Draft.Length-1);}
  else if(c==21)Draft="";
  else if(c>=32&&c<=126&&Draft.Length<300)Draft+=(char)c;
  previous=c;Dirty=true;return commands.ToArray();
 }}
 void Cycle(int direction){if(View=="Settings"){if(!menuSaving){menuSelection=(menuSelection+direction+7)%7;Dirty=true;}return;}if(IsMenu()&&View!="PMs")return;rosterVisible=false;if(View.StartsWith("#"))Switch(lastPM);else Switch(Joined.Contains(lastPublic)?lastPublic:"#lobby");}
 void Submit(string line){
  if(View.StartsWith("#"))navError="";
  if(line=="/quit"||(View.StartsWith("#")&&line.Equals("x",StringComparison.OrdinalIgnoreCase))){commands.Add("@quit");return;}
  if(line=="/network"||line=="/settings connection"){NetworkPending=true;commands.Add("@network");return;}
  if(line=="/sidebar"||line=="/sidebar hide"||line=="/sidebar show"){commands.Add(line);return;}
  if(line=="/settings"){OpenSettings();return;}
  if(line=="/borders ascii"||line=="/borders cp437"){AsciiBorders=line.EndsWith("ascii");Dirty=true;return;}
  if(NavSubmit(line))return;
  if(line=="/pms"){Switch("PMs");return;}
  if(line=="/windows"||line=="/windows on"||line=="/windows off"){Windowed=line!="/windows off";return;}
  if(line.StartsWith("/window ")){string other="#"+line.Substring(8).TrimStart('#');if(Joined.Contains(other)&&other!=Room){OtherRoom=other;Windowed=true;}else Notice("Choose another joined room: /join ROOM, then /window ROOM.");return;}
  if(line=="/panel"||line.StartsWith("/panel ")){string choice=line=="/panel"?"auto":line.Substring(7);if(new[]{"auto","canvas","blackjack","off"}.Contains(choice)){PanelChoice=choice;Windowed=choice!="off";}else Notice("Panels: /panel auto|canvas|blackjack|off");return;}
  if(line.StartsWith("/switch ")){Switch("#"+line.Substring(8).TrimStart('#'));return;}
  if(line=="/layout scroll"){Screen=false;Notice("Scrolling mode. /layout split returns to your saved layout.");return;}
  if(line=="/layout split"){Screen=true;Dirty=true;return;}
  if(line=="/style utf8"||line=="/style cp437"){Encoding=line.Substring(7);Notice("Symbols: "+Encoding);return;}
  if(View.StartsWith("pm:")&&!line.StartsWith("/")){if(line!=""){pendingOut[View.Substring(3)]=line;commands.Add("/pm "+View.Substring(3)+" "+line);}return;}
  if(line=="/canvas")requestedCanvas=true;
  commands.Add(line);
 }
 public void Feed(string line){lock(Gate){
  Dirty=true;
  if(line.StartsWith("Hub-verified Board Sysop"))navError=line;
  if(Regex.IsMatch(line,@"^Room: #[a-z0-9-]+$"))return;
  if(line.StartsWith("UI | ")){
   var d=new JavaScriptSerializer().Deserialize<Dictionary<string,object>>(line.Substring(5));string type=Get(d,"type");
   if(NavEvent(d))return;
   if(type=="self"){SelfId=Get(d,"id");SelfStatus=Get(d,"status");SelfAway=Get(d,"away")=="True";if(!SelfAway)autoReturnPending=false;Dictionary<string,object> menu;if(menus.TryGetValue("Profile",out menu)&&menu.ContainsKey("profile")){var card=(Dictionary<string,object>)menu["profile"];if(Get(card,"id")==SelfId){if(Get(card,"preview")!="True")card["status"]=SelfStatus;card["away"]=SelfAway;}}}
   else if(type=="preference"){bool priorSidebar=Sidebar;Sidebar=!d.ContainsKey("sidebar")||Get(d,"sidebar")!="False";if(priorSidebar!=Sidebar&&(View=="PMs"||View=="Settings"))sidebarAnchor=lastPublic;string selected=Get(d,"layout");Layout=layouts.Contains(selected)?selected:"switchboard";if(View=="Settings"&&menuSaving){if(Layout==menuStage&&Sidebar==menuSidebar)FinishSettings();else{menuSaving=false;menuError="Preference was not confirmed. Retry or cancel.";}}}
   else if(type=="room"){Dictionary<string,object> prior;string channel=Get(d,"room");if(View=="Room"&&channel==Room&&rooms.TryGetValue(channel,out prior)&&new[]{"owner","operator","you_owner"}.Any(key=>Get(prior,key)!=Get(d,key)))navError="";rooms[channel]=d;if(channel==Room&&Get(d,"public")=="True")lastPublic=channel;}
   else if(type=="pm"){
    string id=Get(d,"peer"),view="pm:"+id;peers[id]=Get(d,"name",id);
    int priorUnread=Count(view);Add(view,"<"+(Get(d,"direction")=="out"?"You":Get(d,"name"))+"> "+Get(d,"text"));
    if(Get(d,"direction")=="out"){unread[view]=priorUnread;pendingOut.Remove(id);}else if(View==view&&reviewView!=view)unread[view]=0;
    if(!Screen){if(View==view)scroll.Enqueue("[PM "+(Get(d,"direction")=="out"?"to":"from")+" "+Get(d,"name")+"] "+Get(d,"text"));else if(Get(d,"direction")=="in")scroll.Enqueue("[PM] New private message from "+Get(d,"name")+". /pms to read.");}
   }
   return;
  }
  if(IsMenu()&&!line.StartsWith("CHANNELS | ")&&!line.StartsWith("TYPE | ")&&!line.StartsWith("[ROOM ")&&!line.StartsWith("<")&&!line.StartsWith("* ")&&!line.StartsWith("[PM ")&&!line.StartsWith("Room: ")&&!line.StartsWith("ROOM CANVAS | ")&&!line.StartsWith("|")&&!line.StartsWith("TABLE | ")&&!line.StartsWith("ETERNAL LINK")&&!line.StartsWith("SETTINGS | ")){navError=line;if(!Screen)scroll.Enqueue(line);if(View=="RoomCreate"&&createValues.Count>=4)createValues.Clear();return;}
  if(line.StartsWith("[PM from ")||line.StartsWith("[PM to ")){Add("PMs",line);return;}
  if(line.StartsWith("ROOM ROSTER | ")){rosterLines.Clear();rosterLines.Add(line);rosterCapture=true;rosterVisible=Screen&&View!="Settings";var page=Regex.Match(line,@"page (\d+)/(\d+)");if(page.Success){rosterPage=Int32.Parse(page.Groups[1].Value);rosterPages=Int32.Parse(page.Groups[2].Value);}if(!Screen)scroll.Enqueue(line);return;}
  if(rosterCapture){if(line.StartsWith("TYPE | "))rosterCapture=false;else{if(rosterLines.Count<24)rosterLines.Add(line);if(!Screen)scroll.Enqueue(line);return;}}
  var resumed=Regex.Match(line,@"^Ghost mode resumed in (#[a-z0-9-]+)\.$");
  if(resumed.Success){Room=resumed.Groups[1].Value;View=Room;if(!Joined.Contains(Room))Joined.Add(Room);}
  if(line.StartsWith("CHANNELS | ")){
   string[] p=line.Split(new[]{" | "},StringSplitOptions.None);if(p.Length!=3)return;
   string focus=p[1].Substring(6);Joined.Clear();Joined.AddRange(p[2].Split(' '));
   foreach(var key in logs.Keys.Concat(drafts.Keys).Concat(rooms.Keys).Concat(canvases.Keys).Concat(tables.Keys).Concat(gameDetails.Keys).Concat(gameHands.Keys).Distinct().Where(k=>k.StartsWith("#")&&!Joined.Contains(k)).ToArray()){logs.Remove(key);if(!publicRooms.Contains(key))drafts.Remove(key);unread.Remove(key);rooms.Remove(key);canvases.Remove(key);tables.Remove(key);gameDetails.Remove(key);gameHands.Remove(key);}
   if(!Joined.Contains(canvasRoom)){canvasLeft=0;canvasRows.Clear();canvasRoom="";}
   if(!Joined.Contains(OtherRoom))OtherRoom="";
   if((View.StartsWith("#")&&View!=focus)||View=="Rooms"||View=="Room"||View=="RoomCreate"){if(Joined.Contains(View)||publicRooms.Contains(View))drafts[View]=Draft;View=focus;Draft=drafts.ContainsKey(focus)?drafts[focus]:"";unread[focus]=0;}
   Room=focus;Dictionary<string,object> focused;if(publicRooms.Contains(focus)||(rooms.TryGetValue(focus,out focused)&&Get(focused,"public")=="True"))lastPublic=focus;if(!Joined.Contains(lastPublic))lastPublic=Joined.FirstOrDefault(r=>publicRooms.Contains(r))??"#lobby";
   if(!Joined.Contains(pmReturn))pmReturn=lastPublic;
   if(lastChat.StartsWith("#")&&!Joined.Contains(lastChat)){lastChat=focus;lastChatSource=null;}
   if(reviewView.StartsWith("#")&&!Joined.Contains(reviewView)){reviewSource=null;reviewView="";}
   if(View=="Settings"&&menuReturn.StartsWith("#")&&!Joined.Contains(menuReturn)){menuReturn=focus;menuSource=new List<string>(Source(focus));}
   return;
  }
  if(line.StartsWith("TYPE | ")){Room=line.Split(new[]{" | "},StringSplitOptions.None)[1];return;}
  if(line.StartsWith("ETERNAL LINK"))return;
  if(line.StartsWith("SETTINGS | ")){if(!Screen)Add(Room,line);return;}
  string room=Room;var tagged=Regex.Match(line,@"^\[ROOM (#[a-z0-9-]+)\] (.*)$");if(tagged.Success){room=tagged.Groups[1].Value;line=tagged.Groups[2].Value;}
  if(line.StartsWith("ROOM CANVAS |")){canvasRoom=room;canvasRows.Clear();canvasLeft=6;displayCanvas=requestedCanvas&&(!Windowed||!Screen);requestedCanvas=false;if(!displayCanvas)return;}
  else if(canvasLeft>0&&room==canvasRoom&&line.Length==26&&line.StartsWith("|")&&line.EndsWith("|")){
   canvasRows.Add(line);if(--canvasLeft==0)canvases[room]=canvasRows.ToArray();if(!displayCanvas)return;
  }else canvasLeft=0;
  if(line.StartsWith("TABLE | ")){tables[room]=line.Substring(8).Split(new[]{" | "},StringSplitOptions.None).Take(7).ToArray();if(tables[room].Length==3)gameHands.Remove(room);if(Windowed&&Screen)return;}
  if(line.StartsWith("BLACKJACK | Your cards:"))gameHands[room]=Clip(line.Substring(12),200);
  else if(line.StartsWith("BLACKJACK | ")){gameDetails[room]=Clip(line.Substring(12),200);if(line.StartsWith("BLACKJACK | Hand complete:"))gameHands.Remove(room);}
  else if(line.StartsWith("* BLACKJACK "))gameDetails[room]=Clip(line.Substring(2),200);
  if(menuSaving&&line=="Please slow down."){menuSaving=false;menuError="Save not accepted yet. Retry or cancel.";}
  Add(room,line);
 }}
 // Word wrap visible glyphs while retaining SGR, including hard-wrapped URLs.
 public static List<string> Wrap(string styled,int width){
  var chars=new List<char>();var styles=new List<string>();string active="";
  foreach(Match token in Regex.Matches(styled,"\x1b\\[[0-?]*[ -/]*[@-~]|[^\x1b]")){
   string v=token.Value;if(v.StartsWith("\x1b[")){if(v.EndsWith("m"))active=v=="\x1b[0m"||v=="\x1b[m"?"":active+v;}
   else {chars.Add(v[0]);styles.Add(active);}
  }
  var result=new List<string>();int start=0;
  while(start<chars.Count){int end=start,cells=0,lastSpace=-1;while(end<chars.Count&&cells+Cell(chars[end])<=width){cells+=Cell(chars[end]);if(chars[end]==' ')lastSpace=end;end++;}
   if(end<chars.Count&&lastSpace>start)end=lastSpace+1;if(end==start)end++;
   var row=new StringBuilder();string previous=null;
   for(int i=start;i<end;i++){if(styles[i]!=previous){row.Append("\x1b[0m").Append(styles[i]);previous=styles[i];}row.Append(chars[i]);}
   result.Add(row.Append("\x1b[0m").ToString());start=end;
  }
  if(result.Count==0)result.Add("");return result;
 }
 List<string> Transcript(int width,string view=null){
  var rows=new List<string>();var source=Source(view??View);Theme theme=Colors(Layout);
  foreach(string entry in source){int split=entry.IndexOf('\t');string stamp=entry.Substring(0,split),line=entry.Substring(split+1);if(line.StartsWith("    "))line=line.TrimStart();
   if(Windowed&&(view??View).StartsWith("#")&&(line.StartsWith("TABLE | ")||line.StartsWith("BLACKJACK | Your cards:")))continue;
   var chat=Regex.Match(line,@"^<([^>]+)> (.*)$");string prefix="! ",styledPrefix=theme.Notice+"! ",body=line,color=theme.Notice;
   if(chat.Success){prefix=stamp+" "+Clip(chat.Groups[1].Value.Split('@')[0],9).PadRight(9)+" ";styledPrefix=theme.Clock+stamp+Reset+" "+theme.Handle+Clip(chat.Groups[1].Value.Split('@')[0],9).PadRight(9)+Reset+" ";body=chat.Groups[2].Value;color=Body;}
   else if(line.StartsWith("* ")&&!Regex.IsMatch(line,@" joined #| left[.#]| set #| set .*[-+][vo]| transferred ownership to | kicked | banned ")){prefix=stamp+" * ";body=Regex.Replace(line.Substring(2),@"^(.+?)@[a-z0-9-]+ ","$1 ");color=theme.Action;styledPrefix=theme.Clock+stamp+Reset+theme.Action+" * ";}
   body=Regex.Replace(Program.Style(body,true,Encoding),@"(?<![A-Za-z0-9_])@[A-Za-z0-9_/-]+",m=>theme.Mention+m.Value+Reset+color);
   var wrapped=Wrap(color+body,Math.Max(1,width-prefix.Length));
   for(int i=0;i<wrapped.Count;i++)rows.Add((i==0?styledPrefix:new String(' ',prefix.Length))+wrapped[i]+Reset);
  }return rows;
 }
 void PaintWindows(Action<int,int,string> put,string accent,string memo){
  string[] table;tables.TryGetValue(Room,out table);bool game=PanelChoice=="blackjack"||(PanelChoice=="auto"&&table!=null&&table.Length>3);
  string title=game?"BLACKJACK / "+Room:"ROOM CANVAS / "+Room;
  put(4,1,accent+"+- "+title+" "+new String('-',Math.Max(0,74-title.Length))+"+\x1b[0m");
  for(int y=5;y<=11;y++){put(y,1,accent+"|\x1b[0m");put(y,79,accent+"|\x1b[0m");}
  put(12,1,accent+"+"+new String('-',77)+"+\x1b[0m");
  if(game){
   string detail;gameHands.TryGetValue(Room,out detail);put(5,3,accent+Clip(detail??"Take a seat: /blackjack join 10. Play points only.",74)+"\x1b[0m");
   if(table!=null)for(int i=2;i<Math.Min(table.Length-1,6);i++)put(4+i,3,"\x1b[37m"+Clip(Seat(table[i]),74)+"\x1b[0m");
   put(10,3,accent+"/blackjack hit   /blackjack stand   /blackjack leave\x1b[0m");
   gameDetails.TryGetValue(Room,out detail);put(11,3,"\x1b[0;37m"+Clip(detail??"/blackjack points | Chat stays live below. No cash value.",74)+"\x1b[0m");
  }else{
   string[] canvas;canvases.TryGetValue(Room,out canvas);
   for(int i=0;i<6;i++){put(5+i,3,accent+art[i]+"\x1b[0m");put(5+i,46,accent+(canvas!=null?canvas[i]:"|"+new String(' ',24)+"|")+"\x1b[0m");}
   put(11,3,"\x1b[90mShared public art | /canvas put X Y GLYPH | /panel blackjack\x1b[0m");
  }
  string other=Joined.Contains(OtherRoom)&&OtherRoom!=Room?OtherRoom:Joined.FirstOrDefault(r=>r!=Room);
  put(13,1,accent+Clip(Room+" [typing here]",36)+"\x1b[0m");
  if(other!=null)put(13,41,accent+Clip(other+" +"+Count(other),37)+"\x1b[0m");
  var left=Transcript(other==null?78:36,Room);var right=other==null?new List<string>():Transcript(37,other);
  for(int i=0;i<8;i++){
   int at=left.Count-8+i;if(at>=0)put(14+i,1,left[at]);
   if(other!=null){put(14+i,39,accent+"|\x1b[0m");at=right.Count-8+i;if(at>=0)put(14+i,41,right[at]);}
  }
  var pins=Wrap("PINNED MEMO "+memo,79);for(int i=0;i<Math.Min(1,pins.Count);i++)put(22+i,1,accent+pins[i]);
  Footer(put,Hint());
 }
 string Seat(string line){
  int colon=line.IndexOf(':');if(colon<0)return line;string id=line.Substring(0,colon);
  Dictionary<string,object> room;object items;if(rooms.TryGetValue(Room,out room)&&room.TryGetValue("members",out items))foreach(Dictionary<string,object> member in (IEnumerable)items)if(Get(member,"id")==id)return Get(member,"name")+line.Substring(colon);
  return line;
 }
 string Prompt(){if(new[]{"Help","LinkStatus","Roster","Profile"}.Contains(View))return "";string name;return View.StartsWith("pm:")?"To "+(peers.TryGetValue(View.Substring(3),out name)?name:View.Substring(3))+" > ":View=="PMNew"?"Find caller > ":View=="RoomCreate"?new[]{"Public or invite","Room name","Topic (- for none)","Pinned memo (- for none)"}[Math.Min(3,createValues.Count)]+" > ":View+" > ";}
 public static void SelfTest(){
  var ui=new TerminalUI();ui.Key('d');ui.Key(9);ui.Key(27);ui.Key('[');ui.Key('Z');if(ui.Draft!="d")throw new Exception("draft");
  ui.Feed("UI | {\"type\":\"preference\",\"layout\":\"night-shift\"}");if(ui.Layout!="night-shift")throw new Exception("layout");
  ui.Feed("UI | {\"type\":\"pm\",\"peer\":\"lab/2\",\"name\":\"Peer@lab\",\"text\":\"private sentinel\",\"direction\":\"in\"}");
  if(ui.Count("pm:lab/2")!=1||ui.Paint().Contains("private sentinel"))throw new Exception("pm isolation");
  ui.Switch("pm:lab/2");if(!ui.Paint().Contains("private sentinel"))throw new Exception("pm view");
  foreach(string line in Wrap("\x1b[96mhttps://example.invalid/"+new String('x',200)+"\x1b[0m",36))if(Plain(line).Length>36)throw new Exception("wrap");
  foreach(string layout in layouts){ui.Layout=layout;if(!ui.Paint().Contains(layout.ToUpperInvariant().Replace('-',' ')))throw new Exception("layout render");}
  var guarded=new TerminalUI();foreach(char c in "/network\r")guarded.Key(c);foreach(char c in "must-not-be-chat\r")if(guarded.Key(c).Length!=0)throw new Exception("config paste boundary");
  var resumedUI=new TerminalUI();resumedUI.Feed("Ghost mode resumed in #retro.");resumedUI.Feed("<Peer@lab> missed public sentinel");resumedUI.Feed("CHANNELS | focus=#retro | #lobby #retro");if(resumedUI.View!="#retro"||!resumedUI.Paint().Contains("missed public sentinel"))throw new Exception("ghost history focus");
  TestPanels();TestMenus();TestNavigation();TestReviewPolish();TestScan();TestLounge();TestPresenceAppearance();
  Console.WriteLine("PASS: native terminal UI layouts, drafts, PM isolation/unread and ANSI wrapping.");
 }
 static void TestScan(){
  var ui=new TerminalUI();ui.Draft="public draft";ui.Key(9);if(ui.View!="PMs")throw new Exception("Tab PM list");ui.Submit("/pm lab/2");ui.Draft="private draft";ui.Key(9);if(ui.View!="#lobby"||ui.Draft!="public draft")throw new Exception("Tab public draft");ui.Key(9);if(ui.View!="pm:lab/2"||ui.Draft!="private draft")throw new Exception("Tab last conversation");
  ui.Feed("UI | {\"type\":\"menu\",\"view\":\"Help\",\"title\":\"HELP\",\"lines\":[],\"choices\":[],\"page\":1,\"pages\":6}");ui.Feed("UI | {\"type\":\"pm\",\"peer\":\"lab/2\",\"name\":\"Amy@lab\",\"text\":\"new private message\",\"direction\":\"in\"}");ui.Feed("CHANNELS | focus #lobby | #lobby");ui.Key(9);if(ui.View!="Help")throw new Exception("panel Tab/focus isolation");ui.Back(true);if(ui.View!="#lobby"||ui.Draft!="public draft"||ui.Count("pm:lab/2")!=1||ui.Paint().Contains("new private message"))throw new Exception("panel public return");ui.Key(9);if(ui.Draft!="private draft"||!ui.Paint().Contains("new private message"))throw new Exception("panel PM unread/draft retained");
  ui.Switch("#lobby");int before=ui.Source("#lobby").Count;ui.Feed("Room: #lobby");ui.Feed("<Amy@lab> repeat");ui.Feed("<Amy@lab> repeat");if(ui.Source("#lobby").Count!=before+2)throw new Exception("repeat messages/room noise");
  ui.Feed("UI | {\"type\":\"room\",\"room\":\"#lobby\",\"topic\":\"After-hours chat and door-game meetups\"}");foreach(string layout in layouts){ui.Layout=layout;ui.Draft=new String('z',300);string frame=ui.Paint();if(!ReviewRow(frame,2).Contains("[#lobby]: After-hours")||frame.Contains("TOPIC ")||frame.Contains("/ Today")||!ReviewRow(frame,24).Contains("Tab PMs")||!ReviewRow(frame,25).Contains("#lobby >"))throw new Exception("compact header and footer");ui.Rows=24;if(ui.Paint().Contains("\x1b[25;"))throw new Exception("host status row");ui.Rows=25;}
  var revoked=new TerminalUI();revoked.Feed("CHANNELS | focus #secret | #lobby #secret");revoked.Feed("<Amy@lab> private old message");revoked.Feed("UI | {\"type\":\"menu\",\"view\":\"Help\",\"title\":\"HELP\",\"lines\":[],\"choices\":[]}");revoked.Feed("CHANNELS | focus #lobby | #lobby");revoked.Back(true);if(revoked.Paint().Contains("private old message"))throw new Exception("revoked overlay source leak");
  Console.WriteLine("PASS: compact headers, two-way PM navigation, anchored Help return, unread/draft isolation, real repeats and reserved status row.");
 }
 static void TestPanels(){
  var ui=new TerminalUI();ui.Feed("CHANNELS | focus #retro | #lobby #retro #secret");
  ui.Feed("ROOM CANVAS | #retro | 24 x 6");for(int i=0;i<6;i++)ui.Feed("|"+"canvas-proof".PadRight(24)+"|");
  ui.Feed("<Ada@lab> left chat proof");ui.Feed("[ROOM #lobby] <Bea@lab> right chat proof");
  foreach(char c in "/panel canvas\r")ui.Key(c);foreach(char c in "draft proof")ui.Key(c);
  string painted=Plain(ui.Paint());if(!painted.Contains("canvas-proof")||!painted.Contains("left chat proof")||!painted.Contains("right chat proof")||ui.Draft!="draft proof")throw new Exception("canvas two-room panel and draft");
  ui.Feed("TABLE | BLACKJACK / retro | Play points only | lab/1: 8 8 (16) | controls");
  ui.Feed("BLACKJACK | Your cards: 8 8 (16); dealer shows 8.");ui.PanelChoice="blackjack";
  if(!ui.Paint().Contains("Your cards: 8 8 (16)"))throw new Exception("blackjack panel");
  ui.Feed("* BLACKJACK Other@lab: loss; public result proof");if(!ui.Paint().Contains("Your cards: 8 8 (16)"))throw new Exception("another player's result replaced own hand");
  ui.Feed("BLACKJACK | Hand complete: win. Balance 1000 play points.");if(ui.gameHands.ContainsKey("#retro"))throw new Exception("settled hand still displayed");
  ui.Feed("UI | {\"type\":\"pm\",\"peer\":\"lab/2\",\"name\":\"Peer@lab\",\"text\":\"panel-private-sentinel\",\"direction\":\"in\"}");
  if(ui.Paint().Contains("panel-private-sentinel"))throw new Exception("panel PM isolation");
  ui.Switch("pm:lab/2");if(!ui.Paint().Contains("panel-private-sentinel")||ui.Paint().Contains("ROOM CANVAS"))throw new Exception("panel PM view");
  ui.Switch("#retro");if(ui.Draft!="draft proof")throw new Exception("panel draft restoration");
  ui.Feed("CHANNELS | focus #secret | #lobby #retro #secret");ui.Draft="private draft";ui.OtherRoom="#secret";
  ui.Feed("TABLE | private table proof | only private | secret/1: 9 | controls");
  ui.Feed("CHANNELS | focus #retro | #lobby #retro");
  if(ui.drafts.ContainsKey("#secret")||ui.tables.ContainsKey("#secret")||ui.OtherRoom!=""||ui.Paint().Contains("private table proof"))throw new Exception("revoked panel purge");
  ui.Draft="public recovery draft";ui.Feed("CHANNELS | focus #lobby | #lobby");ui.Feed("CHANNELS | focus #retro | #lobby #retro");
  if(ui.Draft!="public recovery draft")throw new Exception("public reconnect draft");
  ui.Screen=false;ui.Draft="";foreach(char c in "/canvas\r")ui.Key(c);ui.Feed("ROOM CANVAS | #retro | 24 x 6");for(int i=0;i<6;i++)ui.Feed("|"+"scroll-proof".PadRight(24)+"|");
  if(!ui.Paint().Contains("scroll-proof"))throw new Exception("canvas scrolling fallback");
  Console.WriteLine("PASS: native canvas/blackjack windows, room draft recovery and revoked/private panel isolation.");
 }
}
