/* Only this worker touches named pipes. It never calls any BBS/GSBL function. */
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <stdio.h>
#include <string.h>
#include "transport.h"
#include "client_build.h"
#define QSIZE 128
#define HEADER 28
static CRITICAL_SECTION lock;
static HANDLE thread_handle,stop_event;
static ELFrame tx[QSIZE],rx[QSIZE],desired[EL_MAX_CHANNELS];
static unsigned tw,tr,rw,rr;
static int active[EL_MAX_CHANNELS],initialized;
static int push(ELFrame *q,unsigned *w,unsigned r,const ELFrame *f){
 if(*w-r>=QSIZE)return 0;q[(*w)++%QSIZE]=*f;return 1;
}
static int pop(ELFrame *q,unsigned w,unsigned *r,ELFrame *f){
 if(*r==w)return 0;*f=q[*r%QSIZE];SecureZeroMemory(&q[(*r)++%QSIZE],sizeof(*f));return 1;
}
static void notice(const char *text){
 int ch;EnterCriticalSection(&lock);
 for(ch=0;ch<EL_MAX_CHANNELS;ch++)if(active[ch]){ELFrame f=desired[ch];f.op=EL_STATUS;f.length=(uint32_t)strlen(text);strcpy_s(f.text,sizeof(f.text),text);push(rx,&rw,rr,&f);}
 LeaveCriticalSection(&lock);
}
static int io(HANDLE pipe,int writing,void *data,DWORD size){
 OVERLAPPED ov;DWORD done=0,error;BOOL ok;memset(&ov,0,sizeof(ov));ov.hEvent=CreateEvent(NULL,TRUE,FALSE,NULL);if(!ov.hEvent)return 0;
 ok=writing?WriteFile(pipe,data,size,&done,&ov):ReadFile(pipe,data,size,&done,&ov);
 if(!ok){error=GetLastError();if(error!=ERROR_IO_PENDING){CloseHandle(ov.hEvent);return 0;}
  if(WaitForSingleObject(ov.hEvent,200)!=WAIT_OBJECT_0){CancelIoEx(pipe,&ov);GetOverlappedResult(pipe,&ov,&done,TRUE);CloseHandle(ov.hEvent);return 0;}
  ok=GetOverlappedResult(pipe,&ov,&done,FALSE);
 }
 CloseHandle(ov.hEvent);return ok&&done==size;
}
static int send_frame(HANDLE pipe,ELFrame *f){return io(pipe,1,f,HEADER+f->length);}
static int peer_ok(HANDLE pipe){
 ULONG pid=0;HANDLE proc;char actual[1024],normalized[1024],expected[1024],base[768];DWORD n=sizeof(actual);int ok=0;
 if(!GetNamedPipeServerProcessId(pipe,&pid))return 0;
 proc=OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION,FALSE,pid);if(!proc)return 0;
 if(QueryFullProcessImageNameA(proc,0,actual,&n)&&GetEnvironmentVariableA("ProgramData",base,sizeof(base))){
  sprintf_s(expected,sizeof(expected),"%s\\EternalLink\\bin\\EternalLinkCompanion.exe",base);ok=GetFullPathNameA(actual,sizeof(normalized),normalized,NULL)&&_stricmp(normalized,expected)==0;
 }
 CloseHandle(proc);return ok;
}
static DWORD WINAPI run(void *unused){
 HANDLE pipe=INVALID_HANDLE_VALUE;uint32_t seen[EL_MAX_CHANNELS]={0};int warned=0,ch;ELFrame f;
 (void)unused;
 while(WaitForSingleObject(stop_event,20)==WAIT_TIMEOUT){
  if(pipe==INVALID_HANDLE_VALUE){
   pipe=CreateFileA("\\\\.\\pipe\\EternalLink.v1",GENERIC_READ|GENERIC_WRITE,0,NULL,OPEN_EXISTING,FILE_FLAG_OVERLAPPED,NULL);
   if(pipe==INVALID_HANDLE_VALUE||!peer_ok(pipe)){
    if(pipe!=INVALID_HANDLE_VALUE)CloseHandle(pipe);pipe=INVALID_HANDLE_VALUE;
    if(!warned){notice("Companion unavailable. Messages are not queued. X or /quit still exits.");warned=1;}
    WaitForSingleObject(stop_event,250);continue;
   }
   EnterCriticalSection(&lock);while(pop(tx,tw,&tr,&f)){};LeaveCriticalSection(&lock);
   memset(seen,0,sizeof(seen));warned=0;
  }
  for(ch=0;ch<EL_MAX_CHANNELS;ch++){
   ELFrame want;int enabled;
   EnterCriticalSection(&lock);enabled=active[ch];want=desired[ch];LeaveCriticalSection(&lock);
   if(seen[ch]&&(!enabled||seen[ch]!=want.generation)){
    memset(&f,0,sizeof(f));f.magic=EL_MAGIC;f.version=EL_VERSION;f.op=EL_CLOSE;f.channel=ch;f.generation=seen[ch];
    if(!send_frame(pipe,&f))goto lost;seen[ch]=0;
   }
   if(enabled&&!seen[ch]){if(!send_frame(pipe,&want))goto lost;seen[ch]=want.generation;}
  }
  for(ch=0;ch<16;ch++){
   int got,valid;EnterCriticalSection(&lock);got=pop(tx,tw,&tr,&f);valid=got&&(active[f.channel]||f.op==EL_PRESENCE_END||f.op==EL_PRESENCE_TOUCH)&&desired[f.channel].generation==f.generation;LeaveCriticalSection(&lock);
   if(!got)break;if(valid&&!send_frame(pipe,&f))goto lost;SecureZeroMemory(&f,sizeof(f));
  }
  for(ch=0;ch<32;ch++){
   DWORD avail=0;if(!PeekNamedPipe(pipe,NULL,0,NULL,&avail,NULL))goto lost;if(avail<HEADER)break;
   memset(&f,0,sizeof(f));if(!io(pipe,0,&f,HEADER))goto lost;
   if(f.magic!=EL_MAGIC||f.version!=EL_VERSION||f.channel>=EL_MAX_CHANNELS||f.length>=EL_PAYLOAD||f.op<EL_OUTPUT||f.op>EL_CONFIG)goto lost;
   if(f.length&&!io(pipe,0,f.text,f.length))goto lost;f.text[f.length]=0;
   EnterCriticalSection(&lock);if(!push(rx,&rw,rr,&f)){LeaveCriticalSection(&lock);goto lost;}LeaveCriticalSection(&lock);
  }
  continue;
 lost:
  CloseHandle(pipe);pipe=INVALID_HANDLE_VALUE;notice("Companion disconnected; pending messages discarded. Reconnecting to lobby.");
 }
 if(pipe!=INVALID_HANDLE_VALUE)CloseHandle(pipe);SecureZeroMemory(&f,sizeof(f));return 0;
}
int el_transport_init(void){
 InitializeCriticalSection(&lock);stop_event=CreateEvent(NULL,TRUE,FALSE,NULL);if(!stop_event)return 0;
 thread_handle=CreateThread(NULL,0,run,NULL,0,NULL);initialized=thread_handle!=NULL;return initialized;
}
int el_transport_open(int ch,uint32_t gen,const char *account,uint32_t flags){
 ELFrame *f;if(!initialized||ch<0||ch>=EL_MAX_CHANNELS||!TryEnterCriticalSection(&lock))return 0;
 f=&desired[ch];memset(f,0,sizeof(*f));f->magic=EL_MAGIC;f->version=EL_VERSION;f->op=EL_OPEN;f->channel=ch;f->generation=gen;f->flags=flags;
 _snprintf_s(f->text,sizeof(f->text),_TRUNCATE,"%s\t%s\t%s",account,ETERNAL_CLIENT_VERSION,ETERNAL_CLIENT_BUILD);f->length=(uint32_t)strlen(f->text);active[ch]=1;LeaveCriticalSection(&lock);return 1;
}
int el_transport_send(int ch,uint32_t gen,uint32_t op,const char *text){
 ELFrame f;int result=0;size_t length=strlen(text);if(!initialized||ch<0||ch>=EL_MAX_CHANNELS||length>=EL_PAYLOAD||!TryEnterCriticalSection(&lock))return 0;
 if((active[ch]||op==EL_PRESENCE_END||op==EL_PRESENCE_TOUCH)&&desired[ch].generation==gen){memset(&f,0,sizeof(f));f.magic=EL_MAGIC;f.version=EL_VERSION;f.op=op;f.channel=ch;f.generation=gen;f.flags=desired[ch].flags;f.length=(uint32_t)length;memcpy(f.text,text,length);result=push(tx,&tw,tr,&f);SecureZeroMemory(&f,sizeof(f));}
 LeaveCriticalSection(&lock);return result;
}
void el_transport_close(int ch,uint32_t gen){
 /* Main callbacks never wait for the worker. Retry close on the next timer if busy. */
 if(initialized&&ch>=0&&ch<EL_MAX_CHANNELS){if((uint32_t)InterlockedCompareExchange((LONG*)&desired[ch].generation,0,0)==gen)InterlockedExchange((LONG*)&active[ch],0);}
}
int el_transport_poll(ELFrame *f){int result;if(!initialized||!TryEnterCriticalSection(&lock))return 0;result=pop(rx,rw,&rr,f);LeaveCriticalSection(&lock);return result;}
void el_transport_shutdown(void){
 if(!initialized)return;SetEvent(stop_event);WaitForSingleObject(thread_handle,INFINITE);
 CloseHandle(thread_handle);CloseHandle(stop_event);DeleteCriticalSection(&lock);SecureZeroMemory(tx,sizeof(tx));SecureZeroMemory(rx,sizeof(rx));initialized=0;
}
