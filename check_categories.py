from services.receipt_parser import parse_receipt

files = [
    "data/receipts/IMG_20261213_150059.jpg",
    "data/receipts/618956921_14f175d2129b41b5901a78721a479623.jpg",
]

for file in files:
    result = parse_receipt(file)
    print(f"\n{file}")
    for item in result["items"]:
        print(f'{item["name"]} | {item["amount"]} | {item.get("category", "НЕТ КАТЕГОРИИ")}')
