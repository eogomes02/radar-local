"""Nichos, temas visuais e textos-base. Qualquer negócio fora da lista cai em 'generico',
que gera paleta, fontes e layout próprios a partir do nome do negócio (cada um sai diferente)."""
import colorsys
import hashlib
import re
import unicodedata


def sem_acento(t):
    n = unicodedata.normalize("NFKD", t or "")
    return "".join(c for c in n if not unicodedata.combining(c)).lower().strip()


def hash_int(s, mod):
    return int(hashlib.sha1((s or "").encode()).hexdigest(), 16) % mod


# Pares tipográficos (Google Fonts). hspec/bspec vazios = fonte de peso único.
FONTES = {
    "grotesk":   dict(head="Bricolage Grotesque", hspec="wght@500;700", hw=700, body="Hanken Grotesk", bspec="wght@400;600", fh="sans-serif", fb="sans-serif"),
    "editorial": dict(head="Instrument Serif", hspec="ital@0;1", hw=400, body="Inter Tight", bspec="wght@400;600", fh="Georgia,serif", fb="sans-serif"),
    "luxe":      dict(head="Marcellus", hspec="", hw=400, body="Jost", bspec="wght@400;500;600", fh="Georgia,serif", fb="sans-serif"),
    "soft":      dict(head="Young Serif", hspec="", hw=400, body="Karla", bspec="wght@400;600", fh="Georgia,serif", fb="sans-serif"),
    "condensed": dict(head="Barlow Condensed", hspec="wght@600;700", hw=700, body="Barlow", bspec="wght@400;600", fh="sans-serif", fb="sans-serif"),
    "classic":   dict(head="Libre Caslon Text", hspec="wght@400;700", hw=700, body="Public Sans", bspec="wght@400;600", fh="Georgia,serif", fb="sans-serif"),
    "tech":      dict(head="Space Grotesk", hspec="wght@500;700", hw=700, body="DM Sans", bspec="wght@400;600", fh="sans-serif", fb="sans-serif"),
    "humanist":  dict(head="Outfit", hspec="wght@500;700", hw=700, body="Nunito Sans", bspec="wght@400;600", fh="sans-serif", fb="sans-serif"),
}

PASSOS = [("Você chama no WhatsApp", "Conte em poucas linhas o que precisa."),
          ("Combinamos os detalhes", "Escolha o dia e o horário que forem melhores."),
          ("Atendimento", "Você é recebido com tudo alinhado.")]

NICHOS = {
    "dentista": dict(
        label="Consultório odontológico", schema="Dentist", hue=190, mode="light", fonte="grotesk", hero="split",
        kw=["dentist", "odonto", "ortodont", "implante"], pexels=["dentist clinic", "smile dental care", "dental office"],
        hero_t=("Cuidado com o seu", "sorriso, sem pressa."), lead="Consultas, prevenção e tratamentos {local}. Agende pelo WhatsApp.",
        cta="Agendar consulta", msg="Olá! Vi o site do {nome} e gostaria de agendar uma consulta.",
        servicos=["Limpeza e prevenção::Profilaxia e orientação de higiene bucal.", "Clareamento::Avaliação para indicar a técnica adequada.",
                  "Restaurações::Reparo de cáries e dentes fraturados.", "Avaliação ortodôntica::Consulta para entender as opções de alinhamento."],
        faq0=("Estou com dor, há horário para hoje?", "Descreva o caso pelo WhatsApp e a equipe informa a disponibilidade.")),
    "estetica": dict(
        label="Clínica de estética", schema="BeautySalon", hue=335, mode="light", fonte="luxe", hero="full",
        kw=["estetic", "skin", "depila", "sobrancelha", "laser", "podolog", "spa"], pexels=["skin care facial", "beauty spa treatment", "aesthetic clinic"],
        hero_t=("Cuidar de você", "é um ritual."), lead="Tratamentos para pele e corpo {local}. Comece com uma avaliação.",
        cta="Agendar avaliação", msg="Olá! Vi o site do {nome} e gostaria de agendar uma avaliação.",
        servicos=["Limpeza de pele::Procedimento indicado após avaliação.", "Tratamentos faciais::Protocolos conforme o tipo de pele.",
                  "Tratamentos corporais::Drenagem, massagem e outros cuidados.", "Depilação::Consulte as opções e os horários."],
        faq0=("É a minha primeira vez. Por onde começo?", "Agende uma avaliação pelo WhatsApp para definir o melhor tratamento.")),
    "advogado": dict(
        label="Escritório de advocacia", schema="LegalService", hue=222, mode="dark", fonte="classic", hero="split",
        kw=["lawyer", "advoc", "advog", "juridic", "law_firm", "direito"], pexels=["law office", "lawyer desk", "legal books"],
        hero_t=("Orientação jurídica", "clara e responsável."), lead="Atendimento {local}. Marque uma conversa para entender o seu caso.",
        cta="Marcar conversa", msg="Olá! Vi o site do {nome} e gostaria de marcar uma conversa sobre o meu caso.",
        servicos=["Primeira conversa::Reunião para entender o caso e os caminhos possíveis.", "Direito de família::Divórcio, pensão, guarda e inventário.",
                  "Direito do consumidor::Problemas com compras, serviços e cobranças.", "Direito trabalhista::Dúvidas sobre contrato, verbas e rescisão."],
        faq0=("Como são definidos os honorários?", "Os valores são apresentados após entender o caso, de forma transparente."),
        aviso="Publicidade na advocacia segue as regras da OAB (sem promessa de resultado, sem captação). Revise textos e serviços."),
    "fisioterapia": dict(
        label="Fisioterapia", schema="MedicalBusiness", hue=200, mode="light", fonte="humanist", hero="split",
        kw=["fisio", "physio"], pexels=["physiotherapy", "physical therapy session", "stretching exercise"],
        hero_t=("Cuidar do corpo", "é cuidar do seu dia a dia."), lead="Fisioterapia {local}. Agende uma avaliação pelo WhatsApp.",
        cta="Agendar avaliação", msg="Olá! Vi o site do {nome} e gostaria de agendar uma avaliação.",
        servicos=["Avaliação fisioterapêutica::Primeira consulta para entender o seu caso.", "Reabilitação::Acompanhamento conforme a indicação profissional.",
                  "Pilates clínico::Consulte a disponibilidade de turmas.", "Atendimento domiciliar::Consulte a disponibilidade na sua região."],
        faq0=("Preciso de pedido médico?", "Pergunte pelo WhatsApp: a equipe explica como funciona o primeiro atendimento."),
        aviso="Publicidade em saúde segue as normas do conselho profissional (sem promessa de cura ou resultado). Revise os textos."),
    "psicologo": dict(
        label="Psicologia", schema="MedicalBusiness", hue=165, mode="light", fonte="editorial", hero="split",
        kw=["psycholog", "psicolog", "psicanal", "psicoterap"], pexels=["therapy session", "calm office plants", "counseling room"],
        hero_t=("Um espaço para", "pensar com calma."), lead="Atendimento psicológico {local}. Entre em contato para saber como funciona.",
        cta="Conversar sobre atendimento", msg="Olá! Vi o site do {nome} e gostaria de saber como funciona o atendimento.",
        servicos=["Atendimento individual::Sessões com horário combinado.", "Atendimento online::Para quem prefere a distância.",
                  "Primeira conversa::Para entender se o formato faz sentido para você."],
        faq0=("Como funciona a primeira sessão?", "Chame no WhatsApp e a equipe explica o formato e os horários."),
        aviso="Publicidade em psicologia segue as normas do CFP (sem promessa de resultado). Revise os textos."),
    "veterinario": dict(
        label="Clínica veterinária", schema="VeterinaryCare", hue=150, mode="light", fonte="humanist", hero="split",
        kw=["veterin", "animal"], pexels=["veterinarian dog", "pet care clinic", "cat vet"],
        hero_t=("Cuidado de verdade", "para quem você ama."), lead="Atendimento para cães e gatos {local}.",
        cta="Marcar atendimento", msg="Olá! Vi o site da {nome} e gostaria de marcar um atendimento para o meu pet.",
        servicos=["Consultas::Avaliação clínica de cães e gatos.", "Vacinação::Calendário de vacinas e reforços.",
                  "Exames::Consulte os exames disponíveis.", "Orientação de rotina::Alimentação, vermifugação e prevenção."],
        faq0=("Há atendimento de urgência?", "Pergunte pelo WhatsApp sobre disponibilidade e horários.")),
    "contabilidade": dict(
        label="Contabilidade", schema="AccountingService", hue=205, mode="light", fonte="tech", hero="split",
        kw=["accounting", "contab", "contador"], pexels=["accounting desk", "small business owner laptop", "calculator finance"],
        hero_t=("Contas em dia,", "cabeça tranquila."), lead="Contabilidade para pequenos negócios {local}.",
        cta="Falar com a contabilidade", msg="Olá! Vi o site do {nome} e gostaria de conversar sobre contabilidade para o meu negócio.",
        servicos=["Abertura de empresa::Orientação e acompanhamento do processo.", "Contabilidade mensal::Rotina fiscal e contábil.",
                  "Imposto de renda::Declaração para pessoa física.", "Consultoria::Conversa para organizar a parte financeira."],
        faq0=("Vocês atendem MEI?", "Pergunte pelo WhatsApp: a equipe explica os serviços disponíveis para cada porte.")),
    "imobiliaria": dict(
        label="Imobiliária", schema="RealEstateAgent", hue=35, mode="light", fonte="classic", hero="full",
        kw=["real_estate", "imobili", "corretor"], pexels=["modern house exterior", "apartment interior", "real estate keys"],
        hero_t=("O imóvel certo", "no lugar certo."), lead="Compra, venda e aluguel {local}.",
        cta="Falar com um corretor", msg="Olá! Vi o site da {nome} e gostaria de falar sobre um imóvel.",
        servicos=["Venda::Avaliação e divulgação do imóvel.", "Compra::Ajuda para encontrar opções dentro do seu perfil.",
                  "Aluguel::Opções para locação residencial e comercial."],
        faq0=("Como anuncio meu imóvel?", "Chame no WhatsApp e combine uma visita para avaliação.")),
    "academia": dict(
        label="Treino e condicionamento", schema="SportsActivityLocation", hue=18, mode="dark", fonte="condensed", hero="full",
        kw=["gym", "academia", "personal", "crossfit", "pilates", "fitness", "treino"], pexels=["personal trainer", "gym workout", "fitness training"],
        hero_t=("Treino com", "acompanhamento de perto."), lead="Treinos para o seu objetivo e o seu nível {local}.",
        cta="Quero treinar", msg="Olá! Vi o site do {nome} e quero saber como funciona o treino.",
        servicos=["Treino individual::Planejado para o seu objetivo.", "Treino online::Acompanhamento à distância, no seu horário.",
                  "Avaliação física::Ponto de partida para montar o plano.", "Acompanhamento mensal::Ajustes conforme a sua evolução."],
        faq0=("Preciso ter experiência?", "Não. O treino é montado de acordo com o seu nível atual.")),
    "oficina": dict(
        label="Oficina mecânica", schema="AutoRepair", hue=6, mode="light", fonte="tech", hero="full",
        kw=["car_repair", "oficina", "mecanic", "auto_", "funilaria", "borracharia"], pexels=["car mechanic", "auto repair garage", "car maintenance"],
        hero_t=("Seu carro em boas", "mãos, do início ao fim."), lead="Manutenção e reparos {local}. Peça um orçamento pelo WhatsApp.",
        cta="Pedir orçamento", msg="Olá! Vi o site da {nome} e gostaria de pedir um orçamento.",
        servicos=["Revisão preventiva::Verificação dos itens principais do veículo.", "Freios e suspensão::Diagnóstico e reparo.",
                  "Troca de óleo e filtros::Serviço rápido de rotina.", "Diagnóstico::Avaliação de barulhos, luzes no painel e falhas."],
        faq0=("Como peço um orçamento?", "Mande no WhatsApp o modelo, o ano e o problema. Fotos ajudam.")),
    "restaurante": dict(
        label="Restaurante", schema="Restaurant", hue=24, mode="dark", fonte="editorial", hero="full",
        kw=["restaurant", "restaurante", "lanchonete", "pizzaria", "hamburg", "bar_", "cafe", "padaria", "bakery", "food"],
        pexels=["restaurant food", "chef cooking", "restaurant interior"],
        hero_t=("Comida feita", "para voltar sempre."), lead="Venha conhecer {local} ou peça pelo WhatsApp.",
        cta="Fazer pedido ou reserva", msg="Olá! Vi o site do {nome} e gostaria de fazer um pedido/reserva.",
        servicos=["Almoço::Consulte o cardápio do dia.", "Jantar::Horários e opções pelo WhatsApp.",
                  "Pedidos::Faça seu pedido pelo WhatsApp.", "Eventos e reservas::Combine datas e número de pessoas."],
        faq0=("Posso reservar uma mesa?", "Chame no WhatsApp com data, horário e número de pessoas.")),
    "estetica_cabelo": dict(
        label="Salão de beleza", schema="HairSalon", hue=275, mode="light", fonte="soft", hero="editorial",
        kw=["hair_care", "hair_salon", "salao", "cabelei", "barbear", "barber", "manicure", "nail", "beleza", "beauty_salon"],
        pexels=["hair salon", "hairdresser", "barber shop"],
        hero_t=("Cabelo bem cuidado,", "dia bem começado."), lead="Corte, cor e cuidados {local}. Agende seu horário.",
        cta="Agendar horário", msg="Olá! Vi o site do {nome} e gostaria de agendar um horário.",
        servicos=["Corte::Feminino, masculino e infantil.", "Coloração::Cor, mechas e retoques.",
                  "Escova e penteados::Para o dia a dia e ocasiões especiais.", "Tratamentos capilares::Hidratação e cuidados para o seu cabelo."],
        faq0=("Preciso levar alguma referência?", "Se tiver uma foto do resultado desejado, ajuda bastante.")),
}
ORDEM = ["dentista", "advogado", "fisioterapia", "psicologo", "veterinario", "contabilidade", "imobiliaria", "academia", "oficina",
         "restaurante", "estetica", "estetica_cabelo"]
ALIAS_CHAVE = {"salao": "estetica_cabelo"}

FAQ_COMUM = [("Como entro em contato?", "Pelo botão de WhatsApp desta página. A resposta vem por lá."),
             ("Quais formas de pagamento são aceitas?", "Pergunte pelo WhatsApp: a equipe confirma as opções.")]


def detectar(*textos, forcar=""):
    """Escolhe o nicho a partir de texto livre, tipos do Google e nome. Devolve a chave do preset ou 'generico'."""
    f = sem_acento(forcar)
    f = ALIAS_CHAVE.get(f, f)
    if f in NICHOS:
        return f
    hay = " ".join(sem_acento(t) for t in textos if t)
    for chave in ORDEM:
        p = NICHOS.get(chave) or NICHOS["estetica_cabelo"]
        if chave == "estetica":
            p = NICHOS["estetica"]
        if any(k in hay for k in p["kw"]):
            return chave if chave in NICHOS else "estetica_cabelo"
    return "generico"


def preset(chave, nome="", tipos=None, tipo_rotulo=""):
    """Preset do nicho; para 'generico' monta um preset único usando o nome e o tipo do Google."""
    if chave in NICHOS:
        return dict(NICHOS[chave])
    h = hash_int(nome, 10_000)
    tipo = (tipos or [""])[0].replace("_", " ") if tipos else ""
    rot = tipo_rotulo or "Atendimento local"
    return dict(
        label=rot, schema="LocalBusiness", hue=(h * 37) % 360, mode=("dark" if h % 4 == 0 else "light"),
        fonte=list(FONTES)[h % len(FONTES)], hero=["split", "full", "editorial"][h % 3], kw=[],
        pexels=([tipo + " business", tipo] if tipo else []) + ["small business storefront", "customer service team"],
        hero_t=("Atendimento que", "faz diferença."), lead="{label} {local}. Fale com a equipe pelo WhatsApp.".replace("{label}", rot),
        cta="Falar no WhatsApp", msg="Olá! Vi o site do {nome} e gostaria de mais informações.",
        servicos=["Atendimento::Conte o que você precisa e receba as opções.", "Orçamento::Peça uma estimativa pelo WhatsApp.",
                  "Agendamento::Combine o melhor dia e horário."],
        faq0=("Como funciona o atendimento?", "Você explica o que precisa e a equipe responde com as opções."))


# ---------------------------------------------------------------- cores
def _hex(r, g, b):
    return "#%02x%02x%02x" % (round(r * 255), round(g * 255), round(b * 255))


def _hls(h, l, s):
    return colorsys.hls_to_rgb((h % 360) / 360, max(0, min(1, l)), max(0, min(1, s)))


def _lum(rgb):
    def f(c):
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = (f(c) for c in rgb)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contraste(a, b):
    la, lb = _lum(a), _lum(b)
    hi, lo = max(la, lb), min(la, lb)
    return (hi + 0.05) / (lo + 0.05)


def hex_para_hls(hx):
    hx = hx.lstrip("#")
    r, g, b = (int(hx[i:i + 2], 16) / 255 for i in (0, 2, 4))
    h, l, s = colorsys.rgb_to_hls(r, g, b)
    return h * 360, l, s


def tema(hue, mode="light", s_brand=None):
    """Paleta completa (com contraste verificado) a partir de um matiz. Funciona para qualquer cor de marca."""
    if mode == "dark":
        bg = _hls(hue, .085, .38); ink = _hls(hue, .96, .25); muted = _hls(hue, .72, .12)
        soft = _hls(hue, .125, .36); line = _hls(hue, .22, .25)
        brand = _hls(hue, .62, s_brand or .85); on_brand = bg
        accent = _hls(hue + 38, .66, .85)
        # garante contraste do texto sobre o botão
        l = .62
        while contraste(brand, on_brand) < 4.5 and l < .9:
            l += .03; brand = _hls(hue, l, s_brand or .85)
    else:
        bg = _hls(hue, .975, .30); ink = _hls(hue, .12, .35); muted = _hls(hue, .36, .14)
        soft = _hls(hue, .935, .32); line = _hls(hue, .86, .2)
        brand = _hls(hue, .33, s_brand or .65); on_brand = (1, 1, 1)
        accent = _hls(hue + 38, .6, .85)
        l = .33
        while contraste(brand, on_brand) < 4.5 and l > .1:
            l -= .02; brand = _hls(hue, l, s_brand or .65)
    return dict(bg=_hex(*bg), ink=_hex(*ink), muted=_hex(*muted), soft=_hex(*soft), line=_hex(*line),
                brand=_hex(*brand), on_brand=_hex(*on_brand), accent=_hex(*accent), mode=mode)

