/* XInput for 32-bit programs: no controller is connected (the 64-bit route reads real ones through GameController,
   w64/game.m). Without these the import was a stub of unknown argument size, so a game that imports XInput by
   ordinal only (Battle vs Chess: XINPUT1_3 #2 and #3) stopped the first time it polled its pad. Each function answers
   as Windows does with no pad plugged in: ERROR_DEVICE_NOT_CONNECTED, and the game goes on with mouse and keyboard. */
#include "pe2.h"
#include <string.h>

#define XI_NOT_CONNECTED 1167u
#define XI32(D) \
    NATIVE_ORD(D, XInputGetState, 2, 2) { return XI_NOT_CONNECTED; } \
    NATIVE_ORD(D, XInputSetState, 3, 2) { return XI_NOT_CONNECTED; } \
    NATIVE_ORD(D, XInputGetCapabilities, 4, 3) { return XI_NOT_CONNECTED; } \
    NATIVE_ORD(D, XInputEnable, 5, 1) { return 0; } \
    NATIVE_ORD(D, XInputGetDSoundAudioDeviceGuids, 6, 3) { return XI_NOT_CONNECTED; } \
    NATIVE_ORD(D, XInputGetBatteryInformation, 7, 3) { return XI_NOT_CONNECTED; } \
    NATIVE_ORD(D, XInputGetKeystroke, 8, 3) { return XI_NOT_CONNECTED; }
XI32(xinput1_1)
XI32(xinput1_2)
XI32(xinput1_3)
XI32(xinput1_4)
XI32(xinput9_1_0)
