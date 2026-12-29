/* C:\daisy in two layers (overlay.c): the pe2_ calls take the Mac path below W64_ROOT that w64_hpath_n gives, and with
   no layer in the app they are the plain calls they are named after */
#pragma once
#include <sys/stat.h>
extern const char *pe2_base;                                                             /* the app's own files, or 0 */
void w64_drive_init(void); int w64_drive(char *o, int n, int how), w64_in_base(const char *);
int w64_hpath_w(const char *w, char *o, int n), w64_hpath_n(const char *w, char *o, int n);   /* k32.c: to write or create; the name alone */
int pe2_visible(const char *, struct stat *), pe2_unlink(const char *), pe2_rmdir(const char *), pe2_rename(const char *, const char *);
int pe2_listdir(const char *, char ***); void pe2_listdir_free(char **, int);
