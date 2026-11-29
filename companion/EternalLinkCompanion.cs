// Eternal Link client companion. No BBS SDK calls, hub hosting or IRC client.
using System;
using System.IO;
using System.IO.Pipes;
using System.Linq;
using System.Text;
using System.Text.RegularExpressions;
using System.Net.Sockets;
using System.Net.Security;
using System.Security.Authentication;
using System.Security.AccessControl;
using System.Security.Cryptography;
using System.Security.Principal;
using System.Runtime.InteropServices;
using System.Collections.Generic;
using System.Threading;
using System.Threading.Tasks;
using System.Web.Script.Serialization;
using Microsoft.Win32.SafeHandles;

public sealed class Config {
 public string host="127.0.0.1",board="",token_protected="",bbs_executable="";
 public int port=8765,max_sessions=32; public bool tls=true;
 public string mode="client";
}
public sealed class Frame {
 public uint op,ch,gen,flags; public byte[] body=new byte[0];
 public string Text {get{return Encoding.ASCII.GetString(body);}}
}
public sealed class Session {
 public uint ch,gen,flags; public string clientVersion="",clientBuild=""; public string account,uid,state="Connecting",room="lobby",encoding="cp437";
 public CancellationTokenSource stop=new CancellationTokenSource();
 public TcpClient tcp;public Stream stream;public readonly SemaphoreSlim writeLock=new SemaphoreSlim(1,1);
 public bool terminal,configuring;public Config settings;public TerminalUI ui;
 public readonly object queueLock=new object();public readonly Queue<string> inputs=new Queue<string>();
 public readonly SemaphoreSlim inputReady=new SemaphoreSlim(0);
 public void Close(){stop.Cancel();if(tcp!=null)tcp.Close();state="Closed";}
}
public static class Program {
 const int MaxFrame=4096;const uint Magic=0x4b4e4c45;
 static Config config;static string configPath;
 static readonly object configLock=new object(),sessionLock=new object();
 static readonly Dictionary<uint,Session> sessions=new Dictionary<uint,Session>();
 sealed class GhostRecord {public uint gen;public string account,uid;}
 static readonly Dictionary<uint,GhostRecord> ghostWatch=new Dictionary<uint,GhostRecord>();
 static readonly JavaScriptSerializer json=new JavaScriptSerializer();
 static readonly SemaphoreSlim pipeWrite=new SemaphoreSlim(1,1);
 static NamedPipeServerStream pipe;static CancellationTokenSource pipeStop;
 static int pendingWrites;
 static readonly Queue<string> diagnostics=new Queue<string>();
 [DllImport("kernel32.dll",SetLastError=true)]static extern bool GetNamedPipeClientProcessId(SafePipeHandle h,out uint pid);
 [DllImport("kernel32.dll",CharSet=CharSet.Unicode,SetLastError=true)]static extern bool GetNamedPipeClientComputerName(SafePipeHandle h,StringBuilder name,uint length);
 [DllImport("kernel32.dll",SetLastError=true)]static extern IntPtr OpenProcess(uint access,bool inherit,uint pid);
 [DllImport("kernel32.dll",CharSet=CharSet.Unicode,SetLastError=true)]static extern bool QueryFullProcessImageName(IntPtr h,uint flags,StringBuilder name,ref uint length);
 [DllImport("kernel32.dll")]static extern bool CloseHandle(IntPtr h);
 // Permit the elevated BBS to verify our image; no process memory/termination rights.
 [DllImport("advapi32.dll",SetLastError=true)]static extern bool GetKernelObjectSecurity(IntPtr h,uint flags,byte[] descriptor,uint size,out uint needed);
 [DllImport("advapi32.dll",SetLastError=true)]static extern bool SetKernelObjectSecurity(IntPtr h,uint flags,byte[] descriptor);
 static void AllowPeerImageQuery(){
  using(var process=System.Diagnostics.Process.GetCurrentProcess()){
   uint needed;GetKernelObjectSecurity(process.Handle,4,null,0,out needed);
   if(needed==0)throw new UnauthorizedAccessException();byte[] data=new byte[needed];
   if(!GetKernelObjectSecurity(process.Handle,4,data,needed,out needed))throw new UnauthorizedAccessException();
   var sd=new RawSecurityDescriptor(data,0);sd.DiscretionaryAcl.InsertAce(sd.DiscretionaryAcl.Count,new CommonAce(AceFlags.None,AceQualifier.AccessAllowed,0x1000,new SecurityIdentifier("S-1-5-32-544"),false,null));
   data=new byte[sd.BinaryLength];sd.GetBinaryForm(data,0);if(!SetKernelObjectSecurity(process.Handle,4,data))throw new UnauthorizedAccessException();
  }
 }
 static string Canonical(string account){return account.Trim().ToUpperInvariant();}
 public static string UserId(string account){using(var sha=SHA256.Create())return "u"+BitConverter.ToString(sha.ComputeHash(Encoding.UTF8.GetBytes(Canonical(account)))).Replace("-","").ToLowerInvariant().Substring(0,23);}
 static string Token(Config c){return Encoding.ASCII.GetString(ProtectedData.Unprotect(Convert.FromBase64String(c.token_protected),null,DataProtectionScope.LocalMachine));}
 static Config CopyConfig(){lock(configLock)return json.Deserialize<Config>(json.Serialize(config));}
 static void Validate(Config c){
  if(c.mode!="client"||c.port<1||c.port>65535||c.max_sessions<1||c.max_sessions>64||
     !Regex.IsMatch(c.host??"","^[A-Za-z0-9.-]{1,253}$")||(!c.tls&&c.host!="127.0.0.1")||
     !Regex.IsMatch(c.board??"","^[a-z0-9-]{1,20}$")||!Path.IsPathRooted(c.bbs_executable??""))throw new InvalidDataException();
  if(String.IsNullOrEmpty(c.token_protected))return; // Authenticated local Sysop bootstrap; no hub link until keyed.
  string token=Token(c);if(token.Length<32||token.Length>256||token.Any(x=>x<33||x>126))throw new InvalidDataException();
 }
 static void CheckAcl(string path){
  var rules=File.GetAccessControl(path).GetAccessRules(true,true,typeof(SecurityIdentifier));
  foreach(FileSystemAccessRule r in rules)if(r.AccessControlType==AccessControlType.Allow&&
   (r.FileSystemRights&FileSystemRights.ReadData)!=0&&r.IdentityReference.Value!="S-1-5-18"&&r.IdentityReference.Value!="S-1-5-32-544")throw new UnauthorizedAccessException();
 }
 static void Save(Config next){
  Validate(next);string temp=configPath+".new";lock(configLock){File.WriteAllText(temp,json.Serialize(next),new UTF8Encoding(false));CheckAcl(temp);File.Replace(temp,configPath,null);config=next;}
 }
 static void Diagnostic(string code){try{lock(configLock){diagnostics.Enqueue(DateTime.UtcNow.ToString("o")+" "+code);while(diagnostics.Count>16)diagnostics.Dequeue();File.WriteAllText(Path.Combine(Path.GetDirectoryName(configPath),"status.json"),json.Serialize(new{status=code,recent=diagnostics.ToArray()}),new UTF8Encoding(false));}}catch{}}
 static bool Peer(){
  uint pid,n=1024;StringBuilder host=new StringBuilder(256),path=new StringBuilder(1024);
  // ERROR_PIPE_LOCAL is the explicit local-client result. All network clients fail closed.
  if(GetNamedPipeClientComputerName(pipe.SafePipeHandle,host,512)){Diagnostic("Network pipe client rejected");return false;}
  int locationError=Marshal.GetLastWin32Error();if(locationError!=229){Diagnostic("Peer location query failed "+locationError);return false;}
  if(!GetNamedPipeClientProcessId(pipe.SafePipeHandle,out pid)){Diagnostic("Peer pid query failed");return false;}
  IntPtr h=OpenProcess(0x1000,false,pid);if(h==IntPtr.Zero){Diagnostic("Peer process query denied");return false;}
  try{bool ok=QueryFullProcessImageName(h,0,path,ref n)&&String.Equals(Path.GetFullPath(path.ToString()),Path.GetFullPath(config.bbs_executable),StringComparison.OrdinalIgnoreCase);Diagnostic(ok?"Module peer accepted":"Peer executable mismatch: "+path.ToString());return ok;}finally{CloseHandle(h);}
 }
 static async Task Exact(Stream s,byte[] b,int length,CancellationToken ct){int n=0;while(n<length){int read=await s.ReadAsync(b,n,length-n,ct);if(read==0)throw new EndOfStreamException();n+=read;}}
 static async Task<Frame> ReadFrame(Stream s,CancellationToken ct){
  byte[] h=new byte[28];await Exact(s,h,28,ct);
  uint length=BitConverter.ToUInt32(h,24);if(BitConverter.ToUInt32(h,0)!=Magic||BitConverter.ToUInt32(h,4)!=1||length>=MaxFrame)throw new InvalidDataException();
  Frame f=new Frame{op=BitConverter.ToUInt32(h,8),ch=BitConverter.ToUInt32(h,12),gen=BitConverter.ToUInt32(h,16),flags=BitConverter.ToUInt32(h,20),body=new byte[length]};
  if(f.ch>=256||f.gen==0||f.op<1||f.op>13)throw new InvalidDataException();await Exact(s,f.body,(int)length,ct);return f;
 }
 static async Task Emit(Session s,uint op,byte[] text){
  if(text.Length>=MaxFrame||s.stop.IsCancellationRequested)return;
  var p=pipe;var stop=pipeStop;if(p==null||stop==null||stop.IsCancellationRequested)return;
  if(Interlocked.Increment(ref pendingWrites)>128){Interlocked.Decrement(ref pendingWrites);stop.Cancel();p.Dispose();return;}
  bool held=false;
  try{
   held=await pipeWrite.WaitAsync(1000,stop.Token);if(!held){stop.Cancel();p.Dispose();return;}
   if(!Current(s))return;
   byte[] frame=new byte[28+text.Length];uint[] fields={Magic,1,op,s.ch,s.gen,0,(uint)text.Length};
   for(int i=0;i<7;i++)Buffer.BlockCopy(BitConverter.GetBytes(fields[i]),0,frame,i*4,4);Buffer.BlockCopy(text,0,frame,28,text.Length);
   Task write=p.WriteAsync(frame,0,frame.Length,stop.Token);
   if(await Task.WhenAny(write,Task.Delay(1000,stop.Token))!=write){stop.Cancel();p.Dispose();return;}await write;
  }catch(IOException){}catch(ObjectDisposedException){}catch(OperationCanceledException){}
  finally{if(held)pipeWrite.Release();Interlocked.Decrement(ref pendingWrites);}
 }
 static Task Say(Session s,string text){if(s.ui!=null&&!s.configuring&&!s.terminal){lock(s.ui.Gate)s.ui.Notice(text);return Task.FromResult(0);}return Emit(s,101,Encoding.ASCII.GetBytes(text));}
 static void QueueInput(Session s,string line){lock(s.queueLock){if(s.inputs.Count>=32){s.Close();return;}s.inputs.Enqueue(line);s.inputReady.Release();}}
 static async Task ProcessInputs(Session s){
  while(Current(s)){
   try{await s.inputReady.WaitAsync(s.stop.Token);}catch(OperationCanceledException){return;}
   string line=null;lock(s.queueLock){if(s.inputs.Count>0)line=s.inputs.Dequeue();}if(line==null)continue;
   if(line=="@quit"){s.state="Leaving";s.terminal=true;await Emit(s,103,new byte[0]);if(s.tcp!=null)s.tcp.Close();return;}
   if(line=="@network"){
    if((s.flags&1)==0){lock(s.ui.Gate)s.ui.NetworkPending=false;await Say(s,"Sysop key required for /network connection controls.");continue;}
    s.configuring=true;await Emit(s,106,new byte[0]);continue;
   }
   await Input(s,line);
  }
 }
 static async Task Render(Session s){
  while(Current(s)&&!s.terminal){
   string text=null;string encoding="cp437";
   string[] pending;lock(s.ui.Gate){pending=s.ui.TakePendingCommands();}foreach(string cmd in pending)QueueInput(s,cmd);
   lock(s.ui.Gate){s.ui.FlushEscape();if(s.ui.Dirty&&!s.configuring){text=s.ui.Paint();encoding=s.ui.Encoding;}}
   if(text!=null){byte[] bytes=(encoding=="utf8"?Encoding.UTF8:Encoding.GetEncoding(437)).GetBytes(text);
    for(int i=0;i<bytes.Length;i+=4000){int length=Math.Min(4000,bytes.Length-i);byte[] chunk=new byte[length];Buffer.BlockCopy(bytes,i,chunk,0,length);await Emit(s,104,chunk);}
   }
   try{await Task.Delay(100,s.stop.Token);}catch(OperationCanceledException){return;}
  }
 }
 static bool Current(Session s){lock(sessionLock){Session found;return sessions.TryGetValue(s.ch,out found)&&Object.ReferenceEquals(s,found)&&!s.stop.IsCancellationRequested;}}
 static async Task<string> Line(StreamReader reader,CancellationToken ct){
  var b=new StringBuilder();char[] ch=new char[1];
  while(true){ct.ThrowIfCancellationRequested();int n=await reader.ReadAsync(ch,0,1);if(n==0)throw new EndOfStreamException();if(ch[0]=='\n')return b.ToString().TrimEnd('\r');if(b.Length>=8192)throw new InvalidDataException();b.Append(ch[0]);}
 }
 static string Clean(string text){return new string(text.Where(c=>c>=32&&c<=126).ToArray());}
 static readonly Dictionary<string,string> colors=new Dictionary<string,string>{{"bold","1"},{"underline","4"},{"red","91"},{"green","92"},{"yellow","93"},{"blue","94"},{"magenta","95"},{"cyan","96"},{"white","97"},{"reset","0"}};
 static readonly Dictionary<string,string> cpSymbols=new Dictionary<string,string>{{"heart","<3"},{"smile",":)"},{"star","*"},{"music","~"},{"check","√"},{"block","█"},{"shade","▒"},{"spark","∙"}};
 static readonly Dictionary<string,string> utfSymbols=new Dictionary<string,string>{{"heart","♥"},{"smile","☺"},{"star","★"},{"music","♪"},{"check","✓"},{"block","█"},{"shade","▒"},{"spark","∙"}};
 public static string Style(string text,bool ansi,string encoding){
  return Regex.Replace(text,@"\{\{|\{\b([a-z]+)\}|:([a-z]+):",m=>{
   if(m.Value=="{{")return "{";string key=m.Groups[1].Value.ToLowerInvariant(),v;
   if(key!=""&&colors.TryGetValue(key,out v))return ansi?"\x1b["+v+"m":"";
   key=m.Groups[2].Value.ToLowerInvariant();if(ansi&&(encoding=="utf8"?utfSymbols:cpSymbols).TryGetValue(key,out v))return v;return m.Value;
  },RegexOptions.IgnoreCase|RegexOptions.CultureInvariant);
 }
 static string Header(){return "\x1b[2J\x1b[H\x1b[0;36m  +----------------------------------------------------------------------+\r\n"+
 "  |\x1b[1;36m ##### ##### ##### ####  #   #  ###  #       #     ##### #   # #   #  \x1b[0;36m|\r\n"+
 "  |\x1b[1;36m #       #   #     #   # ##  # #   # #       #       #   ##  # #  #   \x1b[0;36m|\r\n"+
 "  |\x1b[1;37m ####    #   ####  ####  # # # ##### #       #       #   # # # ###    \x1b[0;36m|\r\n"+
 "  |\x1b[0;36m #       #   #     # #   #  ## #   # #       #       #   #  ## #  #   \x1b[0;36m|\r\n"+
 "  |\x1b[0;34m #####   #   ##### #  ## #   # #   # #####   ##### ##### #   # #   #  \x1b[0;36m|\r\n"+
 "  |\x1b[1;33m                       N E T W O R K   C H A T                        \x1b[0;36m|\r\n"+
 "  +----------------------------------------------------------------------+\r\n\x1b[1;33m  LOBBY\x1b[0;37m       /rooms   /mentions   /profile   /style   /help\x1b[0m\r\n"+
 "\x1b[0;36m  CONNECTED\x1b[0;37m   Type a message. Press Enter on an empty line for the roster.\x1b[0m\r\n";}
 public static string Format(string line,bool ansi,string encoding){
  line=Clean(line);if(line.StartsWith("ETERNAL LINK"))return ansi?Header():line+"\r\n";
  bool formatted=line.StartsWith("ROOM NOTICE | ")||line.StartsWith("<")||line.StartsWith("[PM ")||line.StartsWith("    ")||line.StartsWith("* ");
  if(!ansi)return (formatted?Style(line,false,encoding):line)+"\r\n";
  if(line.StartsWith("TYPE | ")){var parts=line.Split(new[]{" | "},StringSplitOptions.None);return "\x1b[1;33m"+parts[1]+" > \x1b[0m\x1b[0;37m"+parts[2]+"\x1b[0m\r\n";}
  if(line.StartsWith("ROOM ROSTER | "))return "\x1b[1;36m  ROOM ROSTER  /  "+line.Substring(14)+"\x1b[0m\r\n";
  if(line.StartsWith("<")&&line.Contains(">")){int p=line.IndexOf('>');return "\x1b[1;32m"+line.Substring(0,p+1)+"\x1b[0m"+Style(line.Substring(p+1),true,encoding)+"\x1b[0m\r\n";}
  string color=line.StartsWith("[MENTION]")?"1;33":line.StartsWith("[PM")?"1;35":line.StartsWith("MENTIONS |")||line.StartsWith("PROFILE |")||line.StartsWith("* ")||line.StartsWith("Room:")?"1;36":"0;37";
  return "\x1b["+color+"m"+(formatted?Style(line,true,encoding):line)+"\x1b[0m\r\n";
 }
 static async Task Receive(Session s,StreamReader reader){
  while(Current(s)){
   string line=await Line(reader,s.stop.Token);
   if(line.StartsWith("Ghost mode saved for #")){lock(sessionLock)ghostWatch[s.ch]=new GhostRecord{gen=s.gen,account=s.account,uid=s.uid};s.terminal=true;s.state="Ghost";await Say(s,line);await Emit(s,103,new byte[0]);return;}
   if(line=="A network sysop ended your session."){s.terminal=true;await Say(s,"Hub ended this session. Re-enter only after operator review.");return;}
   if(s.ui!=null){lock(s.ui.Gate){s.ui.Feed(line);s.room=s.ui.Room.TrimStart('#');}continue;}
   if(line.StartsWith("TYPE | #")){string[] p=line.Split(new[]{" | "},StringSplitOptions.None);s.room=p[1].TrimStart('#');await Emit(s,102,Encoding.ASCII.GetBytes((s.flags&2)!=0?"\x1b[1;33m#"+s.room+" > \x1b[0m":"#"+s.room+" > "));}
   await Emit(s,100,(s.encoding=="utf8"?Encoding.UTF8:Encoding.GetEncoding(437)).GetBytes(Format(line,(s.flags&2)!=0,s.encoding)));
  }
 }
 static async Task RunSession(Session s){
  if(String.IsNullOrEmpty(CopyConfig().token_protected)){
   s.state="Setup";
   if((s.flags&1)!=0){s.configuring=true;await Emit(s,106,new byte[0]);}
   else {await Say(s,"Board link key missing. A local Sysop must complete first-run /network setup.");}
   return;
  }
  int attempt=0;
  while(Current(s)&&!s.terminal){
   try{
    s.state="Connecting";s.settings=CopyConfig();s.tcp=new TcpClient();
    Task connecting=s.tcp.ConnectAsync(s.settings.host,s.settings.port);
    if(await Task.WhenAny(connecting,Task.Delay(5000,s.stop.Token))!=connecting)throw new IOException();await connecting;
    Stream stream=s.tcp.GetStream();
    if(s.settings.tls){var tls=new SslStream(stream,false);Task auth=tls.AuthenticateAsClientAsync(s.settings.host,null,SslProtocols.Tls12,true);if(await Task.WhenAny(auth,Task.Delay(5000,s.stop.Token))!=auth)throw new IOException();await auth;stream=tls;}
    s.stream=stream;string login;lock(configLock)login=json.Serialize(new{board=s.settings.board,token=Token(s.settings),user=s.uid,alias=s.account,terminal_ui=s.ui!=null,caller_menus=s.ui!=null,scan_ui=s.ui!=null,lounge_ui=s.ui!=null,entry_ui=s.ui!=null,client_type="MajorBBS module",client_version=s.clientVersion,client_build=s.clientBuild});
    byte[] bytes=Encoding.ASCII.GetBytes(login+"\n");await stream.WriteAsync(bytes,0,bytes.Length,s.stop.Token);Array.Clear(bytes,0,bytes.Length);
    var reader=new StreamReader(stream,Encoding.ASCII,false,4096,true);Task<string> greeting=Line(reader,s.stop.Token);
    if(await Task.WhenAny(greeting,Task.Delay(8000,s.stop.Token))!=greeting)throw new IOException();string first=await greeting;
    if(first=="Board authentication failed."||first=="Already online or hub full."){Diagnostic("Hub authentication rejected");s.terminal=true;s.state="Rejected";await Say(s,"Hub rejected authentication or identity. No automatic retry; sysop review required.");return;}
    if(!first.StartsWith("ETERNAL LINK |"))throw new InvalidDataException();
    s.state="Online";s.room="lobby";attempt=0;Diagnostic("Hub connected");
    await Say(s,"Connected as "+s.account+"@"+s.settings.board+" ("+s.settings.board+"/"+s.uid+"). Hub roles apply.");
    if(s.ui!=null){lock(s.ui.Gate)s.ui.Feed(first);}
    else await Emit(s,100,(s.encoding=="utf8"?Encoding.UTF8:Encoding.GetEncoding(437)).GetBytes(Format(first,(s.flags&2)!=0,s.encoding)));
    await Receive(s,reader);if(s.terminal){s.state="Kicked";return;}
   }catch(OperationCanceledException){return;}
   catch(Exception ex){if(!(ex is IOException||ex is SocketException||ex is AuthenticationException||ex is ObjectDisposedException||ex is InvalidDataException||ex is InvalidOperationException)){s.terminal=true;s.state="Configuration error";}}
   finally{if(s.tcp!=null)s.tcp.Close();s.stream=null;lock(s.queueLock)s.inputs.Clear();}
   if(!Current(s)||s.state=="Leaving")return;if(s.terminal){await Say(s,"Companion configuration failed. Sysop review required.");return;}s.state="Retrying";
   await Say(s,"Hub disconnected. Unconfirmed messages are discarded, not replayed. Reconnect returns to lobby; X or /quit still exits.");
   try{await Task.Delay(Math.Min(15000,1000*(1<<Math.Min(attempt++,4)))+new Random().Next(200),s.stop.Token);}catch(OperationCanceledException){return;}
  }
 }
 static async Task Input(Session s,string text){
  if(text.Length>300||text.Any(c=>c<32||c>126)){await Say(s,"Invalid input; maximum 300 printable characters. Nothing sent.");return;}
  if(text=="/style"||text=="/style utf8"||text=="/style cp437"){
   if(text!="/style")s.encoding=text.Substring(7);
   await Say(s,"Color: {cyan}Hello{reset} | red green yellow blue magenta cyan white\r\nSymbols: :heart: :smile: :star: :music: :check: :block: :shade: :spark:\r\nUse {{ for literal { | /style utf8 or /style cp437 | Symbols: "+s.encoding);return;
  }
  if(s.state!="Online"||s.stream==null){await Say(s,"Not connected; message not sent or queued. X or /quit still exits.");return;}
  if(!await s.writeLock.WaitAsync(0)){await Say(s,"Previous send pending; input not queued. Retry when connected.");return;}
  bool failed=false;var tcp=s.tcp;
  try{
   var stream=s.stream;byte[] data=Encoding.ASCII.GetBytes(text+"\n");Task write=stream.WriteAsync(data,0,data.Length,s.stop.Token);
   if(await Task.WhenAny(write,Task.Delay(3000,s.stop.Token))!=write){tcp.Close();return;}await write;
  }catch(Exception ex){if(!(ex is IOException||ex is ObjectDisposedException||ex is OperationCanceledException||ex is SocketException))throw;failed=true;if(tcp!=null)tcp.Close();}
  finally{s.writeLock.Release();}
  if(failed)await Say(s,"Message not confirmed and will not be replayed.");
 }
 static async Task Settings(Session s,Frame f){
  if((s.flags&1)==0){await Say(s,"Sysop key required for settings.");return;}
  if(f.op==4){Config c=CopyConfig();await Say(s,"SYSOP SETTINGS | external hub client (hub hosting reserved, not implemented)\r\nEndpoint: "+c.host+":"+c.port+" | TLS: "+(c.tls?"validated":"loopback authenticated tunnel required")+"\r\nBoard: "+c.board+" | Credential: "+(String.IsNullOrEmpty(c.token_protected)?"MISSING - enter hub-issued key with T":"configured [hidden, DPAPI protected]")+"\r\nCaller: "+s.state+" | Room: #"+s.room+"\r\nLocal Sysop access does not grant hub moderator or #staff membership. Changes apply on next entry/reconnect.");return;}
  bool saved=false;
  try{Config c=CopyConfig();string value=f.Text;
   switch(f.op){case 5:c.host=value;break;case 6:c.port=Int32.Parse(value);break;case 7:c.board=value;break;
    case 8:if(value.Length<32||value.Length>256||value.Any(x=>x<33||x>126))throw new InvalidDataException();c.token_protected=Convert.ToBase64String(ProtectedData.Protect(Encoding.ASCII.GetBytes(value),null,DataProtectionScope.LocalMachine));break;
    case 9:if(value!="0"&&value!="1")throw new InvalidDataException();c.tls=value=="1";break;default:throw new InvalidDataException();}
   Save(c);saved=true;
  }catch(Exception ex){if(!(ex is IOException||ex is ArgumentException||ex is FormatException||ex is OverflowException||ex is CryptographicException||ex is UnauthorizedAccessException))throw;}
  await Say(s,saved?"Settings saved privately. Re-enter the module to apply. Credential values are never displayed.":"Settings not saved. Check endpoint, TLS requirement, board ID, credential and file permissions.");
 }
 static async Task GhostPresence(GhostRecord ghost,string action){
  Config settings=CopyConfig();if(String.IsNullOrEmpty(settings.token_protected))return;
  using(var tcp=new TcpClient()){Task connect=tcp.ConnectAsync(settings.host,settings.port);if(await Task.WhenAny(connect,Task.Delay(5000))!=connect)return;await connect;Stream stream=tcp.GetStream();
   if(settings.tls){var tls=new SslStream(stream,false);Task auth=tls.AuthenticateAsClientAsync(settings.host,null,SslProtocols.Tls12,true);if(await Task.WhenAny(auth,Task.Delay(5000))!=auth)return;await auth;stream=tls;}
   string hello=json.Serialize(new{board=settings.board,token=Token(settings),user=ghost.uid,alias=ghost.account,presence_action=action})+"\n";byte[] bytes=Encoding.ASCII.GetBytes(hello);await stream.WriteAsync(bytes,0,bytes.Length);await stream.FlushAsync();byte[] result=new byte[64];Task<int> read=stream.ReadAsync(result,0,result.Length);await Task.WhenAny(read,Task.Delay(3000));Array.Clear(bytes,0,bytes.Length);
  }
 }
 static async Task Handle(Frame f){
  Session s=null;if(f.op!=10)Diagnostic("IPC operation "+f.op);
  if(f.op==12||f.op==13){GhostRecord ghost;lock(sessionLock){if(!ghostWatch.TryGetValue(f.ch,out ghost)||ghost.gen!=f.gen)return;if(f.op==12)ghostWatch.Remove(f.ch);}Observe(GhostPresence(ghost,f.op==12?"end":"touch"));return;}
  if(f.op==1){
   lock(sessionLock)ghostWatch.Remove(f.ch);
   string[] open=f.Text.Split('\t');if(open.Length!=1&&open.Length!=3)throw new InvalidDataException();string version=open.Length==3?open[1]:"",build=open.Length==3?open[2]:"";if(!Regex.IsMatch(version,@"^[A-Za-z0-9._-]{0,24}$")||!Regex.IsMatch(build,@"^[A-Za-z0-9._-]{0,24}$"))throw new InvalidDataException();string account=open[0];if(account.Length<1||account.Length>63||account.Any(c=>c<32||c>126))throw new InvalidDataException();
   lock(sessionLock){if(sessions.TryGetValue(f.ch,out s)){s.Close();sessions.Remove(f.ch);}if(sessions.Count>=config.max_sessions)throw new InvalidDataException();
    s=new Session{ch=f.ch,gen=f.gen,flags=f.flags&7,account=account,uid=UserId(account),clientVersion=version,clientBuild=build};
    if(sessions.Values.Any(x=>x.uid==s.uid&&!String.Equals(Canonical(x.account),Canonical(s.account),StringComparison.Ordinal)))throw new InvalidDataException();sessions[f.ch]=s;}
   if((s.flags&4)!=0){s.ui=new TerminalUI();Observe(Render(s));Observe(ProcessInputs(s));}
   Observe(RunSession(s));return;
  }
  lock(sessionLock){if(!sessions.TryGetValue(f.ch,out s)||s.gen!=f.gen)return;if(f.op==3){sessions.Remove(f.ch);s.Close();return;}}
  if(f.op==10&&s.ui!=null){foreach(string value in f.Text.Split(',')){int key;if(!Int32.TryParse(value,out key)||key<0||key>255)throw new InvalidDataException();foreach(string line in s.ui.Key(key))QueueInput(s,line);}}
  else if(f.op==11&&s.ui!=null){if(s.state=="Setup"&&!String.IsNullOrEmpty(CopyConfig().token_protected))Observe(RunSession(s));s.configuring=false;lock(s.ui.Gate){s.ui.NetworkPending=false;s.ui.Dirty=true;}}
  else if(f.op==2)Observe(Input(s,f.Text));else await Settings(s,f);
 }
 static async void Observe(Task task){try{await task;}catch{ /* No input, credentials, PMs or exception text in logs. */}}
 static async Task Serve(){
  while(true){
   var security=new PipeSecurity();security.SetAccessRuleProtection(true,false);
   security.AddAccessRule(new PipeAccessRule(new SecurityIdentifier("S-1-5-2"),PipeAccessRights.FullControl,AccessControlType.Deny));
   foreach(string sid in new[]{"S-1-5-18","S-1-5-32-544"})security.AddAccessRule(new PipeAccessRule(new SecurityIdentifier(sid),PipeAccessRights.FullControl,AccessControlType.Allow));
   using(var p=new NamedPipeServerStream("EternalLink.v1",PipeDirection.InOut,1,PipeTransmissionMode.Byte,PipeOptions.Asynchronous,65536,65536,security)){
    pipe=p;pipeStop=new CancellationTokenSource();Diagnostic("Waiting for module pipe");
    try{await p.WaitForConnectionAsync(pipeStop.Token);if(!Peer())continue;
     while(p.IsConnected&&!pipeStop.IsCancellationRequested){Frame f=await ReadFrame(p,pipeStop.Token);await Handle(f);Array.Clear(f.body,0,f.body.Length);}
    }catch(IOException ex){Diagnostic("Pipe I/O ended "+ex.HResult);}catch(OperationCanceledException){Diagnostic("Pipe cancelled");}catch(ObjectDisposedException){Diagnostic("Pipe disposed");}catch(UnauthorizedAccessException){Diagnostic("Pipe access denied");}
    finally{pipeStop.Cancel();lock(sessionLock){foreach(var s in sessions.Values)s.Close();sessions.Clear();}pipe=null;}
   }
  }
 }
 static void SelfTest(){
  TerminalUI.SelfTest();
  if(UserId("Sysop")!=UserId("SYSOP")||UserId("Sysop")==UserId("Other")||!Regex.IsMatch(UserId("A B"),"^[a-z0-9_-]{1,24}$"))throw new Exception();
  if(Style("{red}hi{reset} :heart:",true,"cp437")!="\x1b[91mhi\x1b[0m <3"||Style("{{safe",false,"cp437")!="{safe")throw new Exception();
  if(Format("<x@board> hello %s\x1b[2J",true,"cp437").Contains("\x1b[2J"))throw new Exception();
  if(Format("[PM from x] hi",true,"cp437").IndexOf("\x1b[1;35m")!=0)throw new Exception();
  if(Encoding.GetEncoding(437).GetBytes(cpSymbols["check"])[0]!=0xfb)throw new Exception();
  Console.WriteLine("PASS: stable hub-safe case-canonical identity, style/colors/symbols, terminal control filtering and PM presentation.");
 }
 public static int Main(string[] args){
  try{if(args.Length==1&&args[0]=="--self-test"){SelfTest();return 0;}
   if(args.Length!=1)throw new InvalidDataException();configPath=Path.GetFullPath(args[0]);CheckAcl(configPath);config=json.Deserialize<Config>(File.ReadAllText(configPath));Validate(config);
   using(var mutex=new Mutex(false,"Global\\EternalLinkCompanion.v1")){if(!mutex.WaitOne(0))return 2;Console.WriteLine("Eternal Link companion started; private client configuration loaded.");AllowPeerImageQuery();Serve().GetAwaiter().GetResult();}
   return 0;
  }catch(Exception ex){if(args.Length==1&&args[0]=="--self-test")Console.Error.WriteLine("Self-test assertion: "+ex.Message);Console.Error.WriteLine("Companion stopped: "+ex.GetType().Name+". Review private configuration/ACLs; credentials are not logged.");return 1;}
 }
}
