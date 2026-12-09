import socket
from email.message import Message
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
import unittest
from unittest.mock import MagicMock, patch

from mc_client.assistant import permission
from mc_client.assistant_skills import installed_skills, load_skill
from mc_client.assistant_web import PublicConnection, fetch, public_addresses, target


class InternetTest(unittest.TestCase):
    def test_url_validation(self):
        for url in ("http://example.org", "https://user@example.org", "https://example.org:8443",
                    "https://localhost/", "https://example.org\\@evil.org", "https://foo.org/a\nb"):
            with self.subTest(url=url), self.assertRaises(ValueError):
                target(url)
        self.assertEqual(target("https://example.org/a%20b?q=x"), ("example.org", "/a%20b?q=x"))

    def test_mixed_dns_answers_fail_closed(self):
        public = (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("8.8.8.8", 443))
        for ip in ("127.0.0.1", "169.254.169.254", "10.0.0.1", "::ffff:8.8.8.8", "2002:7f00:1::"):
            record = (*public[:4], (ip, 443))
            with self.subTest(ip=ip), patch("socket.getaddrinfo", return_value=[public, record]):
                with self.assertRaises(ValueError):
                    public_addresses("public.example")

    def test_connection_dials_only_validated_address(self):
        public = (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("8.8.8.8", 443))
        with patch("socket.getaddrinfo", return_value=[public]) as resolve, patch("socket.socket") as make:
            with patch("mc_client.assistant_web.time.monotonic", return_value=0):
                connection = PublicConnection("public.example", 20)
                connection.connect_address(("public.example", 443), 5, None)
        resolve.assert_called_once()
        make.return_value.connect.assert_called_once_with(("8.8.8.8", 443))
        self.assertEqual(connection.host, "public.example")

    @staticmethod
    def response(status, content, **headers):
        response = MagicMock(status=status)
        response.__enter__.return_value = response
        response.read1.side_effect = [content, b""]
        response.headers = Message()
        for name, value in headers.items():
            response.headers[name.replace("_", "-")] = value
        return response

    def test_each_redirect_rechecks_network(self):
        redirect = self.response(302, b"", Location="https://127.0.0.1/private")
        with patch("mc_client.assistant_web.public_addresses", side_effect=[[], ValueError("private")]) as dns:
            with patch.object(PublicConnection, "request"), patch.object(PublicConnection, "getresponse",
                                                                        return_value=redirect):
                with self.assertRaisesRegex(ValueError, "private"):
                    fetch("https://example.org/", 100, Event())
        self.assertEqual([call.args[0] for call in dns.call_args_list], ["example.org", "127.0.0.1"])

    def test_truncation_and_size_limit(self):
        for headers, body in (({"Content_Length": "5"}, b"xx"), ({}, b"123456")):
            response = self.response(200, body, **headers)
            with patch("mc_client.assistant_web.public_addresses", return_value=[]):
                with patch.object(PublicConnection, "request"), patch.object(PublicConnection, "getresponse",
                                                                            return_value=response):
                    with self.assertRaises(ValueError):
                        fetch("https://example.org/", 5, Event())

    def test_download_permissions(self):
        self.assertEqual(permission("read-only", "web_read"), "allow")
        self.assertEqual(permission("read-only", "web_download"), "deny")
        self.assertEqual(permission("confirm", "web_download"), "confirm")
        self.assertEqual(permission("full", "web_download"), "allow")


class SkillTest(unittest.TestCase):
    def test_local_discovery_and_relevance(self):
        with TemporaryDirectory() as folder:
            home = Path(folder)
            for root, name in ((".agents", "minecraft"), (".agents", "unrelated"), (".codex", "private")):
                location = home / root / "skills" / name
                location.mkdir(parents=True)
                description = "Minecraft operations" if name == "minecraft" else "Other tasks"
                (location / "SKILL.md").write_text(
                    f"---\nname: {name}\ndescription: {description}\n---\nInstructions.", encoding="utf-8")
                (location / "script.py").write_text("raise RuntimeError()", encoding="utf-8")
            skills = installed_skills(home)
            self.assertEqual([(skill.name, skill.suggested) for skill in skills],
                             [("minecraft", True), ("unrelated", False)])
            with self.assertRaises(ValueError):
                load_skill(home / ".agents/skills/minecraft/script.py", "manual")
