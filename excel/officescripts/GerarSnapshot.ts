/**
 * Export Intelligence · Account Sales — GerarSnapshot (Office Script, Excel para a Web)
 *
 * Equivalente ao modSnapshot.GerarSnapshot (VBA) para o arquivo compartilhado no SharePoint.
 * Agendamento sugerido (Power Automate):
 *   Recorrência (último dia útil do mês, 19h) › Excel Online (Business) › Executar script
 *   › arquivo Export_Intelligence_Account_Sales.xlsx › script GerarSnapshot.
 *
 * Regras: pedidos abertos + encerrados alterados nos últimos 60 dias; um snapshot por data;
 * grava também um evento em tbl_LogAuditoria (Origem = "Office Script").
 */
function main(workbook: ExcelScript.Workbook): string {
  const ABERTOS = ["Oportunidade", "Proposta", "Confirmado", "Em Produção", "Embarcado"];
  const hoje = new Date();
  hoje.setHours(0, 0, 0, 0);
  const serialHoje = paraSerial(hoje);

  const tPed = workbook.getTable("tbl_Pedidos");
  const tItens = workbook.getTable("tbl_PedidoItens");
  const tHist = workbook.getTable("tbl_HistSnapshot");
  const tLog = workbook.getTable("tbl_LogAuditoria");
  if (!tPed || !tItens || !tHist || !tLog) {
    throw new Error("Estrutura inválida: tabelas tbl_Pedidos/tbl_PedidoItens/tbl_HistSnapshot/tbl_LogAuditoria não encontradas.");
  }

  // não duplicar fotografia do dia
  const datasHist = tHist.getColumnByName("Data_Snapshot").getRangeBetweenHeaderAndTotal().getValues();
  const jaExiste = datasHist.some((l) => typeof l[0] === "number" && Math.floor(l[0] as number) === serialHoje);
  if (jaExiste) {
    return "Já existe snapshot para hoje — nada gravado.";
  }

  // total por pedido
  const itens = tItens.getRangeBetweenHeaderAndTotal().getValues();
  const cabI = tItens.getHeaderRowRange().getValues()[0] as string[];
  const iId = cabI.indexOf("ID_Pedido"), iQtd = cabI.indexOf("Quantidade");
  const iPreco = cabI.indexOf("Preco_Unitario"), iDesc = cabI.indexOf("Desconto_Pct");
  const total = new Map<string, number>();
  for (const l of itens) {
    const id = String(l[iId]);
    const v = Number(l[iQtd]) * Number(l[iPreco]) * (1 - Number(l[iDesc] || 0));
    total.set(id, (total.get(id) || 0) + (isFinite(v) ? v : 0));
  }

  const ped = tPed.getRangeBetweenHeaderAndTotal().getValues();
  const cab = tPed.getHeaderRowRange().getValues()[0] as string[];
  const c = (n: string) => cab.indexOf(n);
  const linhas: (string | number | boolean)[][] = [];
  for (const l of ped) {
    const status = String(l[c("Status")]);
    const alterado = Number(l[c("Alterado_Em")]);
    const recente = isFinite(alterado) && alterado > 0 && serialHoje - alterado <= 60;
    if (ABERTOS.indexOf(status) >= 0 || recente) {
      const id = String(l[c("ID_Pedido")]);
      linhas.push([
        serialHoje, id, l[c("ID_Cliente")], l[c("ID_AM")], status,
        l[c("Data_Prevista_Embarque")], Math.round((total.get(id) || 0) * 100) / 100, l[c("Moeda")],
      ]);
    }
  }
  if (linhas.length === 0) return "Nenhum pedido elegível.";

  tHist.addRows(-1, linhas);
  const nLog = tLog.getRowCount() + 1;
  tLog.addRow(-1, [
    "LOG" + String(nLog).padStart(6, "0"), paraSerial(new Date()), "office-script", "tbl_HistSnapshot",
    hoje.toISOString().slice(0, 10), "(snapshot)", "", `${linhas.length} pedidos fotografados`, "Office Script",
  ]);
  return `${linhas.length} pedidos gravados em HIST_SNAPSHOT.`;
}

/** Converte Date em número de série do Excel (dias desde 30/12/1899). */
function paraSerial(d: Date): number {
  const base = Date.UTC(1899, 11, 30);
  const utc = Date.UTC(d.getFullYear(), d.getMonth(), d.getDate(), d.getHours(), d.getMinutes(), d.getSeconds());
  return Math.round(((utc - base) / 86400000) * 100000) / 100000;
}
