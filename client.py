#!/usr/bin/env python3
import argparse
import os
import sys
import time
import common as c

def search_servers():
    deadline = time.monotonic() + c.TIMEOUT
    print(f"[клиент] ищу сервер (до {c.TIMEOUT:g} сек)...")
    while True:
        servers = c.find_servers()
        if servers:
            time.sleep(0.5)  # дать шанс запуститься остальным серверам
            return c.find_servers() or servers
        if time.monotonic() >= deadline:
            return []
        time.sleep(0.5)

def choose_server(servers, wanted):
    if wanted:
        if wanted in servers:
            return wanted
        sys.exit(f"Ошибка: сервер '{wanted}' не найден. Доступны: {', '.join(servers)}")
    if len(servers) == 1:
        return servers[0]
    print("[клиент] найдено несколько серверов:")
    for i, s in enumerate(servers, 1):
        print(f"  {i}) {s}")
    while True:
        try:
            ans = input("Выберите сервер (номер или id): ").strip()
        except EOFError:
            sys.exit("Ввод закончился, сервер не выбран")
        if ans in servers:
            return ans
        if ans.isdigit() and 1 <= int(ans) <= len(servers):
            return servers[int(ans) - 1]
        print("Нет такого сервера, попробуйте ещё раз")

def wait_reply(inbox, sid, timeout, accept):
    """Ждать сообщение от сервера sid с командой из accept."""
    deadline = time.monotonic() + timeout
    while True:
        left = deadline - time.monotonic()
        if left <= 0:
            return None
        for sender, cmd, text in inbox.read(left):
            if sender == sid and cmd in accept:
                return cmd, text
def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--id", default=f"cli{os.getpid()}", help="id клиента")
    parser.add_argument("--server", help="id сервера (иначе поиск/выбор)")
    args = parser.parse_args()
    cid = args.id
    if not c.valid_id(cid):
        sys.exit("Ошибка: id - латинские буквы, цифры, _ и -, до 32 символов")

    c.ensure_dir()
    mypath = c.client_path(cid)
    if os.path.exists(mypath) and c.is_alive(mypath):
        sys.exit(f"Ошибка: клиент с id '{cid}' уже запущен")

    servers = search_servers()
    if not servers:
        sys.exit("Ошибка: сервер не найден")
    sid = choose_server(servers, args.server)
    spath = c.server_path(sid)

    inbox = c.Inbox(mypath)
    try:
        if not c.send(spath, cid, c.HELLO):
            sys.exit(f"Ошибка: сервер '{sid}' недоступен")
        if wait_reply(inbox, sid, c.REPLY_TIMEOUT, {c.ACK}) is None:
            sys.exit(f"Ошибка: сервер '{sid}' не ответил на подключение")
        print(f"[клиент {cid}] подключён к серверу '{sid}'. "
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
            if not c.send(spath, cid, c.MSG, text):
                print("Ошибка: сервер пропал")
                break
            reply = wait_reply(inbox, sid, c.REPLY_TIMEOUT, {c.PONG, c.ERROR})
            if reply is None:
                print("Ошибка: сервер не отвечает")
                break
            cmd, answer = reply
            print(answer if cmd == c.PONG else f"Ошибка: {answer}")
    finally:
        c.send(spath, cid, c.BYE)
        inbox.close()


if __name__ == "__main__":
    main()
