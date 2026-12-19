with open('telegram_bot.py', 'r', encoding='utf-8') as f:
    content = f.read()

replacements = {
    'description="Запустить бота"': 'description="🚀 Запустить бота"',
    'description="Показать баланс"': 'description="💰 Показать баланс"',
    'description="История операций"': 'description="📜 История операций"',
    'description="Добавить операцию"': 'description="➕ Добавить операцию"',
    'description="Выбрать язык"': 'description="🌐 Выбрать язык"',
    'description="+ Добавить категорию"': 'description="🏷️ Добавить категорию"',
    'description="Добавить категорию"': 'description="🏷️ Добавить категорию"'
}

for old, new in replacements.items():
    content = content.replace(old, new)

with open('telegram_bot.py', 'w', encoding='utf-8') as f:
    f.write(content)

print('✅ Эмодзи добавлены ко всем командам')
