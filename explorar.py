from t2sql import db

conn = db.connect_readonly("data/worldcup.db")

print("1) TABELAS DO BANCO")
for t in db.list_tables(conn):
    print("  ", t)

print("\n2) COLUNAS DA TABELA tournaments")
info = db.describe_table(conn, "tournaments")
for col in info["columns"]:
    print("  ", col["name"], "-", col["type"])

print("\n3) UM SELECT DE VERDADE")
r = db.run_query(conn, """
    SELECT winner, COUNT(*) AS titulos
    FROM tournaments
    WHERE winner <> 'not applicable'
    GROUP BY winner
    ORDER BY titulos DESC
    LIMIT 5
""")
print("  colunas:", r["columns"])
for linha in r["rows"]:
    print("  ", linha)

print("\n4) TENTANDO APAGAR UMA TABELA (deve ser bloqueado)")
try:
    db.run_query(conn, "DROP TABLE teams")
except Exception as e:
    print("   BLOQUEADO:", e)