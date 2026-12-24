#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <wchar.h>
#include <stdio.h>
#include <stdlib.h>

static void show_error(const wchar_t *message)
{
    MessageBoxW(NULL, message, L"XRevival", MB_OK | MB_ICONERROR);
}

int WINAPI wWinMain(HINSTANCE instance, HINSTANCE previous, PWSTR command_line, int show)
{
    (void)instance;
    (void)previous;
    (void)command_line;
    (void)show;

    DWORD capacity = 512;
    wchar_t *module = NULL;
    DWORD length = 0;
    int located = 0;
    while (capacity <= 32768) {
        wchar_t *next = (wchar_t *)realloc(module, (size_t)capacity * sizeof(wchar_t));
        if (!next) {
            free(module);
            show_error(L"Not enough memory to locate the XRevival portable folder.");
            return 1;
        }
        module = next;
        SetLastError(ERROR_SUCCESS);
        length = GetModuleFileNameW(NULL, module, capacity);
        if (!length) {
            free(module);
            show_error(L"Could not locate the XRevival portable folder.");
            return 1;
        }
        if (length < capacity - 1 || (length < capacity && GetLastError() != ERROR_INSUFFICIENT_BUFFER)) {
            located = 1;
            break;
        }
        capacity *= 2;
    }
    if (!module || !located) {
        free(module);
        show_error(L"The XRevival folder path is too long.");
        return 1;
    }

    wchar_t *slash = wcsrchr(module, L'\\');
    if (!slash) {
        free(module);
        show_error(L"Could not determine the XRevival folder.");
        return 1;
    }
    *slash = L'\0';

    const wchar_t suffix[] = L"\\Runtime\\Python\\pythonw.exe";
    size_t python_length = wcslen(module) + (sizeof(suffix) / sizeof(suffix[0]));
    wchar_t *python = (wchar_t *)malloc(python_length * sizeof(wchar_t));
    if (!python) {
        free(module);
        show_error(L"Not enough memory to start XRevival.");
        return 1;
    }
    if (swprintf_s(python, python_length, L"%ls%ls", module, suffix) < 0) {
        free(python);
        free(module);
        show_error(L"Could not build the bundled Python path.");
        return 1;
    }

    size_t command_length = wcslen(python) + wcslen(L" -m launcher.bootstrap") + 3;
    wchar_t *arguments = (wchar_t *)malloc(command_length * sizeof(wchar_t));
    if (!arguments) {
        free(python);
        free(module);
        show_error(L"Not enough memory to start XRevival.");
        return 1;
    }
    if (swprintf_s(arguments, command_length, L"\"%ls\" -m launcher.bootstrap", python) < 0) {
        free(arguments);
        free(python);
        free(module);
        show_error(L"Could not build the XRevival startup command.");
        return 1;
    }

    STARTUPINFOW startup = {0};
    startup.cb = sizeof(startup);
    PROCESS_INFORMATION process = {0};
    if (!CreateProcessW(python, arguments, NULL, NULL, FALSE, CREATE_NO_WINDOW, NULL, module, &startup, &process)) {
        DWORD error = GetLastError();
        wchar_t message[160];
        _snwprintf_s(message, 160, _TRUNCATE,
            L"Could not start the bundled Python runtime. Windows error: %lu", error);
        show_error(message);
        free(arguments);
        free(python);
        free(module);
        return 2;
    }

    CloseHandle(process.hThread);
    CloseHandle(process.hProcess);
    free(arguments);
    free(python);
    free(module);
    return 0;
}
