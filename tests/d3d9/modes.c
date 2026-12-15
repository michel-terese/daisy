/* The display modes Direct3D 9 offers on several screens.
   cc -o /tmp/d9modes tests/d3d9/modes.c && /tmp/d9modes   -> "modes: 0 failed" */
#include "../../runtime/d3d9_modes.h"
#include <stdio.h>
static int bad;
static void is(const char *screen, uint32_t pw, uint32_t ph, uint32_t xw, uint32_t xh, uint32_t count, uint32_t w, uint32_t h) {
    const uint32_t *l[sizeof D9MODES / sizeof *D9MODES]; uint32_t n = d9_modes(pw, ph, xw, xh, l);
    int ok = n == count && l[n - 1][0] == w && l[n - 1][1] == h;
    for (uint32_t i = 15; i < n; i++) if (l[i][0] > xw || l[i][1] > xh || l[i][0] * 3 > pw * 5 || l[i][1] * 3 > ph * 5) ok = 0;
    printf("%s %s: %u modes, last %ux%u\n", ok ? "ok  " : "FAIL", screen, n, l[n - 1][0], l[n - 1][1]); bad += !ok;
}
int main(void) {
    is("6K at 2880x1620", 2880, 1620, 5760, 3240, 21, 3840, 2160);
    is("5K at 2560x1440", 2560, 1440, 5120, 2880, 21, 3840, 2160);
    is("4K at 1920x1080", 1920, 1080, 3840, 2160, 20, 2880, 1800);
    is("laptop at 1728x1117", 1728, 1117, 3456, 2234, 20, 2880, 1800);
    is("2560x1440, one pixel a point", 2560, 1440, 2560, 1440, 17, 2560, 1440);
    is("1920x1080, one pixel a point", 1920, 1080, 1920, 1080, 15, 1920, 1080);
    is("smaller than 1920x1080", 1280, 800, 1280, 800, 15, 1920, 1080);
    printf("modes: %d failed\n", bad); return bad != 0;
}
