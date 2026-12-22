"""Validação de destinos externos usados ao analisar sites de leads."""
import ipaddress
import socket
import urllib.parse
import urllib.request


class URLBloqueada(ValueError):
    """O destino não é uma URL pública HTTP(S) segura para consultar."""


def validar_url_publica(url):
    """Aceita HTTP(S) público e rejeita arquivos, credenciais e redes privadas."""
    try:
        partes = urllib.parse.urlsplit(url)
        host = partes.hostname
        porta = partes.port
    except (TypeError, ValueError) as e:
        raise URLBloqueada("URL inválida.") from e
    if partes.scheme.lower() not in ("http", "https"):
        raise URLBloqueada("Somente sites públicos HTTP ou HTTPS podem ser analisados.")
    if not host or partes.username is not None or partes.password is not None:
        raise URLBloqueada("A URL precisa ter um endereço público válido, sem usuário ou senha.")
    if porta is not None and not 1 <= porta <= 65535:
        raise URLBloqueada("Porta inválida na URL.")
    host = host.rstrip(".").lower()
    if not host or host == "localhost" or host.endswith(".localhost") or host.endswith(".local"):
        raise URLBloqueada("Endereços locais ou privados não podem ser analisados.")
    try:
        enderecos = {ipaddress.ip_address(host.split("%", 1)[0])}
    except ValueError:
        try:
            enderecos = {
                ipaddress.ip_address(info[4][0].split("%", 1)[0])
                for info in socket.getaddrinfo(host, porta or (443 if partes.scheme == "https" else 80), type=socket.SOCK_STREAM)
            }
        except (OSError, ValueError) as e:
            raise URLBloqueada("Não foi possível confirmar que o endereço é público.") from e
    if not enderecos or any(not ip.is_global for ip in enderecos):
        raise URLBloqueada("Endereços locais ou privados não podem ser analisados.")
    return url


class RedirecionadorSeguro(urllib.request.HTTPRedirectHandler):
    """Revalida cada destino antes de seguir um redirecionamento HTTP."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        validar_url_publica(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def abrir_url_publica(req, timeout, context):
    validar_url_publica(req.full_url)
    opener = urllib.request.build_opener(
        RedirecionadorSeguro(),
        urllib.request.HTTPSHandler(context=context),
    )
    return opener.open(req, timeout=timeout)


