/* Linux callback/queue test doubles; actual SDK build and BBS acceptance separate. */
#include <assert.h>
#include <stdarg.h>
#include <stdio.h>
#include <string.h>
#include <strings.h>
#include "../adapters/majorbbs/ELINK.c"
static struct user callers[2];
static struct usracc accounts[2]={{"LabCallerA",ANSON},{"LabCallerB",0}};
struct user *usrptr=&callers[0];struct usracc *usaptr=&accounts[0];
INT usrnum,margc,inplen,nterms=2,status;CHAR input[INPSIZ],*margv[INPSIZ/2],*syskey="SYSOP";
static char output[16384],last_sent[4096];static INT status_calls,flushes,admin,echo=1,closed,posted;
static uint32_t last_op,last_flags,last_gen;static int send_busy;
static struct module *registered;static ELFrame incoming[8];static int wi,ri;
VOID prf(const char *fmt,...){va_list a;size_t n=strlen(output);va_start(a,fmt);vsnprintf(output+n,sizeof(output)-n,fmt,a);va_end(a);}
VOID outprf(INT channel){assert(channel>=0&&channel<2);++flushes;}
VOID stzcpy(CHAR*d,const CHAR*s,INT n){snprintf(d,(size_t)n,"%s",s);}
GBOOL sameas(const CHAR*a,const CHAR*b){return strcasecmp(a,b)==0;}
CHAR *gmdnam(const CHAR*n){assert(!strcmp(n,"ELINK.MDF"));return "Eternal Link";}
INT register_module(struct module*m){registered=m;return 42;}
VOID dfsthn(VOID){++status_calls;}
VOID rstrin(VOID){int i;for(i=0;i<inplen;i++)if(!input[i])input[i]=' ';}
struct user *usroff(INT n){return &callers[n];}struct usracc *uacoff(INT n){return &accounts[n];}
INT haskey(const CHAR*s){assert(!strcmp(s,"SYSOP"));return admin;}
INT btuech(INT n,INT e){assert(n==usrnum);echo=e;return 0;}
INT btuinj(INT n,INT s){assert(n>=0&&n<2&&s==CYCLE);posted++;return 0;}
INT btuoes(INT ch,INT on){assert(ch==usrnum&&on==1);return 0;}
INT btuchi(INT ch,CHAR(*fn)(INT,INT)){(void)ch;(void)fn;return 0;}
INT btuxmn(INT ch,CHAR*text){(void)ch;(void)text;assert(!"Use byte-counted btuxct for immutable output");return 0;}
INT btuxct(INT ch,INT length,const CHAR*text){assert(ch==usrnum);prf("%.*s",length,text);return 0;}
VOID echonu(INT ch){assert(ch>=0&&ch<2);echo=1;}
VOID rtihdlr(VOID(*fn)(VOID)){assert(fn==elink_pulse);}
VOID chiinj(INT ch,INT code){btuinj(ch,code);}
VOID chiinp(INT ch,CHAR c){assert(ch==usrnum&&c==13);}
VOID rtkick(INT delay,VOID(*fn)(VOID)){assert(delay==1&&fn==elink_tick);}
int el_transport_init(void){return 1;}
int el_transport_open(int ch,uint32_t gen,const char*account,uint32_t flags){assert(ch==usrnum&&!strcmp(account,usaptr->userid));last_gen=gen;last_flags=flags;return 1;}
int el_transport_send(int ch,uint32_t gen,uint32_t op,const char*text){assert(ch>=0&&ch<2&&gen==generation[ch]);if(op!=EL_PRESENCE_END&&op!=EL_PRESENCE_TOUCH)assert(ch==usrnum);if(send_busy)return 0;last_op=op;strcpy(last_sent,text);return 1;}
void el_transport_close(int ch,uint32_t gen){assert(ch>=0&&ch<2);(void)gen;closed++;}
int el_transport_poll(ELFrame*f){if(ri==wi)return 0;*f=incoming[ri++];return 1;}
void el_transport_shutdown(void){closed++;}
static void select_user(int ch){usrnum=ch;usrptr=&callers[ch];usaptr=&accounts[ch];}
static void line(const char*t){output[0]=0;strcpy(input,t);inplen=(int)strlen(t);margc=*t?1:0;margv[0]=margc?input:NULL;}
static void event(int ch,uint32_t gen,const char*text){ELFrame*f=&incoming[wi++];memset(f,0,sizeof(*f));f->channel=ch;f->generation=gen;f->op=EL_OUTPUT;strcpy(f->text,text);}
int main(void){
 init__elink();assert(registered&&!strcmp(registered->descrp,"Eternal Link"));callers[0].state=callers[1].state=42;
 line("C");assert(registered->sttrou()==1);assert(last_flags==(EL_ANSI|EL_UI)&&last_gen);assert(usrptr->flags&NOGLOB);uint32_t first=last_gen;
 assert(elink_character(0,65)==0);send_keys(0);assert(last_op==EL_KEY&&!strcmp(last_sent,"65"));{int k;long before=key_read[0];for(k=0;k<300;k++)elink_character(0,'a');send_busy=1;send_keys(0);assert(key_read[0]==before);send_busy=0;for(k=0;k<4;k++)send_keys(0);assert(key_read[0]==key_write[0]&&!key_overflow[0]);}raw_ui[0]=0;
 line("");assert(registered->sttrou()==1&&last_op==EL_SEND&&!last_sent[0]);
 line("hello world %s%n\033");input[5]=0;margc=3;registered->sttrou();assert(!strcmp(last_sent,"hello world %s%n?"));
 line("/network");registered->sttrou();assert(strstr(output,"Sysop key required"));
 admin=1;line("/network");registered->sttrou();assert(last_op==EL_SETTINGS&&usrptr->substt==2);
 line("T");registered->sttrou();assert(!echo&&usrptr->substt==6);
 line("synthetic-only-token-0123456789abcdef");registered->sttrou();assert(echo&&last_op==EL_TOKEN&&!input[0]&&!strstr(output,"synthetic-only"));
 line("X");registered->sttrou();assert(usrptr->substt==1);
 select_user(1);admin=0;line("C");registered->sttrou();assert(last_flags==0&&callers[0].substt==1);
 event(0,first,"<peer@sync> queued 100% safely");event(1,generation[1]-1,"STALE_SECRET");elink_tick();assert(posted==1);
 select_user(0);output[0]=0;status=CYCLE;registered->stsrou();assert(strstr(output,"queued 100% safely")&&!strstr(output,"STALE_SECRET"));
 raw_ui[0]=1;elink_character(0,29);registered->stsrou();assert(exit_pending[0]);line("");assert(!registered->sttrou());usrptr->flags&=~INJOIP;line("C");registered->sttrou();
 event(0,generation[0],"");incoming[wi-1].op=EL_EXIT;registered->stsrou();assert(exit_pending[0]&&(usrptr->flags&INJOIP));
 line("/quit");assert(!registered->sttrou()&&usrptr->substt==0&&!(usrptr->flags&NOGLOB));
 usrptr->flags&=~INJOIP;line("C");registered->sttrou();assert(generation[0]!=first);
 event(0,first,"OLD_CHANNEL_DATA");elink_tick();line("");registered->sttrou();assert(!strstr(output,"OLD_CHANNEL_DATA"));
 usrptr->state=99;usrptr->substt=7;registered->huprou();assert(usrptr->substt==7&&!identity[usrnum][0]&&last_op==EL_PRESENCE_END);
 usrptr->state=42;registered->huprou();assert(usrptr->substt==0);
 line("C");registered->sttrou();assert(registered->lofrou&&registered->lofrou()==0&&!identity[usrnum][0]);raw_ui[usrnum]=0;line("x");assert(!registered->sttrou()&&strstr(output,"Leaving"));
 usaptr->userid[0]=0;registered->stsrou();assert(!status_calls);registered->finrou();assert(closed&&flushes);
 puts("PASS: SDK callback doubles: authenticated identity, two channels, empty roster input, safe queueing, Sysop-only masked settings, generation rejection, NOGLOB/echo restore, quit/hangup/shutdown.");return 0;
}
