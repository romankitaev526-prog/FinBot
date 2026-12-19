from database.db import get_connection

connection = get_connection()

rows = connection.execute(
    "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name"
).fetchall()

print("Таблицы базы данных:")
for row in rows:
    print("-", row["name"])

connection.close()
