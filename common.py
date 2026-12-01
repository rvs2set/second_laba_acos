import errno
import glob
import os
import re
import select
import time

BASE_DIR = os.environ.get("PINGPONG_DIR", "/tmp/pingpong")
TIMEOUT = float(os.environ.get("PINGPONG_TIMEOUT", "10"))  
REPLY_TIMEOUT = 5.0                                         
SEP = "\t"
ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,32}$")
HELLO, ACK, MSG, PONG, ERROR, BYE = "HELLO", "ACK", "MSG", "PONG", "ERROR", "BYE"

def ensure_dir():
    os.makedirs(BASE_DIR, exist_ok=True)
    try:
        os.chmod(BASE_DIR, 0o777)  # чтобы работало и от разных пользователей
    except OSError:
        pass

def server_path(sid):
    return os.path.join(BASE_DIR, f"server_{sid}.fifo")

def client_path(cid):
    return os.path.join(BASE_DIR, f"client_{cid}.fifo")

def valid_id(value):
    return bool(ID_RE.match(value or ""))

def is_alive(path):
    """Есть ли у FIFO читатель? Открытие на запись без читателя даёт ENXIO."""
    try:
        fd = os.open(path, os.O_WRONLY | os.O_NONBLOCK)
    except OSError as e:
        if e.errno in (errno.ENXIO, errno.ENOENT):
            return False
        raise
    os.close(fd)
    return True

def send(path, sender_id, cmd, text=""):
    """Записать одно сообщение в FIFO получателя. True - доставлено."""
    text = text.replace("\t", " ").replace("\n", " ")
    body = f"{sender_id}{SEP}{cmd}{SEP}{text}"
    data = body.encode("utf-8")[:900].decode("utf-8", "ignore") + "\n"
    try:
        fd = os.open(path, os.O_WRONLY | os.O_NONBLOCK)
    except OSError as e:
        if e.errno in (errno.ENXIO, errno.ENOENT):
            return False  # получатель умер / FIFO нет
        raise
    try:
        os.write(fd, data.encode("utf-8"))
        return True
    except BlockingIOError:
        return False  # канал переполнен
    finally:
        os.close(fd)

class Inbox:
    """Входящий FIFO процесса: создаётся при старте, удаляется при выходе."""

    def __init__(self, path):
        self.path = path
        try:
            os.mkfifo(path, 0o666)
        except FileExistsError:
            pass
        os.chmod(path, 0o666)
        # O_RDWR: канал не получает EOF, когда клиенты закрывают свою сторону;
        # O_NONBLOCK: open/read не зависают.
        self.fd = os.open(path, os.O_RDWR | os.O_NONBLOCK)
        self.buf = b""

    def read(self, timeout):
        """Ждать данные до timeout сек. Вернуть список (sender, cmd, text)."""
        ready, _, _ = select.select([self.fd], [], [], timeout)
        if not ready:
            return []
        try:
            chunk = os.read(self.fd, 4096)
        except BlockingIOError:
            return []
        self.buf += chunk
        out = []
        while b"\n" in self.buf:
            line, self.buf = self.buf.split(b"\n", 1)
            parts = line.decode("utf-8", "replace").split(SEP, 2)
            if len(parts) == 3:
                out.append(tuple(parts))
        return out

    def close(self):
        try:
            os.close(self.fd)
        except OSError:
            pass
        try:
            os.unlink(self.path)
        except OSError:
            pass

def find_servers():
    found = []
    for path in glob.glob(os.path.join(BASE_DIR, "server_*.fifo")):
        sid = os.path.basename(path)[len("server_"):-len(".fifo")]
        if is_alive(path):
            found.append(sid)
        else:
            try:  
                if time.time() - os.stat(path).st_mtime > 2:
                    os.unlink(path)
            except OSError:
                pass
    return sorted(found)
