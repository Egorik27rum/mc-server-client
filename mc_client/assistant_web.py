"""Read bounded public HTTPS responses without a proxy or DNS re-resolution."""

import base64
import json
from html.parser import HTMLParser
from http.client import HTTPSConnection
from ipaddress import ip_address, ip_network
import socket
from threading import Timer
import time
from urllib.parse import quote, urlencode, urljoin, urlsplit
from xml.etree import ElementTree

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


def search_web(query, cancel):
    query = query.strip()
    if not query or len(query) > 400:
        raise ValueError("Поисковый запрос должен содержать от 1 до 400 символов.")
    url = "https://www.bing.com/search?" + urlencode({"format": "rss", "q": query})
    _, _, data = fetch(url, READ_LIMIT, cancel)
    if b"<!DOCTYPE" in data.upper() or b"<!ENTITY" in data.upper():
        raise ValueError("Недопустимый формат результатов поиска.")
    items = ElementTree.fromstring(data).findall("./channel/item")[:8]
    results = []
    for item in items:
        link = item.findtext("link", "")
        try:
            target(link)
        except ValueError:
            continue
        title = item.findtext("title", "")[:300]
        description = item.findtext("description", "")[:450]
        results.append(f"{title}\n{link}\n{description}")
    return "\n\n".join(results) or "Поиск не нашёл публичных HTTPS-результатов."


def github_repository(url, cancel):
    host, _ = target(url)
    parts = urlsplit(url).path.strip("/").split("/")
    if host != "github.com" or len(parts) != 2:
        return None
    if not all(part and all(c.isascii() and (c.isalnum() or c in "._-") for c in part)
               and part not in {".", ".."} for part in parts):
        return None
    endpoint = "https://api.github.com/repos/" + "/".join(parts)
    _, _, data = fetch(endpoint, READ_LIMIT, cancel)
    repository = json.loads(data)
    if not isinstance(repository, dict) or "default_branch" not in repository:
        return None
    _, _, data = fetch(endpoint + "/contents", READ_LIMIT, cancel)
    files = json.loads(data)
    if not isinstance(files, list):
        files = []
    entries = [f"{entry['type']} {entry['name']} {entry.get('download_url') or entry.get('html_url')}"
               for entry in files[:60]]
    readme = ""
    if any(entry["name"].lower().startswith("readme") for entry in files):
        _, _, data = fetch(endpoint + "/readme", READ_LIMIT, cancel)
        value = json.loads(data)
        if value.get("encoding") == "base64":
            readme = base64.b64decode(value["content"]).decode("utf-8", "replace")
    metadata = f"{url}\n{repository.get('description') or ''}\nВетка: {repository['default_branch']}"
    return host, "\n".join([metadata, *entries, "", readme])[:16000]


def read_page(url, cancel):
    repo = github_repository(url, cancel)
    if repo is not None:
        return repo
    parts = urlsplit(url)
    path = parts.path.strip("/").split("/")
    if parts.netloc == "github.com" and len(path) >= 5 and path[2] == "blob":
        url = "https://raw.githubusercontent.com/" + "/".join(path[:2] + path[3:])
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
