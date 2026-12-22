# Segurança da fase 1

A análise de sites aceita apenas URLs HTTP/HTTPS, rejeita URLs com credenciais, arquivos locais, IPs não públicos e domínios que resolvam para endereços não públicos. Cada redirecionamento e a URL do primeiro CSS passam pela mesma validação. A conexão HTTPS exige certificado válido.

O gerador escapa texto não confiável e só transforma URLs HTTP/HTTPS em links de Maps e créditos; o painel também limita os esquemas de links que pode abrir. Demos continuam com faixa de demonstração e `noindex`.

## Testes

Na pasta `radar_local`, rode:

```powershell
python -m unittest discover -s tests -v
```

A suíte exercita bloqueios de SSRF, redirecionamento, texto malicioso em HTML e `noindex`. Ela não chama APIs pagas.

## Limitação

Isto reduz riscos comuns e não equivale a uma auditoria de segurança completa. A verificação DNS acontece antes da conexão; um domínio malicioso que altere a resposta DNS entre verificação e conexão ainda pode exigir defesa adicional contra DNS rebinding.

