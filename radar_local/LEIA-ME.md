# Radar Local

Painel que roda no seu computador para: **achar negócios no Google Maps → analisar a presença digital → preparar briefings e prompts para IAs de criação de sites → ver como contatar**, tudo no mesmo lugar.

## Instalar (uma vez)
1. Instale o Python 3.9 ou mais novo (python.org). No Windows, marque "Add Python to PATH".
2. Descompacte esta pasta. Não precisa instalar mais nada.

## Abrir
- Windows: clique duas vezes em `INICIAR.bat`.
- Mac/Linux: `./iniciar.sh` (ou `python3 app.py`).
O painel abre em http://127.0.0.1:8765. Só você acessa.

## Testar sem gastar nada
No painel, use **Carregar demonstração** para experimentar ou **Cadastrar lead manualmente** para registrar um estabelecimento que você encontrou. Na aba **Dados e revisão**, edite e confira tudo; marque a confirmação antes de baixar o pacote. Na aba **Pacote para IA**, escolha entre usar fotos enviadas, gerar imagens com IA ou combinar as duas opções. Para usar fotos, envie ao menos uma (até 40, 3 MB cada e 40 MB no total). Extraia o ZIP e envie briefing.json junto com o prompt escolhido. Os dados são fictícios.

### Cadastrar e revisar um lead
Clique em **Cadastrar lead manualmente** e informe o nome. Em **Dados e revisão**, edite contatos, links do Maps, Instagram e Linktree, serviços, horários, descrição, fontes e observações. O pacote só pode ser baixado depois que você marcar que conferiu as informações. Qualquer correção nos dados principais exige nova confirmação.

### Criar o site com outra IA
Na aba **Pacote para IA**, baixe o pacote daquele lead e escolha v0, Lovable, Bolt ou Replit. Para o v0, anexe o ZIP à conversa e cole a mensagem gerada pelo botão **Copiar instrução para o v0** (também salva no ZIP como INSTRUCAO-PARA-V0.txt). Os outros prompts e o briefing.json também estão no pacote. Confira os dados, imagens, custos/limites da conta e a prévia antes de aprovar ou publicar. O Radar não envia os dados nem publica por você.

## Buscar leads
Informe o nicho e a área. Por padrão, o Radar busca uma página (até 20 resultados por consulta) e faz até três consultas em paralelo. **Todos os nichos** e mais páginas ampliam a busca, o tempo e as chamadas à API.

## Usar de verdade
### 1. Chave do Google (busca no Maps)
1. Google Cloud → crie um projeto → ative a **Places API (New)** → crie uma chave de API.
2. O Google exige faturamento ativo, mas há cota gratuita mensal por tipo de chamada. **Defina um limite diário de requisições** em "Cotas" para nunca ter surpresa.
3. Cole a chave em **Configurações**. O painel também conta suas chamadas no mês e para sozinho no limite que você definir.
> Confira os valores e cotas atuais na página de preços do Google Maps Platform: eles mudam.

Sem chave? Use **Importar CSV** com a exportação de uma ferramenta como Outscraper ou Apify (têm teste grátis) e o resto do sistema funciona igual.

**Proteção da análise de sites:** o Radar só consulta URLs HTTP/HTTPS públicas. Ele recusa arquivos locais, endereços IP privados/locais e redirecionamentos para esses endereços. Se o certificado HTTPS estiver inválido, a conexão é interrompida em vez de ignorar o aviso.

### 2. Fotos (opcional, grátis)
As imagens são produzidas ou escolhidas na plataforma de criação que você usar. O pacote inclui uma direção visual para imagens originais; confirme direitos de uso e não apresente imagem ilustrativa como foto real do estabelecimento.

### 3. Revisar e publicar
A plataforma escolhida gera a prévia e oferece as opções de publicação. Revise as informações com o responsável pelo negócio e mantenha o site como demonstração privada/noindex até receber aprovação. Publicação, domínio e custos ficam sob sua decisão na plataforma.

## O que cada aba faz
- **Resumo:** dados do Maps, por que é boa oportunidade, problemas do site atual e o que o novo resolve.
- **Dados e revisão:** edita as informações do negócio e confirma que você conferiu as fontes.
- **Pacote para IA:** baixa o pacote de briefing e prompts para Lovable, Bolt ou Replit.
- **Domínios:** sugere nomes e checa se constam livres (consulta pública RDAP). Sempre confirme no Registro.br.
- **Contato:** canais do melhor ao pior (WhatsApp achado no site > celular do Maps > e-mail > Instagram > formulário > ligação), mensagens prontas e acompanhamento (status, follow-up, notas).

## Regras de bolso para não se queimar
- Envie **1 a 1**, poucos por dia, só com a demo publicada e revisada.
- Não prometa resultado. Identifique-se. Se pedirem para parar, pare.
- Instagram não é lido automaticamente (a plataforma bloqueia); o painel só usa o link se o site do negócio tiver.
- Textos de serviços e FAQ são sugestões do nicho: confirme com o cliente. Em advocacia e psicologia, revise as regras de publicidade do conselho.
- Avaliações do Google aparecem no painel só como argumento interno; no site vai apenas a nota e a contagem.

## Se der erro
Veja o botão **Se der erro** no painel e o arquivo `radar.log`.

### Verificar os testes locais
Na pasta `radar_local`, execute `python -m unittest discover -s tests -v`. Os testes não chamam APIs externas nem consomem cotas.

