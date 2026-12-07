#!/usr/bin/env python3
import argparse
import os
import select
import socket
import sys
import time

import common as c

def search_servers():
    deadline = time.monotonic() + c.TIMEOUT
    print(f"[клиент] ищу сервер в сети (до {c.TIMEOUT:g} сек)...")
    while True:
        servers = c.discover(1.5)
        if servers:
            return servers
        if time.monotonic() >= deadline:
            return []

def choose_server(servers, wanted):
    """servers: [(id, host, port)]. Вернуть один из них."""
    if wanted:
        for s in servers:
            if s[0] == wanted:
                return s
        ids = ", ".join(s[0] for s in servers)
        sys.exit(f"Ошибка: сервер '{wanted}' не найден. Доступны: {ids}")
    if len(servers) == 1:
        return servers[0]
    print("[клиент] найдено несколько серверов:")
    for i, (sid, host, port) in enumerate(servers, 1):
        print(f"  {i}) {sid}  ({host}:{port})")
    while True:
        try:
            ans = input("Выберите сервер (номер или id): ").strip()
        except EOFError:
            sys.exit("Ввод закончился, сервер не выбран")
        if ans.isdigit() and 1 <= int(ans) <= len(servers):
            return servers[int(ans) - 1]
        for s in servers:
            if s[0] == ans:
                return s
        print("Нет такого сервера, попробуйте ещё раз")


def wait_reply(conn, timeout, accept):
    """Ждать сообщение с командой из accept. None - таймаут, ('CLOSED','') - обрыв."""
    deadline = time.monotonic() + timeout
    while True:
        left = deadline - time.monotonic()
        if left <= 0:
            return None
        ready, _, _ = select.select([conn.sock], [], [], left)
        if not ready:
            return None
        for sender, cmd, text in conn.recv():
            if cmd in accept:
                return sender, cmd, text
        if conn.closed:
            return "", "CLOSED", ""


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--id", default=f"cli{os.getpid()}", help="id клиента")
    parser.add_argument("--server", help="id сервера (иначе поиск/выбор)")
    parser.add_argument("--connect", metavar="IP:порт",
                        help="подключиться напрямую, без поиска (например 192.168.1.5:5000)")
    args = parser.parse_args()
    cid = args.id
    if not c.valid_id(cid):
        sys.exit("Ошибка: id - латинские буквы, цифры, _ и -, до 32 символов")

    if args.connect:
        host, _, port = args.connect.rpartition(":")
        if not host or not port.isdigit():
            sys.exit("Ошибка: формат --connect IP:порт, например 192.168.1.5:5000")
        sid, host, port = "?", host, int(port)
    else:
        servers = search_servers()
        if not servers:
            sys.exit("Ошибка: сервер не найден")
        sid, host, port = choose_server(servers, args.server)

    try:
        sock = socket.create_connection((host, port), timeout=c.REPLY_TIMEOUT)
    except OSError as e:
        sys.exit(f"Ошибка: не удалось подключиться к {host}:{port} ({e})")
    conn = c.Conn(sock, (host, port))

    try:
        if not conn.send(cid, c.HELLO):
            sys.exit("Ошибка: сервер недоступен")
        reply = wait_reply(conn, c.REPLY_TIMEOUT, {c.ACK, c.ERROR})
        if reply is None:
            sys.exit("Ошибка: сервер не ответил на подключение")
        if reply[1] == "CLOSED":
            sys.exit("Ошибка: сервер закрыл соединение")
        if reply[1] == c.ERROR:
            sys.exit(f"Ошибка: {reply[2]}")
        sid = reply[0]                    # настоящий id сервера
        print(f"[клиент {cid}] подключён к серверу '{sid}' ({host}:{port}). "
              "Вводите команды (exit - выход):")

        while True:
            try:
                text = input("> ")
            except (EOFError, KeyboardInterrupt):
                print()
                break
            if text == "exit":
                break
            if text == "":
                continue
            if not conn.send(cid, c.MSG, text):
                print("Ошибка: сервер пропал")
                break
            reply = wait_reply(conn, c.REPLY_TIMEOUT, {c.PONG, c.ERROR})
            if reply is None:
                print("Ошибка: сервер не отвечает")
                break
            _, cmd, answer = reply
            if cmd == "CLOSED":
                print("Ошибка: сервер отключился")
                break
            print(answer if cmd == c.PONG else f"Ошибка: {answer}")
    finally:
        conn.send(cid, c.BYE)
        conn.close()
if __name__ == "__main__":
    main()
