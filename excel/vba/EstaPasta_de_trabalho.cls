'==========================================================================================
' Cole este código no módulo "EstaPasta_de_trabalho" (ThisWorkbook) do projeto VBA.
'==========================================================================================
Option Explicit

Private Sub Workbook_Open()
    modAuditoria.ProtegerAbasGovernanca
End Sub

Private Sub Workbook_SheetSelectionChange(ByVal Sh As Object, ByVal Target As Range)
    modAuditoria.CapturarValores Sh, Target
End Sub

Private Sub Workbook_SheetChange(ByVal Sh As Object, ByVal Target As Range)
    modAuditoria.RegistrarAlteracao Sh, Target
End Sub
