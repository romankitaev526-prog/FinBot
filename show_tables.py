import sqlite3

connection = sqlite3.connect("finbot.db")

rows = connection.execute(
    "SELECT name, sql FROM sqlite_master "
    "WHERE type = 'table' "
    "ORDER BY name"
).fetchall()

for name, sql in rows:
    print(f"\n{name}:")
    print(sql)

connection.close()
