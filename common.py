import os
import re
import select
import socket
import time

TIMEOUT = float(os.environ.get("PINGPONG_TIMEOUT", "10"))     
REPLY_TIMEOUT = 5.0                                           
BASE_PORT = int(os.environ.get("PINGPONG_PORT", "5000"))      
PORT_TRIES = 20                                               
DISCOVERY_PORT = int(os.environ.get("PINGPONG_DISCOVERY_PORT", "50505"))  
SEP = "\t"
ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,32}$")

# команды протокола
HELLO, ACK, MSG, PONG, ERROR, BYE = "HELLO", "ACK", "MSG", "PONG", "ERROR", "BYE"

DISCOVER_REQ = b"PINGPONG_DISCOVER"
DISCOVER_RESP = "PINGPONG_OFFER"

def valid_id(value):
    return bool(ID_RE.match(value or ""))

def encode(sender_id, cmd, text=""):
    text = text.replace("\t", " ").replace("\n", " ").replace("\r", " ")
    body = f"{sender_id}{SEP}{cmd}{SEP}{text}".encode("utf-8")[:900]
    return body.decode("utf-8", "ignore").encode("utf-8") + b"\n"

def write_all(fd, data, timeout=5.0):
    """Записать все байты в дескриптор. False, если не удалось (связь оборвалась)."""
    deadline = time.monotonic() + timeout
    while data:
        try:
            n = os.write(fd, data)
            data = data[n:]
        except BlockingIOError:
            left = deadline - time.monotonic()
            if left <= 0:
                return False
            select.select([], [fd], [], left)
        except OSError:       # BrokenPipe, ConnectionReset ...
            return False
    return True


class Conn:

    def __init__(self, sock, addr=None):
        sock.setblocking(False)
        self.sock = sock
        self.fd = sock.fileno()        
        self.addr = addr
        self.buf = b""
        self.client_id = None          
        self.closed = False

    def send(self, sender_id, cmd, text=""):
        ok = write_all(self.fd, encode(sender_id, cmd, text))
        if not ok:
            self.closed = True
        return ok

    def recv(self):
        """Прочитать всё, что пришло. Вернуть список (sender, cmd, text)."""
        out = []
        try:
            chunk = os.read(self.fd, 4096)
        except BlockingIOError:
            return out
        except OSError:
            self.closed = True
            return out
        if not chunk:                  
            self.closed = True
            return out
        self.buf += chunk
        if len(self.buf) > 65536:      
            self.closed = True
            return out
        while b"\n" in self.buf:
            line, self.buf = self.buf.split(b"\n", 1)
            parts = line.decode("utf-8", "replace").split(SEP, 2)
            if len(parts) == 3:
                out.append(tuple(parts))
        return out

    def close(self):
        self.closed = True
        try:
            self.sock.close()
        except OSError:
            pass

def discovery_server_socket():
    u = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    u.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    try:
        u.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEPORT, 1)
    except (AttributeError, OSError):
        pass
    u.bind(("", DISCOVERY_PORT))
    u.setblocking(False)
    return u

def answer_discovery(udp, sid, tcp_port):
    try:
        data, addr = udp.recvfrom(1024)
    except OSError:
        return
    if data == DISCOVER_REQ:
        reply = f"{DISCOVER_RESP}{SEP}{sid}{SEP}{tcp_port}".encode("utf-8")
        try:
            udp.sendto(reply, addr)
        except OSError:
            pass

def discover(wait=1.5):
    found = {}
    u = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        u.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        u.bind(("", 0))
        # 255.255.255.255 - вся локальная сеть, 127.255.255.255 - эта же машина
        for target in ("255.255.255.255", "127.255.255.255"):
            try:
                u.sendto(DISCOVER_REQ, (target, DISCOVERY_PORT))
            except OSError:
                pass
        end = time.monotonic() + wait
        while True:
            left = end - time.monotonic()
            if left <= 0:
                break
            ready, _, _ = select.select([u], [], [], left)
            if not ready:
                break
            data, addr = u.recvfrom(1024)
            parts = data.decode("utf-8", "replace").split(SEP)
            if (len(parts) == 3 and parts[0] == DISCOVER_RESP
                    and valid_id(parts[1]) and parts[2].isdigit()):
                found[(addr[0], int(parts[2]))] = parts[1]
    finally:
        u.close()
    real = {(sid, port) for (host, port), sid in found.items()
            if not host.startswith("127.")}
    return sorted((sid, host, port) for (host, port), sid in found.items()
                  if not (host.startswith("127.") and (sid, port) in real))
