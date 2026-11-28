@echo off
REM build_exe.bat - 一键打包 client 和 server 的 exe
REM 需要先安装 PyInstaller: pip install pyinstaller
REM
REM 注意：--onefile 的单文件包在部分 Windows 11 + Defender 环境下会被静默杀掉
REM       （双击没反应、目录里连日志都没有）。遇到这种情况把下面的
REM       --onefile 改成 --onedir，产物会变成一个文件夹，运行其中的 exe。

echo ========================================
echo  WebShell Manager - EXE Build Script
echo ========================================
echo.

echo [1/4] Cleaning old build files...
if exist "..\build_client" rmdir /s /q "..\build_client"
if exist "..\build_server" rmdir /s /q "..\build_server"
if exist "webshell_manager.exe" del /q "webshell_manager.exe"
echo Done.
echo.

echo [2/4] Building client (webshell_manager.exe)...
cd /d "%~dp0\client"
python -m PyInstaller --onefile --windowed --name webshell_manager --distpath "." --workpath "../build_client" --specpath "../build_client" --clean --noconfirm main.py
if not exist "webshell_manager.exe" (
    echo ERROR: Client build failed!
    pause
    exit /b 1
)
echo Client build OK.
echo.

echo [3/4] Building server (reverse_client.exe)...
cd /d "%~dp0\server"
python -m PyInstaller --onefile --windowed --name reverse_client --distpath "." --workpath "../build_server" --specpath "../build_server" --clean --noconfirm reverse_client.py
if not exist "reverse_client.exe" (
    echo ERROR: Server build failed!
    pause
    exit /b 1
)
echo Server build OK.
echo.

echo [4/4] Cleaning temp files...
cd /d "%~dp0"
rmdir /s /q "build_client" 2>nul
rmdir /s /q "build_server" 2>nul
del /q "client\*.spec" 2>nul
del /q "server\*.spec" 2>nul
echo Done.
echo.

echo ========================================
echo  Build complete!
echo  Client: client\webshell_manager.exe
echo  Server: server\reverse_client.exe
echo ========================================
pause
