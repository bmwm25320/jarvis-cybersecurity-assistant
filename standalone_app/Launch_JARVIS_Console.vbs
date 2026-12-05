On Error Resume Next
Set WshShell = CreateObject("WScript.Shell")

Function ConsoleReady()
    Dim http
    Set http = CreateObject("MSXML2.XMLHTTP")
    Err.Clear
    http.Open "GET", "http://127.0.0.1:3910/health", False
    http.Send
    If Err.Number = 0 And http.Status = 200 Then
        ConsoleReady = True
    Else
        ConsoleReady = False
    End If
End Function

If Not ConsoleReady() Then
    WshShell.Run """C:\Users\Sumit\AppData\Local\Programs\Python\Python311\pythonw.exe"" ""C:\Users\Sumit\Jarvis\jarvis_standalone\app.py""", 0, False
    Dim i
    For i = 1 To 20
        WScript.Sleep 200
        If ConsoleReady() Then Exit For
    Next
End If

WshShell.Run "http://127.0.0.1:3910", 1, False
