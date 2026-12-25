/* games/options.c alone: "options_main vars" prints the variables it set, "options_main launch" goes through the launcher */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
void daisy_launcher(void); void daisy_options(void);
void u4coeurs_start(void) { printf("start cores %s\n", getenv("U4_COEURS")); }
void u4charge_start(void) { printf("start loading\n"); }
void u4galaxy_start(void) { printf("start galaxy\n"); }
int main(int c, char **v) {
    if (getenv("OPTIONS_LAUNCH")) { daisy_launcher(); printf("game after launcher, DAISY_LAUNCHER=%s\n", getenv("DAISY_LAUNCHER") ?: "-"); return 0; }
    daisy_options(); fflush(stdout);
    static const char *n[] = {"U4_COEURS", "PE2_MAX_FPS", "U4_CHARGE", "U4_GALAXY", "W64_GPUSERIAL", "W64_MISSING", "W64_EXC", "W64_TRACE", 0};
    for (int i = 0; n[i]; i++) printf("%s=%s\n", n[i], getenv(n[i]) ?: "-"); return 0; }
