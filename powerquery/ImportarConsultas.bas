Attribute VB_Name = "modImportarConsultas"
'==========================================================================================
' Export Intelligence · Account Sales — importa todas as consultas .pq de uma vez
'------------------------------------------------------------------------------------------
' Use num arquivo Excel em branco (desktop):
'   1. Alt+F11 › Arquivo › Importar arquivo… › ImportarConsultas.bas
'   2. Execute ImportarConsultas e selecione a pasta "powerquery" do repositório.
'   3. Dados › Consultas e Conexões: as consultas aparecem (sem carregar dados).
'   4. Abra o Editor do Power Query, selecione todas as consultas (Ctrl+A no painel esquerdo),
'      copie (Ctrl+C) e cole (Ctrl+V) no Editor do Power Query do Power BI Desktop.
' Consultas já existentes com o mesmo nome são substituídas.
'==========================================================================================
Option Explicit

Public Sub ImportarConsultas()
    Dim pasta As String, subpastas As Variant, sp As Variant, arq As String
    Dim nome As String, formula As String, n As Long

    With Application.FileDialog(4) ' msoFileDialogFolderPicker
        .Title = "Selecione a pasta 'powerquery' do repositório"
        If .Show <> -1 Then Exit Sub
        pasta = .SelectedItems(1)
    End With
    If Right$(pasta, 1) <> Application.PathSeparator Then pasta = pasta & Application.PathSeparator

    subpastas = Array("01_Parametros", "02_Contrato", "03_Funcoes", "04_Staging", _
                      "05_Dimensoes", "06_Fatos", "07_Governanca")
    For Each sp In subpastas
        arq = Dir$(pasta & sp & Application.PathSeparator & "*.pq")
        Do While Len(arq) > 0
            nome = Left$(arq, Len(arq) - 3)
            formula = LerUtf8(pasta & sp & Application.PathSeparator & arq)
            On Error Resume Next
            ThisWorkbook.Queries(nome).Delete
            On Error GoTo 0
            ThisWorkbook.Queries.Add Name:=nome, Formula:=formula, Description:=CStr(sp)
            n = n + 1
            arq = Dir$()
        Loop
    Next sp
    MsgBox n & " consultas importadas. Agora copie-as do Editor do Power Query para o Power BI.", vbInformation
End Sub

Private Function LerUtf8(ByVal caminho As String) As String
    Dim st As Object
    Set st = CreateObject("ADODB.Stream")
    st.Type = 2               ' texto
    st.Charset = "utf-8"
    st.Open
    st.LoadFromFile caminho
    LerUtf8 = st.ReadText(-1)
    st.Close
End Function
