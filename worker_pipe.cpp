// worker_pipe.cpp  —  Windows Named Pipe
// Допоміжний процес (C++/WinAPI):
//   читає double з іменованого каналу \\.\pipe\lab3_py2cpp,
//   логує, пише результат (число * 2) у \\.\pipe\lab3_cpp2py
#include <windows.h>
#include <iostream>
#include <ctime>
#include <cstring>

void log_msg(double v, double r) {
    SYSTEMTIME t; GetLocalTime(&t);
    std::cerr << "[C++ Worker | Named Pipe | "
              << t.wHour << ":" << t.wMinute << ":" << t.wSecond << "] "
              << "Отримано: " << v << "  ->  Результат: " << r << "\n";
}

int main() {
    // Підключаємось до каналу Python→C++ (читання)
    HANDLE hIn = CreateFileA(
        "\\\\.\\pipe\\lab3_py2cpp",
        GENERIC_READ, 0, NULL,
        OPEN_EXISTING, 0, NULL);
    if (hIn == INVALID_HANDLE_VALUE) {
        std::cerr << "C++: не вдалось відкрити pipe py2cpp: " << GetLastError() << "\n";
        return 1;
    }

    // Підключаємось до каналу C++→Python (запис)
    HANDLE hOut = CreateFileA(
        "\\\\.\\pipe\\lab3_cpp2py",
        GENERIC_WRITE, 0, NULL,
        OPEN_EXISTING, 0, NULL);
    if (hOut == INVALID_HANDLE_VALUE) {
        std::cerr << "C++: не вдалось відкрити pipe cpp2py: " << GetLastError() << "\n";
        CloseHandle(hIn);
        return 1;
    }

    double value, result;
    DWORD bytesRead, bytesWritten;

    while (true) {
        BOOL ok = ReadFile(hIn, &value, sizeof(double), &bytesRead, NULL);
        if (!ok || bytesRead == 0) break;   // Python закрив канал — завершуємо

        result = value * 2.0;
        log_msg(value, result);
        WriteFile(hOut, &result, sizeof(double), &bytesWritten, NULL);
    }

    CloseHandle(hIn);
    CloseHandle(hOut);
    return 0;
}
