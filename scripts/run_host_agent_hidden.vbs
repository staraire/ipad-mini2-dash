Option Explicit

Dim shell, fso, repo, agent, python
Set shell = CreateObject("WScript.Shell")
Set fso = CreateObject("Scripting.FileSystemObject")
repo = fso.GetParentFolderName(fso.GetParentFolderName(WScript.ScriptFullName))
agent = fso.BuildPath(repo, "scripts\ipad_host_agent.py")

python = FindPython("pythonw.exe")
If python = "" Then python = FindPython("python.exe")
If python = "" Or Not fso.FileExists(agent) Then WScript.Quit 1

On Error Resume Next
shell.CurrentDirectory = repo
shell.Run Quote(python) & " " & Quote(agent) & " --daemon --interval 120 --quiet", 0, False
If Err.Number <> 0 Then WScript.Quit 1

Function FindPython(exe)
    Dim folder, root, subfolder, candidate
    FindPython = ""
    For Each folder In Split(shell.ExpandEnvironmentStrings("%PATH%"), ";")
        folder = Trim(Replace(folder, Chr(34), ""))
        candidate = FindInFolder(folder, exe)
        If candidate <> "" Then
            FindPython = candidate
            Exit Function
        End If
    Next

    For Each root In Array("%LOCALAPPDATA%\Programs\Python", "%ProgramFiles%", "%ProgramFiles(x86)%")
        root = shell.ExpandEnvironmentStrings(root)
        If fso.FolderExists(root) Then
            For Each subfolder In fso.GetFolder(root).SubFolders
                If LCase(Left(subfolder.Name, 6)) = "python" Then
                    candidate = FindInFolder(subfolder.Path, exe)
                    If candidate <> "" Then
                        FindPython = candidate
                        Exit Function
                    End If
                End If
            Next
        End If
    Next
End Function

Function FindInFolder(folder, exe)
    Dim candidate
    FindInFolder = ""
    If folder = "" Then Exit Function
    candidate = fso.BuildPath(folder, exe)
    On Error Resume Next
    If fso.FileExists(candidate) Then
        ' Ignore zero-byte Windows Store aliases.
        If fso.GetFile(candidate).Size > 0 Then FindInFolder = candidate
    End If
End Function

Function Quote(value)
    Quote = Chr(34) & value & Chr(34)
End Function
