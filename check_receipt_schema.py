from database.db import get_connection

connection = get_connection()

for table in ("receipts", "receipt_items"):
    print(f"\n=== {table} ===")
    rows = connection.execute(
        f"PRAGMA table_info({table})"
    ).fetchall()

    for row in rows:
        print(
            f"{row['name']} | "
            f"type={row['type']} | "
            f"notnull={row['notnull']} | "
            f"pk={row['pk']}"
        )

    print("Foreign keys:")
    for row in connection.execute(
        f"PRAGMA foreign_key_list({table})"
    ):
        print(dict(row))

connection.close()
