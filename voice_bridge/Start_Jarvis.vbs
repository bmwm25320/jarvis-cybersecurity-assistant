On Error Resume Next
Set WshShell = CreateObject("WScript.Shell")

Function BridgeReady()
    Dim http
    Set http = CreateObject("MSXML2.XMLHTTP")
    Err.Clear
    http.Open "GET", "http://127.0.0.1:3900/health", False
    http.Send
    If Err.Number = 0 And http.Status = 200 Then
        BridgeReady = True
    Else
        BridgeReady = False
    End If
End Function

If Not BridgeReady() Then
    WshShell.Run """C:\Users\Sumit\AppData\Local\Programs\Python\Python311\pythonw.exe"" ""C:\Users\Sumit\Jarvis\voice_bridge\server.py""", 0, False
    Dim i
    For i = 1 To 15
        WScript.Sleep 200
        If BridgeReady() Then Exit For
    Next
End If

WshShell.CurrentDirectory = "C:\Users\Sumit\AppData\Local\Jarvis"
WshShell.Run """C:\Users\Sumit\AppData\Local\Jarvis\jarvis.exe""", 1, False
