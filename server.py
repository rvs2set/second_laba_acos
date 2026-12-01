#!/usr/bin/env python3
import argparse
import os
import signal
import sys
import time

import common as c

def is_ping(text):
    return text.lower() == "ping"
def ask_continue():
    try:
        ans = input(f"[сервер] Клиентов нет уже {c.TIMEOUT:g} сек. "
                    "Работаем дальше или заканчиваем? [w=работаем / q=закончить]: ")
    except EOFError:
        return False
    return ans.strip().lower() not in ("q", "quit", "exit", "з", "закончить")

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--id", default=f"srv{os.getpid()}", help="id сервера")
    args = parser.parse_args()
    sid = args.id
    if not c.valid_id(sid):
        sys.exit("Ошибка: id - латинские буквы, цифры, _ и -, до 32 символов")

    c.ensure_dir()
    path = c.server_path(sid)
    if os.path.exists(path) and c.is_alive(path):
        sys.exit(f"Ошибка: сервер с id '{sid}' уже запущен")

    inbox = c.Inbox(path)
    signal.signal(signal.SIGTERM, lambda *_: (_ for _ in ()).throw(KeyboardInterrupt()))
    clients = set()
    last_activity = time.monotonic()
    print(f"[сервер {sid}] запущен, канал: {path}")

    try:
        while True:
            for sender, cmd, text in inbox.read(1.0):
                last_activity = time.monotonic()
                if not c.valid_id(sender):
                    continue
                reply = c.client_path(sender)

                if cmd == c.HELLO:
                    clients.add(sender)
                    print(f"[сервер {sid}] клиент '{sender}' подключился")
                    c.send(reply, sid, c.ACK, "connected")
                elif cmd == c.BYE:
                    clients.discard(sender)
                    print(f"[сервер {sid}] клиент '{sender}' отключился")
                elif cmd == c.MSG:
                    if sender not in clients:
                        c.send(reply, sid, c.ERROR, "сначала подключитесь")
                    elif is_ping(text):
                        print(f"[сервер {sid}] от '{sender}': {text!r} -> pong")
                        if not c.send(reply, sid, c.PONG, "pong"):
                            clients.discard(sender)
                    else:
                        print(f"[сервер {sid}] от '{sender}': {text!r} -> ошибка")
                        c.send(reply, sid, c.ERROR, "нет, неправильно")

            for cid in list(clients):
                if not c.is_alive(c.client_path(cid)):
                    clients.discard(cid)
                    print(f"[сервер {sid}] клиент '{cid}' пропал")

            if not clients and time.monotonic() - last_activity >= c.TIMEOUT:
                if not ask_continue():
                    break
                last_activity = time.monotonic()
    except KeyboardInterrupt:
        print()
    finally:
        inbox.close()
        print(f"[сервер {sid}] остановлен")
if __name__ == "__main__":
    main()
