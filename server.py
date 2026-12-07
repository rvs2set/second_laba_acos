#!/usr/bin/env python3
import argparse
import os
import select
import signal
import socket
import sys
import time
import common as c
def is_ping(text):
    return text.lower() == "ping"
def open_listen_socket(port):
    ports = [port] if port else range(c.BASE_PORT, c.BASE_PORT + c.PORT_TRIES)
    for p in ports:
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            s.bind(("", p))          
        except OSError:
            s.close()
            continue
        s.listen(5)
        s.setblocking(False)
        return s
    sys.exit("Ошибка: не удалось занять TCP-порт (все заняты?)")
def ask_continue(listen, udp, sid, port):
    """Спросить 'работаем или заканчиваем', но не зависать: отвечаем на поиск
    серверов, а если пришёл клиент - вопрос снимается."""
    print(f"[сервер] Клиентов нет уже {c.TIMEOUT:g} сек. "
          "Работаем дальше или заканчиваем? [w=работаем / q=закончить]: ",
          end="", flush=True)
    while True:
        ready, _, _ = select.select([sys.stdin, listen, udp], [], [])
        if udp in ready:
            c.answer_discovery(udp, sid, port)
        if listen in ready:
            print("\n[сервер] пришёл клиент, продолжаю работу")
            return True
        if sys.stdin in ready:
            line = sys.stdin.readline()
            if line == "":               # ввод закрыт (Ctrl+D)
                return False
            ans = line.strip().lower()
            if ans in ("q", "quit", "exit", "з", "закончить"):
                return False
            if ans in ("w", "", "work", "ц", "работаем"):
                return True
            print("Введите w (работаем) или q (закончить): ", end="", flush=True)
def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--id", default=f"srv{os.getpid()}", help="id сервера")
    parser.add_argument("--port", type=int, default=0,
                        help=f"TCP-порт (по умолчанию {c.BASE_PORT}, если занят - следующий)")
    args = parser.parse_args()
    sid = args.id
    if not c.valid_id(sid):
        sys.exit("Ошибка: id - латинские буквы, цифры, _ и -, до 32 символов")
    listen = open_listen_socket(args.port)
    port = listen.getsockname()[1]
    try:
        udp = c.discovery_server_socket()
    except OSError as e:
        listen.close()
        sys.exit(f"Ошибка: не удалось открыть UDP-порт {c.DISCOVERY_PORT}: {e}")
    signal.signal(signal.SIGTERM, lambda *_: (_ for _ in ()).throw(KeyboardInterrupt()))
    conns = {}                       
    last_activity = time.monotonic()
    print(f"[сервер {sid}] запущен: TCP-порт {port}, поиск по UDP-порту {c.DISCOVERY_PORT}")
    def registered():
        return {cn.client_id: cn for cn in conns.values() if cn.client_id}
    def handle(conn, sender, cmd, text):
        who = conn.addr[0] if conn.addr else "?"
        if not c.valid_id(sender):
            return
        if cmd == c.HELLO:
            if sender in registered() and registered()[sender] is not conn:
                print(f"[сервер {sid}] id '{sender}' уже занят, отказ ({who})")
                conn.send(sid, c.ERROR, f"id '{sender}' уже занят")
                conn.close()
                return
            conn.client_id = sender
            print(f"[сервер {sid}] клиент '{sender}' ({who}) подключился")
            conn.send(sid, c.ACK, "connected")
        elif cmd == c.BYE:
            conn.close()
        elif cmd == c.MSG:
            if conn.client_id is None:
                conn.send(sid, c.ERROR, "сначала подключитесь")
            elif sender != conn.client_id:
                conn.send(sid, c.ERROR, "чужой id")
            elif is_ping(text):
                print(f"[сервер {sid}] от '{sender}': {text!r} -> pong")
                conn.send(sid, c.PONG, "pong")
            else:
                print(f"[сервер {sid}] от '{sender}': {text!r} -> ошибка")
                conn.send(sid, c.ERROR, "нет, неправильно")
    try:
        while True:
            watch = [listen, udp] + [cn.sock for cn in conns.values()]
            ready, _, _ = select.select(watch, [], [], 1.0)
            for s in ready:
                if s is listen:
                    try:
                        sock, addr = listen.accept()
                    except OSError:
                        continue
                    cn = c.Conn(sock, addr)
                    conns[cn.fd] = cn
                    last_activity = time.monotonic()
                elif s is udp:
                    c.answer_discovery(udp, sid, port)   # просто "я здесь"
                else:
                    cn = conns.get(s.fileno())
                    if cn is None:
                        continue
                    for sender, cmd, text in cn.recv():
                        last_activity = time.monotonic()
                        handle(cn, sender, cmd, text)
            for fd, cn in list(conns.items()):
                if cn.closed:
                    if cn.client_id:
                        print(f"[сервер {sid}] клиент '{cn.client_id}' отключился")
                    cn.close()
                    del conns[fd]

            if not registered() and time.monotonic() - last_activity >= c.TIMEOUT:
                if not ask_continue(listen, udp, sid, port):
                    break
                last_activity = time.monotonic()
    except KeyboardInterrupt:
        print()
    finally:
        for cn in conns.values():
            cn.close()
        listen.close()
        udp.close()
        print(f"[сервер {sid}] остановлен")
if __name__ == "__main__":
    main()
