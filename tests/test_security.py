import socket
import sys
import unittest
import urllib.request
from pathlib import Path
from unittest.mock import patch

APP = Path(__file__).resolve().parents[1] / "radar_local"
sys.path.insert(0, str(APP))

import analyze
import niches
import safe_url
import sitegen


def dns_result(address):
    return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (address, 80))]


class SafeURLTests(unittest.TestCase):
    def test_rejects_non_http_schemes_and_credentials(self):
        for value in ("file:///etc/passwd", "ftp://example.com/file", "javascript:alert(1)",
                      "https://user:pass@example.com/"):
            with self.subTest(value=value), self.assertRaises(safe_url.URLBloqueada):
                safe_url.validar_url_publica(value)

    def test_rejects_local_and_reserved_ip_addresses(self):
        for value in ("http://127.0.0.1/", "http://10.0.0.8/", "http://169.254.169.254/",
                      "http://[::1]/", "http://localhost/"):
            with self.subTest(value=value), self.assertRaises(safe_url.URLBloqueada):
                safe_url.validar_url_publica(value)

    def test_rejects_domain_resolving_to_private_ip(self):
        with patch.object(safe_url.socket, "getaddrinfo", return_value=dns_result("192.168.1.20")):
            with self.assertRaises(safe_url.URLBloqueada):
                safe_url.validar_url_publica("https://empresa.example/")

    def test_rejects_mixed_public_and_private_dns_answers(self):
        answers = dns_result("8.8.8.8") + dns_result("10.0.0.1")
        with patch.object(safe_url.socket, "getaddrinfo", return_value=answers):
            with self.assertRaises(safe_url.URLBloqueada):
                safe_url.validar_url_publica("https://empresa.example/")

    def test_accepts_public_domain(self):
        with patch.object(safe_url.socket, "getaddrinfo", return_value=dns_result("8.8.8.8")):
            self.assertEqual(safe_url.validar_url_publica("https://empresa.example/"), "https://empresa.example/")

    def test_redirect_to_private_ip_is_rejected(self):
        handler = safe_url.RedirecionadorSeguro()
        with self.assertRaises(safe_url.URLBloqueada):
            handler.redirect_request(urllib.request.Request("https://empresa.example/"), None, 302, "Found", {}, "http://127.0.0.1/privado")

    def test_file_url_is_reported_without_reading_local_file(self):
        result = analyze.analisar("file:///etc/passwd")
        self.assertFalse(result["ok"])
        self.assertTrue(any("HTTP" in item["t"] for item in result["problemas"]))


class HTMLSafetyTests(unittest.TestCase):
    def test_generated_site_escapes_untrusted_text_and_rejects_javascript_map_link(self):
        attack = '<script>alert("xss")</script>'
        preset = niches.preset("generico", attack, tipo_rotulo="Serviço")
        business = {
            "nome": attack,
            "preset": preset,
            "tema": niches.tema(preset["hue"], preset["mode"]),
            "local": "",
            "endereco": attack,
            "maps_url": "javascript:alert(1)",
            "servicos": [attack + "::" + attack],
            "resumo": attack,
            "imagens": {"creditos": [{"url": "javascript:alert(2)", "fotografo": attack}]},
            "demo_banner": True,
        }
        page = sitegen.render(business)
        self.assertNotIn('<script>alert("xss")</script>', page)
        self.assertNotIn("javascript:alert", page)
        self.assertIn("&lt;script&gt;alert(&quot;xss&quot;)&lt;/script&gt;", page)
        self.assertIn('name="robots" content="noindex,nofollow"', page)


if __name__ == "__main__":
    unittest.main()


