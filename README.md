# Automatizador de Recibos Fiscais

Busca, guarda e monitora os recibos de entrega das obrigações acessórias de uma
carteira de clientes:

| Obrigação | Fonte oficial | Como o automatizador obtém |
|---|---|---|
| EFD ICMS/IPI (SPED Fiscal) | ReceitanetBX | **pasta monitorada** (ReceitanetBX desktop; o escritório não é conveniado) |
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
| `sources/dropfolder.py` | Pasta monitorada do ReceitanetBX desktop (modo em uso) |
| `sources/receitanet.py` | Cliente do ReceitanetBX-Serviço (só entidades conveniadas; mantido para o futuro) |
| `pendencias.py` | O que solicitar no ReceitanetBX, em intervalos de datas |
| `sources/sped_parser.py` | Identificação de arquivos SPED pelo registro `|0000|` |
| `sources/reinf.py` | Consulta de recibos da EFD-Reinf |
| `sources/dominio.py` | Cliente da API do Domínio |
| `orchestrator.py` | Planejamento, execução concorrente, retentativas, alertas |
| `notify.py` | Alertas por e-mail (problema novo na hora + lembrete diário) |
| `retention.py` | Guarda de 5 anos e descarte auditado (com suspensão por empresa) |
| `storage.py` | Local (gravação atômica) e S3/MinIO (SSE/KMS) |
| `audit.py` | Trilha de auditoria à prova de adulteração (hash chain) |
| `web/` | Dashboard (FastAPI + Jinja2) |
| `cli.py` | Comando `fra` |

## Instalação

```bash
python -m venv .venv && . .venv/bin/activate
pip install -e ".[postgres,s3,dev]"
pytest                      # 101 testes; para PostgreSQL: FRA_TEST_DATABASE_URL=postgresql+psycopg://...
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

## Rotina com a pasta monitorada (ReceitanetBX desktop)

O escritório não é entidade conveniada, então o ReceitanetBX-Serviço não está
disponível. O fluxo é dividido entre uma pessoa e o automatizador:

```
 fra pendencias / dashboard "Pendências"      operador no ReceitanetBX desktop
 ┌────────────────────────────────────┐       ┌──────────────────────────────────┐
 │ o que falta, por empresa/obrigação,│──────▶│ perfil procurador, CNPJ, sistema,│
 │ em intervalos de datas, vencidos   │       │ intervalo → solicitar → baixar   │
 │ primeiro (CSV para a planilha)     │       └───────────────┬──────────────────┘
 └────────────────▲───────────────────┘                       │ grava em
                  │                                           ▼
                  │                         <FRA_RECEITANET_DROPFOLDER>/inbox
                  │                                           │ worker lê a cada 60 s
                  │       ┌───────────────────────────────────▼──────────────────┐
                  └───────│ espera o arquivo parar de crescer; descompacta zips; │
                          │ identifica pelo |0000|; grava no storage; marca o    │
                          │ período como "recibo obtido"; move para processados/ │
                          │ (ou quarentena/ com o motivo)                        │
                          └──────────────────────────────────────────────────────┘
```

**Onde fica a pasta.** O ReceitanetBX é uma aplicação desktop (Java) que roda com o
certificado do escritório; o worker roda no servidor. Recomendado:

* uma **máquina/VM dedicada ao ReceitanetBX** (Windows ou Linux), usada só para isso,
  com o certificado do escritório instalado e acesso restrito a quem opera;
* a pasta de download do ReceitanetBX apontando para um **compartilhamento** (SMB/NFS)
  montado no servidor do worker como `FRA_RECEITANET_DROPFOLDER/inbox`, com permissão
  de leitura e escrita só para a conta do ReceitanetBX e a conta do worker;
* se preferir não compartilhar, rode o worker na mesma VM (o automatizador também
  roda em Windows) e aponte o storage para o S3/MinIO.

**Rotina sugerida:** semanalmente (e na semana seguinte a cada prazo), o operador abre
**Pendências** no dashboard ou exporta `fra pendencias --csv pendencias.csv`, solicita
no ReceitanetBX os intervalos listados e deixa o download cair na pasta. O resto é
automático. Arquivos com problema aparecem em **Pendências → Pasta monitorada**, com o
motivo.

```bash
fra pendencias                        # lista no terminal (vencidos primeiro)
fra pendencias --csv pendencias.csv   # para o operador
fra pasta status                      # inbox, quarentena (com motivo), processados
fra pasta importar                    # lê a pasta agora, sem esperar o worker
fra pasta reprocessar                 # devolve a quarentena para a inbox
```

Garantias do modo pasta:

* **Arquivo incompleto nunca é importado:** só processa arquivos que não mudam há
  `FRA_DROPFOLDER_MIN_AGE_SECONDS` (padrão 120 s) e ignora `.part`/`.tmp`/`.crdownload`.
* **Arquivos de vários GB** são processados em streaming (hash, cópia e upload),
  sem carregar tudo na memória; zips são extraídos com limite contra zip bomb e sem
  seguir caminhos (zip-slip).
* **O nome do arquivo não importa:** a escrituração é identificada pelo registro
  `|0000|` (CNPJ, obrigação, período e se é original ou retificadora); o recibo (`.rec`/PDF)
  é associado pelo nome-base. Um zip com várias empresas é separado corretamente.
* **Nada se perde:** CNPJ não cadastrado, arquivo ilegível ou recibo sem escrituração
  (após 24 h) vão para `quarentena/` com um `.motivo.txt`; o mesmo arquivo baixado
  duas vezes é deduplicado.
* **Sem certificado no servidor para o SPED:** no modo pasta o certificado do
  escritório fica só na máquina do ReceitanetBX. O cofre do servidor só precisa dele
  para a EFD-Reinf, que continua sendo consultada direto pela API.

## Alertas por e-mail

Com `FRA_ALERT_EMAIL_TO` preenchido, o worker manda e-mail:

* **na hora** em que surge um problema novo: período que passou a *ausente* (prazo +
  carência vencidos), erro de consulta, certificado ou procuração vencendo;
* **um lembrete por dia** (`FRA_ALERT_DIGEST_HOUR`, padrão 8 h, horário de Brasília)
  enquanto houver algo em aberto, com a lista completa e os itens novos marcados com `*`.

O mesmo problema não é avisado a cada ciclo; se for resolvido e voltar, é avisado de
novo. Se o SMTP falhar, nada é dado como avisado e o próximo ciclo tenta outra vez.
Cada envio vai para a auditoria (destinatários e contagens, nunca o conteúdo).

```bash
# .env (não versionado)
FRA_ALERT_EMAIL_TO=fulana@exemplo.com            # vários: separados por vírgula
FRA_ALERT_EMAIL_FROM=recibos@escritorio.com.br
FRA_SMTP_HOST=smtp.escritorio.com.br  FRA_SMTP_PORT=587  FRA_SMTP_SECURITY=starttls
FRA_SMTP_USER=recibos@escritorio.com.br
FRA_SMTP_PASSWORD_FILE=/run/secrets/smtp_password
FRA_DASHBOARD_URL=https://recibos.escritorio.local

fra notificar --teste    # confere SMTP e destinatário
fra notificar            # manda agora a lista em aberto
```

O remetente deve ser uma conta do domínio do escritório (com SPF/DKIM), senão o
e-mail tende a cair no spam de quem recebe.

## Guarda dos documentos (5 anos)

Recibos e escriturações ficam guardados por **5 anos contados de 1º de janeiro do ano
seguinte ao prazo de entrega** (leitura conservadora do prazo decadencial, CTN art.
173, I). Depois disso, o worker descarta uma vez por dia o arquivo no storage e o
registro no banco, e anota na auditoria o que foi descartado (empresa, obrigação,
período, quantidade). A trilha de auditoria não é apagada.

| Documento | Prazo de entrega | Guardado até |
|---|---|---|
| EFD ICMS/IPI 11/2026 | 25/12/2026 | 31/12/2031 |
| EFD ICMS/IPI 12/2026 | 25/01/2027 | 31/12/2032 |
| ECD 2025 | jun/2026 | 31/12/2031 |

```bash
fra retencao                     # lista o que já pode ser descartado (não apaga)
fra retencao --aplicar           # descarta agora (o worker já faz isso sozinho)
fra empresa reter <CNPJ> --motivo "fiscalização ICMS TVI 123/2026"   # suspende o descarte
fra empresa liberar <CNPJ>       # volta à regra normal
```

* **Fiscalização ou processo:** a guarda suspensa vale para a empresa inteira até ser
  liberada (CTN art. 195, parágrafo único: documentos devem ser mantidos até a
  solução). Aparece no dashboard e em `fra empresa list`.
* **Arquivo antigo na pasta:** um SPED de período já vencido baixado no ReceitanetBX
  vai para a quarentena em vez de ser gravado — a não ser que a empresa esteja com a
  guarda suspensa (o caso típico de quem baixa arquivos antigos é uma fiscalização).
* **S3 com versionamento:** o descarte cria um *delete marker*; configure
  `NoncurrentVersionExpiration` no bucket para as versões antigas sumirem de fato. Se
  usar Object Lock, o período de retenção do lock não pode passar da política.
* `FRA_RETENTION_PURGE=manual` desliga o descarte automático (só com `--aplicar`).
  Menos de 5 anos é recusado na configuração.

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
* **Pasta monitorada para o ReceitanetBX.** O escritório não é conveniado, então o
  ReceitanetBX-Serviço não está disponível. Identificar o arquivo pelo registro
  `|0000|` funciona com o ReceitanetBX desktop sem depender de nenhum contrato de API.
  No modo pasta os períodos sem arquivo ficam *aguardando* (nunca *erro*), e a lista de
  pendências fecha o ciclo com o operador.
* **"Não encontrado" não é erro.** Antes do prazo legal é *aguardando*; depois do
  prazo + carência vira *ausente* e gera alerta. Erros transitórios têm backoff
  exponencial com jitter; erros definitivos (ex.: HTTP 495/496 na Reinf) param
  imediatamente e são reabertos sozinhos quando um novo certificado é importado.

## ⚠️ O que precisa ser validado na prova de conceito

Estes pontos dependem de documentos/acessos que não estão públicos ou mudam com
frequência. O código deixa cada um **configurável**, sem valores mágicos escondidos:

1. **O que o ReceitanetBX desktop grava na pasta.** Na PoC, baixe um período de cada
   obrigação (EFD ICMS/IPI, Contribuições, ECD, ECF) e confira com `fra pasta importar`:
   (a) se a escrituração vem em `.txt` ou `.zip` — os dois são aceitos; (b) se vem
   também um arquivo de recibo e com que nome/extensão — hoje `.rec`, `.pdf` ou nomes
   com "recibo" são tratados como recibo; (c) se a primeira linha do arquivo baixado é
   o `|0000|` (se vier algum cabeçalho antes, o ajuste é em `sped_parser.py`). Qualquer
   arquivo não reconhecido vai para a quarentena com o motivo, então nada se perde
   durante esse ajuste. (O cliente do ReceitanetBX-Serviço continua no código, mas só
   se aplica a entidades conveniadas.)
2. **Endpoints por evento da EFD-Reinf.** O padrão `/consulta/reciboevento/...` e os
   códigos 422/495/496 seguem o Manual de Orientação ao Desenvolvedor, mas a lista de
   eventos e a ordem dos parâmetros devem ser conferidas na versão vigente (v2.8) e
   ajustadas em `FRA_REINF_EVENT_ENDPOINTS`. Valide primeiro em produção restrita.
3. **Rotas da API do Domínio** (`/integration/v1/activation/...`) e o fluxo OAuth
   contratado com a Thomson Reuters.
4. **Procuração no acesso automatizado.** As procurações cobrem download de SPED e
   EFD-Reinf; na PoC, confirme com 2 ou 3 clientes que o **web service** de cada fonte
   aceita o certificado do procurador (na Reinf, consulta com o CNPJ do contribuinte
   na URL e o certificado do escritório no TLS; no ReceitanetBX desktop, o perfil
   procurador já é o uso manual habitual). Valide antes de migrar a carteira toda.
5. **Prazos.** `fiscal_calendar.py` não considera feriados e a EFD ICMS/IPI varia por
   UF (`FRA_DUE_DAY_EFD_ICMS_IPI`). Eles só decidem *quando alertar*, não o que baixar.

Segurança, LGPD e resposta a incidentes: [docs/SEGURANCA.md](docs/SEGURANCA.md).
