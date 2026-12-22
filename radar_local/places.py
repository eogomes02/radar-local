"""Google Places API (New): busca em lote, detalhes, filtros personalizáveis e nota de oportunidade.
Todos os erros da API viram mensagens em português com a solução."""
import json
import re
import time
import urllib.error
import urllib.request

BASE = "https://places.googleapis.com/v1"
CAMPOS_BUSCA = ",".join("places." + c for c in [
    "id", "displayName", "formattedAddress", "nationalPhoneNumber", "internationalPhoneNumber", "websiteUri",
    "rating", "userRatingCount", "googleMapsUri", "businessStatus", "types", "primaryTypeDisplayName", "location"]) + ",nextPageToken"
CAMPOS_DETALHE = ",".join([
    "id", "displayName", "formattedAddress", "nationalPhoneNumber", "internationalPhoneNumber", "websiteUri", "rating",
    "userRatingCount", "googleMapsUri", "businessStatus", "types", "primaryTypeDisplayName", "location",
    "regularOpeningHours.weekdayDescriptions", "editorialSummary", "reviews.text", "reviews.rating"])
REDES = ("instagram.com", "facebook.com", "fb.com", "linktr.ee", "wa.me", "beacons.ai", "bio.link", "linkin.bio", "tiktok.com", "ifood.com.br")
REDES_FRANQUIA = ["smart fit", "bluefit", "bio ritmo", "drogaria", "farmácia", "farmacia", "pacheco", "droga raia", "boticário",
                  "o boticário", "mcdonald", "burger king", "subway", "habib", "odontocompany", "sorridents", "oral sin", "oral-b",
                  "clínica popular", "clinica popular", "carrefour", "extra ", "assaí", "assai", "lojas americanas", "bradesco", "itaú", "itau"]


class ErroAPI(Exception):
    pass


def _msg_erro(code, corpo):
    try:
        e = json.loads(corpo).get("error", {})
        msg, status = e.get("message", ""), e.get("status", "")
    except Exception:
        msg = status = ""
    if code == 400:
        return f"Pedido inválido ({msg[:160]}). Revise o texto da busca."
    if code in (401, 403):
        if "billing" in msg.lower():
            return "Faturamento não ativado no Google Cloud. Ative o faturamento do projeto (há cota gratuita mensal) e tente de novo."
        if "not been used" in msg.lower() or "disabled" in msg.lower() or status == "PERMISSION_DENIED":
            return "A 'Places API (New)' não está ativada para essa chave. No Google Cloud, ative-a em 'APIs e serviços' e confira as restrições da chave."
        return "Chave do Google recusada. Confira se copiou inteira em Configurações e se a Places API (New) está ativada."
    if code == 429:
        return "Limite de requisições do Google atingido. Aguarde alguns minutos ou aumente a cota no Google Cloud."
    if code >= 500:
        return "O Google está instável agora. Tente novamente em alguns minutos."
    return f"Erro {code} da API do Google: {msg[:160]}"


def _req(url, chave, campos, corpo=None, tentativas=3):
    headers = {"Content-Type": "application/json", "X-Goog-Api-Key": chave, "X-Goog-FieldMask": campos}
    for i in range(tentativas):
        req = urllib.request.Request(url, data=json.dumps(corpo).encode() if corpo is not None else None,
                                     headers=headers, method="POST" if corpo is not None else "GET")
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            texto = e.read().decode(errors="replace")
            if e.code in (429, 500, 502, 503) and i < tentativas - 1:
                time.sleep(2 ** (i + 1))
                continue
            raise ErroAPI(_msg_erro(e.code, texto))
        except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
            if i < tentativas - 1:
                time.sleep(2 ** i)
                continue
            raise ErroAPI("Sem conexão com o Google. Verifique sua internet e tente de novo.")


def eh_celular(tel):
    d = re.sub(r"\D", "", tel or "")
    if d.startswith("55") and len(d) > 11:
        d = d[2:]
    return len(d) == 11 and d[2] == "9"


def normaliza_tel(tel):
    d = re.sub(r"\D", "", tel or "")
    if d.startswith("55") and len(d) in (12, 13):
        return d
    return "55" + d if len(d) in (10, 11) else ""


def normalizar(p):
    tel = p.get("nationalPhoneNumber", "")
    site = p.get("websiteUri", "")
    lead = dict(
        id=p.get("id", ""), nome=p.get("displayName", {}).get("text", ""), endereco=p.get("formattedAddress", ""),
        telefone=tel, whatsapp=normaliza_tel(p.get("internationalPhoneNumber") or tel), celular=eh_celular(tel),
        site=site, nota=p.get("rating"), avaliacoes=p.get("userRatingCount") or 0, maps_url=p.get("googleMapsUri", ""),
        status_maps=p.get("businessStatus", ""), tipos=p.get("types", []), tipo=p.get("primaryTypeDisplayName", {}).get("text", "") if isinstance(p.get("primaryTypeDisplayName"), dict) else "",
        lat=(p.get("location") or {}).get("latitude"), lng=(p.get("location") or {}).get("longitude"))
    if p.get("regularOpeningHours"):
        lead["horario"] = p["regularOpeningHours"].get("weekdayDescriptions", [])
    if p.get("editorialSummary"):
        lead["resumo"] = p["editorialSummary"].get("text", "")
    if p.get("reviews"):
        lead["reviews"] = [dict(nota=r.get("rating"), texto=(r.get("text") or {}).get("text", "")) for r in p["reviews"]]
    return lead


def buscar(chave, consulta, paginas=3, contador=None, limite=None):
    """Uma consulta de texto, até 3 páginas (20 por página). 'contador' é chamado a cada requisição à API."""
    achados, token = [], None
    for _ in range(max(1, min(paginas, 3))):
        if contador is not None and not contador.reservar(limite):
            raise ErroAPI("Limite de chamadas desta busca/mês atingido. Resultados parciais foram mantidos.")
        corpo = {"textQuery": consulta, "languageCode": "pt-BR", "regionCode": "BR", "pageSize": 20}
        if token:
            corpo["pageToken"] = token
        dados = _req(BASE + "/places:searchText", chave, CAMPOS_BUSCA, corpo)
        achados += [normalizar(p) for p in dados.get("places", [])]
        token = dados.get("nextPageToken")
        if not token:
            break
        time.sleep(2)  # o token de próxima página demora um instante para valer
    return achados


def detalhes(chave, place_id, contador=None):
    dados = _req(f"{BASE}/places/{place_id}?languageCode=pt-BR&regionCode=BR", chave, CAMPOS_DETALHE)
    if contador is not None:
        contador.n += 1
    return normalizar(dados)


# ---------------------------------------------------------------- filtros e nota
def situacao_site(lead):
    """sem_site | so_rede | nao_analisado | fraco | ok  (usa a análise se já existir)."""
    s = lead.get("site") or ""
    if not s:
        return "sem_site"
    if any(d in s.lower() for d in REDES):
        return "so_rede"
    a = lead.get("analise")
    if not a:
        return "nao_analisado"
    return "fraco" if (not a.get("ok") or a.get("score", 0) < 60) else "ok"


def marcar_redes(leads):
    """Marca possíveis franquias/redes: nome conhecido ou mesmo nome repetido 3+ vezes nos resultados."""
    cont = {}
    for l in leads:
        k = re.sub(r"\W+", " ", l["nome"].lower()).strip()
        cont[k] = cont.get(k, 0) + 1
    for l in leads:
        k = re.sub(r"\W+", " ", l["nome"].lower()).strip()
        l["rede"] = cont.get(k, 0) >= 3 or any(w in l["nome"].lower() for w in REDES_FRANQUIA)


def passa(lead, f):
    """Aplica os filtros do painel. Devolve (ok, motivo_da_recusa)."""
    if f.get("so_operacionais", True) and lead.get("status_maps") not in ("", "OPERATIONAL", None):
        return False, "fechado/temporário"
    if f.get("nota_min") and (lead.get("nota") or 0) < float(f["nota_min"]):
        return False, "nota baixa"
    if f.get("aval_min") and lead.get("avaliacoes", 0) < int(f["aval_min"]):
        return False, "poucas avaliações"
    if f.get("aval_max") and lead.get("avaliacoes", 0) > int(f["aval_max"]):
        return False, "muito grande"
    if f.get("exigir_telefone") and not lead.get("telefone"):
        return False, "sem telefone"
    if f.get("so_celular") and not lead.get("celular"):
        return False, "sem celular"
    if f.get("excluir_redes", True) and lead.get("rede"):
        return False, "rede/franquia"
    nome = lead["nome"].lower()
    for w in f.get("excluir_palavras", []):
        if w and w.lower() in nome:
            return False, f"nome contém '{w}'"
    for w in f.get("incluir_palavras", []):
        if w and w.lower() not in nome:
            return False, "nome não contém palavra exigida"
    modo, st = f.get("site", "sem_ou_fraco"), situacao_site(lead)
    if modo == "sem" and st not in ("sem_site", "so_rede"):
        return False, "já tem site"
    if modo == "sem_ou_fraco" and st not in ("sem_site", "so_rede", "fraco"):
        return False, "site bom"
    return True, ""


def oportunidade(lead):
    """Nota 0-100: quanto mais chance de fechar, maior. Devolve (nota, motivos)."""
    pts, mot = 0, []
    st = situacao_site(lead)
    if st in ("sem_site", "so_rede"):
        pts += 40; mot.append("sem site próprio")
    elif st == "fraco":
        sc = (lead.get("analise") or {}).get("score", 0)
        pts += 25 + int((60 - min(sc, 60)) / 60 * 10); mot.append(f"site fraco (nota {sc})")
    if (lead.get("nota") or 0) >= 4.3:
        pts += 15; mot.append(f"boa reputação ({lead['nota']})")
    elif (lead.get("nota") or 0) >= 4.0:
        pts += 8
    a = lead.get("avaliacoes", 0)
    if 20 <= a <= 600:
        pts += 15; mot.append(f"{a} avaliações (negócio ativo)")
    elif 5 <= a < 20:
        pts += 6
    if lead.get("celular"):
        pts += 15; mot.append("celular (provável WhatsApp)")
    elif lead.get("telefone"):
        pts += 5
    if (lead.get("analise") or {}).get("whatsapp") or (lead.get("analise") or {}).get("emails"):
        pts += 5; mot.append("contato achado no site")
    if lead.get("rede"):
        pts -= 25; mot.append("possível rede/franquia")
    return max(0, min(100, pts)), mot

