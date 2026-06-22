@echo off
chcp 65001 >nul
cd /d "%~dp0"

if not exist venv (
    echo 正在创建虚拟环境...
    python -m venv venv
)

call venv\Scripts\activate.bat
pip install -r requirements.txt

set DEFAULT_ADMIN_USERNAME=admin
set DEFAULT_ADMIN_PASSWORD=admin123
set SERVER_PORT=8080

echo =========================================
echo  医院信息科 IP 地址管理系统
echo  访问地址: http://localhost:%SERVER_PORT%
echo =========================================
python main.py

pause
