#!/usr/bin/env python3
"""Radar Local: painel no navegador (http://127.0.0.1:8765) para achar negócios no Google Maps,
analisar o que eles já têm, gerar um site de demonstração e já mostrar como e por onde contatá-los.
Só usa a biblioteca padrão do Python 3.9+. Os dados ficam no seu computador (radar.db e config.json)."""
import argparse
import base64
import csv
import hashlib
import io
import json
import mimetypes
import os
import re
import secrets
import socket
import sqlite3
import sys
import threading
import time
import traceback
import webbrowser
import zipfile
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

import analyze
import domains
import images
import niches
import outreach
import places
import sitegen
from demo import demo_leads

ROOT = Path(__file__).parent
CONFIG_PATH, DB_PATH = ROOT / "config.json", ROOT / "radar.db"
SITES, FOTOS = ROOT / "sites", ROOT / "fotos_cliente"
LOG = ROOT / "radar.log"
CFG_PADRAO = dict(google_maps_key="", pexels_key="", limite_mensal=300, seu_nome="", demo_base_url="", baixar_imagens=True)
LOCK = threading.RLock()
JOBS = {}


def log(msg):
    with LOCK, LOG.open("a", encoding="utf-8") as f:
        f.write(f"{datetime.now():%Y-%m-%d %H:%M:%S} {msg}\n")


# ------------------------------------------------------------------ config
def cfg():
    c = dict(CFG_PADRAO)
    if CONFIG_PATH.exists():
        try:
            c.update(json.loads(CONFIG_PATH.read_text(encoding="utf-8")))
        except Exception:
            log("config.json inválido, usando padrão")
    c["google_maps_key"] = os.environ.get("GOOGLE_MAPS_API_KEY", c["google_maps_key"])
    c["pexels_key"] = os.environ.get("PEXELS_API_KEY", c["pexels_key"])
    return c


def salvar_cfg(novo):
    c = cfg()
    for k in CFG_PADRAO:
        if k in novo:
            v = novo[k]
            if k.endswith("_key") and (v == "" or "•" in str(v)):
                continue  # campo mascarado/vazio: mantém a chave atual
            c[k] = v
    CONFIG_PATH.write_text(json.dumps(c, indent=2, ensure_ascii=False), encoding="utf-8")
    try:
        os.chmod(CONFIG_PATH, 0o600)
    except Exception:
        pass


def mask(k):
    return ("••••" + k[-4:]) if k and len(k) > 8 else ("••••" if k else "")


# ------------------------------------------------------------------ banco
CON = sqlite3.connect(DB_PATH, check_same_thread=False, timeout=30)
CON.row_factory = sqlite3.Row
CON.executescript("""CREATE TABLE IF NOT EXISTS leads(id TEXT PRIMARY KEY, data TEXT NOT NULL, status TEXT DEFAULT 'novo', score INTEGER DEFAULT 0, updated TEXT);
CREATE TABLE IF NOT EXISTS usage(mes TEXT PRIMARY KEY, chamadas INTEGER DEFAULT 0);""")


def agora():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def get_lead(i):
    with LOCK:
        r = CON.execute("SELECT data FROM leads WHERE id=?", (i,)).fetchone()
    return json.loads(r["data"]) if r else None


def save_lead(l):
    sc, mot = places.oportunidade(l)
    l["oportunidade"], l["motivos"], l["situacao"] = sc, mot, places.situacao_site(l)
    l.setdefault("status", "novo")
    with LOCK:
        CON.execute("INSERT INTO leads(id,data,status,score,updated) VALUES(?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET data=excluded.data,status=excluded.status,score=excluded.score,updated=excluded.updated",
                    (l["id"], json.dumps(l, ensure_ascii=False), l["status"], sc, agora()))
        CON.commit()


def mes():
    return datetime.now().strftime("%Y-%m")


def usado():
    with LOCK:
        r = CON.execute("SELECT chamadas FROM usage WHERE mes=?", (mes(),)).fetchone()
    return r["chamadas"] if r else 0


def add_uso(n):
    with LOCK:
        CON.execute("INSERT INTO usage(mes,chamadas) VALUES(?,?) ON CONFLICT(mes) DO UPDATE SET chamadas=chamadas+?", (mes(), n, n))
        CON.commit()


class Contador:
    """Conta e reserva chamadas à API com segurança durante buscas paralelas."""
    def __init__(self):
        self.local = 0
        self._lock = threading.Lock()

    @property
    def n(self):
        with self._lock:
            return self.local

    @n.setter
    def n(self, v):
        with self._lock:
            delta = v - self.local
            if delta:
                add_uso(delta)
            self.local = v

    def reservar(self, limite=None):
        """Reserva uma chamada antes de enviá-la para não ultrapassar o limite em paralelo."""
        with self._lock:
            if limite is not None and self.local >= limite:
                return False
            self.local += 1
            add_uso(1)
            return True


# ------------------------------------------------------------------ utilidades
def slug(t):
    return re.sub(r"[^a-z0-9]+", "-", niches.sem_acento(t)).strip("-") or "site"


def pasta_fotos_lead(lead_id):
    """Diretório opaco por lead: IDs do Maps nunca viram caminhos de arquivo."""
    return FOTOS / hashlib.sha256(str(lead_id).encode("utf-8")).hexdigest()[:24]


def parse_endereco(e):
    m = re.search(r"-\s*([^,\-]+),\s*([^,\-]+?)\s*-\s*([A-Z]{2})\b", e or "")
    return (m.group(1).strip(), m.group(2).strip(), m.group(3)) if m else ("", "", "")


def resumo(l):
    return {k: l.get(k) for k in ("id", "nome", "tipo", "endereco", "nota", "avaliacoes", "celular", "status", "oportunidade", "situacao", "demo", "revisado_por_usuario")} | \
        dict(nicho=l.get("nicho", ""), tem_site_gerado=bool(l.get("site_gerado")), motivos=l.get("motivos", []),
             score_site=(l.get("analise") or {}).get("score"), busca=l.get("busca", ""))


def job_novo(tipo):
    j = dict(id=secrets.token_hex(4), tipo=tipo, estado="rodando", progresso=0, msg="Iniciando...", resultado=None)
    JOBS[j["id"]] = j
    return j


def em_thread(fn, j, *a):
    def run():
        try:
            fn(j, *a)
            if j["estado"] == "rodando":
                j["estado"] = "ok"
        except places.ErroAPI as e:
            j.update(estado="erro", msg=str(e))
        except Exception as e:
            log(traceback.format_exc())
            j.update(estado="erro", msg=f"Erro inesperado: {type(e).__name__}: {e}. Detalhes em radar.log.")
    threading.Thread(target=run, daemon=True).start()


# ------------------------------------------------------------------ busca
def estimar(p):
    ns = [x.strip() for x in re.split(r"[\n,;]+", p.get("nichos", "")) if x.strip()]
    ar = [x.strip() for x in re.split(r"[\n;]+", p.get("areas", "")) if x.strip()] or [""]
    q = len(ns) * len(ar)
    pag = max(1, min(int(p.get("paginas", 3) or 3), 3))
    c = cfg()
    return dict(consultas=q, chamadas_max=q * pag, usado_mes=usado(), limite_mensal=int(c["limite_mensal"]),
                aviso=("Passa do limite mensal: a busca para sozinha ao atingi-lo." if usado() + q * pag > int(c["limite_mensal"]) else ""))


def rodar_busca(j, p):
    c = cfg()
    if not c["google_maps_key"]:
        raise places.ErroAPI("Falta a chave do Google. Abra Configurações, cole a chave (veja LEIA-ME) ou teste com 'Carregar demonstração' / 'Importar CSV'.")
    ns = [x.strip() for x in re.split(r"[\n,;]+", p.get("nichos", "")) if x.strip()]
    ar = [x.strip() for x in re.split(r"[\n;]+", p.get("areas", "")) if x.strip()] or [""]
    if not ns:
        raise places.ErroAPI("Informe pelo menos um nicho (ex.: dentista).")
    f = p.get("filtros", {})
    consultas = [f"{n} {a}".strip() for n in ns for a in ar]
    cont = Contador()
    limite = max(0, min(int(p.get("max_chamadas", 60) or 60), int(c["limite_mensal"]) - usado()))
    if limite == 0:
        raise places.ErroAPI("Limite mensal de chamadas já atingido. Aumente em Configurações ou espere o próximo mês.")
    # Remove consultas repetidas e executa poucas em paralelo para reduzir a espera
    # sem disparar rajadas grandes nem exceder o limite local de chamadas.
    consultas_unicas, vistas = [], set()
    for q in consultas:
        chave = " ".join(niches.sem_acento(q).lower().split())
        if chave not in vistas:
            vistas.add(chave)
            consultas_unicas.append(q)
    consultas = consultas_unicas
    todos, erro_parcial = {}, ""

    def buscar_consulta(i, q):
        try:
            achados = places.buscar(c["google_maps_key"], q, int(p.get("paginas", 1) or 1), cont, limite)
            return i, q, achados, ""
        except places.ErroAPI as e:
            return i, q, [], str(e)

    concluidas = 0
    with ThreadPoolExecutor(max_workers=min(3, len(consultas))) as ex:
        tarefas = [ex.submit(buscar_consulta, i, q) for i, q in enumerate(consultas)]
        for tarefa in as_completed(tarefas):
            _, q, achados, erro = tarefa.result()
            if erro and not erro_parcial:
                erro_parcial = erro
            for l in achados:
                l["busca"] = q
                todos.setdefault(l["id"], l)
            concluidas += 1
            j["msg"] = f"Buscando no Maps ({concluidas}/{len(consultas)} consultas): {q}"
            j["progresso"] = int(5 + 55 * concluidas / max(1, len(consultas)))
    leads = list(todos.values())
    places.marcar_redes(leads)
    if f.get("site", "sem_ou_fraco") == "sem_ou_fraco":
        alvo = [l for l in leads if places.situacao_site(l) == "nao_analisado"]
        done = [0]
        def an(l):
            l["analise"] = analyze.analisar(l["site"], 6, buscar_css=False)
            done[0] += 1
            j["msg"] = f"Analisando sites encontrados ({done[0]}/{len(alvo)})"
            j["progresso"] = int(60 + 30 * done[0] / max(1, len(alvo)))
        with ThreadPoolExecutor(max_workers=6) as ex:
            list(ex.map(an, alvo))
    motivos, novos, aceitos = Counter(), 0, 0
    for l in leads:
        ok, m = places.passa(l, f)
        if not ok:
            motivos[m] += 1
            continue
        antigo = get_lead(l["id"])
        if antigo:
            antigo.update({k: v for k, v in l.items() if k not in ("status", "notas", "followup", "site_gerado", "demo_url", "dominios")})
            l = antigo
        else:
            novos += 1
        l["nicho"] = niches.detectar(l.get("busca", ""), l.get("tipo", ""), " ".join(l.get("tipos", [])), l.get("nome", ""))
        save_lead(l)
        aceitos += 1
    j["progresso"] = 100
    desc = ", ".join(f"{n} {m}" for m, n in motivos.most_common(4))
    j["resultado"] = dict(lidos=len(leads), aceitos=aceitos, novos=novos, descartados=dict(motivos), chamadas=cont.n)
    j["msg"] = (f"{len(leads)} negócios lidos, {aceitos} passaram nos filtros ({novos} novos). Descartados: {desc or 'nenhum'}. "
                f"Chamadas: {cont.n}." + (f" Atenção: {erro_parcial}" if erro_parcial else ""))
    if aceitos == 0 and leads:
        j["msg"] += " Dica: afrouxe os filtros (nota mínima, site 'qualquer')."


# ------------------------------------------------------------------ enriquecer e gerar
def calc_melhorias(l):
    a = l.get("analise") or {}
    return [m for cond, m in [
        (a.get("ok") and not a.get("viewport"), "Layout que se adapta ao celular"),
        (a.get("ok") and not a.get("https"), "HTTPS ativo na hospedagem (cadeado de segurança)"),
        (a.get("ok") and not a.get("whatsapp"), "Botão de WhatsApp em todas as seções"),
        (a.get("ok") and (a.get("ms") or 0) > 3000, "Página leve e rápida (site estático)"),
        (a.get("ok") and not a.get("descricao"), "Título e descrição para o Google"),
        (not l.get("site") or places.situacao_site(l) == "so_rede", "Presença própria no Google, além da rede social")] if cond]


def enriquecer(l, forcar=False):
    c = cfg()
    avisos = []
    if not l.get("demo") and c["google_maps_key"] and (forcar or not l.get("_detalhes")):
        try:
            d = places.detalhes(c["google_maps_key"], l["id"], Contador())
            for k, v in d.items():
                if v not in (None, "", []):
                    l[k] = v
            l["_detalhes"] = True
        except places.ErroAPI as e:
            avisos.append(f"Detalhes do Google indisponíveis: {e}")
    if not l.get("demo") and l.get("site") and (forcar or not l.get("analise")):
        l["analise"] = analyze.analisar(l["site"], 12)
    b, ci, uf = parse_endereco(l.get("endereco", ""))
    l.setdefault("bairro", b); l.setdefault("cidade", ci); l.setdefault("uf", uf)
    l["nicho"] = niches.detectar(l.get("busca", ""), l.get("tipo", ""), " ".join(l.get("tipos", [])), l.get("nome", ""), forcar=l.get("nicho_forcado", ""))
    l["avisos"] = avisos
    l["melhorias"] = calc_melhorias(l)
    save_lead(l)
    return l


def montar_biz(l, op, folder):
    nicho = l["nicho"]
    p = niches.preset(nicho, l["nome"], l.get("tipos"), l.get("tipo", ""))
    a = l.get("analise") or {}
    mode = op.get("modo") or p["mode"]
    hue, sb = p["hue"], None
    cor = op.get("cor") or a.get("cor_marca") or ""
    if re.fullmatch(r"#[0-9a-fA-F]{6}", cor or ""):
        h, _, s = niches.hex_para_hls(cor)
        hue, sb = h, max(.45, min(.8, s))
    tema = niches.tema(hue, mode, sb)
    servs = [f"{s}::Saiba mais pelo WhatsApp." for s in a.get("servicos", [])][:8]
    reais = len(servs) >= 3
    if not reais:
        servs = p["servicos"]
    local = f"em {l['bairro']}" if l.get("bairro") else (f"em {l['cidade']}" if l.get("cidade") else "")
    b = dict(nome=l["nome"], preset=p, tema=tema, local=local, cidade=l.get("cidade", ""), bairro=l.get("bairro", ""), endereco=l.get("endereco", ""),
             whatsapp=(a.get("whatsapp") or l.get("whatsapp") or ""), nota=l.get("nota"), avaliacoes=l.get("avaliacoes"), maps_url=l.get("maps_url", ""),
             horario=l.get("horario") or [], resumo=l.get("resumo") or a.get("sobre", ""), servicos=servs, _servicos_reais=reais,
             instagram=a.get("instagram") or l.get("instagram", ""), demo_banner=bool(op.get("demo_banner", True)), variante=op.get("variante", ""))
    ed = l.get("edicao_site") or {}
    b["hero_t"] = (ed.get("hero_l1") or p["hero_t"][0], ed.get("hero_l2") or p["hero_t"][1])
    b["lead_text"] = ed.get("texto_abertura") or p["lead"].replace("{local}", local).replace("  ", " ").strip()
    b["resumo"] = ed.get("sobre") or b["resumo"]
    if ed.get("servicos_texto"):
        linhas = []
        for linha in ed["servicos_texto"].splitlines()[:8]:
            nome_servico, sep, desc = linha.partition("|")
            if not sep:
                nome_servico, sep, desc = linha.partition("::")
            if nome_servico.strip() and sep and desc.strip():
                linhas.append(f"{nome_servico.strip()[:100]}::{desc.strip()[:220]}")
        if linhas:
            b["servicos"] = linhas
    cor_editada = ed.get("cor", "")
    if re.fullmatch(r"#[0-9a-fA-F]{6}", cor_editada):
        hue_editada, _, sat_editada = niches.hex_para_hls(cor_editada)
        b["tema"] = niches.tema(hue_editada, tema["mode"], max(.45, min(.8, sat_editada)))
        b["tema"]["brand"] = cor_editada.lower()
        b["tema"]["on_brand"] = sitegen._on(cor_editada.lower())
    return b


def imagens_do_site(l, p, pasta, op):
    c = cfg()
    key_slug = slug(l["nome"])
    proprias = images.fotos_do_cliente(FOTOS / key_slug)
    if proprias:
        (pasta / "img").mkdir(parents=True, exist_ok=True)
        saida = []
        for k, f in enumerate(proprias[:5]):
            (pasta / "img" / f"cliente{k}{f.suffix.lower()}").write_bytes(f.read_bytes())
            saida.append(f"img/cliente{k}{f.suffix.lower()}")
        return dict(hero=saida[0], gal=saida[1:4], creditos=[], ilustrativas=False), "fotos do cliente"
    fotos, aviso = images.pexels(p["pexels"], c["pexels_key"], 6)
    if not fotos:
        return dict(ilustrativas=True), aviso or "sem banco de imagens (arte gerada)"
    dl = bool(c.get("baixar_imagens", True))
    hero = images.baixar(fotos[0]["grande"], pasta / "img", "hero") if dl else fotos[0]["grande"]
    gal = [(images.baixar(f["media"], pasta / "img", f"g{k}") if dl else f["media"]) for k, f in enumerate(fotos[1:4])]
    return dict(hero=hero, gal=gal, creditos=[dict(fotografo=f["fotografo"], url=f["url"]) for f in fotos[:4]], ilustrativas=True), aviso


def pasta_site_existente(l):
    sg = l.get("site_gerado") or {}
    folder = sg.get("folder", "")
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,99}", folder):
        raise ValueError("Site gerado inválido.")
    pasta = (SITES / folder).resolve()
    if SITES.resolve() not in pasta.parents or not (pasta / "index.html").is_file():
        raise ValueError("A pasta do site gerado não foi encontrada.")
    return folder, pasta


def editor_valores(l):
    sg = l.get("site_gerado") or {}
    if not sg:
        return None
    op = dict(modo=sg.get("modo", ""), variante=sg.get("variante", ""), demo_banner=True)
    b = montar_biz(l, op, sg.get("folder", ""))
    cor = (l.get("edicao_site") or {}).get("cor") or (l.get("analise") or {}).get("cor_marca")
    if not re.fullmatch(r"#[0-9a-fA-F]{6}", cor or ""):
        cor = b["tema"]["brand"]
    servicos = "\n".join(x.partition("::")[0] + " | " + x.partition("::")[2] for x in b["servicos"])
    ed = l.get("edicao_site") or {}
    return dict(hero_l1=ed.get("hero_l1") or b["hero_t"][0], hero_l2=ed.get("hero_l2") or b["hero_t"][1],
                texto_abertura=ed.get("texto_abertura") or b["lead_text"], sobre=ed.get("sobre") or b["resumo"],
                cor=cor, servicos_texto=ed.get("servicos_texto") or servicos,
                imagem=ed.get("imagem", ""), tem_historico=bool(l.get("historico_edicao_site")))


def imagem_enviada(dado, pasta):
    if not dado:
        return ""
    cabecalho, sep, conteudo = dado.partition(",")
    if not sep or cabecalho not in ("data:image/png;base64", "data:image/jpeg;base64", "data:image/webp;base64"):
        raise ValueError("Escolha uma imagem PNG, JPEG ou WebP.")
    try:
        bruto = base64.b64decode(conteudo, validate=True)
    except Exception as e:
        raise ValueError("O arquivo de imagem não pôde ser lido.") from e
    if not bruto or len(bruto) > 4_000_000:
        raise ValueError("A imagem deve ter até 4 MB.")
    if bruto.startswith(b"\x89PNG\r\n\x1a\n"):
        ext = ".png"
    elif bruto.startswith(b"\xff\xd8\xff"):
        ext = ".jpg"
    elif len(bruto) >= 12 and bruto[:4] == b"RIFF" and bruto[8:12] == b"WEBP":
        ext = ".webp"
    else:
        raise ValueError("O conteúdo do arquivo não corresponde a uma imagem PNG, JPEG ou WebP válida.")
    pasta_img = pasta / "img"
    pasta_img.mkdir(parents=True, exist_ok=True)
    nome = "edicao-" + secrets.token_hex(6) + ext
    (pasta_img / nome).write_bytes(bruto)
    return "img/" + nome


def aplicar_imagem_editor(l, b, pasta):
    rel = (l.get("edicao_site") or {}).get("imagem", "")
    if not rel:
        return
    if not re.fullmatch(r"img/edicao-[a-f0-9]{12}\.(?:png|jpg|webp)", rel):
        return
    caminho = (pasta / rel).resolve()
    if pasta.resolve() in caminho.parents and caminho.is_file():
        b["imagens"]["hero"] = rel
        b["imagens"]["ilustrativas"] = False
        b["imagens"]["editada_localmente"] = True


def renderizar_site_existente(l):
    folder, pasta = pasta_site_existente(l)
    sg = l["site_gerado"]
    op = dict(modo=sg.get("modo", ""), variante=sg.get("variante", ""), demo_banner=True)
    b = montar_biz(l, op, folder)
    # Reusa as imagens já escolhidas; editar texto não dispara consultas a bancos externos.
    imagens_base = sg.get("imagens_base") or sg.get("imagens") or {"ilustrativas": True}
    sg.setdefault("imagens_base", dict(imagens_base))
    b["imagens"] = dict(imagens_base)
    aplicar_imagem_editor(l, b, pasta)
    html_site = sitegen.render(b)
    (pasta / "index.html").write_text(html_site, encoding="utf-8")
    rev = sitegen.revisar(b)
    (pasta / "REVISAR.txt").write_text(f"{l['nome']} ({l['nicho']})\n\n" + "\n".join("- " + r for r in rev) + "\n", encoding="utf-8")
    sg["imagens"] = dict(b["imagens"])
    sg["revisar"] = rev
    sg["quando"] = agora()
    l["site_gerado"] = sg


def editar_site(l, p):
    if not l or not l.get("site_gerado"):
        raise ValueError("Gere um site antes de abrir o editor.")
    folder, pasta = pasta_site_existente(l)
    campos = ("hero_l1", "hero_l2", "texto_abertura", "sobre", "cor", "servicos_texto")
    ed = {}
    for campo in campos:
        valor = p.get(campo, "")
        if not isinstance(valor, str):
            raise ValueError("Revise os campos do editor.")
        limite = 7 if campo == "cor" else (1600 if campo == "sobre" else (500 if campo == "texto_abertura" else (800 if campo == "servicos_texto" else 90)))
        if len(valor) > limite:
            raise ValueError(f"O campo {campo.replace('_', ' ')} excedeu o limite de caracteres.")
        ed[campo] = valor.strip()
    if ed["cor"] and not re.fullmatch(r"#[0-9a-fA-F]{6}", ed["cor"]):
        raise ValueError("Escolha uma cor válida.")
    linhas = [linha for linha in ed["servicos_texto"].splitlines() if linha.strip()]
    if len(linhas) > 8:
        raise ValueError("Use no máximo 8 linhas de serviços.")
    for linha in linhas:
        sep = "|" if "|" in linha else "::"
        nome, marcador, desc = linha.partition(sep)
        if not marcador or not nome.strip() or not desc.strip() or len(nome.strip()) > 100 or len(desc.strip()) > 220:
            raise ValueError("Cada serviço deve estar em uma linha no formato: Nome | descrição.")
    hist = list(l.get("historico_edicao_site") or [])
    hist.append(dict(l.get("edicao_site") or {}))
    l["historico_edicao_site"] = hist[-10:]
    imagem = imagem_enviada(p.get("imagem_data", ""), pasta)
    if imagem:
        ed["imagem"] = imagem
    elif (l.get("edicao_site") or {}).get("imagem"):
        ed["imagem"] = l["edicao_site"]["imagem"]
    l["edicao_site"] = ed
    renderizar_site_existente(l)
    save_lead(l)
    return detalhe(get_lead(l["id"]))


def desfazer_edicao_site(l):
    if not l or not l.get("site_gerado"):
        raise ValueError("Gere um site antes de desfazer alterações.")
    hist = list(l.get("historico_edicao_site") or [])
    if not hist:
        raise ValueError("Não há alteração anterior para desfazer.")
    estado = hist.pop()
    l["historico_edicao_site"] = hist
    if estado:
        l["edicao_site"] = estado
    else:
        l.pop("edicao_site", None)
    renderizar_site_existente(l)
    save_lead(l)
    return detalhe(get_lead(l["id"]))

def gerar_um(l, op):
    l = enriquecer(l)
    if not l.get("token"):
        l["token"] = secrets.token_hex(3)
    folder = f"{slug(l['nome'])}-{l['token']}"
    pasta = SITES / folder
    pasta.mkdir(parents=True, exist_ok=True)
    b = montar_biz(l, op, folder)
    b["imagens"], aviso_img = imagens_do_site(l, b["preset"], pasta, op)
    imagens_base = dict(b["imagens"])
    aplicar_imagem_editor(l, b, pasta)
    (pasta / "index.html").write_text(sitegen.render(b), encoding="utf-8")
    rev = sitegen.revisar(b)
    if aviso_img:
        rev.append(f"Imagens: {aviso_img}.")
    (pasta / "REVISAR.txt").write_text(f"{l['nome']} ({l['nicho']})\n\n" + "\n".join("- " + r for r in rev) + "\n", encoding="utf-8")
    base = (cfg().get("demo_base_url") or "").rstrip("/")
    l["site_gerado"] = dict(folder=folder, quando=agora(), nicho=l["nicho"], variante=b["variante"] or b["preset"]["hero"], modo=b["tema"]["mode"], revisar=rev,
                            cor=op.get("cor") or (l.get("analise") or {}).get("cor_marca", ""), imagens=b["imagens"], imagens_base=imagens_base)
    if base:
        l["demo_url"] = f"{base}/{folder}/"
    if l["status"] == "novo":
        l["status"] = "site_pronto"
    save_lead(l)
    return l


def rodar_geracao(j, ids, op):
    erros = []
    for i, lid in enumerate(ids):
        l = get_lead(lid)
        if not l:
            continue
        j["msg"] = f"Gerando site de {l['nome']} ({i + 1}/{len(ids)})"
        j["progresso"] = int(100 * i / len(ids))
        try:
            gerar_um(l, op)
        except Exception as e:
            log(traceback.format_exc())
            erros.append(f"{l['nome']}: {type(e).__name__}: {e}")
    j["progresso"] = 100
    j["resultado"] = dict(gerados=len(ids) - len(erros), erros=erros)
    j["msg"] = f"{len(ids) - len(erros)} site(s) gerado(s)." + (f" Falhas: {'; '.join(erros)}" if erros else "")


# ------------------------------------------------------------------ importação CSV
ALIAS = dict(nome=["name", "title", "nome"], endereco=["full_address", "address", "endereco", "endereço"], telefone=["phone", "phone_1", "telefone", "phonenumber"],
             site=["site", "website", "web", "url_site"], nota=["rating", "totalscore", "nota"], avaliacoes=["reviews", "reviewscount", "user_ratings_total", "avaliacoes", "avaliações"],
             id=["place_id", "placeid", "google_id", "id"], tipo=["type", "categoryname", "category", "tipo"], maps_url=["location_link", "url", "maps_url"], busca=["query", "busca"])


def importar_csv(texto):
    amostra = texto[:2000]
    delim = ";" if amostra.count(";") > amostra.count(",") else ","
    n, total = 0, 0
    for linha in csv.DictReader(io.StringIO(texto), delimiter=delim):
        total += 1
        low = {k.strip().lower(): (v or "").strip() for k, v in linha.items() if k}
        g = lambda k: next((low[a] for a in ALIAS[k] if low.get(a)), "")
        nome = g("nome")
        if not nome:
            continue
        tel = g("telefone")
        try:
            nota = float(g("nota").replace(",", ".")) if g("nota") else None
        except ValueError:
            nota = None
        av = int(re.sub(r"\D", "", g("avaliacoes")) or 0)
        lid = g("id") or "imp_" + hashlib.sha1((nome + g("endereco")).encode()).hexdigest()[:12]
        l = dict(id=lid, nome=nome, endereco=g("endereco"), telefone=tel, whatsapp=places.normaliza_tel(tel), celular=places.eh_celular(tel), site=g("site"), nota=nota,
                 avaliacoes=av, maps_url=g("maps_url"), tipo=g("tipo"), tipos=[], busca=g("busca") or g("tipo"), status_maps="OPERATIONAL", rede=False)
        antigo = get_lead(lid)
        if antigo:
            continue
        l["nicho"] = niches.detectar(l["busca"], l["tipo"], nome)
        save_lead(l)
        n += 1
    return dict(lidas=total, novas=n)


# ------------------------------------------------------------------ exportação
def exportar_zip(ids):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("index.html", "<!doctype html><meta charset=utf-8><meta name=robots content='noindex,nofollow'><title>Demonstrações</title><p>Área reservada.</p>")
        z.writestr("robots.txt", "User-agent: *\nDisallow: /\n")
        z.writestr("_headers", "/*\n  X-Robots-Tag: noindex, nofollow\n")
        for i in ids:
            l = get_lead(i)
            sg = (l or {}).get("site_gerado")
            if not sg:
                continue
            pasta = SITES / sg["folder"]
            for f in pasta.rglob("*"):
                if f.is_file() and f.name != "REVISAR.txt":
                    z.write(f, f"{sg['folder']}/{f.relative_to(pasta).as_posix()}")
    return buf.getvalue()


def dados_pacote_ia(l):
    """Monta briefing e direção de arte para uma IA externa, em português brasileiro."""
    a = l.get("analise") or {}
    loc = {k: l.get(k, "") for k in ("bairro", "cidade", "uf", "endereco") if l.get(k)}
    modo_imagens = l.get("modo_imagens") or "gerar"
    fotos = list(l.get("fotos_upload") or []) if modo_imagens in ("enviadas", "ambas") else []
    fotos = [f for f in fotos if isinstance(f, dict)
             and re.fullmatch(r"foto-\d{2}\.(jpg|png|webp)", f.get("filename", ""))
             and (pasta_fotos_lead(l["id"]) / f["filename"]).is_file()]
    if not fotos and modo_imagens in ("enviadas", "ambas"):
        modo_imagens = "gerar"
    fatos = {
        "revisado_pelo_usuario": bool(l.get("revisado_por_usuario")),
        "data_da_revisao": l.get("revisado_em", ""),
        "nome": l.get("nome", ""),
        "categoria": l.get("tipo") or l.get("nicho", ""),
        "localizacao": loc,
        "telefone_publico": l.get("telefone", ""),
        "whatsapp_publico": l.get("whatsapp") or a.get("whatsapp", ""),
        "instagram_publico": l.get("instagram") or a.get("instagram", ""),
        "linktree_publico": l.get("linktree_url", ""),
        "site_atual": l.get("site", ""),
        "google_maps_url": l.get("maps_url", ""),
        "outras_fontes_publicas": l.get("outras_fontes", ""),
        "nota_google": l.get("nota_manual") or l.get("nota"),
        "quantidade_avaliacoes_google": l.get("avaliacoes_manual") or l.get("avaliacoes"),
        "horarios_encontrados": l.get("horario_manual") or l.get("horario") or [],
        "servicos_encontrados": l.get("servicos_manual") or a.get("servicos") or [],
        "descricao_encontrada": l.get("descricao_manual") or a.get("sobre") or l.get("resumo", ""),
        "observacoes_do_usuario": l.get("observacoes_manual", ""),
        "problemas_observados_no_site_atual": [x.get("t", "") for x in a.get("problemas", []) if isinstance(x, dict) and x.get("t")],
        "oportunidades_de_melhoria": l.get("melhorias") or [],
        "modo_de_imagens": {"enviadas": "usar somente as melhores fotos enviadas", "gerar": "gerar imagens originais com IA", "ambas": "usar fotos enviadas e complementar com imagens geradas por IA"}.get(modo_imagens, "gerar imagens originais com IA"),
        "arquivos_de_foto_anexados": [f"fotos-enviadas/{x['filename']}" for x in fotos],
    }
    if fotos and modo_imagens == "enviadas":
        direcao_imagens = """## Imagens — fotos enviadas pelo usuário
Examine as fotos da pasta `fotos-enviadas/`; escolha de 2 a 6 imagens (ou todas se houver menos) pela nitidez, luz, variedade e relevância, não apenas pelo nome. Use os arquivos locais, preserve a proporção e informe quais escolheu. Não substitua as fotos por banco de imagens ou geração. Não use fotos com pacientes identificáveis, procedimentos ou antes/depois sem confirmação explícita de autorização e contexto; coloque isso na lista de revisão. Com 2 ou mais imagens, faça carrossel com troca a cada 5 segundos, setas, indicadores e pausa/retomada; pause em hover/foco, aceite teclado e swipe, desligue autoplay com `prefers-reduced-motion` e mantenha as imagens dentro de um único quadro estável, sem sobreposição ou mudança de altura. Com 1 foto, use uma imagem estática. Não publique.
"""
        prompt_imagens = f"""# Direção de imagens — {fatos['nome']}
Examine os arquivos em `fotos-enviadas/`, escolha de 2 a 6 imagens nítidas e variadas. Use-as no site e configure um carrossel automático a cada 5 segundos, com setas, indicadores e pausa/retomada acessíveis. Se houver apenas uma, use-a como imagem estática. Não gere substitutas nem use imagens de banco. Informe os nomes dos arquivos usados. Não publique sem confirmação de autorização.
"""
    elif fotos and modo_imagens == "ambas":
        direcao_imagens = f"""## Imagens — fotos enviadas e geração por IA
Examine as fotos em `fotos-enviadas/` e use de 2 a 6 imagens nítidas e variadas do negócio. Não as substitua. Gere até 2 imagens conceituais originais para complementar, somente se a ferramenta de imagem estiver disponível. Salve-as localmente e identifique-as como “imagem ilustrativa”; nunca as apresente como espaço, profissional, paciente ou resultado real. Para odontologia/saúde, prefira interiores vazios e detalhes de ambiente; não gere rostos, bocas, procedimentos, antes/depois ou resultados clínicos. Se faltar confirmação de autorização das fotos enviadas, liste isso para revisão. No carrossel, use um único quadro de altura estável, sem sobrepor uma imagem à outra; adicione setas, indicadores e pausa, desligue autoplay com `prefers-reduced-motion` e liste os arquivos usados e gerados. Não use imagens de banco nem copie fotos do Google Maps.
"""
        prompt_imagens = f"""# Fotos e imagens geradas para {fatos['nome']}
Use as melhores fotos de `fotos-enviadas/` como fotos reais do estabelecimento e gere até 2 imagens conceituais adicionais. Monte um carrossel automático com as imagens disponíveis, identificando as imagens geradas como ilustrativas. Use setas, indicadores e controle de pausa; avance a cada 5 segundos e respeite `prefers-reduced-motion`. Salve tudo localmente e liste os arquivos usados e gerados. Não publique sem confirmação de autorização das fotos.
"""
    else:
        direcao_imagens = f"""## Imagens — nenhuma foto foi enviada
Não há fotos do estabelecimento no pacote. Se a geração de imagens estiver disponível nesta conversa, gere 3 imagens originais: uma capa horizontal e duas imagens de apoio, com direção de arte coerente com o segmento {fatos['categoria']} e com o conceito escolhido. Salve-as como arquivos locais e use-as realmente na página; identifique-as como ilustrativas e não sugira que retratam o estabelecimento, profissionais, pacientes ou clientes reais. Não use URLs quebradas, fotos aleatórias, imagens do Google Maps, nem repita o mesmo arquivo. Para odontologia/saúde, não mostre procedimentos invasivos, resultados clínicos, antes/depois ou pessoas identificáveis. Com duas ou mais imagens, use carrossel com controles acessíveis e respeito a `prefers-reduced-motion`. Se a geração não estiver disponível, conclua o site com uma composição tipográfica ou ilustração própria em CSS/SVG, sem fingir que criou fotos; informe essa limitação ao final.
"""
        prompt_imagens = f"""# Gerar imagens conceituais para {fatos['nome']}
Não foram enviadas fotos. Gere 3 imagens originais para o segmento {fatos['categoria']}: uma imagem horizontal para a capa e duas imagens de apoio diferentes. Use paleta e luz coerentes com a direção visual do briefing; identifique as imagens como ilustrativas. Use as três num carrossel automático que avance a cada 5 segundos, com setas, indicadores, controle de pausa e respeito a `prefers-reduced-motion`. Salve os arquivos no projeto e informe seus nomes. Não inclua texto, marcas, logotipos ou pessoas identificáveis; não sugira que retratam o estabelecimento, sua equipe, pacientes ou clientes reais. Em odontologia/saúde, evite procedimentos invasivos e promessas de resultado. Se a plataforma não puder gerar imagens, informe isso sem usar banco genérico nem alegar geração.
"""

    categoria_busca = niches.sem_acento(str(fatos.get("categoria") or "")).lower()
    if any(termo in categoria_busca for termo in ("odont", "dent")):
        direcao_odonto = """## Direção específica para odontologia
Deixe explícito já no primeiro bloco que se trata de odontologia, sem deixar o slogan substituir o nome da profissional como marca. Enxugue a apresentação institucional para uma ou duas frases. Dê prioridade visual e de leitura a tratamentos/serviços, como pedir informações de orçamento e como entrar em contato. Na navegação, use Serviços, Orçamento/Contato e um link discreto “Saiba mais”; deixe a apresentação completa da Dra. e da clínica numa seção secundária mais abaixo, acessível por esse link.

Use referências visuais reconhecíveis da odontologia e do que a clínica realmente oferece: fotos reais do consultório e, quando necessário, ilustrações próprias de materiais, instrumentos ou elementos dentários. Se as imagens forem geradas, prefira ilustrações editoriais ou ambientes sem pessoas; identifique-as como ilustrativas. Não use close-up de boca genérico, imagem que pareça mostrar paciente real, procedimento, caso clínico ou antes/depois. Não transforme sugestões de tratamento em serviços confirmados.

Crie uma área “Orçamento e contato” logo depois dos serviços. Mostre preço apenas se estiver no briefing; caso contrário, convide a pessoa a consultar valores pelo WhatsApp/telefone confirmado, sem inventar preço, condições, convênios ou promessa de resultado. A área deve responder claramente qual é o próximo passo e usar CTA funcional. Remova frases entre aspas que possam parecer depoimento quando não houver fonte.
"""
    else:
        direcao_odonto = "Use referências visuais específicas do segmento e das atividades reais deste negócio; não aplique símbolos ou imagens odontológicas se o briefing não for de odontologia."

    prompt = f"""# Crie o site completo de {fatos['nome']}

## Entrega
Implemente no projeto aberto uma página completa, responsiva e navegável; não pare em plano, wireframe ou mockup. Preserve a stack e o que já funciona. Converse e escreva todo o conteúdo em português brasileiro. Faça a primeira versão sem perguntas; ao final, liste em português os dados que precisam de confirmação.

## Direção de design
Leia o briefing e examine os arquivos de imagem antes de decidir. Identifique: público, necessidade principal, ação desejada e até três fatos que tornam este negócio específico. Compare brevemente duas direções visuais e escolha uma baseada no nome, identidade existente, fotos, local ou outro detalhe real. Escreva uma frase-conceito que passaria no teste do concorrente: ela deve combinar com este negócio, não com qualquer empresa do nicho.

Antes de implementar, defina uma direção compacta: paleta com 4–6 cores HEX e seus papéis, tipografia, alinhamento, composição diferente para cada seção, tratamento de imagens e um princípio de motion. Dê destaque ao nome do negócio como marca. Se houver identidade ou fotos, use-as como referência; sem identidade definida, faça uma proposta editável. Não aplique automaticamente paletas, hero centralizado, fileiras de cards, gradientes, rótulos decorativos ou a mesma fórmula de páginas de IA. Escolha um elemento memorável ligado ao briefing e mantenha o restante claro e disciplinado.

## Conteúdo completo e conversão
Projete a jornada para uma pessoa que ainda não conhece o negócio: entender quem atende, o que pode encontrar, por que confiar com base em evidências reais e como dar o próximo passo. O nome do profissional/estabelecimento precisa aparecer como marca principal já no primeiro bloco; o slogan não deve tomar o lugar do nome. Mostre o bairro/cidade quando confirmados e um CTA primário claro acima da dobra. Repita uma chamada final depois de apresentar os serviços e informações práticas, sem encher cada seção de botões.

Enxugue a apresentação institucional no início. A primeira tela deve explicar a oferta e levar à ação, não gastar a maior parte da página apresentando a empresa. Ponha serviços e contato/orçamento antes da biografia longa; mova a apresentação completa para uma seção secundária “Saiba mais” ou equivalente. Monte a arquitetura conforme o nicho: início, serviços, orçamento/contato, espaço ou portfólio, localização/horários, apresentação completa e rodapé. Inclua FAQ só quando puder responder sem inventar políticas, preços ou condições.

A seção de serviços sempre deve existir: use os serviços confirmados; se faltarem, proponha uma lista curta e plausível para o nicho em uma área da prévia privada chamada “Sugestões para confirmar”. Faça as sugestões parecerem editáveis, não depoimentos nem ofertas vigentes. O arquivo de revisão do pacote deve listar o que falta validar; não exponha avisos técnicos ou campos vazios no design final da página. Quando não houver preços no briefing, crie um caminho de contato para consultar orçamento, sem publicar preços inventados.

Use somente fatos do briefing. Não invente serviços efetivamente oferecidos, preços, promoções, convênios, credenciais, equipe, resultados, avaliações/depoimentos, horários, endereço, telefone ou funcionalidades. Não use nota/contagem do Google como depoimento. Para saúde/odontologia, não prometa resultado, não use antes/depois, nem sugira tratamento individual. CTA de WhatsApp/ligação/mapa só pode usar destino real do briefing; se houver WhatsApp, prefira mensagem inicial neutra (“Olá, gostaria de informações sobre o atendimento”). Não simule formulário, agendamento ou integração. Mantenha textos, lista de serviços, contatos, links, tema e referências de imagem em uma estrutura de dados central e fácil de editar; use componentes com nomes claros.

## Experiência visual e movimento
Faça um site de nicho, não um pôster com frases soltas: hierarquia forte, nome em evidência, texto legível, seções com composições variadas, fotos grandes e bem recortadas e chamadas claras. Planeje mobile junto com desktop. Garanta contraste, foco de teclado, navegação funcional, texto alternativo e SEO local básico.

## Aplicação ao segmento
{direcao_odonto}

Âncoras devem rolar suavemente até o destino, manter o hash e compensar o cabeçalho fixo; não use scroll hijacking. Use CSS/APIs nativas primeiro; Motion for React só se já estiver instalado ou trouxer benefício claro, sem adicionar bibliotecas redundantes. Crie um momento inicial de motion intencional e microinterações úteis; evite fade-up idêntico em todos os blocos e parallax pesado. Todo conteúdo deve continuar visível se JavaScript falhar. Respeite `prefers-reduced-motion` e desligue autoplay nesse modo.

Se houver duas ou mais imagens, ofereça carrossel real que avança a cada 5 segundos, com setas, indicadores, pausa/retomada, teclado e swipe; pause ao receber foco ou hover e não duplique fotos. Com uma imagem, faça uma composição estática. Confira na prévia as âncoras, botões e carrossel.

## Imagens
{direcao_imagens}
## Briefing do Radar
Os dados abaixo foram reunidos pelo Radar e podem precisar de aprovação do responsável. Trate campos vazios como desconhecidos.
{json.dumps(fatos, ensure_ascii=False, indent=2)}

## Revisão de qualidade e privacidade
Depois de implementar, confira desktop e celular e corrija os três problemas mais importantes. Revise: marca e CTA no primeiro bloco; hierarquia e leitura; cobertura dos fatos do briefing; variedade e sequência das seções; cada link e âncora; foco de teclado; movimento reduzido; carrossel estável em repouso e durante troca; ausência de texto em inglês, imagens inventadas como reais e conteúdo genérico. Mantenha o HTML/conteúdo visível se JavaScript falhar. Só diga que testou o que realmente abriu e verificou. Deixe a prévia privada, editável e com `noindex`; não publique, conecte domínio nem envie mensagens. Termine com as pendências concretas do `CHECKLIST-REVISAO.txt`, separando dados faltantes de sugestões que precisam de aprovação.
"""
    return fatos, prompt, prompt_imagens


def checklist_revisao_site(fatos):
    """Lista dados ausentes e validações humanas antes de apresentar a prévia."""
    def informado(valor):
        if valor is None or valor is False:
            return False
        if isinstance(valor, str):
            return valor.strip().lower() not in ("", "-", "n/a", "não informado", "nao informado")
        if isinstance(valor, dict):
            return any(informado(v) for v in valor.values())
        if isinstance(valor, (list, tuple, set)):
            return any(informado(v) for v in valor)
        return True

    pendencias = []
    local = fatos.get("localizacao") or {}
    if not fatos.get("revisado_pelo_usuario"):
        pendencias.append("Revisar todos os dados do briefing com o responsável pelo negócio.")
    if not informado(fatos.get("nome")):
        pendencias.append("Confirmar a grafia do nome e da marca.")
    if not informado(fatos.get("categoria")):
        pendencias.append("Confirmar a categoria, especialidade ou segmento que deve aparecer no site.")
    if not informado(local.get("endereco")):
        pendencias.append("Confirmar o endereço completo antes de exibir localização.")
    if not informado(fatos.get("google_maps_url")):
        pendencias.append("Confirmar o link correto do Google Maps, se a página oferecer rota.")
    if not informado(fatos.get("horarios_encontrados")):
        pendencias.append("Confirmar dias e horários de atendimento; não publicar horários estimados.")
    if not informado(fatos.get("servicos_encontrados")):
        pendencias.append("Aprovar, editar ou remover as sugestões de serviços do nicho antes de apresentar como oferta.")
    pendencias.append("Confirmar se preços/condições podem ser publicados ou se o orçamento deve ser consultado pelo contato; não usar valores estimados.")
    if not informado(fatos.get("whatsapp_publico")) and not informado(fatos.get("telefone_publico")):
        pendencias.append("Confirmar pelo menos um canal de contato para a chamada principal.")
    if not informado(fatos.get("descricao_encontrada")):
        pendencias.append("Confirmar uma apresentação curta: abordagem, público e diferenciais reais.")
    categoria = str(fatos.get("categoria") or "").casefold()
    descricao = str(fatos.get("descricao_encontrada") or "")
    if any(palavra in categoria for palavra in ("odont", "dent", "medic", "clínic", "clinic")) and not re.search(r"\b(CRO|CRM|COREN|CREFITO)\b", descricao, re.I):
        pendencias.append("Confirmar o nome profissional e o registro de conselho que devem aparecer, se aplicável.")
    if not informado(fatos.get("arquivos_de_foto_anexados")):
        pendencias.append("Revisar as imagens ilustrativas geradas; elas não devem parecer fotos reais do estabelecimento.")
    else:
        pendencias.append("Confirmar autorização de uso das fotos enviadas, especialmente imagens de pacientes ou terceiros.")

    linhas = [
        "CHECKLIST DE REVISÃO — PRÉVIA DO SITE",
        "Use esta lista antes de enviar a proposta ao estabelecimento. Itens ausentes não devem ser preenchidos com suposições.",
        "",
        "DADOS/SUGESTÕES PARA CONFIRMAR",
    ]
    linhas.extend(f"[ ] {item}" for item in pendencias)
    if not pendencias:
        linhas.append("[x] Nenhuma lacuna principal foi detectada automaticamente; ainda confira os dados com o responsável.")
    linhas.extend([
        "",
        "REVISÃO DA PRÉVIA",
        "[ ] Confirme nome, serviços, credenciais e contatos; aprove ou remova cada sugestão.",
        "[ ] Abra todos os botões, links, âncoras e localização; confirme que levam ao destino certo.",
        "[ ] Veja o site em celular e desktop; confira o carrossel parado e durante a troca de imagem.",
        "[ ] Confirme autorização das imagens e que nenhuma ilustração parece retratar pacientes, equipe ou resultados reais.",
        "[ ] Mantenha a prévia privada e `noindex` até receber aprovação; publicar é uma etapa separada.",
    ])
    return "\n".join(linhas) + "\n"


def exportar_pacotes_ia(ids):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for lid in ids:
            l = get_lead(lid)
            if not l:
                continue
            fatos, prompt, prompt_imagens = dados_pacote_ia(l)
            pasta = f"{slug(l.get('nome', 'negocio'))}-{re.sub(r'[^a-zA-Z0-9]', '', lid)[:8]}"
            z.writestr(f"{pasta}/briefing.json", json.dumps(fatos, ensure_ascii=False, indent=2))
            z.writestr(f"{pasta}/CHECKLIST-REVISAO.txt", checklist_revisao_site(fatos))
            z.writestr(f"{pasta}/PROMPT-LOVABLE.md", prompt + "\n\n## Execução no Lovable\nImplemente diretamente no projeto aberto, entregue a prévia nesta resposta e mantenha os arquivos/componentes editáveis. Se precisar perguntar algo, pergunte em português brasileiro somente depois da primeira versão. Não publique.\n")
            z.writestr(f"{pasta}/PROMPT-BOLT.md", prompt + "\n\n## Execução no Bolt\nImplemente como projeto web funcional, rode a prévia, corrija erros de build e preserve uma estrutura de componentes clara e editável. Converse somente em português brasileiro. Não publique.\n")
            z.writestr(f"{pasta}/PROMPT-REPLIT.md", prompt + "\n\n## Execução no Replit\nCrie o projeto web, execute-o no workspace e mostre a prévia funcional. Mantenha código e conteúdo editáveis, corrija erros e converse somente em português brasileiro. Não publique.\n")
            z.writestr(f"{pasta}/PROMPT-V0.md", prompt + "\n\n## Execução no v0\nAbra o ZIP e localize a pasta deste negócio pelo `briefing.json`. Leia o `LEIA-ME.txt`, o `CHECKLIST-REVISAO.txt`, o briefing, este prompt e examine as fotos locais. Implemente no projeto aberto; não responda apenas descrevendo arquivos. Preserve stack, conteúdo existente e componentes úteis. Se precisar gerar imagens e a capacidade não estiver disponível nesta conversa, conclua o site com uma composição visual coerente sem imagens falsas e informe exatamente o que faltou. No fim, apresente a prévia funcional e liste confirmações pendentes. Não publique.\n")
            modo = l.get("modo_imagens") or "gerar"
            if modo in ("enviadas", "ambas") and not fatos["arquivos_de_foto_anexados"]:
                modo = "gerar"
            nome_lead = l.get("nome", "este estabelecimento")
            mensagem_v0 = (
                f"Use o ZIP anexado para implementar o site completo de {nome_lead} no projeto v0 aberto. "
                f"Localize a pasta pelo briefing.json de {nome_lead}; leia o LEIA-ME.txt e PROMPT-V0.md e examine as fotos. "
                "Siga o prompt, use somente os dados dessa pasta e não pergunte antes de criar a primeira versão. "
                "Entregue a prévia completa, responsiva, funcional e editável; não publique nem conecte domínio."
            )
            if modo == "enviadas":
                mensagem_v0 += " Use as melhores fotos reais de fotos-enviadas e não as substitua por imagens geradas."
            elif modo == "ambas":
                mensagem_v0 += " Use as melhores fotos enviadas como imagens reais e complemente com imagens geradas, sinalizadas como ilustrativas."
            else:
                mensagem_v0 += " Gere as imagens originais descritas no prompt se a geração estiver disponível; se não estiver, não simule nem use fotos falsas e informe a limitação."
            z.writestr(f"{pasta}/INSTRUCAO-PARA-V0.txt", mensagem_v0)
            z.writestr(f"{pasta}/PROMPT-IMAGENS.md", prompt_imagens)
            fotos = list(l.get("fotos_upload") or []) if l.get("modo_imagens") in ("enviadas", "ambas") else []
            for foto in fotos:
                arquivo = pasta_fotos_lead(lid) / foto.get("filename", "")
                if arquivo.is_file() and arquivo.parent.resolve() == pasta_fotos_lead(lid).resolve():
                    z.write(arquivo, f"{pasta}/fotos-enviadas/{foto['filename']}")
            leia = "Para usar o v0: anexe o ZIP na conversa e cole a instrução de INSTRUCAO-PARA-V0.txt. O PROMPT-V0.md contém os requisitos completos do site. CHECKLIST-REVISAO.txt lista lacunas do briefing e verificações antes de apresentar.\nPara outras plataformas, envie o prompt correspondente com briefing.json.\n"
            if fotos:
                leia += "As fotos enviadas por você estão em fotos-enviadas/. O prompt pede para usá-las como imagens do estabelecimento. Confirme autorização antes de publicar.\n"
                if l.get("modo_imagens") == "ambas":
                    leia += "Você escolheu as duas opções: o prompt também pede imagens conceituais geradas por IA para complementar as fotos reais.\n"
            else:
                leia += "Não há fotos anexadas. O prompt pede que a plataforma gere 3 imagens originais locais e informe se não tiver recurso de geração; não use imagens genéricas como se fossem do estabelecimento.\n"
            leia += "Todos os prompts e o conteúdo do site devem ficar em português brasileiro. Confira cada informação. O Radar não envia dados, não cria/publica contas e não publica o site por você.\n"
            z.writestr(f"{pasta}/LEIA-ME.txt", leia)

    return buf.getvalue()


# ------------------------------------------------------------------ HTTP
def detalhe(l):
    c = cfg()
    l.setdefault("melhorias", calc_melhorias(l))
    if l.get("site_gerado"):
        l["editor"] = editor_valores(l)
    l["editor_tem_historico"] = bool(l.get("historico_edicao_site"))
    l.pop("historico_edicao_site", None)
    canais, msgs = outreach.canais(l, c, l.get("demo_url", ""))
    return dict(lead=l, canais=canais, mensagens=msgs)


class H(BaseHTTPRequestHandler):
    server_version = "RadarLocal/1.0"

    def log_message(self, *a):
        pass

    def _host_ok(self):
        h = (self.headers.get("Host") or "").split(":")[0]
        return h in ("127.0.0.1", "localhost")

    def _json(self, obj, code=200):
        b = json.dumps(obj, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(b)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(b)

    def _arquivo(self, caminho, tipo=None):
        try:
            dados = caminho.read_bytes()
        except OSError:
            return self._json({"erro": "Arquivo não encontrado."}, 404)
        self.send_response(200)
        self.send_header("Content-Type", tipo or mimetypes.guess_type(str(caminho))[0] or "application/octet-stream")
        self.send_header("Content-Length", str(len(dados)))
        self.end_headers()
        self.wfile.write(dados)

    def do_GET(self):
        if not self._host_ok():
            return self._json({"erro": "Acesso negado."}, 403)
        u = urlparse(self.path)
        q = {k: v[0] for k, v in parse_qs(u.query).items()}
        try:
            if u.path == "/":
                return self._arquivo(ROOT / "dashboard.html", "text/html; charset=utf-8")
            if u.path == "/api/estado":
                c = cfg()
                return self._json(dict(google=bool(c["google_maps_key"]), pexels=bool(c["pexels_key"]), google_mask=mask(c["google_maps_key"]), pexels_mask=mask(c["pexels_key"]),
                                       usado=usado(), limite=int(c["limite_mensal"]), seu_nome=c["seu_nome"], demo_base_url=c["demo_base_url"], baixar_imagens=c["baixar_imagens"],
                                       niches=[dict(k=k, label=v["label"]) for k, v in niches.NICHOS.items()]))
            if u.path == "/api/leads":
                with LOCK:
                    rows = CON.execute("SELECT data FROM leads ORDER BY score DESC, updated DESC").fetchall()
                ls = [json.loads(r["data"]) for r in rows]
                if q.get("status"):
                    ls = [l for l in ls if l.get("status") == q["status"]]
                if q.get("q"):
                    t = niches.sem_acento(q["q"])
                    ls = [l for l in ls if t in niches.sem_acento(l["nome"] + " " + l.get("endereco", "") + " " + l.get("tipo", ""))]
                return self._json([resumo(l) for l in ls])
            if u.path == "/api/lead":
                l = get_lead(q.get("id", ""))
                return self._json(detalhe(l)) if l else self._json({"erro": "Lead não encontrado."}, 404)
            if u.path == "/api/job":
                j = JOBS.get(q.get("id", ""))
                return self._json(j) if j else self._json({"erro": "Tarefa não encontrada."}, 404)
            if u.path.startswith("/preview/"):
                rel = unquote(u.path[len("/preview/"):])
                alvo = (SITES / rel).resolve()
                if SITES.resolve() not in alvo.parents and alvo != SITES.resolve():
                    return self._json({"erro": "Caminho inválido."}, 400)
                if alvo.is_dir():
                    alvo = alvo / "index.html"
                if alvo.name == "REVISAR.txt":
                    return self._json({"erro": "Não disponível."}, 404)
                return self._arquivo(alvo)
            if u.path == "/pacotes-ia.zip":
                ids = [i for i in q.get("ids", "").split(",") if i]
                if not ids:
                    return self._json({"erro": "Selecione ao menos um lead."}, 400)
                leads = [get_lead(i) for i in ids]
                faltam = [(l or {}).get("nome", "lead") for l in leads if not l or not l.get("revisado_por_usuario")]
                if faltam:
                    return self._json({"erro": "Confira e marque como revisados os dados antes de gerar pacote: " + ", ".join(faltam)}, 400)
                dados = exportar_pacotes_ia(ids)
                self.send_response(200)
                self.send_header("Content-Type", "application/zip")
                self.send_header("Content-Disposition", 'attachment; filename="pacotes-para-ias.zip"')
                self.send_header("Content-Length", str(len(dados)))
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(dados)
                return
            if u.path == "/export.zip":
                ids = [i for i in q.get("ids", "").split(",") if i]
                if not ids:
                    with LOCK:
                        ids = [r["id"] for r in CON.execute("SELECT id FROM leads").fetchall()]
                dados = exportar_zip(ids)
                self.send_response(200)
                self.send_header("Content-Type", "application/zip")
                self.send_header("Content-Disposition", 'attachment; filename="radar_demos.zip"')
                self.send_header("Content-Length", str(len(dados)))
                self.end_headers()
                self.wfile.write(dados)
                return
            self._json({"erro": "Não encontrado."}, 404)
        except Exception as e:
            log(traceback.format_exc())
            self._json({"erro": f"Erro interno: {type(e).__name__}. Veja radar.log."}, 500)

    def do_POST(self):
        if not self._host_ok() or self.headers.get("X-Radar") != "1":
            return self._json({"erro": "Requisição recusada (proteção local)."}, 403)
        try:
            n = int(self.headers.get("Content-Length") or 0)
            if n > 8_000_000:
                return self._json({"erro": "Arquivo grande demais."}, 413)
            p = json.loads(self.rfile.read(n) or b"{}")
            r = self.path
            if r == "/api/config":
                salvar_cfg(p)
                return self._json({"ok": True})
            if r == "/api/estimar":
                return self._json(estimar(p))
            if r == "/api/buscar":
                j = job_novo("busca")
                em_thread(rodar_busca, j, p)
                return self._json({"job": j["id"]})
            if r == "/api/gerar":
                ids = p.get("ids", [])
                if not ids:
                    return self._json({"erro": "Selecione ao menos um lead."}, 400)
                j = job_novo("gerar")
                em_thread(rodar_geracao, j, ids, p.get("opcoes", {}))
                return self._json({"job": j["id"]})
            if r == "/api/midias-lead":
                l = get_lead(p.get("id", ""))
                if not l:
                    return self._json({"erro": "Lead não encontrado."}, 404)
                modo = p.get("modo", "gerar")
                if modo == "auto":
                    modo = "enviadas" if p.get("fotos") or l.get("fotos_upload") else "gerar"
                if modo not in ("enviadas", "gerar", "ambas"):
                    return self._json({"erro": "Escolha fotos enviadas, imagens geradas ou as duas opções."}, 400)
                itens = p.get("fotos", [])
                # Uma foto por requisição evita corpos JSON enormes e permite progresso
                # confiável ao enviar coleções de até 40 imagens.
                if not isinstance(itens, list) or len(itens) > 1:
                    return self._json({"erro": "Envie as fotos uma por vez."}, 400)
                if modo == "gerar" and itens:
                    return self._json({"erro": "Você escolheu imagens de IA. Selecione 'Fotos enviadas' ou 'As duas' para anexar fotos."}, 400)
                decodificadas, total = [], 0
                extensoes = {"jpeg": ("jpg", b"\xff\xd8\xff"), "png": ("png", b"\x89PNG\r\n\x1a\n"), "webp": ("webp", b"RIFF")}
                for item in itens:
                    m = re.fullmatch(r"data:image/(jpeg|png|webp);base64,([A-Za-z0-9+/=]+)", str(item.get("data", "")))
                    if not m:
                        return self._json({"erro": "Formato inválido. Use JPG, PNG ou WebP."}, 400)
                    formato, texto = m.group(1), m.group(2)
                    try:
                        conteudo = base64.b64decode(texto, validate=True)
                    except Exception:
                        return self._json({"erro": "Não consegui ler uma das fotos."}, 400)
                    ext, assinatura = extensoes[formato]
                    valido = conteudo.startswith(assinatura) and (formato != "webp" or conteudo[8:12] == b"WEBP")
                    if not valido or not conteudo or len(conteudo) > 3_000_000:
                        return self._json({"erro": "Cada foto deve ser JPG, PNG ou WebP válida e ter até 3 MB."}, 400)
                    total += len(conteudo)
                    if total > 3_000_000:
                        return self._json({"erro": "Cada envio pode conter até 3 MB."}, 413)
                    decodificadas.append((ext, conteudo))
                diretorio = pasta_fotos_lead(l["id"])
                existentes = list(l.get("fotos_upload") or [])
                if modo in ("enviadas", "ambas") and not decodificadas and (p.get("substituir") or not existentes):
                    return self._json({"erro": "Essa opção precisa de ao menos uma foto enviada. Selecione as fotos ou escolha imagens geradas por IA."}, 400)
                contagem_atual = 0 if p.get("substituir") else len(existentes)
                if contagem_atual + len(decodificadas) > 40:
                    return self._json({"erro": "O limite é 40 fotos por lead. Remova fotos antes de enviar outras."}, 400)
                tamanho_atual = 0
                if not p.get("substituir"):
                    for atual in existentes:
                        nome = atual.get("filename", "")
                        if re.fullmatch(r"foto-\d{2}\.(jpg|png|webp)", nome):
                            arquivo_atual = diretorio / nome
                            if arquivo_atual.is_file() and arquivo_atual.parent.resolve() == diretorio.resolve():
                                tamanho_atual += arquivo_atual.stat().st_size
                if tamanho_atual + total > 40_000_000:
                    return self._json({"erro": "O total das fotos deste lead não pode ultrapassar 40 MB."}, 413)
                if p.get("substituir"):
                    for atual in existentes:
                        nome = atual.get("filename", "")
                        if re.fullmatch(r"foto-\d{2}\.(jpg|png|webp)", nome):
                            alvo = diretorio / nome
                            if alvo.is_file() and alvo.parent.resolve() == diretorio.resolve():
                                alvo.unlink()
                    existentes = []
                if decodificadas:
                    diretorio.mkdir(parents=True, exist_ok=True)
                    for ext, conteudo in decodificadas:
                        filename = f"foto-{len(existentes) + 1:02d}.{ext}"
                        (diretorio / filename).write_bytes(conteudo)
                        existentes.append({"filename": filename, "tipo": ext})
                l["fotos_upload"] = existentes
                l["modo_imagens"] = modo
                save_lead(l)
                return self._json({"fotos": existentes, "modo_imagens": modo})
            l = get_lead(p.get("id", "")) if p.get("id") else None
            if r == "/api/enriquecer" and l:
                enriquecer(l, forcar=True)
                return self._json(detalhe(get_lead(l["id"])))
            if r == "/api/dominios" and l:
                enriquecer(l)
                l["dominios"] = dict(quando=agora(), itens=domains.sugerir_e_checar(l["nome"], l.get("cidade", ""), l.get("bairro", ""), l["nicho"], l.get("uf", "").lower()))
                save_lead(l)
                return self._json(l["dominios"])
            if r == "/api/editar-site":
                return self._json(editar_site(l, p))
            if r == "/api/desfazer-site":
                return self._json(desfazer_edicao_site(l))
            if r == "/api/manual":
                nome = str(p.get("nome", "")).strip()[:180]
                if not nome:
                    return self._json({"erro": "Informe o nome do estabelecimento."}, 400)
                lid = "manual_" + secrets.token_hex(8)
                l = dict(id=lid, nome=nome, tipo="", nicho="", endereco="", telefone="", whatsapp="", celular=False,
                         site="", instagram="", linktree_url="", maps_url="", outras_fontes="", nota=None, avaliacoes=0,
                         status="novo", status_maps="MANUAL", busca="Cadastro manual", tipos=[], rede=False,
                         revisado_por_usuario=False, demo=False)
                save_lead(l)
                return self._json(detalhe(l))
            if r == "/api/salvar" and l:
                campos = ("nome", "tipo", "nicho", "endereco", "bairro", "cidade", "uf", "telefone", "whatsapp",
                          "site", "instagram", "linktree_url", "maps_url", "outras_fontes", "horario_manual",
                          "servicos_manual", "descricao_manual", "observacoes_manual", "nota_manual", "avaliacoes_manual", "status", "notas", "followup", "demo_url", "nicho_forcado")
                revisao = bool(p.get("revisado_por_usuario", l.get("revisado_por_usuario", False)))
                alterou_fonte = any(k in p and p[k] != l.get(k, "") for k in campos if k not in ("status", "notas", "followup", "demo_url"))
                for k in campos:
                    if k in p:
                        v = p[k]
                        if isinstance(v, str):
                            v = v[:5000]
                        l[k] = v
                if "whatsapp" in p:
                    l["whatsapp"] = places.normaliza_tel(str(p["whatsapp"])) or str(p["whatsapp"])[:40]
                if alterou_fonte and "revisado_por_usuario" not in p:
                    revisao = False
                l["revisado_por_usuario"] = revisao
                l["revisado_em"] = agora() if revisao else ""
                save_lead(l)
                return self._json(detalhe(l))
            if r == "/api/excluir":
                with LOCK:
                    CON.execute("DELETE FROM leads WHERE id=?", (p.get("id"),)); CON.commit()
                return self._json({"ok": True})
            if r == "/api/importar":
                return self._json(importar_csv(p.get("csv", "")))
            if r == "/api/demo":
                for d in demo_leads():
                    if not get_lead(d["id"]):
                        d["nicho"] = niches.detectar(d["busca"], d["tipo"], " ".join(d["tipos"]), d["nome"])
                        save_lead(d)
                return self._json({"ok": True})
            self._json({"erro": "Ação inválida ou lead não encontrado."}, 400)
        except json.JSONDecodeError:
            self._json({"erro": "Dados inválidos."}, 400)
        except ValueError as e:
            self._json({"erro": str(e)}, 400)
        except places.ErroAPI as e:
            self._json({"erro": str(e)}, 502)
        except Exception as e:
            log(traceback.format_exc())
            self._json({"erro": f"Erro interno: {type(e).__name__}: {e}. Veja radar.log."}, 500)


def main():
    ap = argparse.ArgumentParser(description="Radar Local")
    ap.add_argument("--porta", type=int, default=8765)
    ap.add_argument("--sem-navegador", action="store_true")
    a = ap.parse_args()
    SITES.mkdir(exist_ok=True)
    srv = None
    for porta in range(a.porta, a.porta + 10):
        try:
            srv = ThreadingHTTPServer(("127.0.0.1", porta), H)
            break
        except OSError:
            continue
    if not srv:
        sys.exit("Nenhuma porta livre entre %d e %d. Feche outros programas ou use --porta." % (a.porta, a.porta + 9))
    url = f"http://127.0.0.1:{srv.server_address[1]}"
    print(f"Radar Local rodando em {url}  (Ctrl+C para sair)")
    if not a.sem_navegador:
        threading.Timer(0.8, lambda: webbrowser.open(url)).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\nEncerrado.")


if __name__ == "__main__":
    main()



