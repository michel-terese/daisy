/* Windows functions for 64-bit programs. Grows with each program; the 32-bit runtime's logic moves here as it is needed. */
#include "w64.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <pthread.h>
#include <unistd.h>
#include <time.h>
#include <errno.h>
/* A critical section is 40 bytes of the program's, laid out as Windows does: how often its owner took it, the owner's thread
   id and the spin count are where a program may look for them. The lock itself is the Mac's small one, which costs a quarter
   of a recursive pthread mutex; the owner and the count beside it make it recursive.
   A thread that finds it taken turns for the spin count before it sleeps. Sections are mostly held for less than the time it
   takes to put a thread to sleep and wake it, and engines that share small jobs between a dozen threads take one tens of
   thousands of times a second. Windows gives 2000 turns to a program that asks for none; a program that asks for fewer gets
   that too. */
#include <os/lock.h>
typedef struct { uint64_t debug; os_unfair_lock l; uint32_t count; uint64_t owner, sem, spin; } cs64;
_Static_assert(sizeof(cs64) == 40, "CRITICAL_SECTION");
static uint32_t cs_spin(uint32_t n) { n &= 0xffffff; return n < 2000 ? 2000 : n; }
void w64_cs_init(cs64 *c, uint32_t spin) { memset(c, 0, sizeof *c); c->debug = ~0ull; c->spin = cs_spin(spin); }   /* Windows' own mark of a section without debug information */
uint32_t w64_cs_spin(cs64 *c, uint32_t spin) { uint32_t was = (uint32_t)c->spin; c->spin = cs_spin(spin); return was; }
#define CS_ME (*(uint32_t *)(w64_teb() + 0x48))
static inline int cs_try(cs64 *c) { if (!os_unfair_lock_trylock(&c->l)) return 0; __atomic_store_n(&c->owner, CS_ME, __ATOMIC_RELAXED); c->count = 1; return 1; }
static inline int cs_again(cs64 *c) { if (__atomic_load_n(&c->owner, __ATOMIC_RELAXED) != CS_ME) return 0; c->count++; return 1; }   /* only its owner ever reads its own id there */
W64(KERNEL32, InitializeCriticalSection, void, cs64 *c) { w64_cs_init(c, 0); }
W64(KERNEL32, DeleteCriticalSection, void, cs64 *c) { memset(c, 0, sizeof *c); }
W64(KERNEL32, TryEnterCriticalSection, int, cs64 *c) { return cs_try(c) || cs_again(c); }
void w64_cs_enter(cs64 *c) {
    if (cs_try(c) || cs_again(c)) return;
    /* fewer looks at the lock as the wait goes on: each one takes its cache line from the thread that holds it */
    for (uint32_t left = (uint32_t)c->spin, k = 4; left; ) {
        if (k > left) k = left;
        left -= k;
        for (uint32_t i = 0; i < k; i++)
#ifdef __aarch64__
            __asm__ volatile("isb");             /* a few nanoseconds; yield does nothing on Apple's processors */
#else
            __builtin_ia32_pause();
#endif
        if (cs_try(c)) return;
        if (k < 64) k *= 2;
    }
    os_unfair_lock_lock(&c->l); __atomic_store_n(&c->owner, CS_ME, __ATOMIC_RELAXED); c->count = 1;
}
/* a thread that does not own the section leaves it as it is */
void w64_cs_leave(cs64 *c) {
    if (__atomic_load_n(&c->owner, __ATOMIC_RELAXED) != CS_ME || --c->count) return;
    __atomic_store_n(&c->owner, 0, __ATOMIC_RELAXED); os_unfair_lock_unlock(&c->l); }
W64(KERNEL32, EnterCriticalSection, void, cs64 *c) { w64_cs_enter(c); }
W64(KERNEL32, LeaveCriticalSection, void, cs64 *c) { w64_cs_leave(c); }
W64(KERNEL32, GetLastError, uint32_t, void) { return *(uint32_t *)(w64_teb() + 0x68); }
/* 64-bit microseconds: ms * 1000 in 32 bits wrapped above 71 minutes, and INFINITE sleeps for good */
#include <CoreFoundation/CoreFoundation.h>
/* the Mac main thread's run loop, once, for what is waiting (the main dispatch queue: a program thread asking Cocoa for
   a window change with dispatch_sync); 0 on any other thread. Called by every wait and sleep of the main thread, so a
   main thread waiting on a worker that waits on Cocoa never deadlocks. */
int w64_main_service(void) { if (pthread_main_np() != 1) return 0; CFRunLoopRunInMode(kCFRunLoopDefaultMode, 0, true); return 1; }
void w64_sleep_ms(uint32_t ms) {
    if (pthread_main_np() == 1 && ms) {   /* the main thread sleeps in 2 ms steps, serving its run loop between them */
        uint64_t end = ms == ~0u ? ~0ull : clock_gettime_nsec_np(CLOCK_UPTIME_RAW) + ms * 1000000ull;
        for (;;) { w64_main_service(); uint64_t now = clock_gettime_nsec_np(CLOCK_UPTIME_RAW); if (now >= end) return; uint64_t d = end - now; if (d > 2000000) d = 2000000; struct timespec t = {0, (long)d}; while (nanosleep(&t, &t) && errno == EINTR) {} } }
    if (ms == ~0u) for (;;) pause(); struct timespec t = {ms / 1000, (long)(ms % 1000) * 1000000L}; while (nanosleep(&t, &t) && errno == EINTR) {} }
W64(KERNEL32, Sleep, void, uint32_t ms) { w64_sleep_ms(ms); }
/* old GNU programs fix their own imported addresses at start-up and ask for writable pages to do it */
#include <sys/mman.h>
/* The host page is 16 KB on Apple silicon and Windows pages are 4 KB: a range on a 4 KB boundary is widened to whole host
   pages, and a host page the range only partly covers keeps read and write (it holds other Windows pages: the C runtime
   makes 0x100 bytes of its own data read-only at start-up, and a refusal here made it stop with fast fail 7). On arm64
   the program's pages are never executable: its code runs as lifted blocks, and a jump into its pages must fault. */
int w64_codegen(uint64_t addr, uint64_t n, uint32_t prot, const char *call, uint64_t ret); uint64_t w64_guest_ret(uint64_t host_ret);   /* w64/codegen.c */
/* making memory outside every library executable is run-time code: w64/codegen.c answers it (refused for a generator
   with an interpreter to fall back to, a stop by name for any other) */
W64(KERNEL32, VirtualProtect, int, void *p, uint64_t n, uint32_t prot, uint32_t *old) { if (w64_codegen((uint64_t)p, n, prot, "VirtualProtect", w64_guest_ret((uint64_t)__builtin_return_address(0)))) return 0; uint64_t ps = (uint64_t)getpagesize(), a = (uint64_t)p & ~(ps - 1), e = ((uint64_t)p + n + ps - 1) & ~(ps - 1); int pr = prot == 1 ? 0 : prot == 2 ? PROT_READ : prot == 4 || prot == 8 ? PROT_READ | PROT_WRITE : prot == 0x40 || prot == 0x80 ? PROT_READ | PROT_WRITE | PROT_EXEC : PROT_READ | PROT_EXEC;
#if defined(__aarch64__)
    pr &= ~PROT_EXEC; if (pr == 0 && prot != 1) pr = PROT_READ;
#endif
    if (((uint64_t)p & ~4095ull) != a || (((uint64_t)p + n + 4095) & ~4095ull) != e) pr |= PROT_READ | PROT_WRITE;   /* widened past the Windows pages */
    if (old) { const w64_mod *w64_mod_at(uint64_t); *old = w64_mod_at(a) && prot == 0x40 ? 0x20 : 4; } return !mprotect((void *)a, e - a, pr); }
static pthread_mutex_t g_lock = PTHREAD_RECURSIVE_MUTEX_INITIALIZER;
W64(msvcrt, _lock, void, int n) { pthread_mutex_lock(&g_lock); }
W64(msvcrt, _unlock, void, int n) { pthread_mutex_unlock(&g_lock); }
W64(msvcrt, _initterm, void, WINAPI64 void (**a)(void), WINAPI64 void (**e)(void)) { for (; a < e; a++) if (*a) (*a)(); }
W64(msvcrt, _errno, int *, void) { return &errno; }
/* zeroed, like memory fresh from a Windows heap: programs read fields they never set (ScummVM's graphics manager read a
   recycled dirty-rect count and drew before its window existed, 1 start in 3). macOS malloc hands back freed memory. */
W64(msvcrt, malloc, void *, uint64_t n) { return calloc(1, n ? n : 1); }
W64(msvcrt, calloc, void *, uint64_t a, uint64_t b) { return calloc(a, b); }
W64(msvcrt, realloc, void *, void *p, uint64_t n) { return realloc(p, n); }
W64(msvcrt, free, void, void *p) { free(p); }
W64(msvcrt, memcpy, void *, void *d, const void *s, uint64_t n) { return memcpy(d, s, n); }
W64(msvcrt, memmove, void *, void *d, const void *s, uint64_t n) { return memmove(d, s, n); }
W64(msvcrt, memset, void *, void *d, int c, uint64_t n) { return memset(d, c, n); }
W64(msvcrt, memchr, const void *, const void *d, int c, uint64_t n) { return memchr(d, c, n); }
W64(msvcrt, strlen, uint64_t, const char *s) { return strlen(s); }
W64(msvcrt, strcmp, int, const char *a, const char *b) { return strcmp(a, b); }
W64(msvcrt, abort, void, void) { abort(); }
W64(msvcrt, _time64, int64_t, int64_t *t) { int64_t v = time(0); if (t) *t = v; return v; }
void *w64_module(const char *), *w64_proc(void *, const char *);
W64(KERNEL32, GetModuleHandleA, void *, const char *n) { return n ? w64_module(n) : 0; }
W64(KERNEL32, GetProcAddress, void *, void *h, const char *n) { return w64_proc(h, n); }
/* Wine's marker, offered to plug-in helpers only (w64_proc): JUCE 8 draws with Direct2D, which DAISY does not have,
   unless it finds this, and then uses its software renderer (juce_isRunningInWine, Component::createNewPeer). DAISY
   lacks what Wine lacks there; a standalone program is not shown it, since some refuse to run under Wine. */
W64(KERNEL32, wine_get_version, const char *, void) { return "9.0"; }   /* ntdll's lookups land in KERNEL32 (find_native) */
W64(KERNEL32, LoadLibraryW, void *, const uint16_t *n) { char b[1024]; int i = 0; for (; n[i] && i < 1023; i++) b[i] = (char)n[i]; b[i] = 0; return w64_module(b); }
W64(KERNEL32, IsProcessorFeaturePresent, int, uint32_t f) { return f == 3 || f == 6 || f == 10 || f == 13 || f == 17; }   /* MMX, SSE, SSE2, SSE3, XSAVE */
W64(KERNEL32, IsDBCSLeadByteEx, int, uint32_t cp, uint8_t c) { return 0; }
W64(KERNEL32, GetCurrentProcess, void *, void) { return (void *)-1; }
#include <mach/mach.h>
#include <mach/mach_vm.h>
W64(KERNEL32, VirtualQuery, uint64_t, const void *a, uint64_t *i, uint64_t n) {
    if (n < 48) return 0; mach_vm_address_t ad = (uint64_t)a & ~0xfffull; mach_vm_size_t sz = 0; vm_region_basic_info_data_64_t b; mach_msg_type_number_t c = VM_REGION_BASIC_INFO_COUNT_64; mach_port_t o; mach_vm_address_t q = ad;
    if (mach_vm_region(mach_task_self(), &q, &sz, VM_REGION_BASIC_INFO_64, (vm_region_info_t)&b, &c, &o) || q > ad) { i[0] = ad; i[1] = 0; ((uint32_t *)i)[4] = 0; i[3] = 0x10000; ((uint32_t *)i)[8] = 0x10000; ((uint32_t *)i)[9] = 1; ((uint32_t *)i)[10] = 0; return 48; }
    uint32_t pr = b.protection & 4 ? (b.protection & 2 ? 0x40 : 0x20) : b.protection & 2 ? 4 : b.protection & 1 ? 2 : 1; const w64_mod *w64_mod_at(uint64_t); const w64_mod *m = w64_mod_at(ad);
    uint8_t *tb = w64_teb(); if (tb) { uint64_t hi = *(uint64_t *)(tb + 8), lo = *(uint64_t *)(tb + 16); if (ad >= lo && ad < hi) { if (q < lo) q = lo; sz = hi - q; } }
    i[0] = ad; i[1] = m ? m->base : q; ((uint32_t *)i)[4] = pr; i[3] = q + sz - ad; ((uint32_t *)i)[8] = 0x1000; ((uint32_t *)i)[9] = pr; ((uint32_t *)i)[10] = m ? 0x1000000 : 0x20000; return 48; }
