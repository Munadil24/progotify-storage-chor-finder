// The tool's own window. Shows the report with WebView2, the web view that comes with Windows,
// so the person's browser can stay closed while its cache is cleaned. Closing it leaves an icon in the tray,
// which opens a small window, the widget, for cleaning without the report.
#include <windows.h>
#include <shellapi.h>
#include <objbase.h>
#include "WebView2.h"

static const IID ID_ENV = {0x4e8a3389, 0xc9d8, 0x4bd2, {0xb6, 0xb5, 0x12, 0x4f, 0xee, 0x6c, 0xc1, 0x4d}};
static const IID ID_CTL = {0x6c4819f3, 0xc9b7, 0x4260, {0x81, 0x27, 0xc9, 0xf5, 0xbd, 0xe7, 0xf6, 0x8c}};
static const IID ID_NEW = {0xd4c185fe, 0xc81c, 0x4989, {0x97, 0xaf, 0x2d, 0x3f, 0xa7, 0xab, 0x56, 0x51}};

static const IID ID_MSG = {0x57213f19, 0x00e6, 0x49fa, {0x8e, 0x07, 0x89, 0x8e, 0xa0, 0x1e, 0xcb, 0xd2}};

enum { TRAY = WM_APP + 1, OPEN, QUIT };         // OPEN also comes from a second copy that was started, see launcher.c
static HWND win, pop;                           // the report and the widget
static ICoreWebView2Environment *web;
static ICoreWebView2Controller *ctl, *popctl;
static NOTIFYICONDATAW tray = {sizeof tray};
static UINT restarted;                          // Explorer started again and has forgotten our icon
static ULONGLONG hidden;                        // when the widget was last hidden
static int dpi = 96;
static bool leaving, popstarts;                 // closed while WebView2 was still starting; the widget's page is starting
static ULONGLONG asked;                         // when it was closed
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
static void look(HWND h, DWORD what, DWORD value) {          // how Windows draws the frame; older versions ignore it
    typedef HRESULT(WINAPI * Set)(HWND, DWORD, LPCVOID, DWORD); HMODULE dwm = LoadLibraryExW(L"dwmapi.dll", NULL, LOAD_LIBRARY_SEARCH_SYSTEM32);
    if (dwm) { Set d = (Set)(void *)GetProcAddress(dwm, "DwmSetWindowAttribute"); if (d) d(h, what, &value, sizeof value); }
}
static void fit(HWND h, ICoreWebView2Controller *c) { RECT r; if (c) { GetClientRect(h, &r); c->put_Bounds(r); } }
static void run(ICoreWebView2Controller *c, const wchar_t *js) { ICoreWebView2 *v = NULL; if (c && SUCCEEDED(c->get_CoreWebView2(&v)) && v) { v->ExecuteScript(js, NULL); v->Release(); } }
static void report() {
    if (ctl) ctl->put_IsVisible(TRUE);
    ShowWindow(win, IsIconic(win) ? SW_RESTORE : SW_SHOW); SetForegroundWindow(win);
    run(ctl, L"sync()");                        // the widget may have cleaned meanwhile
}
static void hide() { if (pop && IsWindowVisible(pop)) { hidden = GetTickCount64(); ShowWindow(pop, SW_HIDE); if (popctl) popctl->put_IsVisible(FALSE); } }

static struct : Handler<ICoreWebView2NewWindowRequestedEventHandler, ID_NEW> {       // links open in the normal browser
    HRESULT STDMETHODCALLTYPE Invoke(ICoreWebView2 *, ICoreWebView2NewWindowRequestedEventArgs *a) override {
        LPWSTR u = NULL; a->put_Handled(TRUE);
        if (SUCCEEDED(a->get_Uri(&u)) && u && !wcsncmp(u, L"https://", 8) && !wcschr(u, L'"'))
            ShellExecuteW(NULL, L"open", L"explorer.exe", u, NULL, SW_SHOWNORMAL);
        CoTaskMemFree(u); return S_OK;
    }
} onlink;
static struct : Handler<ICoreWebView2WebMessageReceivedEventHandler, ID_MSG> {              // the buttons of the widget
    HRESULT STDMETHODCALLTYPE Invoke(ICoreWebView2 *, ICoreWebView2WebMessageReceivedEventArgs *a) override {
        LPWSTR s = NULL; if (FAILED(a->TryGetWebMessageAsString(&s)) || !s) return S_OK;
        if (!wcscmp(s, L"quit")) PostMessageW(win, QUIT, 0, 0);
        else if (!wcscmp(s, L"window") || !wcscmp(s, L"window/dev")) { hide(); report(); if (s[6]) run(ctl, L"!scan&&!$('dlg').open&&devs(),0"); }
        CoTaskMemFree(s); return S_OK;
    }
} onmessage;
static struct : Handler<ICoreWebView2CreateCoreWebView2ControllerCompletedHandler, ID_CTL> {
    HRESULT STDMETHODCALLTYPE Invoke(HRESULT hr, ICoreWebView2Controller *c) override {
        ICoreWebView2 *v = NULL; ICoreWebView2Settings *s = NULL; EventRegistrationToken t; wchar_t u[400];
        popstarts = false;
        if (!pop) { if (c) c->Close(); return S_OK; }
        if (FAILED(hr) || !c || FAILED(c->get_CoreWebView2(&v)) || !v) { DestroyWindow(pop); pop = NULL; return S_OK; }
        popctl = c; c->AddRef(); fit(pop, c);
        if (SUCCEEDED(v->get_Settings(&s)) && s) { s->put_AreDevToolsEnabled(FALSE); s->put_AreDefaultContextMenusEnabled(FALSE); s->put_IsStatusBarEnabled(FALSE); s->Release(); }
        v->add_WebMessageReceived(&onmessage, &t); v->add_NewWindowRequested(&onlink, &t);
        lstrcpynW(u, address, 380); lstrcatW(u, L"widget"); v->Navigate(u); v->Release();
        c->put_IsVisible(IsWindowVisible(pop)); c->MoveFocus(COREWEBVIEW2_MOVE_FOCUS_REASON_PROGRAMMATIC);
        return S_OK;
    }
} onpop;
static struct : Handler<ICoreWebView2CreateCoreWebView2ControllerCompletedHandler, ID_CTL> {
    HRESULT STDMETHODCALLTYPE Invoke(HRESULT hr, ICoreWebView2Controller *c) override {
        ICoreWebView2 *v = NULL; ICoreWebView2Settings *s = NULL; EventRegistrationToken t;
        if (FAILED(hr) || !c) { state = -1; return S_OK; }
        ctl = c; c->AddRef(); fit(win, c);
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
        if (FAILED(hr) || !e || FAILED(e->CreateCoreWebView2Controller(win, &onctl))) { state = -1; return S_OK; }
        web = e; e->AddRef();
        return S_OK;
    }
} onenv;

static LRESULT CALLBACK popproc(HWND h, UINT m, WPARAM w, LPARAM l) {
    switch (m) {
    case WM_SIZE: fit(h, popctl); return 0;
    case WM_ACTIVATE: if (LOWORD(w) == WA_INACTIVE) hide(); return 0;           // a click anywhere else
    case WM_SETFOCUS: if (popctl) popctl->MoveFocus(COREWEBVIEW2_MOVE_FOCUS_REASON_PROGRAMMATIC); return 0;
    case WM_CLOSE: hide(); return 0;
    case WM_DESTROY: if (popctl) { popctl->Close(); popctl->Release(); popctl = NULL; } return 0;
    }
    return DefWindowProcW(h, m, w, l);
}
static void widget() {
    if (leaving) return;
    if (pop && IsWindowVisible(pop)) { hide(); return; }
    if (GetTickCount64() - hidden < 400) return;                                // this very click on the icon has just hidden it
    RECT a; POINT p; SystemParametersInfoW(SPI_GETWORKAREA, 0, &a, 0); GetCursorPos(&p);
    int W = MulDiv(340, dpi, 96), H = least(MulDiv(650, dpi, 96), a.bottom - a.top), gap = MulDiv(10, dpi, 96);
    int x = least(p.x - W / 2, a.right - W - gap), y = p.y < (a.top + a.bottom) / 2 ? a.top + gap : a.bottom - H - gap;       // the taskbar may be at the top
    if (x < a.left + gap) x = a.left + gap;
    if (!pop) {
        pop = CreateWindowExW(WS_EX_TOOLWINDOW | WS_EX_TOPMOST, L"ProgotifyStorageChorWidget", tray.szTip, WS_POPUP, x, y, W, H, NULL, NULL, GetModuleHandleW(NULL), NULL);
        if (!pop) return;
        look(pop, 33, 2);                       // round corners
        if (FAILED(web->CreateCoreWebView2Controller(pop, &onpop))) { DestroyWindow(pop); pop = NULL; return; }
        popstarts = true;
    } else { SetWindowPos(pop, HWND_TOPMOST, x, y, W, H, SWP_NOACTIVATE); if (popctl) popctl->put_IsVisible(TRUE); run(popctl, L"show()"); }
    ShowWindow(pop, SW_SHOW); SetForegroundWindow(pop);
}
static void menu() {
    POINT p; HMENU m = CreatePopupMenu(); GetCursorPos(&p); if (!m) return;
    AppendMenuW(m, MF_STRING, OPEN, L"পুরো রিপোর্ট"); AppendMenuW(m, MF_STRING, QUIT, L"বন্ধ করুন");
    SetForegroundWindow(win); int c = TrackPopupMenu(m, TPM_RETURNCMD | TPM_RIGHTBUTTON, p.x, p.y, 0, win, NULL); DestroyMenu(m);
    if (c) PostMessageW(win, c, 0, 0);
}

// WebView2 must not lose its window while it is still starting: the tool would hang. Until then the window only hides.
static void leave(HWND h) {
    if (state && !popstarts) { DestroyWindow(h); return; }
    if (!leaving) { leaving = true; asked = GetTickCount64(); }
    hide(); ShowWindow(h, SW_HIDE);
}
static LRESULT CALLBACK proc(HWND h, UINT m, WPARAM w, LPARAM l) {
    if (restarted && m == restarted) { if (tray.hWnd) { tray.uFlags &= ~NIF_INFO; Shell_NotifyIconW(NIM_ADD, &tray); } return 0; }
    switch (m) {
    case WM_SIZE: fit(h, ctl); return 0;
    case TRAY: if (l == WM_LBUTTONUP) widget(); else if (l == WM_RBUTTONUP) menu(); else if (l == NIN_BALLOONUSERCLICK) widget(); return 0;
    case OPEN: if (leaving) return 0; report(); return 77;
    case QUIT: leave(h); return 0;
    case WM_CLOSE:                                                              // stays in the tray, and says so the first time
        if (!tray.hWnd) { leave(h); return 0; }
        ShowWindow(h, SW_HIDE); if (ctl) ctl->put_IsVisible(FALSE);
        if (!tray.szInfo[0]) { tray.uFlags |= NIF_INFO; tray.dwInfoFlags = NIIF_INFO; lstrcpynW(tray.szInfoTitle, tray.szTip, 64); lstrcpynW(tray.szInfo, L"টুলটা এখানে চালু আছে। আইকনে চাপলে ক্যাশ খালি করা যাবে, পুরো বন্ধ করতে ডান বাটনে চাপুন।", 256); Shell_NotifyIconW(NIM_MODIFY, &tray); }
        return 0;
    case WM_SETFOCUS: if (ctl) ctl->MoveFocus(COREWEBVIEW2_MOVE_FOCUS_REASON_PROGRAMMATIC); return 0;
    case WM_GETMINMAXINFO: ((MINMAXINFO *)l)->ptMinTrackSize = {420, 480}; return 0;
    case WM_TIMER: if (WaitForSingleObject(helper, 0) == WAIT_OBJECT_0) leave(h); return 0;
    case WM_DPICHANGED: { RECT *r = (RECT *)l; SetWindowPos(h, NULL, r->left, r->top, r->right - r->left, r->bottom - r->top, SWP_NOZORDER | SWP_NOACTIVATE); return 0; }
    case WM_DESTROY: if (tray.hWnd) { Shell_NotifyIconW(NIM_DELETE, &tray); tray.hWnd = NULL; } if (pop) { DestroyWindow(pop); pop = NULL; } if (web) { web->Release(); web = NULL; } if (ctl) { ctl->Close(); ctl->Release(); ctl = NULL; } PostQuitMessage(0); return 0;
    }
    return DefWindowProcW(h, m, w, l);
}

static void addTray(HWND h, HICON icon) {
    typedef BOOL(WINAPI * Allow)(HWND, UINT, DWORD, void *); Allow allow = (Allow)(void *)GetProcAddress(GetModuleHandleW(L"user32.dll"), "ChangeWindowMessageFilterEx");
    restarted = RegisterWindowMessageW(L"TaskbarCreated");
    if (allow) { allow(h, restarted, 1, NULL); allow(h, TRAY, 1, NULL); allow(h, OPEN, 1, NULL); }      // from programs without admin rights too
    tray.hWnd = h; tray.uID = 1; tray.uFlags = NIF_MESSAGE | NIF_ICON | NIF_TIP; tray.uCallbackMessage = TRAY; tray.hIcon = icon; GetWindowTextW(h, tray.szTip, 64);
    if (!Shell_NotifyIconW(NIM_ADD, &tray)) tray.hWnd = NULL;                    // no tray: closing the window ends the tool, as before
}
static int show(HMODULE lib, const wchar_t *url, const wchar_t *data, HANDLE process, void (*ready)(void), int small_only) {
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
    WNDCLASSEXW q = c; q.lpfnWndProc = popproc; q.lpszClassName = L"ProgotifyStorageChorWidget"; RegisterClassExW(&q);
    HDC dc = GetDC(NULL); dpi = GetDeviceCaps(dc, LOGPIXELSX); ReleaseDC(NULL, dc);
    RECT a; SystemParametersInfoW(SPI_GETWORKAREA, 0, &a, 0);
    int W = least(MulDiv(1360, dpi, 96), (a.right - a.left) * 94 / 100), H = least(MulDiv(900, dpi, 96), (a.bottom - a.top) * 94 / 100);
    win = CreateWindowExW(0, c.lpszClassName, L"Progotify \x09b8\x09cd\x099f\x09cb\x09b0\x09c7\x099c \x099a\x09cb\x09b0 Finder", WS_OVERLAPPEDWINDOW,
                          a.left + (a.right - a.left - W) / 2, a.top + (a.bottom - a.top - H) / 2, W, H, NULL, NULL, me, NULL);
    if (!win) return 0;
    look(win, 20, TRUE);                        // dark title bar
    SetEnvironmentVariableW(L"WEBVIEW2_DEFAULT_BACKGROUND_COLOR", L"FF080B07");
    if (!small_only) { ShowWindow(win, SW_SHOW); SetForegroundWindow(win); UpdateWindow(win); }
    if (FAILED(create(NULL, data, NULL, &onenv))) state = -1;
    SetTimer(win, 1, 1000, NULL);
    ULONGLONG t0 = GetTickCount64(); bool told = false;
    while (state >= 0) {
        if (state == 0 && GetTickCount64() - t0 > 30000) { state = -1; break; }
        if (state == 1 && leaving && (!popstarts || GetTickCount64() - asked > 15000)) { if (!told) ready(); told = true; leaving = false; DestroyWindow(win); }
        if (state == 1 && !told && !leaving) { told = true; ready(); addTray(win, c.hIconSm); if (small_only) { if (tray.hWnd) { ctl->put_IsVisible(FALSE); widget(); } else report(); } }
        BOOL g = GetMessageW(&m, NULL, 0, 0);
        if (g <= 0) return 1;
        TranslateMessage(&m); DispatchMessageW(&m);
    }
    DestroyWindow(win);
    while (PeekMessageW(&m, NULL, 0, 0, PM_REMOVE)) ;
    return leaving;                             // already closed by the person: do not open the browser instead
}

// Started together with Windows: only the icon, nothing is unpacked or scanned yet. Returns 1 when the icon is clicked, 0 to end.
static int woken;
static LRESULT CALLBACK waiting(HWND h, UINT m, WPARAM w, LPARAM l) {
    if (restarted && m == restarted) { Shell_NotifyIconW(NIM_ADD, &tray); return 0; }
    if (m == TRAY && l == WM_LBUTTONUP) { woken = 1; DestroyWindow(h); return 0; }
    if (m == TRAY && l == WM_RBUTTONUP) {
        POINT p; HMENU u = CreatePopupMenu(); GetCursorPos(&p); if (!u) return 0;
        AppendMenuW(u, MF_STRING, OPEN, L"খুলুন"); AppendMenuW(u, MF_STRING, QUIT, L"বন্ধ করুন");
        SetForegroundWindow(h); int c = TrackPopupMenu(u, TPM_RETURNCMD | TPM_RIGHTBUTTON, p.x, p.y, 0, h, NULL); DestroyMenu(u);
        if (c) { woken = c == OPEN; DestroyWindow(h); }
        return 0;
    }
    if (m == QUIT) { DestroyWindow(h); return 77; }                             // the tool was started by hand: make room
    if (m == WM_DESTROY) { if (tray.hWnd) Shell_NotifyIconW(NIM_DELETE, &tray); tray.hWnd = NULL; PostQuitMessage(0); return 0; }
    return DefWindowProcW(h, m, w, l);
}
extern "C" int wait_in_tray(void) {
    WNDCLASSEXW c = {sizeof c}; MSG m; HINSTANCE me = GetModuleHandleW(NULL);
    c.lpfnWndProc = waiting; c.hInstance = me; c.lpszClassName = L"ProgotifyStorageChorWaiting"; RegisterClassExW(&c);
    HWND h = CreateWindowExW(0, c.lpszClassName, L"Progotify \x09b8\x09cd\x099f\x09cb\x09b0\x09c7\x099c \x099a\x09cb\x09b0 Finder", WS_OVERLAPPED, 0, 0, 0, 0, NULL, NULL, me, NULL);
    if (!h) return 0;
    HICON icon = (HICON)LoadImageW(me, MAKEINTRESOURCEW(1), IMAGE_ICON, GetSystemMetrics(SM_CXSMICON), GetSystemMetrics(SM_CYSMICON), 0);
    addTray(h, icon);
    for (int i = 0; !tray.hWnd && i < 60; i++) { Sleep(1000); addTray(h, icon); }     // right after sign-in the taskbar may not be there yet
    if (!tray.hWnd) DestroyWindow(h);
    while (GetMessageW(&m, NULL, 0, 0) > 0) { TranslateMessage(&m); DispatchMessageW(&m); }
    return woken;
}

// Returns 0 if WebView2 cannot be used here. Otherwise returns 1 after the person closes the window.
extern "C" int show_window(const wchar_t *url, const wchar_t *dll, const wchar_t *data, HANDLE process, void (*ready)(void), int small_only) {
    HMODULE lib = LoadLibraryExW(dll, NULL, LOAD_LIBRARY_SEARCH_DLL_LOAD_DIR | LOAD_LIBRARY_SEARCH_SYSTEM32);
    if (!lib) return 0;
    int r = 0;
    if (SUCCEEDED(CoInitializeEx(NULL, COINIT_APARTMENTTHREADED))) { r = show(lib, url, data, process, ready, small_only); CoUninitialize(); }
    FreeLibrary(lib);                   // otherwise the file stays in use and the temporary folder cannot be removed
    return r;
}
