/* Free disk space for the Athena preflight, as Python's shutil.disk_usage
 * reports it: the bytes available to the current user on the volume that
 * holds `path`. Returns 0 and writes `*out` on success, -1 otherwise. */
#include <stddef.h>
#include <stdint.h>
#include <string.h>

#define ATHENA_PATH_LIMIT 4096

#ifdef _WIN32
#define WIN32_LEAN_AND_MEAN
#include <windows.h>

int32_t athena_free_bytes(const uint8_t *path, size_t length, uint64_t *out) {
    wchar_t wide[ATHENA_PATH_LIMIT];
    ULARGE_INTEGER available;
    int count;
    if (path == NULL || out == NULL || length == 0 || length >= ATHENA_PATH_LIMIT) {
        return -1;
    }
    if (memchr(path, 0, length) != NULL) {
        return -1;
    }
    count = MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, (const char *)path, (int)length, wide,
                                ATHENA_PATH_LIMIT - 1);
    if (count <= 0) {
        return -1;
    }
    wide[count] = L'\0';
    if (!GetDiskFreeSpaceExW(wide, &available, NULL, NULL)) {
        return -1;
    }
    *out = (uint64_t)available.QuadPart;
    return 0;
}
#else
#include <sys/statvfs.h>

int32_t athena_free_bytes(const uint8_t *path, size_t length, uint64_t *out) {
    char terminated[ATHENA_PATH_LIMIT];
    struct statvfs volume;
    if (path == NULL || out == NULL || length == 0 || length >= ATHENA_PATH_LIMIT) {
        return -1;
    }
    if (memchr(path, 0, length) != NULL) {
        return -1;
    }
    memcpy(terminated, path, length);
    terminated[length] = '\0';
    if (statvfs(terminated, &volume) != 0) {
        return -1;
    }
    *out = (uint64_t)volume.f_bavail * (uint64_t)volume.f_frsize;
    return 0;
}
#endif
