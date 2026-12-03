Attribute VB_Name = "modAuditoria"
'==========================================================================================
' Export Intelligence · Account Sales — trilha de auditoria (Excel desktop, arquivo .xlsm)
'------------------------------------------------------------------------------------------
' O que faz
'   * Guarda o valor das células selecionadas (antes) e, ao alterar, grava em tbl_LogAuditoria:
'     data/hora, usuário, tabela, chave do registro, coluna, valor anterior e valor novo.
'   * Em tbl_Pedidos carimba Criado_Por/Criado_Em (registro novo) ou Alterado_Por/Alterado_Em
'     e incrementa Versao (registro existente).
'   * Ignora colunas Calc_* e as próprias colunas de controle.
'
' Instalação (uma vez)
'   1. Salve a planilha como .xlsm.
'   2. Alt+F11 › Arquivo › Importar arquivo… › modAuditoria.bas e modSnapshot.bas.
'   3. Cole o conteúdo de EstaPasta_de_trabalho.cls no módulo "EstaPasta_de_trabalho".
'   4. Troque SENHA_GOVERNANCA abaixo e salve.
'
' Limitações conhecidas (ver docs/03-governanca.md)
'   * Macros não rodam no Excel para a Web. Nesse caso a trilha é coberta pelas colunas de
'     controle, pelo histórico de versões do SharePoint e pela comparação de snapshots
'     (consulta fAuditoria no Power Query).
'   * Edições em massa acima de MAX_CELULAS células não são registradas campo a campo
'     (registra-se um único evento "edição em massa").
'==========================================================================================
Option Explicit

Private Const TABELA_LOG As String = "tbl_LogAuditoria"
Private Const ABA_LOG As String = "LOG_AUDITORIA"
Private Const ABA_HIST As String = "HIST_SNAPSHOT"
Public Const SENHA_GOVERNANCA As String = "troque-esta-senha"
Private Const MAX_CELULAS As Long = 500

Private mAntes As Object          ' Scripting.Dictionary: endereço -> valor anterior
Private mAbaAntes As String
Private mOcupado As Boolean

'------------------------------------------------------------------------------------------
' Tabelas auditadas e suas colunas-chave (compostas separadas por "|")
'------------------------------------------------------------------------------------------
Private Function ColunasChave(ByVal nomeTabela As String) As String
    Select Case nomeTabela
        Case "tbl_Pedidos":      ColunasChave = "ID_Pedido"
        Case "tbl_PedidoItens":  ColunasChave = "ID_Pedido|Item"
        Case "tbl_Embarques":    ColunasChave = "ID_Embarque"
        Case "tbl_Recebimentos": ColunasChave = "ID_Recebimento"
        Case "tbl_Clientes":     ColunasChave = "ID_Cliente"
        Case "tbl_Produtos":     ColunasChave = "SKU"
        Case "tbl_Equipe":       ColunasChave = "ID_AM"
        Case "tbl_Metas":        ColunasChave = "Ano|Mes|ID_AM"
        Case "tbl_Cambio":       ColunasChave = "Mes_Referencia|Moeda"
        Case "tbl_Parametros":   ColunasChave = "Parametro"
        Case Else:               ColunasChave = vbNullString
    End Select
End Function

Private Function EhColunaControle(ByVal nomeColuna As String) As Boolean
    Select Case nomeColuna
        Case "Criado_Por", "Criado_Em", "Alterado_Por", "Alterado_Em", "Versao"
            EhColunaControle = True
        Case Else
            EhColunaControle = (Left$(nomeColuna, 5) = "Calc_")
    End Select
End Function

'------------------------------------------------------------------------------------------
' Chamado por Workbook_SheetSelectionChange
'------------------------------------------------------------------------------------------
Public Sub CapturarValores(ByVal Sh As Object, ByVal Target As Range)
    Dim c As Range
    Set mAntes = CreateObject("Scripting.Dictionary")
    mAbaAntes = Sh.Name
    If Target.CountLarge > MAX_CELULAS Then Exit Sub
    For Each c In Target.Cells
        mAntes(c.Address(False, False)) = TextoSeguro(c.Value)
    Next c
End Sub

'------------------------------------------------------------------------------------------
' Chamado por Workbook_SheetChange
'------------------------------------------------------------------------------------------
Public Sub RegistrarAlteracao(ByVal Sh As Object, ByVal Target As Range)
    Dim lo As ListObject, c As Range, chaves As String, nomeCol As String
    Dim antes As String, depois As String, usuario As String, agora As Date
    Dim linha As Long, linhasVistas As Object, novo As Boolean

    If mOcupado Then Exit Sub
    Set lo = TabelaDaCelula(Target.Cells(1, 1))
    If lo Is Nothing Then Exit Sub
    chaves = ColunasChave(lo.Name)
    If chaves = vbNullString Then Exit Sub
    If lo.DataBodyRange Is Nothing Then Exit Sub

    On Error GoTo Falha
    mOcupado = True
    Application.EnableEvents = False
    usuario = UsuarioAtual()
    agora = Now
    Set linhasVistas = CreateObject("Scripting.Dictionary")

    If Target.CountLarge > MAX_CELULAS Then
        GravarLog agora, usuario, lo.Name, "(várias)", "(edição em massa)", vbNullString, _
                  Target.CountLarge & " células em " & Target.Address(False, False)
        GoTo Fim
    End If

    For Each c In Target.Cells
        If Not Intersect(c, lo.DataBodyRange) Is Nothing Then
            nomeCol = CStr(lo.HeaderRowRange.Cells(1, c.Column - lo.Range.Column + 1).Value)
            If Not EhColunaControle(nomeCol) Then
                linha = c.Row - lo.HeaderRowRange.Row
                If Not linhasVistas.Exists(linha) Then
                    novo = CarimbarLinha(lo, linha, usuario, agora)
                    linhasVistas(linha) = novo
                    If novo Then
                        GravarLog agora, usuario, lo.Name, MontarChave(lo, linha, chaves), "(novo registro)", vbNullString, "incluído"
                    End If
                End If
                If Not linhasVistas(linha) Then
                    antes = ValorAnterior(Sh.Name, c)
                    depois = TextoSeguro(c.Value)
                    If antes <> depois Then
                        GravarLog agora, usuario, lo.Name, MontarChave(lo, linha, chaves), nomeCol, antes, depois
                    End If
                End If
            End If
        End If
    Next c

Fim:
    Application.EnableEvents = True
    mOcupado = False
    CapturarValores Sh, Target
    Exit Sub
Falha:
    Application.EnableEvents = True
    mOcupado = False
    Debug.Print "modAuditoria: " & Err.Number & " - " & Err.Description
End Sub

'------------------------------------------------------------------------------------------
' Auxiliares
'------------------------------------------------------------------------------------------
Private Function TabelaDaCelula(ByVal c As Range) As ListObject
    On Error Resume Next
    Set TabelaDaCelula = c.ListObject
    On Error GoTo 0
End Function

Private Function ValorAnterior(ByVal aba As String, ByVal c As Range) As String
    If mAntes Is Nothing Or aba <> mAbaAntes Then
        ValorAnterior = "(não capturado)"
    ElseIf mAntes.Exists(c.Address(False, False)) Then
        ValorAnterior = mAntes(c.Address(False, False))
    Else
        ValorAnterior = "(não capturado)"
    End If
End Function

Private Function TextoSeguro(ByVal v As Variant) As String
    If IsError(v) Then
        TextoSeguro = "#ERRO"
    ElseIf IsEmpty(v) Then
        TextoSeguro = vbNullString
    ElseIf VarType(v) = vbDate Then
        TextoSeguro = Format$(v, "yyyy-mm-dd")
    ElseIf IsNumeric(v) And VarType(v) <> vbString Then
        TextoSeguro = Replace(CStr(v), ",", ".")
    Else
        TextoSeguro = CStr(v)
    End If
End Function

Private Function IndiceColuna(ByVal lo As ListObject, ByVal nome As String) As Long
    Dim i As Long
    For i = 1 To lo.ListColumns.Count
        If lo.ListColumns(i).Name = nome Then
            IndiceColuna = i
            Exit Function
        End If
    Next i
    IndiceColuna = 0
End Function

Private Function MontarChave(ByVal lo As ListObject, ByVal linha As Long, ByVal chaves As String) As String
    Dim partes() As String, i As Long, idx As Long, s As String
    partes = Split(chaves, "|")
    For i = LBound(partes) To UBound(partes)
        idx = IndiceColuna(lo, partes(i))
        If idx > 0 Then
            If Len(s) > 0 Then s = s & "-"
            s = s & TextoSeguro(lo.DataBodyRange.Cells(linha, idx).Value)
        End If
    Next i
    MontarChave = s
End Function

' Devolve True quando o registro é novo (Criado_Em vazio). Só atua em tabelas com colunas de controle.
Private Function CarimbarLinha(ByVal lo As ListObject, ByVal linha As Long, ByVal usuario As String, ByVal agora As Date) As Boolean
    Dim iCriadoEm As Long, iCriadoPor As Long, iAltEm As Long, iAltPor As Long, iVersao As Long
    iCriadoEm = IndiceColuna(lo, "Criado_Em")
    If iCriadoEm = 0 Then Exit Function
    iCriadoPor = IndiceColuna(lo, "Criado_Por")
    iAltEm = IndiceColuna(lo, "Alterado_Em")
    iAltPor = IndiceColuna(lo, "Alterado_Por")
    iVersao = IndiceColuna(lo, "Versao")
    With lo.DataBodyRange
        If IsEmpty(.Cells(linha, iCriadoEm).Value) Then
            .Cells(linha, iCriadoEm).Value = agora
            If iCriadoPor > 0 Then .Cells(linha, iCriadoPor).Value = usuario
            If iVersao > 0 Then .Cells(linha, iVersao).Value = 1
            CarimbarLinha = True
        Else
            If iAltEm > 0 Then .Cells(linha, iAltEm).Value = agora
            If iAltPor > 0 Then .Cells(linha, iAltPor).Value = usuario
            If iVersao > 0 Then .Cells(linha, iVersao).Value = Val(.Cells(linha, iVersao).Value) + 1
        End If
    End With
End Function

Public Function UsuarioAtual() As String
    UsuarioAtual = LCase$(Environ$("USERNAME"))
    If Len(UsuarioAtual) = 0 Then UsuarioAtual = Application.UserName
End Function

Public Sub GravarLog(ByVal quando As Date, ByVal usuario As String, ByVal tabela As String, _
                     ByVal chave As String, ByVal campo As String, ByVal antes As String, _
                     ByVal depois As String, Optional ByVal origem As String = "Excel (VBA)")
    Dim ws As Worksheet, lo As ListObject, lr As ListRow, seq As Long
    Set ws = ThisWorkbook.Worksheets(ABA_LOG)
    Set lo = ws.ListObjects(TABELA_LOG)
    ws.Unprotect SENHA_GOVERNANCA
    Set lr = lo.ListRows.Add(AlwaysInsert:=True)
    seq = lo.ListRows.Count
    With lr.Range
        .Cells(1, 1).Value = "LOG" & Format$(seq, "000000")
        .Cells(1, 2).Value = quando
        .Cells(1, 3).Value = usuario
        .Cells(1, 4).Value = tabela
        .Cells(1, 5).Value = chave
        .Cells(1, 6).Value = campo
        .Cells(1, 7).Value = "'" & antes
        .Cells(1, 8).Value = "'" & depois
        .Cells(1, 9).Value = origem
    End With
    ws.Protect SENHA_GOVERNANCA, AllowFiltering:=True, AllowSorting:=True
End Sub

'------------------------------------------------------------------------------------------
' Proteção das abas append-only (chamado no Workbook_Open)
'------------------------------------------------------------------------------------------
Public Sub ProtegerAbasGovernanca()
    Dim nome As Variant
    For Each nome In Array(ABA_LOG, ABA_HIST)
        With ThisWorkbook.Worksheets(CStr(nome))
            .Protect SENHA_GOVERNANCA, AllowFiltering:=True, AllowSorting:=True
        End With
    Next nome
End Sub
