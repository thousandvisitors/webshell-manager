' run_hidden.vbs - 隐藏窗口启动反向连接服务端
' 双击此文件即可在后台静默运行 reverse_client.exe
' 不会弹出任何CMD窗口
' 如需停止，请在任务管理器中结束 reverse_client.exe 进程

Set WshShell = CreateObject("WScript.Shell")
Set FSO = CreateObject("Scripting.FileSystemObject")
strDir = FSO.GetParentFolderName(WScript.ScriptFullName)
WshShell.Run """" & strDir & "\reverse_client.exe""", 0, False
