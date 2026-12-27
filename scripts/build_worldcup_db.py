"""Baixa o Fjelstul World Cup Database (CSV público) e monta data/worldcup.db (SQLite).

Dados: (c) 2023 Joshua C. Fjelstul, Ph.D. - CC-BY-SA 4.0
Fonte: https://github.com/jfjelstul/worldcup
Modificação feita aqui: apenas carga dos CSVs originais em um banco SQLite.
"""
import sqlite3
from pathlib import Path

import pandas as pd

BASE = "https://raw.githubusercontent.com/jfjelstul/worldcup/master/data-csv"
TABLES = ["tournaments", "teams", "matches", "goals", "players", "stadiums", "tournament_standings"]
OUT = Path(__file__).resolve().parent.parent / "data" / "worldcup.db"


def main() -> None:
    OUT.parent.mkdir(exist_ok=True)
    if OUT.exists():
        OUT.unlink()
    with sqlite3.connect(OUT) as conn:
        for name in TABLES:
            df = pd.read_csv(f"{BASE}/{name}.csv")
            df.to_sql(name, conn, index=False)
            print(f"{name}: {len(df)} linhas")
    print(f"\nBanco criado em {OUT}")


if __name__ == "__main__":
    main()
