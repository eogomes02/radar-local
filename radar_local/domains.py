"""Gerador de domínios + checagem de disponibilidade via RDAP (consulta pública e gratuita dos registros).
Atenção: 'livre' significa 'não consta como registrado'. Alguns nomes podem ser bloqueados ou reservados,
então confirme sempre no Registro.br (ou no registrador) antes de prometer o domínio ao cliente."""
import json
import re
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor

from niches import sem_acento

STOP = {"de", "da", "do", "das", "dos", "e", "a", "o", "ltda", "me", "epp", "eireli", "mei", "clinica", "consultorio",
        "centro", "studio", "estudio", "espaco", "casa", "grupo", "oficial", "the", "and", "s", "sa"}
# Extensões profissionais do .br (exigem comprovar o registro profissional no Registro.br).
PROFISSIONAL = {"advogado": ("adv.br", "OAB"), "dentista": ("odo.br", "CRO"), "psicologo": ("psc.br", "CRP"),
                "veterinario": ("vet.br", "CRMV"), "contabilidade": ("cnt.br", "CRC")}
PALAVRA_NICHO = {"dentista": "odonto", "advogado": "advocacia", "psicologo": "psicologia", "veterinario": "vet",
                 "contabilidade": "contabil", "imobiliaria": "imoveis", "academia": "fit", "oficina": "auto",
                 "restaurante": "", "estetica": "estetica", "estetica_cabelo": "beauty"}
RDAP = {"br": "https://rdap.registro.br/domain/", "com": "https://rdap.verisign.com/com/v1/domain/"}


def limpa(t):
    return re.sub(r"[^a-z0-9]", "", sem_acento(t))


def tokens(nome):
    ts = [limpa(t) for t in re.split(r"[\s\-_/&.,]+", sem_acento(nome))]
    return [t for t in ts if t and t not in STOP]


def valido(rotulo, tld):
    """Regras do .br: 2 a 26 caracteres, só a-z/0-9/hífen, sem hífen nas pontas."""
    if not re.fullmatch(r"[a-z0-9]([a-z0-9-]*[a-z0-9])?", rotulo or ""):
        return False
    return 2 <= len(rotulo) <= (26 if tld.endswith("br") else 63)


def sugerir(nome, cidade="", bairro="", nicho="generico", uf="", limite=24):
    t = tokens(nome)
    if not t:
        return []
    inteiro = "".join(t)
    dois = "".join(t[:2])
    sigla = "".join(x[0] for x in t) if len(t) >= 3 else ""
    local = [limpa(bairro), limpa(cidade), limpa(uf)]
    nw = PALAVRA_NICHO.get(nicho, "")
    if nw and nw in inteiro:
        nw = ""
    loc = lambda b, i: (b + local[i]) if local[i] and local[i] not in b else ""
    bases = [inteiro, dois, (t[0] + nw) if nw else "", (nw + t[0]) if nw else "", loc(inteiro, 0), loc(dois, 0),
             loc(inteiro, 1), loc(dois, 1), loc(inteiro, 2), loc(dois, 2), (sigla + nw) if sigla and nw else "",
             (t[0] + "-" + (nw or local[0])) if (nw or local[0]) else "", inteiro + "oficial", "use" + dois, dois + "online"]
    tlds = ["com.br", "com"]
    prof = PROFISSIONAL.get(nicho)
    cand, vistos = [], set()
    for ordem, b in enumerate(bases):
        if not b or b.startswith("-") or b.endswith("-"):
            continue
        for tld in tlds + ([prof[0]] if prof else []):
            if not valido(b, tld) or (b, tld) in vistos:
                continue
            vistos.add((b, tld))
            pontos = 100 - ordem * 4 - len(b) * 1.2 - (6 if tld == "com" else 0) - (10 if "-" in b else 0) - (8 if tld == (prof or ("",))[0] else 0)
            cand.append(dict(dominio=f"{b}.{tld}", pontos=round(pontos, 1), tld=tld,
                             nota=(f"Exige comprovar registro profissional ({prof[1]})." if prof and tld == prof[0] else "")))
    cand.sort(key=lambda c: -c["pontos"])
    return cand[:limite]


def checar(dominio, timeout=8):
    """'livre' | 'ocupado' | 'indefinido'. Nunca levanta exceção."""
    tld = dominio.rsplit(".", 1)[-1]
    base = RDAP.get(tld)
    if not base:
        return "indefinido", "Sem servidor de consulta para essa extensão."
    for tentativa in range(2):
        try:
            req = urllib.request.Request(base + dominio, headers={"User-Agent": "RadarLocal/1.0", "Accept": "application/rdap+json"})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                if r.status == 200:
                    return "ocupado", ""
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return "livre", ""
            if e.code == 429 and tentativa == 0:
                import time; time.sleep(2); continue
            return "indefinido", f"Consulta recusada (HTTP {e.code}). Confira no Registro.br."
        except Exception:
            if tentativa == 0:
                continue
            return "indefinido", "Sem resposta da consulta. Confira no Registro.br."
    return "indefinido", "Confira no Registro.br."


def sugerir_e_checar(nome, cidade="", bairro="", nicho="generico", uf="", limite=16):
    cand = sugerir(nome, cidade, bairro, nicho, uf, limite)
    with ThreadPoolExecutor(max_workers=6) as ex:
        res = list(ex.map(lambda c: checar(c["dominio"]), cand))
    for c, (st, msg) in zip(cand, res):
        c["status"] = st
        if msg:
            c["nota"] = (c["nota"] + " " + msg).strip()
    ordem = {"livre": 0, "indefinido": 1, "ocupado": 2}
    cand.sort(key=lambda c: (ordem[c["status"]], -c["pontos"]))
    return cand

