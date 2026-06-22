#!/bin/bash
cd "$(dirname "$0")"

if [ ! -d "venv" ]; then
    echo "正在创建虚拟环境..."
    python3 -m venv venv
fi

source venv/bin/activate
pip install -r requirements.txt

export DEFAULT_ADMIN_USERNAME=${DEFAULT_ADMIN_USERNAME:-admin}
export DEFAULT_ADMIN_PASSWORD=${DEFAULT_ADMIN_PASSWORD:-admin123}
export SERVER_PORT=${SERVER_PORT:-8080}

echo "========================================="
echo " 医院信息科 IP 地址管理系统"
echo " 访问地址: http://localhost:${SERVER_PORT}"
echo "========================================="
python main.py
