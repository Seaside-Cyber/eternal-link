/* Test doubles only. Never part of a Windows SDK build. */
#ifndef ELINK_TEST_GCOMM_H
#define ELINK_TEST_GCOMM_H
#include <stddef.h>
typedef void VOID;
typedef int INT;
typedef int GBOOL;
typedef short SHORT;
typedef char CHAR;
#define EXPORT
#define MNMSIZ 25
#define INPSIZ 256
VOID prf(const char *fmt, ...);
VOID outprf(INT channel);
VOID stzcpy(CHAR *dst, const CHAR *src, INT size);
GBOOL sameas(const CHAR *a, const CHAR *b);
#endif
