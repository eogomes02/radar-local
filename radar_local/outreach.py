"""Canais de contato (do melhor para o pior) e mensagens prontas, sempre com base em fatos verificados do lead."""
import re
import urllib.parse

import places


def _num(t):
    return re.sub(r"\D", "", t or "")


def problemas_chave(lead, n=2):
    a = lead.get("analise") or {}
    return [p["t"].rstrip(".") for p in a.get("problemas", [])[:n]]


def mensagens(lead, cfg, demo_url=""):
    nome = lead.get("nome", "")
    eu = cfg.get("seu_nome") or "[seu nome]"
    demo = demo_url or lead.get("demo_url") or ""
    st = places.situacao_site(lead)
    if st in ("sem_site", "so_rede"):
        gancho = f"Vi o {nome} no Google e notei que ainda n\u00e3o h\u00e1 um site pr\u00f3prio."
    elif st == "fraco":
        pr = problemas_chave(lead)
        pr_txt = "; ".join(p[0].lower() + p[1:] for p in pr) if pr else "ele pode ficar mais r\u00e1pido e melhor no celular"
        gancho = f"Dei uma olhada no site do {nome} e notei alguns pontos de melhoria ({pr_txt})."
    else:
        gancho = f"Encontrei o {nome} e gostaria de apresentar uma ideia de site."
    if demo:
        convite = f" Preparei uma demonstra\u00e7\u00e3o para voc\u00ea avaliar: {demo}"
        proximo = "Se gostar, posso ajustar os detalhes e combinar a publica\u00e7\u00e3o."
        follow = f"Ol\u00e1! Passando para saber se conseguiu ver a demonstra\u00e7\u00e3o do site do {nome}: {demo}\nPosso ajustar textos, cores e imagens antes de qualquer decis\u00e3o. Se n\u00e3o fizer sentido, me avise e n\u00e3o volto a chamar."
    else:
        convite = " Posso preparar uma demonstra\u00e7\u00e3o personalizada para voc\u00ea avaliar, sem compromisso."
        proximo = "Se tiver interesse, preparo a pr\u00e9via e envio para voc\u00ea avaliar."
        follow = f"Ol\u00e1! Passando para saber se teria interesse em receber uma proposta visual de site para o {nome}. Se n\u00e3o fizer sentido, me avise e n\u00e3o volto a chamar."
    curta = f"Ol\u00e1! Aqui \u00e9 {eu}. {gancho}{convite}\n{proximo} Se n\u00e3o fizer sentido, \u00e9 s\u00f3 me avisar que n\u00e3o envio mais mensagens."
    nota = lead.get("nota")
    elog = f" Voc\u00eas t\u00eam nota {nota} no Google." if nota and nota >= 4.3 else ""
    email = (f"Ol\u00e1, tudo bem?\n\nMeu nome \u00e9 {eu}. {gancho}{convite}{elog}\n\n"
             f"{proximo}\n\nSe n\u00e3o fizer sentido, \u00e9 s\u00f3 me avisar que n\u00e3o envio mais mensagens.\n\n{eu}")
    return dict(curta=curta, email=email, followup=follow,
                assunto=f"Ideia de site para {nome}")

def canais(lead, cfg, demo_url=""):
    """Lista ordenada de canais com link pronto para abrir. O envio é sempre manual e 1 a 1."""
    m = mensagens(lead, cfg, demo_url)
    a = lead.get("analise") or {}
    out = []
    wa_site = _num(a.get("whatsapp"))
    if wa_site:
        out.append(dict(tipo="whatsapp", rotulo="WhatsApp (achado no site deles)", valor=wa_site, forca="alta",
                        link=f"https://wa.me/{wa_site}?text={urllib.parse.quote(m['curta'])}",
                        dica="Número que o próprio negócio divulga: é o canal mais seguro."))
    tel = lead.get("whatsapp") or ""
    if tel and tel != wa_site:
        cel = lead.get("celular")
        out.append(dict(tipo="whatsapp", rotulo="WhatsApp (número do Google Maps)" if cel else "WhatsApp (número fixo: teste antes)",
                        valor=tel, forca="media" if cel else "baixa",
                        link=f"https://wa.me/{tel}?text={urllib.parse.quote(m['curta'])}",
                        dica="Celular costuma ter WhatsApp." if cel else "Telefone fixo raramente tem WhatsApp. Se o link não abrir conversa, ligue."))
    for e in (a.get("emails") or [])[:2]:
        out.append(dict(tipo="email", rotulo="E-mail (achado no site)", valor=e, forca="media",
                        link=f"mailto:{e}?subject={urllib.parse.quote(m['assunto'])}&body={urllib.parse.quote(m['email'])}",
                        dica="Bom para quem não responde WhatsApp. Use a mensagem de e-mail."))
    ig = a.get("instagram") or lead.get("instagram")
    if ig:
        out.append(dict(tipo="instagram", rotulo="Instagram (direct)", valor=ig, forca="media", link=ig,
                        dica="Abra o perfil e envie a mensagem curta pelo direct, manualmente."))
    if a.get("formulario") and a.get("url_final"):
        out.append(dict(tipo="formulario", rotulo="Formulário do site deles", valor=a["url_final"], forca="baixa",
                        link=a["url_final"], dica="Cole a mensagem curta no formulário de contato."))
    if lead.get("telefone"):
        out.append(dict(tipo="telefone", rotulo="Ligação", valor=lead["telefone"], forca="media" if not lead.get("celular") else "baixa",
                        link="tel:+" + (lead.get("whatsapp") or _num(lead["telefone"])),
                        dica="Fale com quem decide. Pergunte se pode mandar a demonstração por WhatsApp."))
    ordem = {"alta": 0, "media": 1, "baixa": 2}
    out.sort(key=lambda c: ordem[c["forca"]])
    return out, m

