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
 *   state.txt     - current HID brightness, written by the bridge
 *   command.txt   - requested brightness, written by this DLL
 *   dock_top.txt  - presence = keep the Dock above every window (set by the
 *                   LumeDockTop tray toggle)
 *
 * Dock always-on-top: Lume actively demotes its Dock windows
 * (LumeNativeDesktopDock / LumeNativeDesktopDockBar) back under the lowest
 * application, AND its window procedure rewrites WM_WINDOWPOSCHANGING
 * (desktop_level::Changing) so even external SetWindowPos(HWND_TOPMOST) calls
 * are silently re-anchored below applications.  SetWindowPos IAT patching
 * alone therefore cannot keep the Dock up.  While dock_top.txt exists, this
 * DLL additionally SUBCLASSES the dock windows inside Lume: the subclass
 * proc handles WM_WINDOWPOSCHANGING first and forces HWND_TOPMOST (bypassing
 * Changing entirely), and a watcher thread re-raises any dock window that
 * lost its topmost style.  Removing dock_top.txt restores the original
 * window procedures and normal Lume behavior.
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
static void ensure_dock_hook(void);  /* defined near the bottom */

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
    ensure_dock_hook();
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

/* --- dock always-on-top: SetWindowPos import hook ------------------------- */

typedef BOOL (WINAPI *SetWindowPosFn)(HWND, HWND, int, int, int, int, UINT);

static SetWindowPosFn g_realSetWindowPos = NULL;
static int g_hookDone = 0;
static DWORD g_topCheckTick = 0;
static int g_topEnabled = 0;

static int str_ieq(const char *a, const char *b) {
    while (*a && *b) {
        char ca = *a >= 'A' && *a <= 'Z' ? *a + 32 : *a;
        char cb = *b >= 'A' && *b <= 'Z' ? *b + 32 : *b;
        if (ca != cb) return 0;
        a++; b++;
    }
    return *a == 0 && *b == 0;
}

static int dock_top_enabled(void) {
    DWORD now = GetTickCount();
    if (g_topCheckTick && now - g_topCheckTick < 1500) return g_topEnabled;
    g_topCheckTick = now ? now : 1;
    {
        WCHAR path[MAX_PATH];
        ensure_dir();
        make_path(path, g_dir, L"dock_top.txt");
        g_topEnabled = GetFileAttributesW(path) != INVALID_FILE_ATTRIBUTES;
    }
    return g_topEnabled;
}

static int g_hookCalls = 0;
static int g_keptCalls = 0;
static void diag(const char *message, int value);

static BOOL WINAPI Hooked_SetWindowPos(HWND window, HWND after, int x, int y,
                                       int cx, int cy, UINT flags) {
    g_hookCalls++;
    if ((g_hookCalls & 0x3FF) == 1) diag("hook-calls", g_hookCalls);
    if (g_realSetWindowPos && dock_top_enabled() && after != HWND_TOPMOST && window) {
        WCHAR cls[64];
        if (GetClassNameW(window, cls, 64) &&
            (lstrcmpW(cls, L"LumeNativeDesktopDock") == 0 ||
             lstrcmpW(cls, L"LumeNativeDesktopDockBar") == 0)) {
            flags |= SWP_NOZORDER;  /* keep the Dock where the toggle put it */
            g_keptCalls++;
            if ((g_keptCalls & 0x3FF) == 1) diag("dock-kept", g_keptCalls);
        }
    }
    return g_realSetWindowPos(window, after, x, y, cx, cy, flags);
}

typedef BOOL (WINAPI *EnumModulesFn)(HANDLE, HMODULE *, DWORD, DWORD *);

static void diag(const char *message, int value) {
    WCHAR path[MAX_PATH];
    char buffer[256];
    int i = 0, length = 0;
    DWORD written = 0;
    HANDLE file;
    ensure_dir();
    make_path(path, g_dir, L"dxva2_hook.log");
    file = CreateFileW(path, FILE_APPEND_DATA, FILE_SHARE_READ, NULL,
                       OPEN_ALWAYS, FILE_ATTRIBUTE_NORMAL, NULL);
    if (file == INVALID_HANDLE_VALUE) return;
    while (message[i] && length < 200) { buffer[length++] = message[i++]; }
    buffer[length++] = ' ';
    if (value < 0) { buffer[length++] = '-'; value = -value; }
    if (value >= 100) buffer[length++] = (char)('0' + value / 100);
    if (value >= 10) buffer[length++] = (char)('0' + (value / 10) % 10);
    buffer[length++] = (char)('0' + value % 10);
    buffer[length++] = '\n';
    WriteFile(file, buffer, (DWORD)length, &written, NULL);
    CloseHandle(file);
}

/* Patch every SetWindowPos entry in ONE module's import table. */
static int patch_module(BYTE *base, BYTE *target) {
    IMAGE_DOS_HEADER *dos = (IMAGE_DOS_HEADER *)base;
    IMAGE_NT_HEADERS *nt;
    IMAGE_IMPORT_DESCRIPTOR *desc;
    DWORD protect = 0;
    int patched = 0;
    if (!base || dos->e_magic != IMAGE_DOS_SIGNATURE) return 0;
    nt = (IMAGE_NT_HEADERS *)(base + dos->e_lfanew);
    if (nt->Signature != IMAGE_NT_SIGNATURE) return 0;
    if (nt->OptionalHeader.DataDirectory[IMAGE_DIRECTORY_ENTRY_IMPORT].VirtualAddress == 0)
        return 0;
    desc = (IMAGE_IMPORT_DESCRIPTOR *)(base +
        nt->OptionalHeader.DataDirectory[IMAGE_DIRECTORY_ENTRY_IMPORT].VirtualAddress);
    for (; desc->Name; desc++) {
        IMAGE_THUNK_DATA *thunk;
        const char *name = (const char *)(base + desc->Name);
        if (!str_ieq(name, "user32.dll") && !str_ieq(name, "user32")) continue;
        thunk = (IMAGE_THUNK_DATA *)(base + desc->FirstThunk);
        for (; thunk->u1.Function; thunk++) {
            FARPROC *slot;
            if ((BYTE *)thunk->u1.Function != target) continue;
            slot = (FARPROC *)&thunk->u1.Function;
            if (!VirtualProtect(slot, sizeof(FARPROC), PAGE_READWRITE, &protect)) continue;
            *slot = (FARPROC)Hooked_SetWindowPos;
            VirtualProtect(slot, sizeof(FARPROC), protect, &protect);
            FlushInstructionCache(GetCurrentProcess(), slot, sizeof(FARPROC));
            patched++;
        }
    }
    return patched;
}

/* Patch SetWindowPos in the IAT of EVERY loaded module.  The Dock layer may
 * live in LumeShell.exe or in one of its helper DLLs, each with its own IAT.
 * K32EnumProcessModules is a plain kernel32 query, safe under DllMain. */
static int install_dock_hook(void) {
    HMODULE modules[256];
    DWORD needed = 0;
    HMODULE kernel = GetModuleHandleW(L"kernel32.dll");
    EnumModulesFn enum_modules = NULL;
    BYTE *target;
    int i, count, patched = 0;

    if (g_hookDone) return 1;
    {
        HMODULE user32 = GetModuleHandleW(L"user32.dll");
        if (!user32) { diag("no-user32", 0); return 0; }
        target = (BYTE *)GetProcAddress(user32, "SetWindowPos");
        if (!target) { diag("no-target", 0); return 0; }
        g_realSetWindowPos = (SetWindowPosFn)target;
    }
    if (kernel)
        enum_modules = (EnumModulesFn)GetProcAddress(kernel, "K32EnumProcessModules");
    if (!enum_modules) {
        HMODULE psapi = GetModuleHandleW(L"psapi.dll");
        if (psapi) enum_modules = (EnumModulesFn)GetProcAddress(psapi, "EnumProcessModules");
    }
    /* Always patch the main EXE even if module enumeration is unavailable. */
    patched += patch_module((BYTE *)GetModuleHandleW(NULL), target);
    if (enum_modules &&
        enum_modules(GetCurrentProcess(), modules, sizeof(modules), &needed)) {
        count = (int)(needed / sizeof(HMODULE));
        if (count > 256) count = 256;
        for (i = 0; i < count; i++)
            patched += patch_module((BYTE *)modules[i], target);
    }
    diag("patched-total", patched);
    g_hookDone = patched != 0;
    return g_hookDone;
}

static void ensure_dock_hook(void) {
    if (!g_hookDone) install_dock_hook();
}

/* --- dock always-on-top: in-process subclass of the dock windows ---------- */
/* desktop_level::Changing (WM_WINDOWPOSCHANGING handler inside Lume) rewrites
 * every z-order change for the dock windows, defeating external TOPMOST calls.
 * The only reliable counter is to subclass the windows INSIDE Lume. */

static HINSTANCE g_self = NULL;
static HANDLE g_watcher = NULL;
static HHOOK g_msgHook = NULL;
static int g_subPending = 0;

typedef struct { HWND hwnd; WNDPROC orig; } SubRec;
static SubRec g_sub[16];
static int g_subCount = 0;

/* TinyCC's user32 import lib lacks *LongPtrW; resolve at runtime. */
typedef LONG_PTR (WINAPI *SetWLPFn)(HWND, int, LONG_PTR);
typedef LONG_PTR (WINAPI *GetWLPFn)(HWND, int);
static SetWLPFn fn_set_wlp = NULL;
static GetWLPFn fn_get_wlp = NULL;

static void resolve_longptr(void) {
    HMODULE u = GetModuleHandleW(L"user32.dll");
    if (!u) return;
    fn_set_wlp = (SetWLPFn)GetProcAddress(u, "SetWindowLongPtrW");
    fn_get_wlp = (GetWLPFn)GetProcAddress(u, "GetWindowLongPtrW");
}

static int is_dock_class(HWND h) {
    WCHAR cls[64];
    if (!GetClassNameW(h, cls, 64)) return 0;
    return lstrcmpW(cls, L"LumeNativeDesktopDock") == 0 ||
           lstrcmpW(cls, L"LumeNativeDesktopDockBar") == 0;
}

static int already_subclassed(HWND h) {
    int i;
    for (i = 0; i < g_subCount; i++)
        if (g_sub[i].hwnd == h) return 1;
    return 0;
}

/* Runs on the dock window's own thread (via WH_GETMESSAGE hook). */
static LRESULT CALLBACK DockSubProc(HWND hwnd, UINT message,
                                    WPARAM wparam, LPARAM lparam) {
    int i;
    WNDPROC orig = NULL;
    for (i = 0; i < g_subCount; i++)
        if (g_sub[i].hwnd == hwnd) { orig = g_sub[i].orig; break; }
    if (message == WM_NCDESTROY && i < g_subCount) {
        g_sub[i] = g_sub[g_subCount - 1];
        g_subCount--;
    }
    if (message == WM_WINDOWPOSCHANGING && dock_top_enabled()) {
        WINDOWPOS *wp = (WINDOWPOS *)lparam;
        if (wp && !(wp->flags & SWP_NOZORDER)) {
            /* Bypass desktop_level::Changing: force the topmost band. */
            wp->hwndInsertAfter = HWND_TOPMOST;
            return DefWindowProcW(hwnd, message, wparam, lparam);
        }
    }
    return orig ? CallWindowProcW(orig, hwnd, message, wparam, lparam)
                : DefWindowProcW(hwnd, message, wparam, lparam);
}

typedef struct { int n; HWND list[16]; } DockList;

static BOOL CALLBACK CollectDock(HWND h, LPARAM lp) {
    DockList *dl = (DockList *)lp;
    int i;
    if (!is_dock_class(h)) return TRUE;
    for (i = 0; i < g_subCount; i++)
        if (g_sub[i].hwnd == h) return TRUE;  /* already ours */
    if (dl->n < 16) dl->list[dl->n++] = h;
    return TRUE;
}

/* Called from the dock thread only (message hook / DockSubProc thread). */
static void subclass_dock_windows(void) {
    DockList dl;
    int i;
    dl.n = 0;
    EnumWindows(CollectDock, (LPARAM)&dl);
    for (i = 0; i < dl.n && g_subCount < 16; i++) {
        LONG_PTR prev = fn_set_wlp(dl.list[i], GWLP_WNDPROC,
                                   (LONG_PTR)DockSubProc);
        if (prev) {
            g_sub[g_subCount].hwnd = dl.list[i];
            g_sub[g_subCount].orig = (WNDPROC)prev;
            g_subCount++;
            diag("subclass", (int)(LONG_PTR)dl.list[i]);
        }
    }
    diag("subclass-count", g_subCount);
}

static LRESULT CALLBACK SubclassInstallHook(int code, WPARAM wparam, LPARAM lparam) {
    if (code >= 0 && g_subPending) {
        g_subPending = 0;
        subclass_dock_windows();
        if (g_msgHook) {
            HHOOK hook = g_msgHook;
            g_msgHook = NULL;
            UnhookWindowsHookEx(hook);
        }
    }
    return CallNextHookEx(NULL, code, wparam, lparam);
}

/* Watcher: find dock windows, get them subclassed on their own thread, and
 * re-raise any dock window that lost its topmost style while the flag is on. */
static DWORD WINAPI DockWatcher(LPVOID arg) {
    (void)arg;
    Sleep(2000);  /* let the loader finish if we were created in DllMain */
    for (;;) {
        DockList dl;
        int i;
        dl.n = 0;
        EnumWindows(CollectDock, (LPARAM)&dl);
        if (dl.n > 0) {
            int pending = 0;
            for (i = 0; i < dl.n; i++)
                if (!already_subclassed(dl.list[i])) { pending = 1; break; }
            if (pending && !g_msgHook && !g_subPending) {
                DWORD tid = GetWindowThreadProcessId(dl.list[0], NULL);
                g_subPending = 1;
                g_msgHook = SetWindowsHookExW(WH_GETMESSAGE, SubclassInstallHook,
                                              g_self, tid);
                if (!g_msgHook) g_subPending = 0;
            }
            if (dock_top_enabled()) {
                for (i = 0; i < dl.n; i++) {
                    if (GetWindowLongW(dl.list[i], GWL_EXSTYLE) & WS_EX_TOPMOST)
                        continue;
                    SetWindowPos(dl.list[i], HWND_TOPMOST, 0, 0, 0, 0,
                                 SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE |
                                 SWP_NOOWNERZORDER);
                    diag("watcher-raise", (int)(LONG_PTR)dl.list[i]);
                }
            }
        }
        Sleep(1000);
    }
    return 0;
}

BOOL WINAPI DllMain(HINSTANCE instance, DWORD reason, LPVOID reserved) {
    (void)reserved;
    if (reason == DLL_PROCESS_ATTACH) {
        g_self = instance;
        DisableThreadLibraryCalls(instance);
        resolve_longptr();
        install_dock_hook();
        /* Watcher sleeps 2s first, so creating it here is loader-lock safe. */
        if (!g_watcher) g_watcher = CreateThread(NULL, 0, DockWatcher, NULL, 0, NULL);
    }
    return TRUE;
}
