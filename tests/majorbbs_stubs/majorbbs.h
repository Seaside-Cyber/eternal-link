/* Minimal callback test doubles, never SDK/ABI verification. */
#include "gcomm.h"
#define CYCLE 240
#define INJOIP 2UL
#define NOGLOB 8192UL
#define ANSON 1
struct user { INT state; INT substt; unsigned long flags; };
struct usracc { CHAR userid[32]; CHAR ansifl; };
struct module {CHAR descrp[MNMSIZ];GBOOL(*lonrou)(VOID);GBOOL(*sttrou)(VOID);VOID(*stsrou)(VOID);GBOOL(*injrou)(VOID);SHORT(*lofrou)(VOID);VOID(*huprou)(VOID);VOID(*mcurou)(VOID);VOID(*dlarou)(CHAR*);VOID(*finrou)(VOID);};
extern struct user *usrptr;
extern struct usracc *usaptr;
extern INT usrnum,margc,inplen,nterms,status;
extern CHAR input[INPSIZ];extern CHAR *margv[INPSIZ/2];extern CHAR *syskey;
CHAR *gmdnam(const CHAR*);INT register_module(struct module*);VOID dfsthn(VOID);VOID rstrin(VOID);
struct user *usroff(INT);struct usracc *uacoff(INT);INT haskey(const CHAR*);INT btuech(INT,INT);INT btuinj(INT,INT);VOID rtkick(INT,VOID(*)(VOID));

INT btuoes(INT channel,INT enabled);

INT btuchi(INT channel,CHAR (*routine)(INT,INT));
INT btuxmn(INT channel,CHAR *text);
VOID echonu(INT channel);

VOID rtihdlr(VOID (*routine)(VOID));
VOID chiinj(INT channel,INT status);
VOID chiinp(INT channel,CHAR c);

INT btuxct(INT channel,INT length,const CHAR *text);
