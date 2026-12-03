"""
Build completo do Export Intelligence Account Sales.

    python scripts/build.py           # planilha com dados de exemplo + tudo
    python scripts/build.py --vazio   # planilha de go-live (sem movimento)

Ordem: contrato -> Power Query -> dicionário -> planilha -> protótipo do painel.
Requer Python 3.10+ e openpyxl (pip install -r requirements.txt).
"""
import runpy
import sys
from pathlib import Path

AQUI = Path(__file__).parent
for etapa in ("build_powerquery.py", "build_docs.py", "build_workbook.py", "build_dashboard.py"):
    print(f"» {etapa}")
    runpy.run_path(str(AQUI / etapa), run_name="__main__")
