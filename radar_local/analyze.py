"""Analisa o site que o lead já tem: qualidade técnica, contatos, textos e cor da marca.
Só lê páginas públicas (uma página + o primeiro CSS), com timeout e identificação clara.
Bloqueia destinos locais/privados e mantém a verificação TLS; falhas viram diagnósticos sem derrubar o fluxo."""
import colorsys
import re
import socket
import ssl
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter
from datetime import date
from html.parser import HTMLParser

import safe_url

UA = "Mozilla/5.0 (compatible; RadarLocal/1.0)"
REDES = ("instagram.com", "facebook.com", "fb.com", "linktr.ee", "wa.me", "whatsapp.com", "beacons.ai",
         "bio.link", "linkin.bio", "tiktok.com", "youtube.com", "twitter.com", "x.com", "linkedin.com", "ifood.com.br")
CONSTRUCAO = re.compile(r"em constru[cç][aã]o|under construction|coming soon|domain (is )?for sale|dom[ií]nio.{0,20}venda|parked|account suspended", re.I)


def eh_rede_social(url):
    host = urllib.parse.urlparse(url if "//" in url else "//" + url).netloc.lower()
    return any(host == d or host.endswith("." + d) for d in REDES)


class _P(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.title = ""; self.meta = {}; self.h = []; self.links = []; self.imgs = 0; self.forms = 0
        self.css = []; self.styles = []; self.text = []; self.lis = []; self.paras = []
        self._tag = None; self._buf = []; self._skip = 0; self.viewport = False; self.generator = ""
        self.inline_colors = []; self.sect_heading = ""; self.lists_after = {}

    def handle_starttag(self, tag, a):
        a = {k: (v or "") for k, v in a}
        if tag in ("script", "noscript"):
            self._skip += 1
        if tag == "style":
            self._tag = "style"; self._buf = []
        if tag in ("title", "h1", "h2", "h3", "li", "p"):
            self._tag = tag; self._buf = []
        if tag == "meta":
            n = (a.get("name") or a.get("property") or "").lower()
            self.meta[n] = a.get("content", "")
            if n == "viewport":
                self.viewport = True
            if n == "generator":
                self.generator = a.get("content", "")
        if tag == "link" and "stylesheet" in a.get("rel", "").lower() and a.get("href"):
            self.css.append(a["href"])
        if tag == "link" and "icon" in a.get("rel", "").lower():
            self.meta.setdefault("icon", a.get("href", ""))
        if tag == "a" and a.get("href"):
            self.links.append(a["href"])
        if tag == "img":
            self.imgs += 1
        if tag == "form":
            self.forms += 1
        if a.get("style"):
            self.inline_colors += re.findall(r"#[0-9a-fA-F]{6}\b", a["style"])

    def handle_endtag(self, tag):
        if tag in ("script", "noscript") and self._skip:
            self._skip -= 1
        if self._tag == tag:
            txt = re.sub(r"\s+", " ", "".join(self._buf)).strip()
            if tag == "style":
                self.styles.append("".join(self._buf))
            elif tag == "title":
                self.title = txt
            elif tag in ("h1", "h2", "h3") and txt:
                self.h.append((tag, txt)); self.sect_heading = txt
            elif tag == "li" and 3 <= len(txt) <= 60:
                self.lis.append((self.sect_heading, txt))
            elif tag == "p" and len(txt) >= 60:
                self.paras.append((self.sect_heading, txt))
            self._tag = None; self._buf = []

    def handle_data(self, d):
        if self._skip:
            return
        if self._tag:
            self._buf.append(d)


def _abrir(url, timeout):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Language": "pt-BR,pt;q=0.9"})
    t0 = time.time()
    r = safe_url.abrir_url_publica(req, timeout, ssl.create_default_context())
    corpo = r.read(1_500_000)
    return r, corpo, int((time.time() - t0) * 1000)


def _decodificar(corpo, resp):
    cs = resp.headers.get_content_charset()
    if not cs:
        m = re.search(rb"charset=[\"']?([\w-]+)", corpo[:2048])
        cs = m.group(1).decode() if m else "utf-8"
    try:
        return corpo.decode(cs, errors="replace")
    except LookupError:
        return corpo.decode("utf-8", errors="replace")


def cor_da_marca(hexes):
    """Cor mais frequente que não seja cinza/branco/preto. Devolve '#rrggbb' ou ''."""
    c = Counter(h.lower() for h in hexes)
    for hx, _ in c.most_common(30):
        r, g, b = (int(hx[i:i + 2], 16) / 255 for i in (1, 3, 5))
        h, l, s = colorsys.rgb_to_hls(r, g, b)
        if s >= .28 and .2 <= l <= .75:
            return hx
    return ""


def analisar(url, timeout=12, buscar_css=True):
    """Devolve um dict com tudo que foi possível ler. Nunca levanta exceção."""
    if not url:
        return dict(ok=False, motivo="sem_url", problemas=[], score=0)
    if "//" not in url:
        url = "http://" + url
    out = dict(url=url, ok=False, https=url.lower().startswith("https://"), cert_ok=None, status=None, ms=None, bytes=0,
               problemas=[], score=0, titulo="", descricao="", h1=[], whatsapp="", emails=[], telefones=[],
               instagram="", facebook="", formulario=False, imagens=0, viewport=False, gerador="",
               ano_copyright=None, servicos=[], sobre="", cor_marca="", og_image="", rede_social=eh_rede_social(url))
    if out["rede_social"]:
        out["problemas"].append(dict(g=2, t="O 'site' é uma rede social ou página de links, não um site próprio."))
        return out
    try:
        resp, corpo, ms = _abrir(url, timeout)
        out["ms"] = ms
        if url.lower().startswith("https://"):
            out["cert_ok"] = True
    except urllib.error.HTTPError as e:
        out["status"] = e.code
        out["problemas"].append(dict(g=3, t=f"O site respondeu com erro {e.code}."))
        return _fechar(out)
    except safe_url.URLBloqueada as e:
        out["problemas"].append(dict(g=3, t=str(e)))
        return _fechar(out)
    except (ssl.SSLError, urllib.error.URLError) as e:
        motivo = getattr(e, "reason", e)
        if isinstance(motivo, ssl.SSLError):
            out["cert_ok"] = False
            out["problemas"].append(dict(g=3, t="O certificado HTTPS é inválido; a conexão foi interrompida."))
        else:
            msg = "demorou demais para responder" if isinstance(motivo, (socket.timeout, TimeoutError)) else "não abriu (domínio inexistente ou servidor fora do ar)"
            out["problemas"].append(dict(g=3, t=f"O site {msg}."))
        return _fechar(out)
    except (socket.timeout, TimeoutError):
        out["problemas"].append(dict(g=3, t="O site demorou demais para responder."))
        return _fechar(out)
    except Exception as e:
        out["problemas"].append(dict(g=3, t=f"Não foi possível abrir o site ({type(e).__name__})."))
        return _fechar(out)

    out["ok"] = True; out["status"] = resp.status; out["bytes"] = len(corpo)
    final = resp.geturl(); out["url_final"] = final; out["https"] = final.startswith("https")
    html = _decodificar(corpo, resp)
    p = _P()
    try:
        p.feed(html)
    except Exception:
        pass  # HTML quebrado é comum; usamos o que foi lido

    out.update(titulo=p.title, descricao=p.meta.get("description", ""), viewport=p.viewport, gerador=p.generator,
               imagens=p.imgs, formulario=p.forms > 0, og_image=urllib.parse.urljoin(final, p.meta.get("og:image", "")) if p.meta.get("og:image") else "",
               h1=[t for tg, t in p.h if tg == "h1"][:3])
    for l in p.links:
        ll = l.lower()
        m = re.search(r"(?:wa\.me/|api\.whatsapp\.com/send\?phone=|whatsapp://send\?phone=)(\+?\d{10,15})", ll)
        if m and not out["whatsapp"]:
            out["whatsapp"] = re.sub(r"\D", "", m.group(1))
        if ll.startswith("mailto:"):
            e = ll[7:].split("?")[0].strip()
            if e and e not in out["emails"]:
                out["emails"].append(e)
        if ll.startswith("tel:"):
            t = re.sub(r"\D", "", ll[4:])
            if t and t not in out["telefones"]:
                out["telefones"].append(t)
        if "instagram.com/" in ll and not out["instagram"] and not re.search(r"instagram\.com/(p|reel|explore|accounts)/", ll):
            out["instagram"] = l
        if "facebook.com/" in ll and not out["facebook"] and "sharer" not in ll:
            out["facebook"] = l
    for e in re.findall(r"[\w.+-]+@[\w-]+\.[\w.-]+", html):
        e = e.lower()
        if e not in out["emails"] and not e.endswith((".png", ".jpg", ".webp", ".svg")) and len(out["emails"]) < 3:
            out["emails"].append(e)
    anos = [int(a) for a in re.findall(r"(?:©|&copy;|copyright)[^0-9]{0,30}((?:19|20)\d{2})", html, re.I)]
    out["ano_copyright"] = max(anos) if anos else None

    # conteúdo reaproveitável
    chaves = re.compile(r"servi[cç]o|tratamento|especialidade|[aá]rea|atua[cç][aã]o|o que fazemos|produto", re.I)
    lis = [t for h, t in p.lis if chaves.search(h)]
    out["servicos"] = list(dict.fromkeys(lis))[:8]
    sobre = [t for h, t in p.paras if re.search(r"sobre|quem|hist[oó]ria|conhe[cç]a", h, re.I)] or [t for h, t in p.paras]
    out["sobre"] = (sobre[0][:320] if sobre else "")

    # cor da marca: theme-color, CSS inline e primeiro CSS externo
    hexes = list(p.inline_colors)
    tc = p.meta.get("theme-color", "")
    if re.fullmatch(r"#[0-9a-fA-F]{6}", tc or ""):
        hexes += [tc] * 5
    for st in p.styles:
        hexes += re.findall(r"#[0-9a-fA-F]{6}\b", st)
    if p.css and buscar_css:
        try:
            css_url = urllib.parse.urljoin(final, p.css[0])
            r2, c2, _ = _abrir(css_url, 6)
            hexes += re.findall(r"#[0-9a-fA-F]{6}\b", c2[:300_000].decode("utf-8", "replace"))
        except Exception:
            pass
    out["cor_marca"] = cor_da_marca(hexes)

    if CONSTRUCAO.search(html[:20000]):
        out["problemas"].append(dict(g=3, t="O site parece estar em construção, suspenso ou à venda."))
    return _fechar(out)


def _fechar(o):
    """Transforma sinais em problemas legíveis e calcula a nota (0 a 100) do site atual."""
    pr = o["problemas"]
    if not o["ok"]:
        o["score"] = 0
        return o
    nota = 100
    def add(g, t, pen):
        nonlocal nota
        pr.append(dict(g=g, t=t)); nota -= pen
    if not o["https"]:
        add(3, "Sem HTTPS: navegadores mostram 'não seguro' para quem visita.", 20)
    elif o["cert_ok"] is False:
        add(3, "Certificado de segurança inválido ou vencido (o navegador avisa o visitante).", 25)
    if not o["viewport"]:
        add(3, "Não está adaptado ao celular (sem configuração de viewport).", 25)
    if o["ms"] and o["ms"] > 6000:
        add(2, f"Muito lento para abrir ({o['ms']/1000:.1f}s).", 20)
    elif o["ms"] and o["ms"] > 3000:
        add(1, f"Lento para abrir ({o['ms']/1000:.1f}s).", 10)
    if o["bytes"] >= 1_400_000:
        add(1, "Página muito pesada (pode travar em 4G).", 8)
    if not o["titulo"]:
        add(1, "Sem título de página (prejudica o Google).", 5)
    if not o["descricao"]:
        add(1, "Sem descrição para o Google.", 5)
    if not o["whatsapp"]:
        add(2, "Sem botão de WhatsApp: o cliente precisa procurar como entrar em contato.", 10)
    if o["ano_copyright"] and o["ano_copyright"] <= date.today().year - 3:
        add(1, f"Rodapé com © {o['ano_copyright']}: passa impressão de site abandonado.", 10)
    if o["imagens"] == 0:
        add(1, "Quase sem imagens.", 5)
    o["score"] = max(0, min(100, nota))
    pr.sort(key=lambda x: -x["g"])
    return o



