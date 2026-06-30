#!/usr/bin/env bash
set -e

cd "$(dirname "$0")"

python3 -m venv venv
source venv/bin/activate
pip install --upgrade pip
pip install -r requirements.txt

mkdir -p data ede_exports

echo
echo "Installation fertig."
echo "Start:"
echo "  source venv/bin/activate"
echo "  python app.py"
echo
