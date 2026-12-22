"""Gerador de site de uma página: tipografia forte, layout por nicho, motion com fallback seguro.
Entrada: dict 'biz' (veja render). Saída: HTML completo, autocontido (só Google Fonts como recurso externo).
Se o JavaScript falhar, ou o visitante preferir menos movimento, todo o conteúdo continua visível."""
import html
import json
import re
from datetime import date
from urllib.parse import quote, urlsplit

import images
import niches

esc = lambda v: html.escape(str(v if v is not None else ""), quote=True)


def _http_url(value):
    """Aceita somente links HTTP(S) absolutos em campos importados ou externos."""
    try:
        u = urlsplit(str(value or ""))
        if u.scheme.lower() in ("http", "https") and u.hostname and u.username is None and u.password is None:
            return str(value)
    except (TypeError, ValueError):
        pass
    return ""


def _fonts_url(f):
    def fam(nome, spec):
        return nome.replace(" ", "+") + (":" + spec if spec else "")
    return ("https://fonts.googleapis.com/css2?family=" + fam(f["head"], f["hspec"]) + "&family=" + fam(f["body"], f["bspec"]) + "&display=swap")


def _on(hexcolor):
    r, g, b = (int(hexcolor[i:i + 2], 16) / 255 for i in (1, 3, 5))
    return "#101214" if niches.contraste((r, g, b), (0.06, 0.07, 0.08)) >= niches.contraste((r, g, b), (1, 1, 1)) else "#ffffff"


def _num_br(x, dec=1):
    return f"{float(x):.{dec}f}".replace(".", ",")


def resumo_endereco(b):
    e = b.get("endereco", "")
    return ", ".join(e.split(",")[:2]).strip() if e else ""


def render(b):
    """b: nome, preset, tema, local, cidade, bairro, endereco, whatsapp, telefone, email, instagram, horario[list],
    nota, avaliacoes, maps_url, resumo, servicos[list 'nome::desc'], imagens{hero,gal[],creditos[],ilustrativas},
    demo_banner(bool), variante(str|'')."""
    p, t = b["preset"], b["tema"]
    f = niches.FONTES[p["fonte"]]
    variante = b.get("variante") or p["hero"]
    nome, local = b["nome"], b.get("local", "")
    num = b.get("whatsapp", "")
    wa = f"https://wa.me/{num}?text={quote(p['msg'].replace('{nome}', nome))}" if num else "#local"
    maps = _http_url(b.get("maps_url")) or ("https://www.google.com/maps/search/?api=1&query=" + quote(f"{nome} {b.get('endereco', '')}".strip()))
    lead = (b.get("lead_text") or p["lead"]).replace("{local}", local).replace("  ", " ").strip()
    l1, l2 = b.get("hero_t") or p["hero_t"]
    cta = p["cta"]
    on_accent = _on(t["accent"])

    tokens = (f":root{{--bg:{t['bg']};--ink:{t['ink']};--muted:{t['muted']};--soft:{t['soft']};--line:{t['line']};"
              f"--brand:{t['brand']};--on-brand:{t['on_brand']};--accent:{t['accent']};--on-accent:{on_accent};"
              f"--head:'{f['head']}',{f['fh']};--body:'{f['body']}',{f['fb']};--hw:{f['hw']}}}")

    # ---- imagens (sempre há fallback)
    im = b.get("imagens") or {}
    art = lambda i: images.arte(nome + str(i), t["brand"], t["soft"] if t["mode"] == "light" else t["line"], t["accent"], i)
    hero_src = im.get("hero") or art(0)
    gal = list(im.get("gal") or [])
    while len(gal) < 4:
        gal.append(art(len(gal) + 1))

    def img(src, alt, i=0, extra=""):
        return f'<img src="{esc(src)}" data-fb="{esc(art(i + 7))}" alt="{esc(alt)}" loading="{"eager" if i == 0 else "lazy"}" decoding="async" {extra}>'

    # ---- serviços
    servs = [s.partition("::") for s in b["servicos"]][:8]
    itens = "".join(
        f'<li class="rv" data-img="{esc(gal[i % len(gal)])}"><h3>{esc(n)}</h3><p>{esc(d)}</p></li>' for i, (n, _, d) in enumerate(servs))
    faixa = "".join(f"<span>{esc(n)}</span><i class='sep'></i>" for n, _, _ in servs) * 2

    # ---- fatos reais (nada inventado)
    nota, aval = b.get("nota"), b.get("avaliacoes") or 0
    fatos = []
    if nota:
        fatos.append(f"Nota {_num_br(nota)} no Google")
    if b.get("endereco"):
        fatos.append(esc(b.get("bairro") or resumo_endereco(b)))
    fatos.append("Resposta pelo WhatsApp")
    fatos_html = "".join(f"<li>{x}</li>" for x in fatos[:3])
    badge = f'<span class="hero__badge">Nota {_num_br(nota)} · {aval} avaliações no Google</span>' if nota and aval else ""

    pilares = []
    if b.get("endereco"):
        pilares.append(("Fácil de encontrar", resumo_endereco(b) or b["endereco"]))
    if nota and aval:
        pilares.append(("Reputação no Google", f"Nota {_num_br(nota)} em {aval} avaliações de clientes."))
    if b.get("horario"):
        pilares.append(("Horários definidos", "Confira os dias e horários de atendimento mais abaixo."))
    pilares.append(("Resposta rápida", "Fale pelo WhatsApp e combine tudo sem sair de casa."))
    pilares = pilares[:3]
    pil_html = "".join(f'<div class="pillar rv"><h3>{esc(a)}</h3><p>{esc(c)}</p></div>' for a, c in pilares)
    sobre = b.get("resumo") or f"{nome} atende {local or 'na sua região'}. Tire dúvidas, peça informações e combine o seu atendimento direto pelo WhatsApp."
    contadores = ""
    if nota and aval:
        contadores = (f'<div class="counters rv"><div class="count"><b data-count="{float(nota):.1f}" data-dec="1">{_num_br(nota)}</b><span>nota no Google</span></div>'
                      f'<div class="count"><b data-count="{int(aval)}" data-dec="0">{int(aval)}</b><span>avaliações</span></div></div>')

    passos = "".join(f'<div class="step rv"><h3>{esc(a)}</h3><p>{esc(c)}</p></div>' for a, c in niches.PASSOS)
    faq = [p["faq0"]] + niches.FAQ_COMUM
    faq_html = "".join(
        f'<div class="q rv"><button type="button" aria-expanded="false"><span>{esc(q)}</span><i class="ico" aria-hidden="true"></i></button>'
        f'<div class="ans"><div><p>{esc(a)}</p></div></div></div>' for q, a in faq)

    horas = ""
    if b.get("horario"):
        linhas = []
        for ln in b["horario"]:
            d, _, h = ln.partition(": ")
            linhas.append(f"<tr><td>{esc(d)}</td><td>{esc(h)}</td></tr>")
        horas = f'<table class="hours"><tbody>{"".join(linhas)}</tbody></table>'
    mapa = ""
    if b.get("endereco"):
        q = quote(f"{nome} {b['endereco']}")
        mapa = (f'<div class="map rv"><iframe loading="lazy" title="Mapa: {esc(nome)}" referrerpolicy="no-referrer-when-downgrade" '
                f'src="https://www.google.com/maps?q={q}&output=embed"></iframe></div>')

    cred = ""
    if im.get("creditos"):
        vistos, partes = set(), []
        for c in im["creditos"]:
            foto_url = _http_url(c.get("url"))
            if foto_url and foto_url not in vistos and len(partes) < 4:
                vistos.add(foto_url)
                partes.append(f'<a href="{esc(foto_url)}" rel="noopener noreferrer">{esc(c.get("fotografo") or "Pexels")}</a>')
        cred = "Fotos ilustrativas: " + ", ".join(partes) + " via <a href=\"https://www.pexels.com\" rel=\"noopener\">Pexels</a>."
    elif im.get("ilustrativas"):
        cred = "Imagens ilustrativas."

    banner = (f'<div class="demo">Demonstração criada para {esc(nome)}</div>' if b.get("demo_banner", True) else "")
    desc = f"{p['label']} {local}. {cta} pelo WhatsApp.".replace("  ", " ")
    ld = {"@context": "https://schema.org", "@type": p["schema"], "name": nome, "description": desc}
    if b.get("endereco"):
        ld["address"] = b["endereco"]
    if num:
        ld["telephone"] = "+" + num
    ld_json = json.dumps(ld, ensure_ascii=False).replace("</", "<\\/")
    ig = ""
    if b.get("instagram"):
        h = b["instagram"].strip().rstrip("/").split("/")[-1].lstrip("@")
        ig = f'<a href="https://instagram.com/{esc(h)}" rel="noopener">Instagram @{esc(h)}</a>'
    noindex = '<meta name="robots" content="noindex,nofollow">' if b.get("demo_banner", True) else ""

    return f"""<!DOCTYPE html>
<html lang="pt-BR">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(nome)} | {esc(p['label'])} {esc(local)}</title>
<meta name="description" content="{esc(desc)}">
{noindex}
<meta property="og:title" content="{esc(nome)}"><meta property="og:description" content="{esc(desc)}"><meta property="og:type" content="website">
<meta name="theme-color" content="{t['bg']}">
<link rel="preconnect" href="https://fonts.googleapis.com"><link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link rel="stylesheet" href="{_fonts_url(f)}">
<script>document.documentElement.className+=' js'</script>
<style>{tokens}{CSS}</style>
<script type="application/ld+json">{ld_json}</script>
</head>
<body class="v-{variante}">
<div class="progress" aria-hidden="true"></div>
{banner}
<header class="nav"><div class="wrap">
  <a class="brand" href="#topo">{esc(nome)}</a>
  <nav aria-label="Seções"><a href="#sobre">Sobre</a><a href="#servicos">Serviços</a><a href="#faq">Dúvidas</a><a href="#local">Local</a></nav>
  <a class="btn btn--sm" data-mag href="{esc(wa)}"><span>{esc(cta)}</span></a>
</div></header>
<main id="topo">
<section class="hero"><div class="wrap hero__grid">
  <div class="hero__copy">
    <p class="hero__tag">{esc(p['label'])} {esc(local)}</p>
    <h1 class="split" data-parallax-text>{esc(l1)} <em>{esc(l2)}</em></h1>
    <p class="hero__lead">{esc(lead)}</p>
    <div class="hero__actions"><a class="btn" data-mag href="{esc(wa)}"><span>{esc(cta)}</span></a><a class="btn btn--ghost" href="#servicos"><span>Ver serviços</span></a></div>
    <ul class="facts">{fatos_html}</ul>
  </div>
  <figure class="hero__media">{img(hero_src, ('Imagem de capa de ' if im.get('editada_localmente') else 'Imagem ilustrativa de ') + p['label'], 0, 'data-speed="-.06"')}{badge}</figure>
</div></section>
<div class="marquee" aria-hidden="true"><div class="marquee__track">{faixa}</div></div>
<section class="sec about" id="sobre"><div class="wrap">
  <div><h2 class="rv">Sobre {esc(nome)}</h2><p class="rv lead2">{esc(sobre)}</p>{contadores}</div>
  <div>{pil_html}</div>
</div></section>
<section class="sec svcs" id="servicos"><div class="wrap">
  <h2 class="rv">Serviços</h2>
  <ul class="svc">{itens}<li class="svc__pv" aria-hidden="true"><img alt="" src="{esc(gal[0])}"></li></ul>
</div></section>
<section class="sec steps-sec"><div class="wrap">
  <h2 class="rv">Como funciona</h2>
  <div class="steps"><i class="steps__fill"></i>{passos}</div>
</div></section>
<section class="gal-sec"><div class="wrap gal">
  <figure class="rv">{img(gal[0], 'Imagem ilustrativa', 1, 'data-speed=".05"')}</figure>
  <figure class="rv">{img(gal[1], 'Imagem ilustrativa', 2, 'data-speed=".08"')}</figure>
  <figure class="rv">{img(gal[2], 'Imagem ilustrativa', 3, 'data-speed=".04"')}</figure>
</div></section>
<section class="sec" id="faq"><div class="wrap narrow">
  <h2 class="rv">Dúvidas frequentes</h2>
  <div class="faq">{faq_html}</div>
</div></section>
<section class="sec soft" id="local"><div class="wrap local">
  <div>
    <h2 class="rv">Onde estamos</h2>
    <p class="rv lead2">{esc(b.get('endereco') or 'Confirme o endereço pelo WhatsApp.')}</p>
    {horas}
    <p class="rv acts"><a class="btn btn--ghost" href="{esc(maps)}" rel="noopener"><span>Abrir no Google Maps</span></a></p>
  </div>
  {mapa}
</div></section>
<section class="cta"><div class="wrap">
  <h2 class="rv">{esc(l1)} {esc(l2)}</h2>
  <p class="rv">A resposta vem pelo WhatsApp.</p>
  <a class="btn btn--big" data-mag href="{esc(wa)}"><span>{esc(cta)}</span></a>
</div></section>
</main>
<footer><div class="wrap"><p>&copy; {date.today().year} {esc(nome)}{(' · ' + ig) if ig else ''}</p>{f'<p class="credit">{cred}</p>' if cred else ''}</div></footer>
<a class="fab" href="{esc(wa)}" aria-label="Falar no WhatsApp"><svg viewBox="0 0 24 24" width="26" height="26" fill="currentColor" aria-hidden="true"><path d="M12 2a10 10 0 0 0-8.6 15.1L2 22l5-1.3A10 10 0 1 0 12 2Zm0 18a8 8 0 0 1-4.1-1.1l-.3-.2-3 .8.8-2.9-.2-.3A8 8 0 1 1 12 20Zm4.4-5.9c-.2-.1-1.4-.7-1.6-.8s-.4-.1-.5.1-.6.8-.8 1-.3.2-.5.1a6.600 6.600 0 0 1-3.300-2.900c-.2-.4.2-.4.700-1.300.1-.2 0-.3 0-.4s-.5-1.300-.7-1.700-.4-.4-.5-.4h-.5a.9.9 0 0 0-.7.3 2.900 2.900 0 0 0-.9 2.200 5 5 0 0 0 1 2.700 11.400 11.400 0 0 0 4.400 3.900c1.600.7 2.200.7 3 .6a2.600 2.600 0 0 0 1.700-1.200 2.100 2.100 0 0 0 .1-1.200c-.1-.1-.2-.2-.4-.3Z"/></svg></a>
<script>{JS}</script>
</body>
</html>
"""


def revisar(b):
    p, itens = b["preset"], []
    if not b.get("_servicos_reais"):
        itens.append("Serviços: lista padrão do nicho. Confirmar com o cliente.")
    itens.append("FAQ e textos: padrão do nicho. Ajustar ao que o negócio realmente oferece.")
    im = b.get("imagens") or {}
    if im.get("editada_localmente"):
        itens.append("Imagem de capa escolhida localmente: confirme a autorização de uso e se representa corretamente o negócio.")
    elif im.get("creditos") or im.get("ilustrativas"):
        itens.append("Fotos: ilustrativas (banco gratuito ou arte). Trocar pelas fotos reais do cliente na entrega (pasta fotos_cliente/<slug>).")
    if not b.get("whatsapp"):
        itens.append("WhatsApp: número ausente. Os botões apontam para a seção de local.")
    if not b.get("endereco"):
        itens.append("Endereço ausente: mapa omitido.")
    if not b.get("horario"):
        itens.append("Horários ausentes: tabela omitida.")
    if b.get("demo_banner", True):
        itens.append("Versão de demonstração: tem faixa 'Demonstração' e bloqueio de indexação. Gere sem a faixa para entregar.")
    if p.get("aviso"):
        itens.append(p["aviso"])
    return itens


# =====================================================================================
CSS = r"""
*,*::before,*::after{box-sizing:border-box;margin:0;padding:0}
html{scroll-behavior:smooth;-webkit-text-size-adjust:100%}
body{background:var(--bg);color:var(--ink);font:400 clamp(1rem,.95rem + .25vw,1.12rem)/1.65 var(--body);overflow-x:hidden;-webkit-font-smoothing:antialiased}
body::after{content:"";position:fixed;inset:0;pointer-events:none;z-index:60;opacity:.045;background:url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='180' height='180'%3E%3Cfilter id='n'%3E%3CfeTurbulence type='fractalNoise' baseFrequency='.85' numOctaves='2' stitchTiles='stitch'/%3E%3C/filter%3E%3Crect width='100%25' height='100%25' filter='url(%23n)'/%3E%3C/svg%3E")}
img{display:block;max-width:100%}a{color:inherit}ul{list-style:none}
:focus-visible{outline:3px solid var(--accent);outline-offset:3px}
h1,h2,h3{font-family:var(--head);font-weight:var(--hw);line-height:1.02;letter-spacing:-.02em}
:root{--r:20px;--ease:cubic-bezier(.2,.8,.2,1)}
.wrap{width:min(1240px,100% - 3rem);margin-inline:auto}.narrow{max-width:900px}
.progress{position:fixed;top:0;left:0;right:0;height:3px;background:var(--accent);transform-origin:0 50%;transform:scaleX(0);z-index:70}
.demo{position:fixed;left:1rem;bottom:1rem;z-index:65;background:var(--ink);color:var(--bg);padding:.45rem .9rem;border-radius:999px;font-size:.8rem;opacity:.9}
/* navegação */
.nav{position:fixed;top:0;left:0;right:0;z-index:40;padding:1.1rem 0;transition:background .3s,padding .3s,border-color .3s;border-bottom:1px solid transparent}
.nav .wrap{display:flex;align-items:center;justify-content:space-between;gap:1.5rem}
.nav nav{display:flex;gap:1.8rem}.nav nav a{text-decoration:none;font-size:.95rem;opacity:.85;position:relative}
.nav nav a::after{content:"";position:absolute;left:0;right:0;bottom:-3px;height:1.5px;background:currentColor;transform:scaleX(0);transform-origin:0 50%;transition:transform .35s var(--ease)}
.nav nav a:hover::after{transform:scaleX(1)}
.brand{font-family:var(--head);font-weight:var(--hw);font-size:1.25rem;text-decoration:none;letter-spacing:-.01em}
.nav.scrolled{background:color-mix(in srgb,var(--bg) 84%,transparent);-webkit-backdrop-filter:blur(14px);backdrop-filter:blur(14px);padding:.6rem 0;border-color:var(--line)}
.v-full .nav:not(.scrolled){color:#fff}
/* botões */
.btn{display:inline-flex;align-items:center;justify-content:center;padding:1rem 1.7rem;border-radius:999px;background:var(--brand);color:var(--on-brand);font-weight:600;text-decoration:none;position:relative;overflow:hidden;isolation:isolate;transition:transform .35s var(--ease),color .3s;will-change:transform}
.btn::before{content:"";position:absolute;inset:0;background:var(--accent);transform:translateY(101%);transition:transform .5s var(--ease);z-index:-1;border-radius:inherit}
.btn:hover::before{transform:none}.btn:hover{color:var(--on-accent)}
.btn--ghost{background:transparent;color:inherit;box-shadow:inset 0 0 0 1.5px currentColor}
.btn--sm{padding:.65rem 1.2rem;font-size:.92rem}.btn--big{padding:1.3rem 2.4rem;font-size:1.15rem}
/* hero */
.hero{position:relative;padding:clamp(7.5rem,15vh,10rem) 0 clamp(3rem,8vh,5rem)}
.hero__grid{display:grid;grid-template-columns:minmax(0,1.3fr) minmax(0,.8fr);gap:clamp(2rem,5vw,5rem);align-items:center}
.hero__copy{position:relative;z-index:2}
.hero__tag{font-size:.95rem;color:var(--muted);margin-bottom:1.4rem}
.hero h1{font-size:clamp(2.6rem,6.2vw,5.6rem);overflow-wrap:anywhere}
.hero h1 em{display:block;font-style:italic;color:var(--brand)}
.hero__lead{max-width:34ch;margin:1.6rem 0 2.1rem;color:var(--muted);font-size:clamp(1.1rem,1rem + .5vw,1.35rem)}
.hero__actions{display:flex;flex-wrap:wrap;gap:.8rem}
.facts{display:flex;flex-wrap:wrap;gap:.6rem;margin-top:2.2rem}
.facts li{padding:.4rem .95rem;border:1px solid var(--line);border-radius:999px;font-size:.9rem;color:var(--muted)}
.hero__media{position:relative;aspect-ratio:4/5;border-radius:var(--r) var(--r) 220px 220px;overflow:hidden;background:var(--soft)}
.hero__media img{width:100%;height:116%;object-fit:cover;margin-top:-8%;transform:translate3d(0,var(--py,0px),0)}
.hero__badge{position:absolute;left:1rem;top:1rem;padding:.7rem 1rem;border-radius:14px;background:color-mix(in srgb,var(--bg) 78%,transparent);-webkit-backdrop-filter:blur(10px);backdrop-filter:blur(10px);font-size:.88rem;color:var(--ink)}
.v-full .hero{min-height:100svh;display:flex;align-items:flex-end;color:#fff}
.v-full .hero__grid{display:block;position:static}
.v-full .hero__media{position:absolute;inset:0;border-radius:0;aspect-ratio:auto}
.v-full .hero__media::after{content:"";position:absolute;inset:0;background:linear-gradient(180deg,rgba(0,0,0,.4),rgba(0,0,0,.2) 38%,rgba(0,0,0,.8))}
.v-full .hero__media img{height:120%}
.v-full .hero__badge{display:none}
.v-full .hero .btn:not(.btn--ghost),.v-full .nav:not(.scrolled) .btn{background:var(--accent);color:var(--on-accent)}
.v-full .hero .btn::before,.v-full .nav:not(.scrolled) .btn::before{background:#fff}
.v-full .hero .btn:hover,.v-full .nav:not(.scrolled) .btn:hover{color:#101214}
.v-full .hero h1 em{color:var(--accent)}.v-full .hero__lead,.v-full .hero__tag{color:rgba(255,255,255,.88)}
.v-full .facts li{border-color:rgba(255,255,255,.4);color:#fff}
.v-editorial .hero__grid{display:block}
.v-editorial .hero h1{font-size:clamp(3.2rem,10.5vw,10rem);line-height:.92}
.v-editorial .hero h1 em{display:inline}
.v-editorial .hero__copy{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,.55fr);column-gap:3rem}
.v-editorial .hero h1,.v-editorial .hero__tag{grid-column:1/-1}
.v-editorial .hero__media{aspect-ratio:21/9;border-radius:var(--r);margin-top:3rem}
.v-editorial .hero__media img{height:140%}
/* faixa */
.marquee{overflow:hidden;border-block:1px solid var(--line);padding:1.1rem 0;background:var(--soft)}
.marquee__track{display:flex;align-items:center;gap:2.5rem;width:max-content;animation:mq 42s linear infinite;font-family:var(--head);font-weight:var(--hw);font-size:clamp(1.4rem,3vw,2.3rem);white-space:nowrap}
.marquee:hover .marquee__track{animation-play-state:paused}
.sep{display:inline-block;width:.45em;height:.45em;background:var(--accent);transform:rotate(45deg)}
@keyframes mq{to{transform:translateX(-50%)}}
/* seções */
.sec{padding:clamp(4.5rem,11vw,9rem) 0}.soft{background:var(--soft)}
h2{font-size:clamp(2.3rem,5.6vw,4.6rem)}
.lead2{font-size:clamp(1.15rem,1.05rem + .5vw,1.4rem);color:var(--muted);max-width:40ch;margin-top:1.4rem}
.about .wrap{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,.9fr);gap:clamp(2rem,6vw,6rem)}
.pillar{padding:1.5rem 0;border-top:1px solid var(--line)}.pillar:last-child{border-bottom:1px solid var(--line)}
.pillar h3{font-size:1.5rem;margin-bottom:.35rem}.pillar p{color:var(--muted)}
.counters{display:flex;gap:3.5rem;margin-top:2.6rem;flex-wrap:wrap}
.count b{display:block;font-family:var(--head);font-weight:var(--hw);font-size:clamp(3.4rem,7vw,5.6rem);line-height:1;color:var(--brand)}
.count span{color:var(--muted)}
.svc{position:relative;margin-top:3rem}
.svc li:not(.svc__pv){display:grid;grid-template-columns:minmax(0,1.1fr) minmax(0,1fr);gap:.6rem 3rem;align-items:baseline;padding:1.9rem 0;border-top:1px solid var(--line);transition:padding .45s var(--ease),color .3s}
.svc li:nth-last-child(2){border-bottom:1px solid var(--line)}
.svc h3{font-size:clamp(1.9rem,4.2vw,3.4rem)}.svc p{color:var(--muted)}
.svc__pv{position:absolute;left:0;top:0;width:min(260px,28vw);aspect-ratio:4/5;border-radius:14px;overflow:hidden;pointer-events:none;opacity:0;transform:translate(-50%,-50%) scale(.85) rotate(-3deg);transition:opacity .25s,transform .4s var(--ease);z-index:5;box-shadow:0 24px 60px rgba(0,0,0,.28)}
.svc__pv.on{opacity:1;transform:translate(-50%,-50%) scale(1) rotate(-3deg)}.svc__pv img{width:100%;height:100%;object-fit:cover}
@media(hover:hover) and (pointer:fine){.svc li:not(.svc__pv):hover{padding-left:1.5rem;color:var(--brand)}.svc li:hover p{color:var(--ink)}}
@media(hover:none),(pointer:coarse){.svc__pv{display:none}}
.steps{display:grid;grid-template-columns:repeat(3,1fr);gap:2rem;position:relative;margin-top:3.5rem;counter-reset:s}
.steps::before{content:"";position:absolute;top:1.15rem;left:0;right:0;height:2px;background:var(--line)}
.steps__fill{position:absolute;top:1.15rem;left:0;width:100%;height:2px;background:var(--brand);transform-origin:0 50%;transform:scaleX(var(--p,1));z-index:1}
.step{position:relative;padding-top:3.4rem}.step h3{font-size:1.6rem;margin-bottom:.3rem}.step p{color:var(--muted)}
.step::before{counter-increment:s;content:counter(s);position:absolute;top:0;left:0;width:2.4rem;height:2.4rem;border-radius:50%;background:var(--bg);border:2px solid var(--brand);display:grid;place-items:center;font-weight:600;color:var(--brand);z-index:2}
.gal-sec{padding-bottom:clamp(4.5rem,11vw,9rem)}
.gal{display:grid;grid-template-columns:repeat(12,1fr);gap:1.1rem;align-items:start}
.gal figure{overflow:hidden;border-radius:var(--r);position:relative;background:var(--soft)}
.gal figure:nth-child(1){grid-column:1/8;aspect-ratio:16/11}
.gal figure:nth-child(2){grid-column:8/13;aspect-ratio:4/5;margin-top:3.5rem}
.gal figure:nth-child(3){grid-column:3/9;aspect-ratio:16/10;margin-top:-2rem}
.gal img{width:100%;height:115%;margin-top:-7%;object-fit:cover;transform:translate3d(0,var(--py,0px),0) scale(var(--s,1));transition:--s .6s}
.gal figure:hover img{--s:1.05}
.faq .q{border-top:1px solid var(--line)}.faq .q:last-child{border-bottom:1px solid var(--line)}
.q button{all:unset;box-sizing:border-box;width:100%;display:flex;justify-content:space-between;align-items:center;gap:1.2rem;padding:1.6rem 0;cursor:pointer;font-family:var(--head);font-weight:var(--hw);font-size:clamp(1.25rem,2.5vw,1.85rem);line-height:1.15}
.q button:focus-visible{outline:3px solid var(--accent);outline-offset:2px}
.ico{flex:none;position:relative;width:1.3rem;height:1.3rem}
.ico::before,.ico::after{content:"";position:absolute;left:0;right:0;top:50%;height:2px;background:var(--brand);transition:transform .4s var(--ease)}
.ico::after{transform:rotate(90deg)}.q.open .ico::after{transform:rotate(0)}
.ans{display:grid;grid-template-rows:0fr;transition:grid-template-rows .45s var(--ease)}.q.open .ans{grid-template-rows:1fr}
.ans>div{overflow:hidden}.ans p{padding-bottom:1.6rem;color:var(--muted);max-width:60ch}
html:not(.js) .ans{grid-template-rows:1fr}
.local{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1.2fr);gap:clamp(2rem,5vw,5rem);align-items:start}
.hours{width:100%;border-collapse:collapse;margin:1.8rem 0}.hours td{padding:.6rem 0;border-bottom:1px solid var(--line);font-size:.98rem}.hours td:last-child{text-align:right;color:var(--muted)}
.acts{margin-top:1.8rem}
.map iframe{width:100%;height:clamp(300px,42vw,460px);border:0;border-radius:var(--r);background:var(--soft)}
.cta{background:var(--brand);color:var(--on-brand);text-align:center;padding:clamp(4.5rem,12vw,9rem) 0}
.cta h2{font-size:clamp(2.6rem,8vw,7rem);max-width:14ch;margin:0 auto 1.2rem}.cta p{margin-bottom:2.2rem;opacity:.85}
.cta .btn{background:var(--on-brand);color:var(--brand)}
footer{padding:2.2rem 0 5rem;color:var(--muted);font-size:.9rem;border-top:1px solid var(--line)}
footer .credit{margin-top:.5rem;font-size:.82rem}
.fab{position:fixed;right:1.1rem;bottom:calc(1.1rem + env(safe-area-inset-bottom,0px));z-index:55;width:3.5rem;height:3.5rem;border-radius:50%;display:grid;place-items:center;background:var(--brand);color:var(--on-brand);box-shadow:0 10px 28px rgba(0,0,0,.28);opacity:0;transform:translateY(20px) scale(.9);pointer-events:none;transition:opacity .35s,transform .45s var(--ease)}
.fab.show{opacity:1;transform:none;pointer-events:auto}
/* movimento (só quando o JS está ativo) */
.js .w{display:inline-block;overflow:hidden;vertical-align:top;padding-bottom:.1em;margin-bottom:-.1em}
.js .w>span{display:inline-block;transform:translateY(112%)}
.js.loaded .w>span{transform:none;transition:transform 1.05s var(--ease);transition-delay:calc(var(--i)*70ms + 150ms)}
.js .hero__media{clip-path:inset(0 0 100% 0)}.js.loaded .hero__media{clip-path:inset(0);transition:clip-path 1.3s var(--ease) .2s}
.js .hero__tag,.js .hero__lead,.js .hero__actions,.js .facts{opacity:0;transform:translateY(16px)}
.js.loaded .hero__tag,.js.loaded .hero__lead,.js.loaded .hero__actions,.js.loaded .facts{opacity:1;transform:none;transition:opacity .8s .55s,transform .9s var(--ease) .55s}
.js .rv{opacity:0;transform:translateY(28px)}.js .rv.in{opacity:1;transform:none;transition:opacity .8s var(--ease) var(--d,0s),transform .9s var(--ease) var(--d,0s)}
.js .gal figure.rv{clip-path:inset(12% 6% 12% 6%);opacity:1;transform:none}.js .gal figure.rv.in{clip-path:inset(0);transition:clip-path 1.2s var(--ease)}
.nomotion .w>span,.nomotion .rv,.nomotion .hero__media,.nomotion .hero__tag,.nomotion .hero__lead,.nomotion .hero__actions,.nomotion .facts{opacity:1!important;transform:none!important;clip-path:none!important}
@media(prefers-reduced-motion:reduce){
  *,*::before,*::after{animation-duration:.01ms!important;animation-iteration-count:1!important;transition-duration:.01ms!important;scroll-behavior:auto!important}
  .js .w>span,.js .rv,.js .hero__media,.js .hero__tag,.js .hero__lead,.js .hero__actions,.js .facts,.js .gal figure.rv{opacity:1!important;transform:none!important;clip-path:none!important}
  .marquee__track{animation:none}}
@media(max-width:860px){
  .nav nav{display:none}
  .hero__grid,.about .wrap,.local,.v-editorial .hero__copy{grid-template-columns:1fr}
  .hero__media{aspect-ratio:4/4.4;border-radius:var(--r) var(--r) 140px 140px}
  .v-editorial .hero__media{aspect-ratio:4/3;border-radius:var(--r)}
  .svc li:not(.svc__pv){grid-template-columns:1fr}
  .steps{grid-template-columns:1fr;gap:2.2rem}.steps::before,.steps__fill{top:0;bottom:0;left:1.15rem;right:auto;width:2px;height:auto;transform-origin:50% 0;transform:scaleY(var(--p,1))}
  .steps::before{transform:none}.step{padding:0 0 0 3.6rem}
  .gal figure:nth-child(n){grid-column:1/-1;margin-top:0;aspect-ratio:16/10}
  .count b{font-size:3.2rem}.counters{gap:2rem}}
"""

JS = r"""
(function(){
var d=document,root=d.documentElement;
function $(s,c){return (c||d).querySelector(s)}function $$(s,c){return Array.prototype.slice.call((c||d).querySelectorAll(s))}
window.addEventListener('error',function(){root.classList.add('nomotion')});
d.addEventListener('error',function(e){var t=e.target;if(t&&t.tagName==='IMG'&&t.dataset.fb&&!t.dataset.done){t.dataset.done=1;t.src=t.dataset.fb}},true);
try{
var fine=matchMedia('(hover:hover) and (pointer:fine)').matches;
function split(node,idx){var out=[];Array.prototype.slice.call(node.childNodes).forEach(function(n){
  if(n.nodeType===3){n.textContent.split(/(\s+)/).forEach(function(t){if(!t)return;
    if(/^\s+$/.test(t)){out.push(d.createTextNode(' '))}else{var w=d.createElement('span');w.className='w';var i=d.createElement('span');i.textContent=t;i.style.setProperty('--i',idx.n++);w.appendChild(i);out.push(w)}})}
  else if(n.nodeType===1){var c=n.cloneNode(false);split(n,idx).forEach(function(x){c.appendChild(x)});out.push(c)}});return out}
$$('.split').forEach(function(h){var label=h.textContent;var parts=split(h,{n:0});h.setAttribute('aria-label',label);h.textContent='';parts.forEach(function(p){h.appendChild(p)})});
requestAnimationFrame(function(){requestAnimationFrame(function(){root.classList.add('loaded')})});
// revelar ao rolar
var rv=$$('.rv');
if('IntersectionObserver' in window){var io=new IntersectionObserver(function(es){es.forEach(function(e){if(e.isIntersecting){e.target.classList.add('in');io.unobserve(e.target)}})},{threshold:.12,rootMargin:'0px 0px -6% 0px'});
  rv.forEach(function(el,i){var sib=Array.prototype.indexOf.call(el.parentNode.children,el);el.style.setProperty('--d',Math.min(sib,5)*.08+'s');io.observe(el)})}
else{rv.forEach(function(el){el.classList.add('in')})}
// contadores
function count(el){var to=parseFloat(el.dataset.count),dec=parseInt(el.dataset.dec||'0',10),t0=null;
  function f(ts){if(!t0)t0=ts;var p=Math.min((ts-t0)/1400,1),e=1-Math.pow(1-p,3);el.textContent=(to*e).toLocaleString('pt-BR',{minimumFractionDigits:dec,maximumFractionDigits:dec});if(p<1)requestAnimationFrame(f)}requestAnimationFrame(f)}
if('IntersectionObserver' in window){var ic=new IntersectionObserver(function(es){es.forEach(function(e){if(e.isIntersecting){count(e.target);ic.unobserve(e.target)}})},{threshold:.6});$$('[data-count]').forEach(function(el){ic.observe(el)})}
// rolagem: progresso, nav, fab, parallax, passos
var par=$$('[data-speed]'),nav=$('.nav'),bar=$('.progress'),fab=$('.fab'),steps=$('.steps'),tick=false;
function onScroll(){tick=false;var y=window.pageYOffset,h=root.scrollHeight-innerHeight,vh=innerHeight;
  bar.style.transform='scaleX('+(h>0?y/h:0)+')';nav.classList.toggle('scrolled',y>40);fab.classList.toggle('show',y>500);
  par.forEach(function(el){var r=el.parentNode.getBoundingClientRect();if(r.bottom<-120||r.top>vh+120)return;var c=r.top+r.height/2-vh/2;el.style.setProperty('--py',(-c*parseFloat(el.dataset.speed)).toFixed(1)+'px')});
  if(steps){var r2=steps.getBoundingClientRect();var p=Math.max(0,Math.min(1,(vh*.75-r2.top)/(r2.height+vh*.25)));steps.style.setProperty('--p',p.toFixed(3))}}
window.addEventListener('scroll',function(){if(!tick){tick=true;requestAnimationFrame(onScroll)}},{passive:true});window.addEventListener('resize',onScroll);onScroll();
// FAQ
$$('.q button').forEach(function(b){b.addEventListener('click',function(){var q=b.parentNode,open=q.classList.toggle('open');b.setAttribute('aria-expanded',open?'true':'false')})});
if(fine){
  // pré-visualização que segue o mouse nos serviços
  var svc=$('.svc'),pv=$('.svc__pv');
  if(svc&&pv){var tx=0,ty=0,x=0,y2=0,run=false,pi=pv.querySelector('img');
    svc.addEventListener('mousemove',function(e){var r=svc.getBoundingClientRect();tx=e.clientX-r.left;ty=e.clientY-r.top;if(!run){x=tx;y2=ty;run=true;loop()}});
    $$('li[data-img]',svc).forEach(function(li){li.addEventListener('mouseenter',function(){pi.src=li.dataset.img;pv.classList.add('on')})});
    svc.addEventListener('mouseleave',function(){pv.classList.remove('on')});
    function loop(){x+=(tx-x)*.14;y2+=(ty-y2)*.14;pv.style.left=x+'px';pv.style.top=y2+'px';if(pv.classList.contains('on')||Math.abs(tx-x)>1){requestAnimationFrame(loop)}else{run=false}}}
  // botões magnéticos
  $$('[data-mag]').forEach(function(b){b.addEventListener('mousemove',function(e){var r=b.getBoundingClientRect();b.style.transform='translate('+((e.clientX-r.left-r.width/2)*.22)+'px,'+((e.clientY-r.top-r.height/2)*.3)+'px)'});b.addEventListener('mouseleave',function(){b.style.transform=''})});
}
}catch(err){root.classList.add('nomotion');if(window.console)console.warn(err)}
})();
"""

