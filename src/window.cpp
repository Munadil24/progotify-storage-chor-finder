// The tool's own window. Shows the report with WebView2, the web view that comes with Windows,
// so the person's browser can stay closed while its cache is cleaned.
#include <windows.h>
#include <shellapi.h>
#include <objbase.h>
#include "WebView2.h"

static const IID ID_ENV = {0x4e8a3389, 0xc9d8, 0x4bd2, {0xb6, 0xb5, 0x12, 0x4f, 0xee, 0x6c, 0xc1, 0x4d}};
static const IID ID_CTL = {0x6c4819f3, 0xc9b7, 0x4260, {0x81, 0x27, 0xc9, 0xf5, 0xbd, 0xe7, 0xf6, 0x8c}};
static const IID ID_NEW = {0xd4c185fe, 0xc81c, 0x4989, {0x97, 0xaf, 0x2d, 0x3f, 0xa7, 0xab, 0x56, 0x51}};

static HWND win;
static ICoreWebView2Controller *ctl;
static const wchar_t *address;
static HANDLE helper;
static int state;                       // 0 starting, 1 page shown, -1 failed

template <class T, const IID &ID> struct Handler : T {      // these objects live as long as the program
    ULONG STDMETHODCALLTYPE AddRef() override { return 2; }
    ULONG STDMETHODCALLTYPE Release() override { return 1; }
    HRESULT STDMETHODCALLTYPE QueryInterface(REFIID r, void **o) override {
        if (IsEqualIID(r, ID) || IsEqualIID(r, IID_IUnknown)) { *o = this; return S_OK; }
        *o = NULL; return E_NOINTERFACE;
    }
};
static int least(int a, int b) { return a < b ? a : b; }
static void fit() { RECT r; if (ctl) { GetClientRect(win, &r); ctl->put_Bounds(r); } }

static struct : Handler<ICoreWebView2NewWindowRequestedEventHandler, ID_NEW> {       // links open in the normal browser
    HRESULT STDMETHODCALLTYPE Invoke(ICoreWebView2 *, ICoreWebView2NewWindowRequestedEventArgs *a) override {
        LPWSTR u = NULL; a->put_Handled(TRUE);
        if (SUCCEEDED(a->get_Uri(&u)) && u && !wcsncmp(u, L"https://", 8) && !wcschr(u, L'"'))
            ShellExecuteW(NULL, L"open", L"explorer.exe", u, NULL, SW_SHOWNORMAL);
        CoTaskMemFree(u); return S_OK;
    }
} onlink;
static struct : Handler<ICoreWebView2CreateCoreWebView2ControllerCompletedHandler, ID_CTL> {
    HRESULT STDMETHODCALLTYPE Invoke(HRESULT hr, ICoreWebView2Controller *c) override {
        ICoreWebView2 *v = NULL; ICoreWebView2Settings *s = NULL; EventRegistrationToken t;
        if (FAILED(hr) || !c) { state = -1; return S_OK; }
        ctl = c; c->AddRef(); fit();
        if (FAILED(c->get_CoreWebView2(&v)) || !v) { state = -1; return S_OK; }
        if (SUCCEEDED(v->get_Settings(&s)) && s) { s->put_AreDevToolsEnabled(FALSE); s->put_IsStatusBarEnabled(FALSE); s->Release(); }
        v->add_NewWindowRequested(&onlink, &t);
        state = SUCCEEDED(v->Navigate(address)) ? 1 : -1;
        c->MoveFocus(COREWEBVIEW2_MOVE_FOCUS_REASON_PROGRAMMATIC);
        return S_OK;
    }
} onctl;
static struct : Handler<ICoreWebView2CreateCoreWebView2EnvironmentCompletedHandler, ID_ENV> {
    HRESULT STDMETHODCALLTYPE Invoke(HRESULT hr, ICoreWebView2Environment *e) override {
        if (FAILED(hr) || !e || FAILED(e->CreateCoreWebView2Controller(win, &onctl))) state = -1;
        return S_OK;
    }
} onenv;

static LRESULT CALLBACK proc(HWND h, UINT m, WPARAM w, LPARAM l) {
    switch (m) {
    case WM_SIZE: fit(); return 0;
    case WM_SETFOCUS: if (ctl) ctl->MoveFocus(COREWEBVIEW2_MOVE_FOCUS_REASON_PROGRAMMATIC); return 0;
    case WM_GETMINMAXINFO: ((MINMAXINFO *)l)->ptMinTrackSize = {420, 480}; return 0;
    case WM_TIMER: if (WaitForSingleObject(helper, 0) == WAIT_OBJECT_0) DestroyWindow(h); return 0;
    case WM_DPICHANGED: { RECT *r = (RECT *)l; SetWindowPos(h, NULL, r->left, r->top, r->right - r->left, r->bottom - r->top, SWP_NOZORDER | SWP_NOACTIVATE); return 0; }
    case WM_DESTROY: if (ctl) { ctl->Close(); ctl->Release(); ctl = NULL; } PostQuitMessage(0); return 0;
    }
    return DefWindowProcW(h, m, w, l);
}

static int show(HMODULE lib, const wchar_t *url, const wchar_t *data, HANDLE process, void (*ready)(void)) {
    typedef HRESULT(STDAPICALLTYPE * Create)(PCWSTR, PCWSTR, ICoreWebView2EnvironmentOptions *, ICoreWebView2CreateCoreWebView2EnvironmentCompletedHandler *);
    typedef HRESULT(STDAPICALLTYPE * Version)(PCWSTR, LPWSTR *);
    LPWSTR ver = NULL; MSG m; WNDCLASSEXW c = {sizeof c};
    Create create = (Create)(void *)GetProcAddress(lib, "CreateCoreWebView2EnvironmentWithOptions");
    Version version = (Version)(void *)GetProcAddress(lib, "GetAvailableCoreWebView2BrowserVersionString");
    if (!create || !version || FAILED(version(NULL, &ver)) || !ver) return 0;
    CoTaskMemFree(ver);
    HINSTANCE me = GetModuleHandleW(NULL); address = url; helper = process;
    c.lpfnWndProc = proc; c.hInstance = me; c.lpszClassName = L"ProgotifyStorageChorFinder"; c.hCursor = LoadCursorW(NULL, (LPCWSTR)IDC_ARROW);
    c.hbrBackground = CreateSolidBrush(RGB(8, 11, 7));
    c.hIcon = (HICON)LoadImageW(me, MAKEINTRESOURCEW(1), IMAGE_ICON, GetSystemMetrics(SM_CXICON), GetSystemMetrics(SM_CYICON), 0);
    c.hIconSm = (HICON)LoadImageW(me, MAKEINTRESOURCEW(1), IMAGE_ICON, GetSystemMetrics(SM_CXSMICON), GetSystemMetrics(SM_CYSMICON), 0);
    RegisterClassExW(&c);
    HDC dc = GetDC(NULL); int dpi = GetDeviceCaps(dc, LOGPIXELSX); ReleaseDC(NULL, dc);
    RECT a; SystemParametersInfoW(SPI_GETWORKAREA, 0, &a, 0);
    int W = least(MulDiv(1360, dpi, 96), (a.right - a.left) * 94 / 100), H = least(MulDiv(900, dpi, 96), (a.bottom - a.top) * 94 / 100);
    win = CreateWindowExW(0, c.lpszClassName, L"Progotify \x09b8\x09cd\x099f\x09cb\x09b0\x09c7\x099c \x099a\x09cb\x09b0 Finder", WS_OVERLAPPEDWINDOW,
                          a.left + (a.right - a.left - W) / 2, a.top + (a.bottom - a.top - H) / 2, W, H, NULL, NULL, me, NULL);
    if (!win) return 0;
    typedef HRESULT(WINAPI * Dark)(HWND, DWORD, LPCVOID, DWORD); BOOL on = TRUE;
    HMODULE dwm = LoadLibraryExW(L"dwmapi.dll", NULL, LOAD_LIBRARY_SEARCH_SYSTEM32);
    if (dwm) { Dark d = (Dark)(void *)GetProcAddress(dwm, "DwmSetWindowAttribute"); if (d) d(win, 20, &on, sizeof on); }
    SetEnvironmentVariableW(L"WEBVIEW2_DEFAULT_BACKGROUND_COLOR", L"FF080B07");
    ShowWindow(win, SW_SHOW); SetForegroundWindow(win); UpdateWindow(win);
    if (FAILED(create(NULL, data, NULL, &onenv))) state = -1;
    SetTimer(win, 1, 1000, NULL);
    ULONGLONG t0 = GetTickCount64(); bool told = false;
    while (state >= 0) {
        if (state == 0 && GetTickCount64() - t0 > 30000) { state = -1; break; }
        if (state == 1 && !told) { told = true; ready(); }
        BOOL g = GetMessageW(&m, NULL, 0, 0);
        if (g <= 0) return 1;
        TranslateMessage(&m); DispatchMessageW(&m);
    }
    DestroyWindow(win);
    while (PeekMessageW(&m, NULL, 0, 0, PM_REMOVE)) ;
    return 0;
}

// Returns 0 if WebView2 cannot be used here. Otherwise returns 1 after the person closes the window.
extern "C" int show_window(const wchar_t *url, const wchar_t *dll, const wchar_t *data, HANDLE process, void (*ready)(void)) {
    HMODULE lib = LoadLibraryExW(dll, NULL, LOAD_LIBRARY_SEARCH_DLL_LOAD_DIR | LOAD_LIBRARY_SEARCH_SYSTEM32);
    if (!lib) return 0;
    int r = 0;
    if (SUCCEEDED(CoInitializeEx(NULL, COINIT_APARTMENTTHREADED))) { r = show(lib, url, data, process, ready); CoUninitialize(); }
    FreeLibrary(lib);                   // otherwise the file stays in use and the temporary folder cannot be removed
    return r;
}
