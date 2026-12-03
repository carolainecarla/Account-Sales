# Power Query: consultas do modelo

Cada arquivo `.pq` é uma consulta. **O nome do arquivo é o nome da consulta.** As pastas
correspondem aos grupos do Editor do Power Query e seguem a ordem de dependência.

| Grupo | Consultas | Habilitar carga? |
|---|---|---|
| `01_Parametros` | `pFonteDados`, `pCaminhoArquivo`, `pERP_Servidor`, `pERP_Banco`, `pERP_Schema`, `pEntidadesERP`, `pToleranciaOTD` | — (parâmetros) |
| `02_Contrato` | `Contrato` (**gerado**, não editar) | Não |
| `03_Funcoes` | `fnObterTabela`, `fnAplicarContrato`, `fnAdicionarCambio`, `fnPrimeiroDoMes` | Não |
| `04_Staging` | `stg_*` (**gerados**), `aux_DataCorte`, `aux_CambioMensal` | **Não** |
| `05_Dimensoes` | `dCalendario`, `dCliente`, `dProduto`, `dAccountManager`, `dStatus`, `dMoedaExibicao`, `dParametro` | Sim |
| `06_Fatos` | `fVendas`, `fEmbarques`, `fContasReceber`, `fMetas`, `fHistoricoPedidos` | Sim |
| `07_Governanca` | `fAuditoria`, `dRegrasQualidade`, `fOcorrenciasQualidade` | Sim |

## Como importar

**Opção A: todas de uma vez (recomendada).** Use `ImportarConsultas.bas` num Excel em branco.
A macro lê as pastas e cria as 45 consultas. Depois, no Editor do Power Query do Excel, selecione
todas, copie e cole no Editor do Power Query do Power BI Desktop. Os parâmetros continuam sendo
parâmetros.

**Opção B: manual.** Para cada arquivo, na ordem das pastas: *Página Inicial › Nova fonte ›
Consulta nula › Editor avançado*, cole o conteúdo e renomeie a consulta com o nome do arquivo.

**Depois de importar:**

1. Crie os grupos (botão direito › *Mover para grupo › Novo grupo*) com os nomes das pastas.
2. Botão direito › desmarque **Habilitar carga** em tudo de `02`, `03` e `04`.
3. Defina `pCaminhoArquivo`:
   - SharePoint/OneDrive: no Excel, *Arquivo › Informações › Copiar caminho*, e retire o
     `?web=1` do fim;
   - local: o caminho completo, por exemplo `C:\Dados\Export_Intelligence_Account_Sales.xlsx`.
4. *Fechar e aplicar*. Na primeira vez, informe a credencial (*Conta organizacional* para
   SharePoint).

## Fluxo de uma entidade

```
fnObterTabela("Pedidos")          ← Excel (tbl_Pedidos) ou ERP (ei.vw_Pedidos), conforme parâmetros
  └─ fnAplicarContrato(…,"Pedidos")  ← colunas obrigatórias, remove extras, limpa texto, tipa
       └─ stg_Pedidos              ← staging tipado (sem carga)
            └─ fVendas / fEmbarques / dCliente / fOcorrenciasQualidade …
```

## Regras para manutenção

- **Não edite** `Contrato.pq` nem `stg_*.pq`. Altere `scripts/modelo.py` e rode
  `python scripts/build.py`.
- Nenhuma consulta fora de `fnObterTabela` acessa a fonte diretamente. Isso é o que permite
  a troca para o ERP.
- Passos que quebram o *query folding* (`Table.Buffer`, índices, mesclas com tabelas locais) só
  depois do staging.
- Um erro de contrato ("coluna obrigatória ausente") é intencional. Corrija a fonte, não a
  consulta.

Para trocar a fonte para o ERP, ver [docs/05-integracao-erp.md](../docs/05-integracao-erp.md).
