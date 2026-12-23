/* No dynamic allocation: preserve the Keil project's zero-byte heap policy. */
#include <errno.h>
#include <stddef.h>
void *_sbrk(ptrdiff_t increment) {
    (void)increment;
    errno = ENOMEM;
    return (void *)-1;
}
/* -nostartfiles: no platform initialization/finalization beyond startup.S. */
void _init(void) {}
void _fini(void) {}
