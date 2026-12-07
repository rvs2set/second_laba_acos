import argparse
import logging
import socket
import string
import threading

from protocol import PacketFormatError, pack_text, unpack_text
log = logging.getLogger(__name__)
def process_client(client_sock: socket.socket, client_addr: tuple) -> None:
    log.info("Подключение от %s", client_addr)
    try:
        with client_sock, client_sock.makefile("rb") as stream:
            client_sock.settimeout(60.0)
            while True:
                try:
                    incoming = unpack_text(stream)
                except PacketFormatError as err:
                    client_sock.sendall(pack_text(f"error: {err}"))
                    break
                except UnicodeDecodeError:
                    client_sock.sendall(pack_text("error: invalid UTF-8"))
                    continue

                if incoming is None:
                    break

                reply = "pong" if check_ping_command(incoming) else "error: expected ping"
                client_sock.sendall(pack_text(reply))
                log.info("%s | запрос: %r -> ответ: %s", client_addr, incoming, reply)
    except OSError as err:
        log.info("Сбой соединения с %s: %s", client_addr, err)
    finally:
        log.info("Клиент %s отключён", client_addr)


def check_ping_command(raw_text: str) -> bool:
    trim_chars = string.whitespace + string.punctuation + "…—–«»"
    normalized = raw_text.lower().strip(trim_chars)
    return normalized in {"ping", "пинг"}


def start_server() -> None:
    cli = argparse.ArgumentParser(description="TCP-сервер обмена сообщениями ping/pong")
    cli.add_argument("--host", default="0.0.0.0", help="IP-адрес для прослушивания")
    cli.add_argument("--port", type=int, default=5000, help="TCP-порт сервера")
    opts = cli.parse_args()

    logging.basicConfig(level=logging.INFO, format="[%(threadName)s] %(message)s")

    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as srv_sock:
        srv_sock.bind((opts.host, opts.port))
        srv_sock.listen()
        bind_host, bind_port = srv_sock.getsockname()
        print(
            f"Сервер запущен на {bind_host}:{bind_port} (для выхода нажмите Ctrl+C)",
            flush=True,
        )

        while True:
            conn, addr = srv_sock.accept()
            client_thread = threading.Thread(
                target=process_client,
                args=(conn, addr),
                name=f"session-{addr[0]}:{addr[1]}",
                daemon=True,
            )
            client_thread.start()

if __name__ == "__main__":
    try:
        start_server()
    except KeyboardInterrupt:
        print("\nРабота сервера завершена.")
    except OSError as err:
        print(f"Критическая ошибка сервера: {err}")
        raise SystemExit(1)
