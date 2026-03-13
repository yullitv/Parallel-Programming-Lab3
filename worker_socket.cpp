// worker_socket.cpp  —  Windows TCP Socket (Winsock2)
// Допоміжний процес (C++/Winsock2):
//   слухає на порту 19876, отримує double, логує, відповідає double*2.
#include <winsock2.h>
#include <ws2tcpip.h>
#include <windows.h>
#include <iostream>
#include <ctime>

#pragma comment(lib, "ws2_32.lib")

const int PORT = 19876;

void log_msg(double v, double r) {
    SYSTEMTIME t; GetLocalTime(&t);
    std::cerr << "[C++ Worker | TCP Socket | "
              << t.wHour << ":" << t.wMinute << ":" << t.wSecond << "] "
              << "Отримано: " << v << "  ->  Результат: " << r << "\n";
}

int main() {
    // Ініціалізація Winsock
    WSADATA wsa;
    if (WSAStartup(MAKEWORD(2,2), &wsa) != 0) {
        std::cerr << "WSAStartup failed\n"; return 1;
    }

    SOCKET server = socket(AF_INET, SOCK_STREAM, 0);
    if (server == INVALID_SOCKET) {
        std::cerr << "socket() failed\n"; WSACleanup(); return 1;
    }

    int opt = 1;
    setsockopt(server, SOL_SOCKET, SO_REUSEADDR, (char*)&opt, sizeof(opt));

    sockaddr_in addr{};
    addr.sin_family      = AF_INET;
    addr.sin_addr.s_addr = INADDR_ANY;
    addr.sin_port        = htons(PORT);

    if (bind(server, (sockaddr*)&addr, sizeof(addr)) == SOCKET_ERROR) {
        std::cerr << "bind() failed: " << WSAGetLastError() << "\n";
        closesocket(server); WSACleanup(); return 1;
    }
    listen(server, 1);

    SOCKET client = accept(server, NULL, NULL);
    if (client == INVALID_SOCKET) {
        std::cerr << "accept() failed\n";
        closesocket(server); WSACleanup(); return 1;
    }
    closesocket(server);

    double value, result;
    int received;

    while (true) {
        // Читаємо рівно 8 байт
        char* buf = (char*)&value;
        int total = 0;
        while (total < 8) {
            received = recv(client, buf + total, 8 - total, 0);
            if (received <= 0) goto done;
            total += received;
        }

        result = value * 2.0;
        log_msg(value, result);
        send(client, (char*)&result, sizeof(double), 0);
    }

done:
    closesocket(client);
    WSACleanup();
    return 0;
}
