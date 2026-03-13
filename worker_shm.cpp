// worker_shm.cpp  —  Windows Shared Memory (File Mapping)
// Допоміжний процес (C++/WinAPI):
//   читає double зі спільної пам'яті "lab3_shm",
//   логує, пише результат назад.
//
// Структура 32-байтового блоку:
//   [0..7]  double  вхідне число   (Python -> C++)
//   [8..15] double  результат      (C++ -> Python)
//   [16]    BYTE    ready_flag     (1 = Python поклало дані)
//   [17]    BYTE    done_flag      (1 = C++ відповів)
//   [18]    BYTE    stop_flag      (1 = завершити)
#include <windows.h>
#include <iostream>
#include <cstring>
#include <ctime>

void log_msg(double v, double r) {
    SYSTEMTIME t; GetLocalTime(&t);
    std::cerr << "[C++ Worker | Shared Memory | "
              << t.wHour << ":" << t.wMinute << ":" << t.wSecond << "] "
              << "Отримано: " << v << "  ->  Результат: " << r << "\n";
}

int main() {
    // Відкриваємо вже створений Python'ом mapping
    HANDLE hMap = OpenFileMappingA(FILE_MAP_ALL_ACCESS, FALSE, "lab3_shm");
    if (!hMap) {
        std::cerr << "C++: OpenFileMapping failed: " << GetLastError() << "\n";
        return 1;
    }

    BYTE* mem = (BYTE*)MapViewOfFile(hMap, FILE_MAP_ALL_ACCESS, 0, 0, 32);
    if (!mem) {
        std::cerr << "C++: MapViewOfFile failed: " << GetLastError() << "\n";
        CloseHandle(hMap);
        return 1;
    }

    volatile BYTE* ready = mem + 16;
    volatile BYTE* done  = mem + 17;
    volatile BYTE* stop  = mem + 18;

    while (true) {
        // Spin-wait: чекаємо ready або stop
        while (*ready == 0 && *stop == 0) Sleep(0);
        if (*stop) break;

        double value, result;
        memcpy(&value, mem, sizeof(double));
        result = value * 2.0;
        log_msg(value, result);

        memcpy(mem + 8, &result, sizeof(double));
        *done  = 1;
        *ready = 0;
    }

    UnmapViewOfFile(mem);
    CloseHandle(hMap);
    return 0;
}
