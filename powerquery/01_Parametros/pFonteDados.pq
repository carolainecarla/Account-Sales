// Parâmetro — origem padrão dos dados.
//   EXCEL : lê as tabelas tbl_<Entidade> da planilha operacional (SharePoint/OneDrive ou caminho local)
//   ERP   : lê as views <pERP_Schema>.vw_<Entidade> do banco do ERP, para as entidades listadas em pEntidadesERP
"EXCEL" meta [IsParameterQuery = true, List = {"EXCEL", "ERP"}, DefaultValue = "EXCEL", Type = "Text", IsParameterQueryRequired = true]
