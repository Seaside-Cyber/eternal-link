#ifndef ELINK_TRANSPORT_H
#define ELINK_TRANSPORT_H
#include <stdint.h>
#define EL_MAX_CHANNELS 256
#define EL_PAYLOAD 4096
#define EL_MAGIC 0x4b4e4c45u
#define EL_VERSION 1u
#define EL_SYSOP 1u
#define EL_ANSI 2u
#define EL_UI 4u
#define EL_OPEN 1u
#define EL_SEND 2u
#define EL_CLOSE 3u
#define EL_SETTINGS 4u
#define EL_HOST 5u
#define EL_PORT 6u
#define EL_BOARD 7u
#define EL_TOKEN 8u
#define EL_TLS 9u
#define EL_KEY 10u
#define EL_RESUME 11u
#define EL_PRESENCE_END 12u
#define EL_PRESENCE_TOUCH 13u
#define EL_OUTPUT 100u
#define EL_STATUS 101u
#define EL_PROMPT 102u
#define EL_EXIT 103u
#define EL_RENDER 104u
#define EL_CONFIG 106u
/* Wire header is seven little-endian uint32s, then length bytes, no NUL. */
typedef struct {uint32_t magic,version,op,channel,generation,flags,length; char text[EL_PAYLOAD];} ELFrame;
int el_transport_init(void);
int el_transport_open(int channel,uint32_t generation,const char *account,uint32_t flags);
int el_transport_send(int channel,uint32_t generation,uint32_t op,const char *text);
void el_transport_close(int channel,uint32_t generation);
int el_transport_poll(ELFrame *frame);
void el_transport_shutdown(void);
#endif
