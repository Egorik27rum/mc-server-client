"""Read bounded public HTTPS responses without a proxy or DNS re-resolution."""

from html.parser import HTMLParser
from http.client import HTTPSConnection
from ipaddress import ip_address, ip_network
import socket
from threading import Timer
import time
from urllib.parse import quote, urljoin, urlsplit

READ_LIMIT = 256 * 1024
DOWNLOAD_LIMIT = 8 * 1024 * 1024
GLOBAL_V6 = ip_network("2000::/3")


def target(url):
    if (len(url) > 2048 or "\\" in url
            or any(ord(char) <= 32 or ord(char) == 127 for char in url)):
        raise ValueError("Введите корректный публичный HTTPS-адрес.")
    parts = urlsplit(url)
    if (parts.scheme != "https" or not parts.hostname or parts.port not in (443, None)
            or parts.username is not None or parts.password is not None
            or "%" in parts.hostname or "." not in parts.hostname and ":" not in parts.hostname):
        raise ValueError("Разрешён публичный HTTPS на порту 443, без учётных данных.")
    host = parts.hostname.encode("idna").decode("ascii")
    resource = quote(parts.path or "/", safe="/%:@!$&'()*+,;=-._~")
    if parts.query:
        resource += "?" + quote(parts.query, safe="/%?:@!$&'()*+,;=-._~")
    return host, resource


def public_addresses(host):
    records = socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)
    addresses = []
    for family, kind, protocol, _, address in records:
        ip = ip_address(address[0])
        if (not ip.is_global or ip.is_multicast or ip.is_reserved
                or (ip.version == 6 and
                    (ip not in GLOBAL_V6 or ip.sixtofour or ip.teredo or ip.ipv4_mapped))):
            raise ValueError("Адрес ведёт в закрытую или специальную сеть.")
        addresses.append((family, kind, protocol, address))
    if not addresses:
        raise ValueError("У адреса нет публичного сетевого назначения.")
    return addresses


class PublicConnection(HTTPSConnection):
    def __init__(self, host, deadline):
        super().__init__(host, timeout=5)
        self.deadline = deadline
        self.addresses = public_addresses(host)
        # Keep hostname verification and SNI in HTTPSConnection; dial only checked addresses.
        self._create_connection = self.connect_address

    def connect(self):
        super().connect()
        # The response may detach the socket from HTTPConnection on a closing response.
        self.read_socket = self.sock

    def abort(self):
        active = getattr(self, "read_socket", None)
        if active is not None:
            try:
                active.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass

    def connect_address(self, _address, _timeout, _source_address):
        error = TimeoutError()
        for family, kind, protocol, address in self.addresses:
            connection = socket.socket(family, kind, protocol)
            try:
                remaining = self.deadline - time.monotonic()
                if remaining <= 0:
                    raise TimeoutError()
                connection.settimeout(min(5, remaining))
                connection.connect(address)
                return connection
            except OSError as exc:
                error = exc
                connection.close()
        raise error


def fetch(url, limit, cancel):
    deadline = time.monotonic() + 20
    for _ in range(4):
        if cancel.is_set() or time.monotonic() >= deadline:
            raise TimeoutError()
        host, resource = target(url)
        connection = PublicConnection(host, deadline)
        # TLS/socket operations also have an idle timeout. Stop a slow response
        # at the total deadline even if it continuously dribbles header bytes.
        watchdog = Timer(max(0, deadline - time.monotonic()), connection.abort)
        watchdog.daemon = True
        watchdog.start()
        try:
            connection.request("GET", resource, headers={"Accept-Encoding": "identity",
                                                         "User-Agent": "MinecraftServerClient"})
            with connection.getresponse() as response:
                if response.status in {301, 302, 303, 307, 308}:
                    location = response.headers.get("Location")
                    if not location:
                        raise ValueError("Сайт вернул неполное перенаправление.")
                    url = urljoin(url, location)
                    continue
                if response.status != 200:
                    raise ValueError(f"Сайт вернул HTTP {response.status}.")
                encoding = response.headers.get("Content-Encoding", "identity").lower()
                if encoding != "identity":
                    raise ValueError("Сайт вернул сжатый ответ.")
                size = response.headers.get("Content-Length")
                if size is not None and (not size.isdecimal() or int(size) > limit):
                    raise ValueError("Ответ превышает лимит или имеет неверный размер.")
                transfer = response.headers.get("Transfer-Encoding")
                if transfer and (transfer.lower() != "chunked" or size is not None):
                    raise ValueError("Сайт вернул противоречивый формат передачи.")
                data = bytearray()
                while not cancel.is_set() and time.monotonic() < deadline:
                    chunk = response.read1(min(65536, limit + 1 - len(data)))
                    if not chunk:
                        if time.monotonic() >= deadline or cancel.is_set():
                            raise TimeoutError()
                        if size is not None and len(data) != int(size):
                            raise ValueError("Сайт закрыл соединение до конца загрузки.")
                        return host, response.headers.get_content_type(), bytes(data)
                    data.extend(chunk)
                    if len(data) > limit:
                        raise ValueError("Ответ превышает лимит.")
                raise TimeoutError()
        finally:
            watchdog.cancel()
            connection.close()
    raise ValueError("Слишком много перенаправлений.")


class VisibleText(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.hidden = None
        self.text = []

    def handle_starttag(self, tag, attrs):
        if tag in {"script", "style", "template", "noscript"} and self.hidden is None:
            self.hidden = tag

    def handle_endtag(self, tag):
        if tag == self.hidden:
            self.hidden = None

    def handle_data(self, data):
        if self.hidden is None and data.strip():
            self.text.append(data.strip())


def read_page(url, cancel):
    host, mime, data = fetch(url, READ_LIMIT, cancel)
    if (not mime.startswith("text/") and mime not in {"application/json", "application/xml"}
            or b"\0" in data):
        raise ValueError("Для чтения выберите текстовую страницу или исходник в режиме Raw.")
    text = data.decode("utf-8-sig", "replace")
    if mime == "text/html":
        parser = VisibleText()
        parser.feed(text)
        text = "\n".join(parser.text)
    return host, text[:16000]
