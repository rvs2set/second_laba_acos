from typing import BinaryIO, Optional
MAX_PACKET_SIZE = 128
class PacketFormatError(ValueError):
    pass

def unpack_text(stream: BinaryIO) -> Optional[str]:
    raw_line = stream.readline(MAX_PACKET_SIZE + 1)
    if not raw_line:
        return None
    if len(raw_line) > MAX_PACKET_SIZE:
        raise PacketFormatError(
            f"длина пакета превышает {MAX_PACKET_SIZE} байт с учётом символа \\n"
        )
    if not raw_line.endswith(b"\n"):
        raise PacketFormatError("соединение закрыто до получения конца сообщения")
    return raw_line[:-1].decode("utf-8")

def pack_text(text: str) -> bytes:
    if "\n" in text:
        raise PacketFormatError("сообщение не должно содержать символ переноса строки")
    encoded = text.encode("utf-8") + b"\n"
    if len(encoded) > MAX_PACKET_SIZE:
        raise PacketFormatError(
            f"длина пакета превышает {MAX_PACKET_SIZE} байт с учётом символа \\n"
        )
    return encoded
