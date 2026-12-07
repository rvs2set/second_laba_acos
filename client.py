import argparse
import math
import socket
import sys
from contextlib import ExitStack

from protocol import PacketFormatError, pack_text, unpack_text
def interactive_session(server_host: str, server_port: int, wait_timeout: float) -> None:
    with ExitStack() as resources:
        active_sock = None
        stream = None
        while True:
            try:
                user_input = input("> " if sys.stdin.isatty() else "")
            except EOFError:
                return

            if user_input == "/quit":
                return

            try:
                packet = pack_text(user_input)
            except (PacketFormatError, ValueError) as err:
                print(f"Некорректный ввод: {err}. Повторите попытку.", file=sys.stderr)
                continue

            try:
                if active_sock is None:
                    active_sock = resources.enter_context(
                        socket.create_connection(
                            (server_host, server_port), timeout=wait_timeout
                        )
                    )
                    stream = resources.enter_context(active_sock.makefile("rb"))

                active_sock.sendall(packet)
                server_reply = unpack_text(stream)
                if server_reply is None:
                    raise ConnectionError("сервер закрыл соединение")
            except (OSError, PacketFormatError, UnicodeError) as err:
                resources.close()
                active_sock = None
                stream = None
                err_detail = (
                    "превышено время ожидания"
                    if isinstance(err, socket.timeout)
                    else str(err)
                )
                print(
                    f"Сбой передачи данных: {err_detail}. При следующем вводе будет выполнено переподключение.",
                    file=sys.stderr,
                )
                continue

            print(server_reply, flush=True)

def start_client() -> None:
    cli = argparse.ArgumentParser(description="TCP-клиент для отправки ping-запросов")
    cli.add_argument("--host", required=True, help="IP-адрес или доменное имя сервера")
    cli.add_argument("--port", type=int, default=5000, help="Порт подключения")
    cli.add_argument(
        "--timeout", type=float, default=5.0, help="Тайм-аут операций в секундах"
    )
    opts = cli.parse_args()

    if not (1 <= opts.port <= 65535):
        cli.error("номер порта должен находиться в диапазоне 1..65535")
    if not math.isfinite(opts.timeout) or opts.timeout <= 0:
        cli.error("тайм-аут должен быть положительным числом")

    try:
        interactive_session(opts.host, opts.port, opts.timeout)
    except KeyboardInterrupt:
        print("\nРабота клиента остановлена.", file=sys.stderr)
if __name__ == "__main__":
    start_client()
