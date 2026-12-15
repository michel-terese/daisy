/* The display modes a Direct3D 9 program is offered. Up to 1920x1080 always, whatever the Mac's screen: the picture is
   scaled to it. Larger ones only up to the screen's own pixels, since more is work nobody sees, and up to 5/3 of the
   desktop the program sees, which is in points: a game can refuse a mode much larger than its desktop. */
#include <stdint.h>
static const uint32_t D9MODES[][2] = {{640,480},{800,600},{1024,768},{1152,864},{1280,720},{1280,768},{1280,800},{1280,960},
                                      {1280,1024},{1360,768},{1440,900},{1600,900},{1600,1200},{1680,1050},{1920,1080},
                                      {1920,1200},{2560,1440},{2560,1600},{2880,1620},{2880,1800},{3840,2160}};
/* pw x ph: the screen in points; xw x xh: in pixels. Fills out[] with rows of D9MODES, returns how many */
static uint32_t d9_modes(uint32_t pw, uint32_t ph, uint32_t xw, uint32_t xh, const uint32_t *out[]) {
    uint32_t mw = pw * 5 / 3 < xw ? pw * 5 / 3 : xw, mh = ph * 5 / 3 < xh ? ph * 5 / 3 : xh, n = 0;
    for (uint32_t i = 0; i < sizeof D9MODES / sizeof *D9MODES; i++) {
        const uint32_t *m = D9MODES[i];
        if (m[0] * m[1] <= 1920 * 1080 || (m[0] <= mw && m[1] <= mh)) out[n++] = m;
    }
    return n;
}
