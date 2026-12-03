Attribute VB_Name = "modSnapshot"
'==========================================================================================
' Export Intelligence · Account Sales — fotografia periódica da carteira (HIST_SNAPSHOT)
'------------------------------------------------------------------------------------------
' Rotina recomendada: executar GerarSnapshot no último dia útil de cada mês (e, se quiser,
' toda sexta-feira). No Excel para a Web, use o Office Script equivalente
' (excel/officescripts/GerarSnapshot.ts) agendado pelo Power Automate.
'
' Regras
'   * Inclui todos os pedidos abertos (Oportunidade, Proposta, Confirmado, Em Produção,
'     Embarcado) e os encerrados alterados nos últimos 60 dias.
'   * Valor_Total = soma de Quantidade x Preço x (1 - Desconto) dos itens, na moeda do pedido.
'   * Não grava duas fotografias na mesma data.
'==========================================================================================
Option Explicit

Public Sub GerarSnapshot()
    Dim wsH As Worksheet, loP As ListObject, loI As ListObject, loH As ListObject
    Dim dP As Variant, dI As Variant, totais As Object
    Dim i As Long, n As Long, hoje As Date, chave As String
    Dim cId As Long, cCli As Long, cAM As Long, cSt As Long, cPrev As Long, cMoeda As Long, cAlt As Long
    Dim iId As Long, iQtd As Long, iPreco As Long, iDesc As Long
    Dim saida() As Variant, st As String, alterado As Variant

    hoje = Date
    Set loP = ThisWorkbook.Worksheets("PEDIDOS").ListObjects("tbl_Pedidos")
    Set loI = ThisWorkbook.Worksheets("PEDIDO_ITENS").ListObjects("tbl_PedidoItens")
    Set wsH = ThisWorkbook.Worksheets("HIST_SNAPSHOT")
    Set loH = wsH.ListObjects("tbl_HistSnapshot")

    If Not loH.DataBodyRange Is Nothing Then
        If Application.WorksheetFunction.Max(loH.ListColumns("Data_Snapshot").DataBodyRange) >= CDbl(hoje) Then
            MsgBox "Já existe fotografia com data de hoje (" & Format$(hoje, "dd/mm/yyyy") & ").", vbInformation
            Exit Sub
        End If
    End If

    ' totais por pedido
    Set totais = CreateObject("Scripting.Dictionary")
    dI = loI.DataBodyRange.Value
    iId = loI.ListColumns("ID_Pedido").Index
    iQtd = loI.ListColumns("Quantidade").Index
    iPreco = loI.ListColumns("Preco_Unitario").Index
    iDesc = loI.ListColumns("Desconto_Pct").Index
    For i = 1 To UBound(dI, 1)
        chave = CStr(dI(i, iId))
        totais(chave) = totais(chave) + Val(dI(i, iQtd)) * Val(dI(i, iPreco)) * (1 - Val(dI(i, iDesc)))
    Next i

    dP = loP.DataBodyRange.Value
    cId = loP.ListColumns("ID_Pedido").Index
    cCli = loP.ListColumns("ID_Cliente").Index
    cAM = loP.ListColumns("ID_AM").Index
    cSt = loP.ListColumns("Status").Index
    cPrev = loP.ListColumns("Data_Prevista_Embarque").Index
    cMoeda = loP.ListColumns("Moeda").Index
    cAlt = loP.ListColumns("Alterado_Em").Index

    ReDim saida(1 To UBound(dP, 1), 1 To 8)
    For i = 1 To UBound(dP, 1)
        st = CStr(dP(i, cSt))
        alterado = dP(i, cAlt)
        If st = "Oportunidade" Or st = "Proposta" Or st = "Confirmado" Or st = "Em Produção" Or st = "Embarcado" _
           Or (IsDate(alterado) And hoje - CDate(alterado) <= 60) Then
            n = n + 1
            saida(n, 1) = hoje
            saida(n, 2) = dP(i, cId)
            saida(n, 3) = dP(i, cCli)
            saida(n, 4) = dP(i, cAM)
            saida(n, 5) = st
            saida(n, 6) = dP(i, cPrev)
            saida(n, 7) = Round(totais(CStr(dP(i, cId))), 2)
            saida(n, 8) = dP(i, cMoeda)
        End If
    Next i
    If n = 0 Then Exit Sub

    Dim inicio As Long
    Application.ScreenUpdating = False
    Application.EnableEvents = False
    wsH.Unprotect modAuditoria.SENHA_GOVERNANCA
    If loH.DataBodyRange Is Nothing Then
        loH.ListRows.Add
        inicio = 1
    ElseIf Application.WorksheetFunction.CountA(loH.DataBodyRange.Rows(loH.ListRows.Count)) = 0 Then
        inicio = loH.ListRows.Count          ' última linha vazia (tabela recém-criada)
    Else
        inicio = loH.ListRows.Count + 1
    End If
    loH.Resize loH.Range.Resize(inicio + n)
    loH.DataBodyRange.Cells(inicio, 1).Resize(n, 8).Value = TrimArray(saida, n)
    wsH.Protect modAuditoria.SENHA_GOVERNANCA, AllowFiltering:=True, AllowSorting:=True
    Application.EnableEvents = True
    Application.ScreenUpdating = True

    modAuditoria.GravarLog Now, modAuditoria.UsuarioAtual(), "tbl_HistSnapshot", Format$(hoje, "yyyy-mm-dd"), _
                           "(snapshot)", vbNullString, n & " pedidos fotografados", "Excel (VBA)"
    MsgBox n & " pedidos gravados em HIST_SNAPSHOT.", vbInformation
End Sub

Private Function TrimArray(ByRef a() As Variant, ByVal n As Long) As Variant
    Dim r() As Variant, i As Long, j As Long
    ReDim r(1 To n, 1 To UBound(a, 2))
    For i = 1 To n
        For j = 1 To UBound(a, 2)
            r(i, j) = a(i, j)
        Next j
    Next i
    TrimArray = r
End Function
