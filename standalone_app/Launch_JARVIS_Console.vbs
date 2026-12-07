On Error Resume Next
Set WshShell = CreateObject("WScript.Shell")
Set Fso = CreateObject("Scripting.FileSystemObject")

Dim ScriptDir, JarvisHome, LocalApp, UserProfile, PyExe, AppPy
ScriptDir = Fso.GetParentFolderName(WScript.ScriptFullName)
JarvisHome = Fso.GetParentFolderName(ScriptDir)
UserProfile = WshShell.ExpandEnvironmentStrings("%USERPROFILE%")
LocalApp = WshShell.ExpandEnvironmentStrings("%LOCALAPPDATA%")

If Fso.FileExists(ScriptDir & "\app.py") Then
    AppPy = ScriptDir & "\app.py"
ElseIf Fso.FileExists(UserProfile & "\Jarvis\jarvis_standalone\app.py") Then
    JarvisHome = UserProfile & "\Jarvis"
    AppPy = JarvisHome & "\jarvis_standalone\app.py"
Else
    JarvisHome = UserProfile & "\Jarvis"
    AppPy = JarvisHome & "\standalone_app\app.py"
End If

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

Function ConsoleReady()
    On Error Resume Next
    Dim http
    Set http = CreateObject("WinHttp.WinHttpRequest.5.1")
    http.SetTimeouts 200, 200, 200, 200
    Err.Clear
    http.Open "GET", "http://127.0.0.1:3910/health", False
    http.Send
    If Err.Number = 0 Then
        If http.Status = 200 Then
            ConsoleReady = True
            Exit Function
        End If
    End If
    ConsoleReady = False
End Function

If Not ConsoleReady() Then
    PyExe = ResolvePythonW()
    WshShell.Run """" & PyExe & """ """ & AppPy & """", 0, False
    Dim i
    For i = 1 To 200
        WScript.Sleep 100
        If ConsoleReady() Then Exit For
    Next
End If

WshShell.Run "http://127.0.0.1:3910", 1, False
