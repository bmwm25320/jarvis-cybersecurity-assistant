On Error Resume Next
Set WshShell = CreateObject("WScript.Shell")
Set Fso = CreateObject("Scripting.FileSystemObject")

Dim ScriptDir, JarvisHome, LocalApp, UserProfile, PyExe, ServerPy, JarvisExe
ScriptDir = Fso.GetParentFolderName(WScript.ScriptFullName)
JarvisHome = Fso.GetParentFolderName(ScriptDir)
UserProfile = WshShell.ExpandEnvironmentStrings("%USERPROFILE%")
LocalApp = WshShell.ExpandEnvironmentStrings("%LOCALAPPDATA%")

If Not Fso.FileExists(ScriptDir & "\server.py") Then
    JarvisHome = UserProfile & "\Jarvis"
    ScriptDir = JarvisHome & "\voice_bridge"
End If
ServerPy = ScriptDir & "\server.py"
JarvisExe = LocalApp & "\Jarvis\jarvis.exe"

Function ResolvePythonW()
    Dim cands, c
    cands = Array( _
        JarvisHome & "\.venv\Scripts\pythonw.exe", _
        LocalApp & "\Programs\Python\Python312\pythonw.exe", _
        LocalApp & "\Programs\Python\Python311\pythonw.exe", _
        LocalApp & "\Programs\Python\Python313\pythonw.exe" _
    )
    For Each c In cands
        If Fso.FileExists(c) Then
            ResolvePythonW = c
            Exit Function
        End If
    Next
    ResolvePythonW = "pythonw.exe"
End Function

Function BridgeReady()
    On Error Resume Next
    Dim http
    Set http = CreateObject("WinHttp.WinHttpRequest.5.1")
    http.SetTimeouts 200, 200, 200, 200
    Err.Clear
    http.Open "GET", "http://127.0.0.1:3900/health", False
    http.Send
    If Err.Number = 0 Then
        If http.Status = 200 Then
            BridgeReady = True
            Exit Function
        End If
    End If
    BridgeReady = False
End Function

If Not BridgeReady() Then
    PyExe = ResolvePythonW()
    WshShell.Run """" & PyExe & """ """ & ServerPy & """", 0, False
    Dim i
    For i = 1 To 250
        WScript.Sleep 100
        If BridgeReady() Then Exit For
    Next
End If

If Fso.FileExists(JarvisExe) Then
    WshShell.CurrentDirectory = Fso.GetParentFolderName(JarvisExe)
    WshShell.Run """" & JarvisExe & """", 1, False
End If
