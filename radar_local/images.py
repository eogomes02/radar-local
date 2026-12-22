"""Imagens: fotos do cliente (se houver) > Pexels (banco gratuito, chave grátis) > arte gerada (sempre funciona).
Nada aqui derruba a geração do site: qualquer falha cai para a arte gerada."""
import hashlib
import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

CACHE = Path(__file__).parent / "cache"
EXT_OK = {".jpg", ".jpeg", ".png", ".webp"}


def _get(url, headers=None, timeout=15):
    req = urllib.request.Request(url, headers=headers or {"User-Agent": "RadarLocal/1.0"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def pexels(queries, key, quantidade=6):
    """Busca fotos no Pexels. Cache de 7 dias (a cota grátis é de 200 pedidos/hora)."""
    if not key:
        return [], "sem chave do Pexels"
    CACHE.mkdir(exist_ok=True)
    fotos, aviso = [], ""
    for q in queries[:3]:
        arq = CACHE / ("px_" + hashlib.sha1(q.encode()).hexdigest()[:16] + ".json")
        dados = None
        if arq.exists() and time.time() - arq.stat().st_mtime < 7 * 86400:
            dados = json.loads(arq.read_text(encoding="utf-8"))
        else:
            url = "https://api.pexels.com/v1/search?" + urllib.parse.urlencode(
                {"query": q, "per_page": 10, "orientation": "landscape", "locale": "pt-BR"})
            try:
                dados = json.loads(_get(url, {"Authorization": key, "User-Agent": "RadarLocal/1.0"}))
                arq.write_text(json.dumps(dados), encoding="utf-8")
            except urllib.error.HTTPError as e:
                aviso = {401: "chave do Pexels inválida", 429: "limite do Pexels atingido (200/hora)"}.get(e.code, f"Pexels HTTP {e.code}")
                if e.code in (401, 429):
                    break
                continue
            except Exception as e:
                aviso = f"Pexels indisponível ({type(e).__name__})"
                break
        for p in dados.get("photos", []):
            s = p.get("src", {})
            fotos.append(dict(grande=s.get("large2x") or s.get("large"), media=s.get("large") or s.get("medium"),
                              fotografo=p.get("photographer", ""), url=p.get("url", "https://www.pexels.com"),
                              alt=p.get("alt") or "Imagem ilustrativa"))
        if len(fotos) >= quantidade:
            break
    return fotos[:quantidade], aviso


def fotos_do_cliente(pasta):
    """Se existir uma pasta com fotos reais do cliente, elas têm prioridade sobre qualquer banco de imagens."""
    p = Path(pasta)
    if not p.is_dir():
        return []
    return sorted(f for f in p.iterdir() if f.suffix.lower() in EXT_OK)


def baixar(url, destino_dir, nome):
    """Baixa a imagem para dentro da pasta do site (mais rápido e não depende do banco). Falhou? usa a URL remota."""
    try:
        dados = _get(url, timeout=20)
        if len(dados) < 2000:
            raise ValueError("arquivo muito pequeno")
        ext = ".jpg"
        Path(destino_dir).mkdir(parents=True, exist_ok=True)
        (Path(destino_dir) / (nome + ext)).write_bytes(dados)
        return f"img/{nome}{ext}"
    except Exception:
        return url


def arte(seed, c1, c2, c3, tipo=0):
    """Imagem abstrata (SVG embutido) nas cores do tema. Usada quando não há foto."""
    h = int(hashlib.sha1(seed.encode()).hexdigest(), 16)
    r = lambda i, a, b: a + (h >> (i * 5)) % (b - a)
    if tipo % 3 == 0:  # ondas
        shapes = "".join(
            f"<path d='M0 {r(k,240,420)} C 220 {r(k+1,100,300)}, 420 {r(k+2,400,620)}, 800 {r(k+3,200,420)} L800 800 L0 800Z' "
            f"fill='{c}' opacity='{o}'/>" for k, (c, o) in enumerate(((c2, .55), (c3, .45), (c1, .85))))
    elif tipo % 3 == 1:  # círculos
        shapes = "".join(
            f"<circle cx='{r(k,100,700)}' cy='{r(k+1,100,700)}' r='{r(k+2,120,320)}' fill='{c}' opacity='{o}'/>"
            for k, (c, o) in enumerate(((c2, .5), (c3, .45), (c1, .8), (c2, .35))))
    else:  # faixas diagonais
        shapes = "".join(
            f"<rect x='{-200 + k * 190}' y='-100' width='{r(k,80,170)}' height='1100' fill='{c}' opacity='{o}' transform='rotate(24 400 400)'/>"
            for k, (c, o) in enumerate(((c2, .5), (c3, .4), (c1, .8), (c2, .3), (c3, .5), (c1, .6))))
    svg = (f"<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 800 800' preserveAspectRatio='xMidYMid slice'>"
           f"<rect width='800' height='800' fill='{c1}'/>{shapes}</svg>")
    return "data:image/svg+xml;utf8," + urllib.parse.quote(svg, safe="/:=")

