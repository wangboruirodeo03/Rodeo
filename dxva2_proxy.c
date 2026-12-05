/* dxva2 proxy for Lume Control Center.
 *
 * Lume's native brightness backend calls GetMonitorBrightness /
 * SetMonitorBrightness from dxva2.dll.  An Apple Studio Display does not speak
 * DDC/CI on Windows, so those calls always fail.  Dropping this DLL next to
 * LumeShell.exe makes Lume read/write the Studio Display through our HID
 * bridge.  The three other dxva2 functions Lume imports are forwarded to the
 * real system DLL.
 *
 * Only Win32 APIs are used (no CRT wide-string calls), so TinyCC can compile
 * it without extra headers.
 *
 * IPC with the Python bridge uses two small text files in %LOCALAPPDATA%:
 *   state.txt   - current HID brightness, written by the bridge
 *   command.txt - requested brightness, written by this DLL
 */
#define WIN32_LEAN_AND_MEAN
#include <windows.h>

typedef struct _LUME_PHYSICAL_MONITOR {
    HANDLE hPhysicalMonitor;
    WCHAR szPhysicalMonitorDescription[128];
} LUME_PHYSICAL_MONITOR, *PLUME_PHYSICAL_MONITOR;

typedef BOOL (WINAPI *CountFn)(HMONITOR, DWORD *);
typedef BOOL (WINAPI *PhysicalFn)(HMONITOR, DWORD, PLUME_PHYSICAL_MONITOR);
typedef BOOL (WINAPI *DestroyFn)(DWORD, PLUME_PHYSICAL_MONITOR);

static WCHAR g_dir[MAX_PATH];

static void wcopy(WCHAR *dst, const WCHAR *src) {
    while (*src) *dst++ = *src++;
    *dst = 0;
}

static void wcat(WCHAR *dst, const WCHAR *src) {
    while (*dst) dst++;
    wcopy(dst, src);
}

static void make_path(WCHAR *dst, const WCHAR *dir, const WCHAR *name) {
    wcopy(dst, dir);
    wcat(dst, L"\\");
    wcat(dst, name);
}

static void ensure_dir(void) {
    if (g_dir[0] != 0) return;
    if (!GetEnvironmentVariableW(L"LOCALAPPDATA", g_dir, MAX_PATH)) {
        WCHAR home[MAX_PATH];
        if (GetEnvironmentVariableW(L"USERPROFILE", home, MAX_PATH)) {
            wcopy(g_dir, home);
            wcat(g_dir, L"\\AppData\\Local");
        }
    }
    wcat(g_dir, L"\\StudioBrightnessBridge");
}

static HMODULE real_dxva2(void) {
    static HMODULE module = NULL;
    if (!module) {
        WCHAR path[MAX_PATH];
        UINT length = GetSystemDirectoryW(path, MAX_PATH - 16);
        if (length == 0 || length > MAX_PATH - 16) return NULL;
        wcat(path, L"\\dxva2.dll");
        module = LoadLibraryW(path);
    }
    return module;
}

static int read_level(int *out) {
    WCHAR path[MAX_PATH];
    char buffer[64];
    DWORD read = 0;
    HANDLE file;
    int value = 0, i = 0;
    ensure_dir();
    make_path(path, g_dir, L"state.txt");
    file = CreateFileW(path, GENERIC_READ, FILE_SHARE_READ | FILE_SHARE_WRITE,
                       NULL, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, NULL);
    if (file == INVALID_HANDLE_VALUE) return 0;
    if (!ReadFile(file, buffer, sizeof(buffer) - 1, &read, NULL) || read == 0) {
        CloseHandle(file);
        return 0;
    }
    CloseHandle(file);
    while (i < (int)read && buffer[i] >= '0' && buffer[i] <= '9') {
        value = value * 10 + (buffer[i] - '0');
        i++;
    }
    if (i == 0 || value > 100) return 0;
    *out = value;
    return 1;
}

static void write_command(int level) {
    WCHAR path[MAX_PATH];
    char buffer[16];
    int length = 0, i;
    DWORD written = 0;
    HANDLE file;
    ensure_dir();
    make_path(path, g_dir, L"command.txt");
    file = CreateFileW(path, GENERIC_WRITE, 0, NULL, CREATE_ALWAYS,
                       FILE_ATTRIBUTE_NORMAL, NULL);
    if (file == INVALID_HANDLE_VALUE) return;
    if (level >= 100) {
        buffer[0] = '1'; buffer[1] = '0'; buffer[2] = '0'; length = 3;
    } else if (level >= 10) {
        buffer[0] = (char)('0' + level / 10);
        buffer[1] = (char)('0' + level % 10);
        length = 2;
    } else {
        buffer[0] = (char)('0' + level);
        length = 1;
    }
    for (i = 0; i < length; i++)
        if (buffer[i] < '0' || buffer[i] > '9') return;
    WriteFile(file, buffer, (DWORD)length, &written, NULL);
    CloseHandle(file);
}

/* Lume maps raw DDC values to a percentage with
 *   100 * (current - minimum) / (maximum - minimum)
 * so exposing 0..100 makes the value passed to SetMonitorBrightness exactly
 * the desired percent. */
BOOL WINAPI GetMonitorBrightness(HANDLE monitor, DWORD *minimum,
                                 DWORD *current, DWORD *maximum) {
    int level = 0;
    if (!minimum || !current || !maximum) return FALSE;
    if (!read_level(&level)) return FALSE;
    *minimum = 0;
    *current = (DWORD)level;
    *maximum = 100;
    return TRUE;
}

BOOL WINAPI SetMonitorBrightness(HANDLE monitor, DWORD value) {
    if (value > 100) value = 100;
    write_command((int)value);
    return TRUE;
}

/* --- pass-through for the other dxva2 functions Lume uses ----------------- */
BOOL WINAPI GetNumberOfPhysicalMonitorsFromHMONITOR(HMONITOR monitor, DWORD *count) {
    CountFn fn = (CountFn)GetProcAddress(real_dxva2(), "GetNumberOfPhysicalMonitorsFromHMONITOR");
    return fn ? fn(monitor, count) : FALSE;
}

BOOL WINAPI GetPhysicalMonitorsFromHMONITOR(HMONITOR monitor, DWORD size,
                                            PLUME_PHYSICAL_MONITOR monitors) {
    PhysicalFn fn = (PhysicalFn)GetProcAddress(real_dxva2(), "GetPhysicalMonitorsFromHMONITOR");
    return fn ? fn(monitor, size, monitors) : FALSE;
}

BOOL WINAPI DestroyPhysicalMonitors(DWORD size, PLUME_PHYSICAL_MONITOR monitors) {
    DestroyFn fn = (DestroyFn)GetProcAddress(real_dxva2(), "DestroyPhysicalMonitors");
    return fn ? fn(size, monitors) : FALSE;
}
