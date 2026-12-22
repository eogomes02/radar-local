"""Leads fictícios para testar o sistema inteiro sem chave de API e sem internet."""
import places


def _p(sev, t):
    return dict(g=sev, t=t)


def demo_leads():
    L = [
        dict(id="demo_1", nome="Clínica Sorriso Penha", tipo="Dentista", tipos=["dentist"], endereco="Rua Exemplo, 100 - Penha, Rio de Janeiro - RJ, 21020-000, Brasil",
             telefone="(21) 98765-4321", nota=4.8, avaliacoes=132, site="", busca="dentista Penha",
             horario=["segunda-feira: 08:00 – 18:00", "terça-feira: 08:00 – 18:00", "quarta-feira: 08:00 – 18:00", "quinta-feira: 08:00 – 18:00", "sexta-feira: 08:00 – 17:00", "sábado: Fechado", "domingo: Fechado"],
             reviews=[dict(nota=5, texto="Atendimento muito atencioso e pontual, me senti à vontade."), dict(nota=5, texto="Consultório limpo e dentista explica tudo com calma.")]),
        dict(id="demo_2", nome="Studio Aurora Estética", tipo="Clínica de estética", tipos=["beauty_salon"], endereco="Av. Exemplo, 200 - Tijuca, Rio de Janeiro - RJ, 20270-000, Brasil",
             telefone="(21) 99876-5432", nota=4.6, avaliacoes=58, site="https://www.instagram.com/studioaurora", busca="estética Tijuca",
             reviews=[dict(nota=5, texto="Fiz limpeza de pele e amei o resultado, ambiente muito agradável.")]),
        dict(id="demo_3", nome="Auto Center Norte", tipo="Oficina mecânica", tipos=["car_repair"], endereco="Rua Exemplo, 300 - Olaria, Rio de Janeiro - RJ, 21021-000, Brasil",
             telefone="(21) 3333-4444", nota=4.4, avaliacoes=210, site="http://127.0.0.1:1/site-antigo", busca="oficina mecânica Olaria",
             analise=dict(ok=True, url="http://autocenternorte.example", url_final="http://autocenternorte.example", score=25, https=False, viewport=False, ms=4800, titulo="Auto Center Norte",
                          whatsapp="", emails=["contato@autocenternorte.example"], instagram="https://instagram.com/autocenternorte", formulario=True, cor_marca="#c0392b",
                          servicos=["Troca de óleo", "Alinhamento e balanceamento", "Freios", "Suspensão", "Ar-condicionado automotivo"], sobre="Há muitos anos cuidando do seu carro com honestidade e peças de qualidade.",
                          problemas=[_p(3, "Sem HTTPS: navegadores mostram 'não seguro' para quem visita."), _p(3, "Não está adaptado ao celular (sem configuração de viewport)."),
                                     _p(2, "Sem botão de WhatsApp: o cliente precisa procurar como entrar em contato."), _p(1, "Lento para abrir (4.8s).")])),
        dict(id="demo_4", nome="Silva & Costa Advocacia", tipo="Escritório de advocacia", tipos=["lawyer"], endereco="Rua Exemplo, 400 - Centro, Rio de Janeiro - RJ, 20010-000, Brasil",
             telefone="(21) 2222-1111", nota=4.9, avaliacoes=37, site="", busca="advogado Centro"),
        dict(id="demo_5", nome="Estúdio Pulso Treinamento", tipo="Personal trainer", tipos=["gym"], endereco="Av. Exemplo, 500 - Barra da Tijuca, Rio de Janeiro - RJ, 22640-000, Brasil",
             telefone="(21) 96666-5555", nota=5.0, avaliacoes=24, site="", busca="personal trainer Barra"),
        dict(id="demo_6", nome="Pet Vida Clínica Veterinária", tipo="Veterinário", tipos=["veterinary_care"], endereco="Rua Exemplo, 600 - Penha Circular, Rio de Janeiro - RJ, 21020-100, Brasil",
             telefone="(21) 97777-1212", nota=4.7, avaliacoes=96, site="http://127.0.0.1:1/pet", busca="veterinário Penha",
             analise=dict(ok=True, url="http://petvida.example", url_final="https://petvida.example", score=72, https=True, viewport=True, ms=1500, titulo="Pet Vida", whatsapp="5521977771212", emails=[], instagram="", formulario=False, cor_marca="", servicos=[], sobre="", problemas=[_p(1, "Rodapé com © 2019: passa impressão de site abandonado.")])),
        dict(id="demo_7", nome="Casa do Pão Nova Era", tipo="Padaria", tipos=["bakery"], endereco="Rua Exemplo, 700 - Vila da Penha, Rio de Janeiro - RJ, 21211-000, Brasil",
             telefone="(21) 3555-0000", nota=4.2, avaliacoes=480, site="", busca="padaria Vila da Penha"),
        dict(id="demo_8", nome="Papelaria Cor & Arte", tipo="Papelaria", tipos=["store"], endereco="Rua Exemplo, 800 - Brás de Pina, Rio de Janeiro - RJ, 21012-000, Brasil",
             telefone="(21) 98123-0099", nota=4.5, avaliacoes=61, site="", busca="papelaria Brás de Pina"),
    ]
    for l in L:
        d = "".join(c for c in l["telefone"] if c.isdigit())
        l.update(whatsapp="55" + d, celular=places.eh_celular(l["telefone"]), maps_url="https://www.google.com/maps/search/?api=1&query=" + l["nome"].replace(" ", "+"),
                 status_maps="OPERATIONAL", rede=False, demo=True)
    return L

