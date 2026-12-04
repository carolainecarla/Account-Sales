# Segurança e LGPD

O certificado A1 é a chave do reino: quem tem o PFX e a senha age em nome da empresa
perante a RFB. O desenho abaixo parte dessa premissa.

## Modelo de ameaças (resumo)

| Ameaça | Mitigação no código | Mitigação operacional |
|---|---|---|
| Vazamento do banco | PFX e senha cifrados (AES-256-GCM, DEK por segredo, KEK fora do banco; referência como AAD) | Backups cifrados; banco sem acesso público |
| Vazamento da chave mestra | Rotação sem recifrar dados (`fra rotate-master-key`) | KEK em KMS/Vault, entregue por `FRA_MASTER_KEY_FILE`, nunca em `.env` versionado |
| Servidor comprometido | Chave privada nunca vai para disco (memfd + recifragem efêmera); material descartado após cada chamada; segredos fora de `repr`/logs/pickle | Host dedicado, usuário sem login, `ulimit -c 0`, contêiner `read_only` sem capabilities, patching |
| Uso indevido por funcionário | Toda retirada de certificado e todo download de recibo vão para a auditoria com autor e finalidade | Revisão periódica da trilha; contas nominais (nada de usuário compartilhado) |
| Adulteração da auditoria | Cadeia de hashes (`fra audit-verify`) | Exportar hashes diariamente para storage WORM (S3 Object Lock) |
| Certificado de outro cliente cadastrado por engano | Importação confere CNPJ do e-CNPJ (OID 2.16.76.1.3.3) com a empresa | — |
| Força bruta no dashboard | scrypt + bloqueio após 10 falhas/15 min por IP; CSRF; cabeçalhos restritivos | Proxy HTTPS, VPN ou SSO na frente |
| XML malicioso na resposta | Rejeita DTD/entidades no retorno da Reinf | — |

Limitação conhecida: em Python não há zeroização garantida de memória. O
`SecretBuffer` reduz a janela de exposição, mas a defesa real é o isolamento do
processo. Para um nível acima, mova a operação de assinatura/TLS para um HSM ou para
o Vault Transit e mantenha aqui apenas a orquestração.

## Procuração x certificado do cliente

| | A1 de cada cliente (`OWN_CERTIFICATE`) | A1 do escritório + procuração (`PROCURADOR`) |
|---|---|---|
| Chaves a proteger | uma por cliente | uma |
| Renovação | anual, por cliente | anual, só a do escritório |
| Revogação de acesso | cliente troca o certificado | cliente revoga a procuração no e-CAC |
| Dependência | cliente entrega PFX + senha | procuração válida para cada serviço |

**Configuração adotada pelo escritório:** `PROCURADOR` como padrão (as procurações
cobrem download de SPED e EFD-Reinf), `OWN_CERTIFICATE` só para clientes sem procuração.

### Cuidados extras com o certificado único do escritório

Um certificado que acessa toda a carteira é um alvo mais valioso. Além do que já está
na tabela de ameaças:

* **Use o backend HashiCorp Vault (ou HSM)**, não o cofre local, e restrinja a política
  do Vault ao processo do worker.
* **Titular conferido:** `fra cert import --procurador ... --titular <CNPJ/CPF>` recusa
  certificado de titular diferente do outorgado nas procurações.
* **Vencimento é parada total:** acompanhe `fra cert list --expiring 60` e renove com
  antecedência. O alerta mostra quantas empresas serão afetadas.
* **Revisão da trilha:** cada `certificate.checkout` registra o CNPJ do cliente
  consultado. Consultas de CNPJs fora da carteira indicam uso indevido.
* **Máquina do ReceitanetBX (modo pasta):** é onde o certificado do escritório é usado
  para o SPED. Trate-a como estação privilegiada: VM dedicada, sem e-mail/navegação,
  login nominal com MFA, disco cifrado, certificado instalado como **não exportável**
  quando o sistema operacional permitir, e compartilhamento da pasta restrito à conta
  do ReceitanetBX e à do worker. O servidor do worker não precisa do certificado para
  o SPED, só para a EFD-Reinf.
* **Procurações:** registre a validade (`procuracao_validade`). O cliente pode revogar
  a qualquer momento; o diagnóstico de recusas aponta quais procurações conferir.

## LGPD

* **Base legal:** execução de contrato de prestação de serviços contábeis e
  cumprimento de obrigação legal/regulatória do cliente (art. 7º, II e V).
* **Minimização:** o sistema guarda apenas recibos, escriturações e retornos oficiais;
  a auditoria nunca registra conteúdo de documentos nem segredos (há bloqueio no código).
* **Rastreabilidade:** quem baixou qual recibo, quando — atende a pedidos de titulares
  e investigações.
* **Alertas por e-mail:** levam só CNPJ, razão social, obrigação, período e a
  mensagem de erro — nada de conteúdo das escriturações. Mande para contas
  nominais do escritório; um endereço pessoal (ex.: Gmail) coloca esses dados num
  provedor fora do controle do escritório, o que deve constar no registro de
  operações de tratamento. A senha SMTP entra por `FRA_SMTP_PASSWORD_FILE`.
* **Retenção:** 5 anos contados de 1º/jan do ano seguinte ao prazo de entrega;
  descarte diário e auditado (`retention.purge`). Empresa sob fiscalização ou com
  processo: `fra empresa reter` suspende o descarte. Com S3 versionado, configure a
  expiração das versões antigas, senão o descarte não apaga de fato.
* **Encerramento de cliente:** `fra cert remove cnpj:<CNPJ>` + inativar a empresa;
  exporte os recibos para o cliente e aplique a política de retenção.

## Resposta a incidente (certificado possivelmente exposto)

1. Revogar o certificado junto à AC e emitir outro.
2. `fra cert remove <ref>` e importar o novo (`fra cert import`), que reabre os jobs.
3. Se a KEK pode ter vazado: `fra rotate-master-key --new-key-env NOVA_CHAVE`.
4. `fra audit-verify` e revisão dos eventos `certificate.checkout` do período.
5. Comunicar o cliente e avaliar comunicação à ANPD (art. 48).
