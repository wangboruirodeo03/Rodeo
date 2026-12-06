/* Isolation test for the dock always-on-top IAT hook inside dxva2.dll.
 *
 * Registers window classes named exactly like Lume's Dock windows, loads the
 * proxy DLL (its DllMain patches THIS exe's SetWindowPos import), then tries
 * to demote the windows with HWND_BOTTOM the same way Lume does.
 *
 * Usage: hook_test.exe <on|off>
 *   on  - dock_top.txt exists      -> demote must be blocked, dock stays topmost
 *   off - dock_top.txt removed     -> demote works, dock loses topmost
 * Exit code 0 = behavior as expected.
 */
#define WIN32_LEAN_AND_MEAN
#include <windows.h>

typedef BOOL (WINAPI *GetBrightnessFn)(HANDLE, DWORD *, DWORD *, DWORD *);

static LRESULT CALLBACK WndProc(HWND w, UINT m, WPARAM wp, LPARAM lp) {
    if (m == WM_DESTROY) PostQuitMessage(0);
    return DefWindowProcW(w, m, wp, lp);
}

static HWND make(const WCHAR *cls, const WCHAR *title) {
    WNDCLASSW wc = {0};
    wc.lpfnWndProc = WndProc;
    wc.hInstance = GetModuleHandleW(NULL);
    wc.lpszClassName = cls;
    RegisterClassW(&wc);
    return CreateWindowExW(0, cls, title, WS_POPUP,
                           100, 100, 300, 80, NULL, NULL,
                           GetModuleHandleW(NULL), NULL);
}

static BOOL is_topmost(HWND w) {
    return (GetWindowLongW(w, GWL_EXSTYLE) & WS_EX_TOPMOST) != 0;
}

static void set_flag(int on) {
    WCHAR path[MAX_PATH];
    WCHAR dir[MAX_PATH];
    HANDLE file;
    GetEnvironmentVariableW(L"LOCALAPPDATA", dir, MAX_PATH);
    lstrcpyW(path, dir);
    lstrcatW(path, L"\\StudioBrightnessBridge\\dock_top.txt");
    if (on) {
        file = CreateFileW(path, GENERIC_WRITE, 0, NULL, CREATE_ALWAYS,
                           FILE_ATTRIBUTE_NORMAL, NULL);
        if (file != INVALID_HANDLE_VALUE) {
            DWORD written;
            WriteFile(file, "1", 1, &written, NULL);
            CloseHandle(file);
        }
    } else {
        DeleteFileW(path);
    }
}

int main(int argc, char **argv) {
    int expect_topmost = argc > 1 && lstrcmpA(argv[1], "on") == 0;
    HWND dock, bar, other;
    MSG msg;

    /* Static dxva2 import forces DllMain -> IAT hook install at load time. */
    {
        HMODULE dx = LoadLibraryW(L"dxva2.dll");
        DWORD lo = 0, cur = 0, hi = 0;
        if (dx) {
            GetBrightnessFn fn =
                (GetBrightnessFn)GetProcAddress(dx, "GetMonitorBrightness");
            if (fn) fn(NULL, &lo, &cur, &hi);  /* touch the proxy */
        }
    }

    set_flag(expect_topmost);
    Sleep(2000);  /* outlive the hook's 1.5 s flag cache */

    dock = make(L"LumeNativeDesktopDock", L"test dock");
    bar = make(L"LumeNativeDesktopDockBar", L"test bar");
    other = make(L"LumeTestNormalWindow", L"test other");
    ShowWindow(dock, SW_SHOWNOACTIVATE);
    ShowWindow(bar, SW_SHOWNOACTIVATE);
    ShowWindow(other, SW_SHOWNOACTIVATE);

    /* Park everything topmost first, like the toggle does when enabling. */
    SetWindowPos(dock, HWND_TOPMOST, 0, 0, 0, 0,
                 SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE);
    SetWindowPos(bar, HWND_TOPMOST, 0, 0, 0, 0,
                 SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE);
    SetWindowPos(other, HWND_TOPMOST, 0, 0, 0, 0,
                 SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE);
    Sleep(2000);  /* let the flag cache refresh against the real state */

    /* Lume's Demote(): move the Dock back to the bottom. */
    SetWindowPos(dock, HWND_BOTTOM, 0, 0, 0, 0,
                 SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE | SWP_NOOWNERZORDER);
    SetWindowPos(bar, HWND_BOTTOM, 0, 0, 0, 0,
                 SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE | SWP_NOOWNERZORDER);
    /* Ordinary windows must still demote: control case. */
    SetWindowPos(other, HWND_BOTTOM, 0, 0, 0, 0,
                 SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE | SWP_NOOWNERZORDER);
    Sleep(300);

    /* Pump messages so any queued WM_PAINT etc. settles. */
    while (PeekMessageW(&msg, NULL, 0, 0, PM_REMOVE)) {
        TranslateMessage(&msg);
        DispatchMessageW(&msg);
    }

    {
        BOOL dock_top = is_topmost(dock);
        BOOL bar_top = is_topmost(bar);
        BOOL other_top = is_topmost(other);
        printf("expect_topmost=%d dock=%d bar=%d other=%d\n",
               expect_topmost, dock_top, bar_top, other_top);
        DestroyWindow(dock); DestroyWindow(bar); DestroyWindow(other);
        set_flag(0);
        if (dock_top != expect_topmost || bar_top != expect_topmost) return 1;
        if (other_top) return 2;  /* control demote must work */
    }
    printf("OK\n");
    return 0;
}
