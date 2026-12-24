#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <wchar.h>
#include <stdio.h>

int WINAPI wWinMain(HINSTANCE instance, HINSTANCE previous, PWSTR command_line, int show)
{
    (void)instance; (void)previous; (void)command_line; (void)show;
    wchar_t module[MAX_PATH];
    DWORD length = GetModuleFileNameW(NULL, module, MAX_PATH);
    if (!length || length >= MAX_PATH) {
        MessageBoxW(NULL, L"Could not locate the XRevival portable folder.", L"XRevival", MB_OK | MB_ICONERROR);
        return 1;
    }
    wchar_t* slash = wcsrchr(module, L'\\');
    if (!slash) return 1;
    *slash = L'\0';

    wchar_t python[MAX_PATH];
    _snwprintf_s(python, MAX_PATH, _TRUNCATE, L"%ls\\Runtime\\Python\\pythonw.exe", module);
    wchar_t arguments[MAX_PATH * 2];
    _snwprintf_s(arguments, MAX_PATH * 2, _TRUNCATE, L"\"%ls\" -m launcher.bootstrap", python);

    STARTUPINFOW startup = {0};
    startup.cb = sizeof(startup);
    PROCESS_INFORMATION process = {0};
    if (!CreateProcessW(python, arguments, NULL, NULL, FALSE, CREATE_NO_WINDOW, NULL, module, &startup, &process)) {
        wchar_t message[512];
        _snwprintf_s(message, 512, _TRUNCATE, L"Could not start the bundled Python runtime. Windows error: %lu", GetLastError());
        MessageBoxW(NULL, message, L"XRevival", MB_OK | MB_ICONERROR);
        return 2;
    }
    CloseHandle(process.hThread);
    CloseHandle(process.hProcess);
    return 0;
}
