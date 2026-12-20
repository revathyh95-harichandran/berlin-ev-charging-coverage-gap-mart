Attribute VB_Name = "scenario_runner"
Option Explicit

' ---------------------------------------------------------------------------
' scenario_runner
' Runs the charging site business case for the Low, Base and High scenarios
' and re-reads the top-20 site list from the exported CSV file.
' Everything stays inside this workbook: no web calls, no other files changed.
' ---------------------------------------------------------------------------

' Layout constants, so the code reads like the sheets.
Private Const SITE_COUNT As Long = 20
Private Const CF_FIRST_ROW As Long = 6       ' first site row on CashFlow
Private Const CF_NPV_COL As Long = 14        ' column N on CashFlow = NPV
Private Const CF_PAYBACK_COL As Long = 15    ' column O on CashFlow = payback year
Private Const RES_FIRST_ROW As Long = 5      ' first site row on Results
Private Const RES_NPV_COL As Long = 4        ' column D = NPV Low (E Base, F High)
Private Const RES_PAYBACK_COL As Long = 7    ' column G = payback Low (H Base, I High)
Private Const SITES_FIRST_ROW As Long = 2    ' first data row on Sites
Private Const SITES_VALUE_COLS As Long = 10  ' columns A to J hold values from the CSV

' Loops over Low, Base and High: sets the scenario cell, recalculates,
' and copies NPV and payback year for every site into Results.
Public Sub RunAllScenarios()
    Dim scenarios As Variant
    Dim wsInputs As Worksheet
    Dim wsCashFlow As Worksheet
    Dim wsResults As Worksheet
    Dim originalScenario As String
    Dim i As Long
    Dim site As Long

    Set wsInputs = ThisWorkbook.Worksheets("Inputs")
    Set wsCashFlow = ThisWorkbook.Worksheets("CashFlow")
    Set wsResults = ThisWorkbook.Worksheets("Results")
    scenarios = Array("Low", "Base", "High")

    ' Remember the scenario the user had selected, to put it back at the end.
    originalScenario = CStr(wsInputs.Range("ScenarioCell").Value)
    Application.ScreenUpdating = False

    ' One pass per scenario.
    For i = 0 To 2
        wsInputs.Range("ScenarioCell").Value = scenarios(i)
        Application.Calculate

        ' Copy the result of every site for this scenario.
        For site = 1 To SITE_COUNT
            wsResults.Cells(RES_FIRST_ROW + site - 1, RES_NPV_COL + i).Value = _
                wsCashFlow.Cells(CF_FIRST_ROW + site - 1, CF_NPV_COL).Value
            wsResults.Cells(RES_FIRST_ROW + site - 1, RES_PAYBACK_COL + i).Value = _
                wsCashFlow.Cells(CF_FIRST_ROW + site - 1, CF_PAYBACK_COL).Value
        Next site
    Next i

    ' Restore the original scenario and stamp the time of this run.
    wsInputs.Range("ScenarioCell").Value = originalScenario
    Application.Calculate
    wsResults.Range("B2").Value = Now
    wsResults.Range("B2").NumberFormat = "yyyy-mm-dd hh:mm"
    Application.ScreenUpdating = True
End Sub

' Re-reads top20_sites.csv (same folder as the workbook) into Sites, columns A to J.
' Only values are replaced; the formula columns to the right stay untouched.
Public Sub RefreshSites()
    Dim csvPath As String
    Dim txtPath As String
    Dim csvBook As Workbook
    Dim wsSites As Worksheet
    Dim lastRow As Long

    csvPath = ThisWorkbook.Path & Application.PathSeparator & "top20_sites.csv"
    txtPath = ThisWorkbook.Path & Application.PathSeparator & "top20_sites_import.txt"
    If Dir(csvPath) = "" Then
        MsgBox "File not found: " & csvPath, vbExclamation
        Exit Sub
    End If

    Set wsSites = ThisWorkbook.Worksheets("Sites")
    Application.ScreenUpdating = False

    ' Excel ignores import settings for .csv files, so read a .txt copy instead.
    FileCopy csvPath, txtPath

    ' Read it as UTF-8 (umlauts), with "." as decimal point whatever the PC's language,
    ' and column 2 (area id) as text so its leading zero is kept.
    Workbooks.OpenText Filename:=txtPath, Origin:=65001, DataType:=xlDelimited, _
        Comma:=True, Semicolon:=False, Tab:=False, _
        DecimalSeparator:=".", ThousandsSeparator:=",", _
        FieldInfo:=Array(Array(1, 1), Array(2, 2), Array(3, 2), Array(4, 2))
    Set csvBook = ActiveWorkbook

    ' Copy the 20 data rows (header row skipped) as values.
    lastRow = SITES_FIRST_ROW + SITE_COUNT - 1
    wsSites.Range(wsSites.Cells(SITES_FIRST_ROW, 2), wsSites.Cells(lastRow, 2)).NumberFormat = "@"
    wsSites.Range(wsSites.Cells(SITES_FIRST_ROW, 1), wsSites.Cells(lastRow, SITES_VALUE_COLS)).Value = _
        csvBook.Worksheets(1).Range("A2").Resize(SITE_COUNT, SITES_VALUE_COLS).Value

    ' Close the copy without saving and delete it.
    csvBook.Close SaveChanges:=False
    Kill txtPath
    Application.Calculate
    Application.ScreenUpdating = True
End Sub
