Set fso = CreateObject("Scripting.FileSystemObject")
Set shell = CreateObject("WScript.Shell")
helperDir = fso.GetParentFolderName(WScript.ScriptFullName)
rootDir = fso.GetParentFolderName(helperDir)
scriptPath = helperDir & "\translator_helper.py"
pythonw = rootDir & "\.venv\Scripts\pythonw.exe"
If fso.FileExists(pythonw) Then
    command = """" & pythonw & """ """ & scriptPath & """"
Else
    command = "pyw.exe -3 """ & scriptPath & """"
End If
shell.Run command, 0, False
