# Automatizador de Recibos Fiscais

Busca, guarda e monitora os recibos de entrega das obrigações acessórias de uma
carteira de clientes:

| Obrigação | Fonte oficial | Como o automatizador obtém |
|---|---|---|
| EFD ICMS/IPI (SPED Fiscal) | ReceitanetBX | web service do ReceitanetBX-Serviço **ou** pasta monitorada |
| EFD-Contribuições | ReceitanetBX | idem |
| ECD (SPED Contábil) | ReceitanetBX | idem |
| ECF | ReceitanetBX | idem |
| EFD-Reinf | API REST da RFB (`/consulta/reciboevento`) | chamada direta com mTLS (certificado A1) |
| Carteira / vínculo | Domínio (Thomson Reuters) | OAuth2 + `x-integration-key` por empresa |

Para cada **empresa × obrigação × período** ele sabe dizer: *recibo obtido*,
*aguardando entrega* (ainda no prazo), *ausente* (prazo vencido sem recibo → alerta)
ou *erro* (ex.: certificado recusado). Os recibos ficam num storage organizado por
cliente/período e podem ser baixados por um dashboard web com auditoria.

![dashboard](docs/dashboard.png)

---

## Arquitetura

```
                    ┌──────────────────────────────────────────────┐
  CSV / cadastro ──▶│  Carteira (empresas, obrigações, modo de     │◀── Domínio API
                    │  autenticação: A1 próprio ou procurador)     │    (valida vínculo)
                    └───────────────┬──────────────────────────────┘
                                    │ plan(): períodos encerrados na janela
                                    ▼
                    ┌──────────────────────────────────────────────┐
                    │  fetch_jobs  (1 por empresa/obrigação/período,│
                    │  constraint única, lease, backoff, retomada)  │
                    └───────────────┬──────────────────────────────┘
                                    │ run_due(): N threads
          ┌─────────────────────────┼─────────────────────────────┐
          ▼                         ▼                             ▼
 ReceitanetBX-Serviço       Pasta monitorada               API EFD-Reinf
 (pedido → situação →       (|0000| identifica             (mTLS com A1 retirado
  download; resume_token)    CNPJ/obrigação/período)        do cofre só para a chamada)
          │                         │                             │
          └────────────┬────────────┴──────────────┬──────────────┘
                       ▼                           ▼
          Storage local / S3 / MinIO        Cofre de certificados
          {cnpj}/{obrig}/{periodo}/…        (AES-256-GCM envelope ou HashiCorp Vault)
          dedupe por SHA-256                        │
                       │                            ▼
                       └──────▶ Dashboard ◀── Auditoria encadeada por hash
```

Código em `src/fiscal_receipts/`:

| Módulo | Responsabilidade |
|---|---|
| `cnpj.py` | Validação de CNPJ numérico **e alfanumérico** (IN RFB 2.229/2024, vigente desde jul/2026) |
| `domain.py`, `fiscal_calendar.py` | Obrigações, períodos, prazos legais aproximados |
| `security/pfx.py` | Leitura do PFX, extração de CNPJ/CPF (OIDs ICP-Brasil), contexto mTLS sem chave em disco |
| `security/vault.py` | Cofre: `LocalEncryptedStore` (envelope encryption) e `HashiCorpVaultStore` (KV v2) |
| `sources/receitanet.py` | Cliente do ReceitanetBX-Serviço e ingestor de pasta monitorada |
| `sources/sped_parser.py` | Identificação de arquivos SPED pelo registro `|0000|` |
| `sources/reinf.py` | Consulta de recibos da EFD-Reinf |
| `sources/dominio.py` | Cliente da API do Domínio |
| `orchestrator.py` | Planejamento, execução concorrente, retentativas, alertas |
| `storage.py` | Local (gravação atômica) e S3/MinIO (SSE/KMS) |
| `audit.py` | Trilha de auditoria à prova de adulteração (hash chain) |
| `web/` | Dashboard (FastAPI + Jinja2) |
| `cli.py` | Comando `fra` |

## Instalação

```bash
python -m venv .venv && . .venv/bin/activate
pip install -e ".[postgres,s3,dev]"
pytest                      # 75 testes; para PostgreSQL: FRA_TEST_DATABASE_URL=postgresql+psycopg://...
```

### Conhecer em 1 minuto (dados fictícios, fontes simuladas)

```bash
export FRA_MASTER_KEY=$(fra gen-master-key)
fra demo --data-dir ./data/demo
export FRA_DATABASE_URL=sqlite:///./data/demo/demo.db FRA_STORAGE_ROOT=./data/demo/recibos
export FRA_DASHBOARD_USERS="$(fra hash-password admin)"
fra serve        # http://127.0.0.1:8000
```

## Operação

O escritório já tem procurações eletrônicas que cobrem o download de SPED e a
EFD-Reinf, então o **modo procurador é o padrão**: um único certificado do escritório
atende toda a carteira, e o A1 do cliente fica como exceção.

```bash
# 1. Chaves e padrão do escritório
fra gen-master-key > secrets/fra_master_key        # guarde também fora do servidor
export FRA_MASTER_KEY_FILE=secrets/fra_master_key
export FRA_DEFAULT_PROCURADOR=escritorio           # empresas novas usam o certificado do escritório
fra init-db

# 2. Certificado do escritório — --titular é o CNPJ/CPF que RECEBEU as procurações;
#    um certificado de outro titular é recusado na importação. Senha pedida de forma oculta.
fra cert import --procurador escritorio --titular 99.888.777/0001-00 --pfx escritorio.pfx

# 3. Carteira (coluna procuracao_validade = validade da procuração no e-CAC)
fra empresa import-csv docs/exemplo-carteira.csv
fra empresa add 11.222.333/0001-81 --nome "Alfa" --obrigacoes EFD_ICMS_IPI,ECD,ECF,EFD_REINF \
    --procuracao-validade 30/06/2028
fra empresa usar-procurador escritorio --todas     # migra empresas já cadastradas
fra empresa list                                   # mostra modo e validade da procuração

# Exceção: cliente sem procuração continua com o próprio A1
fra empresa add 12.ABC.345/01DE-35 --nome "Gama" --obrigacoes ECD,ECF --modo OWN_CERTIFICATE
fra cert import --cnpj 12.ABC.345/01DE-35 --pfx gama.pfx
fra cert list --expiring 30

# 4. Domínio (opcional)
fra dominio vincular 11.222.333/0001-81      # pede a chave do cliente gerada no Onvio
fra dominio verificar

# 5. Execução
fra run-once                 # um ciclo
fra worker                   # loop (systemd/compose); SIGTERM encerra limpo
fra alerts                   # ausentes, erros, certificados e procurações vencendo; código 2 se houver
fra audit-verify
fra serve --host 127.0.0.1   # atrás de proxy HTTPS
```

Toda a configuração está em [`.env.example`](.env.example). Segredos aceitam a forma
`FRA_<NOME>_FILE` (Docker/Kubernetes secrets). Há `Dockerfile` e `docker-compose.yml`
de referência (contêineres sem root, `read_only`, sem capabilities, sem core dumps).

## Decisões de projeto

* **Fila no próprio banco, não Celery/Hangfire.** O volume (centenas a poucos milhares
  de consultas/dia) não justifica um broker. Jobs ficam no PostgreSQL com constraint
  única, reivindicação por `UPDATE` condicional e *lease*; isso dá idempotência,
  retomada após queda e histórico consultável — com uma peça a menos para operar.
* **Procurador como padrão, A1 do cliente como exceção.** `PROCURADOR` usa **um**
  certificado do escritório + procuração eletrônica no e-CAC; `OWN_CERTIFICATE` usa o
  e-CNPJ do cliente. Com um só certificado há uma chave a proteger em vez de centenas,
  mas ele vira ponto único de falha. Por isso o sistema:
  - confere o titular na importação (`--titular`);
  - mostra quantas empresas dependem de cada certificado e alerta o vencimento;
  - controla a validade de cada procuração (`procuracao_validade`) e alerta antes;
  - **diagnostica** recusas: se quase todas as empresas do certificado falham, o
    problema é o certificado do escritório; se são poucas, a procuração delas
    (vencida ou revogada pelo cliente).
  Cada uso do certificado do escritório é auditado com o CNPJ do cliente consultado.
* **Pasta monitorada como caminho padrão do ReceitanetBX.** Identificar o arquivo
  pelo registro `|0000|` funciona com qualquer forma de execução do ReceitanetBX
  (desktop, serviço, linha de comando) e não depende do contrato do web service.
* **"Não encontrado" não é erro.** Antes do prazo legal é *aguardando*; depois do
  prazo + carência vira *ausente* e gera alerta. Erros transitórios têm backoff
  exponencial com jitter; erros definitivos (ex.: HTTP 495/496 na Reinf) param
  imediatamente e são reabertos sozinhos quando um novo certificado é importado.

## ⚠️ O que precisa ser validado na prova de conceito

Estes pontos dependem de documentos/acessos que não estão públicos ou mudam com
frequência. O código deixa cada um **configurável**, sem valores mágicos escondidos:

1. **Contrato do web service do ReceitanetBX-Serviço.** O manual do serviço remete a
   um documento separado ("Interface do web service do serviço de download do
   ReceitanetBX"). As rotas e campos em `FRA_RECEITANET_PATHS` / `receitanet.py` são
   um ponto de partida e devem ser ajustados a esse documento. **Verifique também a
   elegibilidade**: há notícias de que o ReceitanetBX-Serviços é restrito a entidades
   conveniadas — se for o seu caso, use `FRA_RECEITANET_MODE=dropfolder`.
2. **Endpoints por evento da EFD-Reinf.** O padrão `/consulta/reciboevento/...` e os
   códigos 422/495/496 seguem o Manual de Orientação ao Desenvolvedor, mas a lista de
   eventos e a ordem dos parâmetros devem ser conferidas na versão vigente (v2.8) e
   ajustadas em `FRA_REINF_EVENT_ENDPOINTS`. Valide primeiro em produção restrita.
3. **Rotas da API do Domínio** (`/integration/v1/activation/...`) e o fluxo OAuth
   contratado com a Thomson Reuters.
4. **Procuração no acesso automatizado.** As procurações cobrem download de SPED e
   EFD-Reinf; na PoC, confirme com 2 ou 3 clientes que o **web service** de cada fonte
   aceita o certificado do procurador (no ReceitanetBX, o perfil "procurador" no
   serviço; na Reinf, consulta com o CNPJ do contribuinte na URL e o certificado do
   escritório no TLS). Valide antes de migrar a carteira toda.
5. **Prazos.** `fiscal_calendar.py` não considera feriados e a EFD ICMS/IPI varia por
   UF (`FRA_DUE_DAY_EFD_ICMS_IPI`). Eles só decidem *quando alertar*, não o que baixar.

Segurança, LGPD e resposta a incidentes: [docs/SEGURANCA.md](docs/SEGURANCA.md).
