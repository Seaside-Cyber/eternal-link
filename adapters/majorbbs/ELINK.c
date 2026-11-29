/* All SDK functions run on SDK callbacks. Network/TLS and settings I/O are in
 * the companion; local pipe I/O is on transport.c's worker. No callback waits. */
#include "gcomm.h"
#include "majorbbs.h"
#include "transport.h"
#include <string.h>
#include <stdio.h>
#include <time.h>
#define PENDING 32
#define KEYCAP 1024
static volatile long key_write[EL_MAX_CHANNELS],key_read[EL_MAX_CHANNELS];
static unsigned char key_buffer[EL_MAX_CHANNELS][KEYCAP];
static INT elink_state;
static int exit_pending[EL_MAX_CHANNELS],raw_ui[EL_MAX_CHANNELS],key_overflow[EL_MAX_CHANNELS],config_edit[EL_MAX_CHANNELS],local_exit[EL_MAX_CHANNELS];
static CHAR elink_character(INT ch,INT character);
static int live,ready[EL_MAX_CHANNELS],head[EL_MAX_CHANNELS],tail[EL_MAX_CHANNELS];
static uint32_t generation[EL_MAX_CHANNELS];
static unsigned long previous_noglob[EL_MAX_CHANNELS];
static char identity[EL_MAX_CHANNELS][64],prompt[EL_MAX_CHANNELS][80];
static ELFrame pending[EL_MAX_CHANNELS][PENDING];
static GBOOL elink_input(VOID);
static SHORT elink_logoff(VOID);
static VOID presence_end(INT ch);
static time_t presence_tick[EL_MAX_CHANNELS];
static VOID elink_status(VOID),elink_hangup(VOID),elink_shutdown(VOID),elink_tick(VOID),elink_pulse(VOID),collect_frames(VOID);
static struct module elink_module={"",NULL,elink_input,elink_status,NULL,elink_logoff,elink_hangup,NULL,NULL,elink_shutdown};
static int valid_channel(int ch){return ch>=0&&ch<EL_MAX_CHANNELS&&ch<nterms;}
static int sysop(void){return syskey&&*syskey&&haskey(syskey);}
static VOID show_prompt(VOID){
 if(raw_ui[usrnum]&&usrptr->substt==1)return;
 if(usrptr->substt>=2)prf("\r\nSettings [H host, P port, B board, T credential, L TLS, S status, X back]> ");
 else if(!raw_ui[usrnum]) {prf("\r\n%s",prompt[usrnum][0]?prompt[usrnum]:"Eternal Link> ");}
 outprf(usrnum);
}
static VOID close_session(int ch){
 if(raw_ui[ch]){btuchi(ch,NULL);echonu(ch);raw_ui[ch]=0;}
 el_transport_close(ch,generation[ch]);ready[ch]=0;local_exit[ch]=0;key_overflow[ch]=0;config_edit[ch]=0;key_write[ch]=key_read[ch]=0;head[ch]=tail[ch]=0;exit_pending[ch]=0;
}
static VOID request_exit(INT ch){
 static const char restore[]="\x1b[0m\x1b[r\x1b[?7h\x1b[25;1H\r\n";
 btuchi(ch,NULL);raw_ui[ch]=0;echonu(ch);exit_pending[ch]=1;usrptr->flags|=INJOIP;btuoes(ch,1);btuxct(ch,sizeof(restore)-1,restore);
}
static VOID drain(VOID){
 int ch=usrnum,n=0;
 while(head[ch]!=tail[ch]&&n++<8){ELFrame *f=&pending[ch][head[ch]++%PENDING];
  if(f->op==EL_EXIT){request_exit(ch);}
  else if(f->op==EL_RENDER){btuxct(ch,(INT)f->length,f->text);}
  else if(f->op==EL_CONFIG){
   if(sysop()){config_edit[ch]=1;key_read[ch]=key_write[ch];echonu(ch);usrptr->substt=2;el_transport_send(ch,generation[ch],EL_SETTINGS,"");}
  }
  else if(f->op==EL_PROMPT)stzcpy(prompt[ch],f->text,sizeof(prompt[ch]));
  else {prf("\r\n%s",f->text);outprf(ch);}
  memset(f,0,sizeof(*f));
 }
}
VOID EXPORT init__elink(VOID){
 stzcpy(elink_module.descrp,gmdnam("ELINK.MDF"),MNMSIZ);elink_state=register_module(&elink_module);
 live=el_transport_init();rtkick(1,elink_tick);rtihdlr(elink_pulse);
}
static CHAR elink_character(INT ch,INT character){
 long write;
 if(!valid_channel(ch)||!ready[ch])return (CHAR)character;
 if(config_edit[ch])return (CHAR)character;
 if(character==29){local_exit[ch]=1;return 0;}
 if(character<=0||character>255)return 0;
 write=key_write[ch];
 if(write-key_read[ch]>=KEYCAP){key_overflow[ch]=1;return 0;}
 key_buffer[ch][write%KEYCAP]=(unsigned char)character;
 key_write[ch]=write+1;
 return 0;
}
static VOID send_keys(INT ch){
 long read=key_read[ch],write=key_write[ch];char value[400];int length=0,count=0;
 while(read<write&&count++<96){int n=sprintf(value+length,"%s%u",length?",":"",(unsigned)key_buffer[ch][read%KEYCAP]);length+=n;read++;}
 if(length&&el_transport_send(ch,generation[ch],EL_KEY,value))key_read[ch]=read;
}
/* The documented 18 Hz callback may call only interrupt-safe chi* GSBL APIs.
 * It does no I/O, queue work or formatting; CYCLE dispatch does foreground work. */
static VOID elink_pulse(VOID){int i;if(!live)return;for(i=0;i<EL_MAX_CHANNELS;i++)if(ready[i]&&raw_ui[i]&&!config_edit[i])chiinj(i,CYCLE);}
static VOID collect_frames(VOID){
 ELFrame f;int i,n=0;if(!live)return;
 while(n++<64&&el_transport_poll(&f)){
  i=(int)f.channel;
  if(valid_channel(i)&&ready[i]&&f.generation==generation[i]){
   if(tail[i]-head[i]>=PENDING){close_session(i);prf("\r\nEternal Link output limit reached. Session closed; X returns to menu.\r\n");outprf(i);continue;}
   pending[i][tail[i]++%PENDING]=f;
  }
 }
 }
static VOID elink_tick(VOID){
 int i;time_t now=time(NULL);if(!live)return;collect_frames();
 for(i=0;i<nterms&&i<EL_MAX_CHANNELS;i++)if(identity[i][0]&&generation[i]&&now-presence_tick[i]>=20){presence_tick[i]=now;el_transport_send(i,generation[i],EL_PRESENCE_TOUCH,"");}
 for(i=0;i<nterms&&i<EL_MAX_CHANNELS;i++)if(ready[i]){
  if(key_overflow[i]){close_session(i);prf("\r\nInput queue full. Nothing is replayed. X returns to menu.\r\n");outprf(i);continue;}
  if(usroff(i)->state!=elink_state||strcmp(uacoff(i)->userid,identity[i])){close_session(i);continue;}
  if(head[i]!=tail[i])btuinj(i,CYCLE);
 }
 rtkick(1,elink_tick);
}
static GBOOL elink_input(VOID){
 int i,length,ch=usrnum;char line[INPSIZ];uint32_t op=EL_SEND;
 if(!valid_channel(ch)||!usaptr->userid[0])return 0;
 if(exit_pending[ch]){close_session(ch);usrptr->flags=(usrptr->flags&~NOGLOB)|previous_noglob[ch];usrptr->substt=0;prf("\r\nReturning to BBS.\r\n");outprf(ch);return 0;}
 if(!usrptr->substt){
  if(!live){prf("\r\nEternal Link transport is unavailable.\r\n");outprf(ch);return 0;}
  close_session(ch);if(++generation[ch]==0)++generation[ch];stzcpy(identity[ch],usaptr->userid,sizeof(identity[ch]));
  stzcpy(prompt[ch],"Eternal Link> ",sizeof(prompt[ch]));previous_noglob[ch]=usrptr->flags&NOGLOB;usrptr->flags|=NOGLOB;
  ready[ch]=el_transport_open(ch,generation[ch],identity[ch],(sysop()?EL_SYSOP:0)|((usaptr->ansifl&ANSON)?(EL_ANSI|EL_UI):0));
  if(!ready[ch]){usrptr->flags=(usrptr->flags&~NOGLOB)|previous_noglob[ch];prf("\r\nTransport busy. Please re-enter.\r\n");outprf(ch);return 0;}
  raw_ui[ch]=(usaptr->ansifl&ANSON)!=0;if(raw_ui[ch]){btuech(ch,0);btuchi(ch,elink_character);}
  usrptr->substt=1;prf("\r\nEternal Link | Connecting as %s\r\nX or /quit returns. /settings: caller layout. /network: Sysop connection controls.\r\n",identity[ch]);show_prompt();return 1;
 }
 if(usrptr->flags&INJOIP){
  if(exit_pending[ch]){btuech(ch,1);close_session(ch);usrptr->flags=(usrptr->flags&~NOGLOB)|previous_noglob[ch];usrptr->substt=0;prf("\r\nReturning to BBS.\r\n");outprf(ch);return 0;}
  show_prompt();return 1;
 }
 if(raw_ui[ch]&&usrptr->substt==1){show_prompt();return 1;}
 if(margc){rstrin();}
 length=inplen;if(length<0)length=0;if(length>=INPSIZ)length=INPSIZ-1;
 for(i=0;i<length;i++){unsigned char c=(unsigned char)input[i];line[i]=(c>=32&&c<=126)?(char)c:'?';}line[length]=0;
 if(sameas(line,"/quit")||(sameas(line,"X")&&usrptr->substt==1)){
  btuech(ch,1);memset(input,0,(size_t)length);close_session(ch);usrptr->flags=(usrptr->flags&~NOGLOB)|previous_noglob[ch];usrptr->substt=0;
  prf("\r\nLeaving Eternal Link.\r\n");outprf(ch);return 0;
 }
 drain();
 if(sameas(line,"/network")||usrptr->substt>=2){
  if(!sysop()){btuech(ch,1);usrptr->substt=1;prf("\r\nSysop key required.\r\n");show_prompt();return 1;}
  if(sameas(line,"/network")){usrptr->substt=2;op=EL_SETTINGS;line[0]=0;}
  else if(usrptr->substt==2){
   if(sameas(line,"X")){usrptr->substt=1;config_edit[ch]=0;el_transport_send(ch,generation[ch],EL_RESUME,"");if(raw_ui[ch])btuech(ch,0);show_prompt();return 1;}
   if(sameas(line,"S")){op=EL_SETTINGS;line[0]=0;}
   else{int state=sameas(line,"H")?3:sameas(line,"P")?4:sameas(line,"B")?5:sameas(line,"T")?6:sameas(line,"L")?7:0;
    if(!state){show_prompt();return 1;}usrptr->substt=state;
    if(state==6){btuech(ch,0);}
    prf("\r\nNew value%s (blank cancels): ",state==6?" [hidden]":"");outprf(ch);return 1;
   }
  }else{op=usrptr->substt==3?EL_HOST:usrptr->substt==4?EL_PORT:usrptr->substt==5?EL_BOARD:usrptr->substt==6?EL_TOKEN:EL_TLS;
   if(usrptr->substt==6){btuech(ch,1);memset(input,0,(size_t)length);}usrptr->substt=2;if(!line[0]){show_prompt();return 1;}
  }
 }
 if(op==EL_SEND&&strlen(line)>300){prf("\r\nMaximum 300 printable characters. Message not sent.\r\n");}
 else if(!el_transport_send(ch,generation[ch],op,line))prf("\r\nLocal queue busy; input not sent. Retry when connected.\r\n");
 memset(line,0,sizeof(line));show_prompt();return 1;
}
static VOID elink_status(VOID){if(!valid_channel(usrnum)||!usaptr->userid[0])return;if(status==CYCLE&&ready[usrnum]){if(local_exit[usrnum]){local_exit[usrnum]=0;request_exit(usrnum);return;}send_keys(usrnum);collect_frames();drain();if(!exit_pending[usrnum])show_prompt();}else dfsthn();}
static VOID presence_end(INT ch){if(valid_channel(ch)&&identity[ch][0]&&generation[ch]){el_transport_send(ch,generation[ch],EL_PRESENCE_END,"");identity[ch][0]=0;}}
static SHORT elink_logoff(VOID){presence_end(usrnum);return 0;}
static VOID elink_hangup(VOID){presence_end(usrnum);if(valid_channel(usrnum)&&usrptr->state==elink_state){btuech(usrnum,1);close_session(usrnum);usrptr->flags=(usrptr->flags&~NOGLOB)|previous_noglob[usrnum];usrptr->substt=0;}}
static VOID elink_shutdown(VOID){live=0;el_transport_shutdown();}
