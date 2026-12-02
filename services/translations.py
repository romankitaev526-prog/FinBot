
TRANSLATIONS = {
    "ru": {
        "start": "Привет! Я FinBot — твой финансовый помощник 💰",
        "balance_title": "📊 Финансовая сводка",
        "income": "Общий доход",
        "expense": "Общий расход",
        "current_balance": "Текущий баланс",
        "history_title": "📋 Последние операции:",
        "empty_history": "Операций пока нет.",
        "category": "Категория",
        "add_success": "Операция добавлена!",
        "operation_id": "ID",
        "amount": "Сумма",
        "invalid_format": (
            "Формат:\n/add income 1500 Премия\n"
            "Или:\n/add expense 500 Продукты"
        ),
        "invalid_type": "Тип операции: income или expense.",
        "invalid_amount": "Некорректная сумма.",
        "positive_amount": "Укажи положительную сумму с точностью до копеек.",
        "language_prompt": "Выбери язык:",
        "language_changed": "Язык изменён на русский 🇷🇺",
    },
    "en": {
        "start": "Hello! I'm FinBot — your personal finance assistant 💰",
        "balance_title": "📊 Financial summary",
        "income": "Total income",
        "expense": "Total expenses",
        "current_balance": "Current balance",
        "history_title": "📋 Recent transactions:",
        "empty_history": "No transactions yet.",
        "category": "Category",
        "add_success": "Transaction added!",
        "operation_id": "ID",
        "amount": "Amount",
        "invalid_format": (
            "Format:\n/add income 1500 Salary\n"
            "Or:\n/add expense 500 Groceries"
        ),
        "invalid_type": "Transaction type: income or expense.",
        "invalid_amount": "Invalid amount.",
        "positive_amount": "Enter a positive amount with up to two decimal places.",
        "language_prompt": "Choose your language:",
        "language_changed": "Language changed to English 🇬🇧",
    },
}


CATEGORY_TRANSLATIONS = {
    "ru": {
        "Продукты": "Продукты",
        "Groceries": "Продукты",
        "Премия": "Премия",
        "Bonus": "Премия",
        "Зарплата": "Зарплата",
        "Salary": "Зарплата",
        "Транспорт": "Транспорт",
         "Transport": "Транспорт",
        "Entertainment": "Развлечения",
        "Развлечения": "Развлечения",
    },
    "en": {
        "Продукты": "Groceries",
        "Groceries": "Groceries",
        "Премия": "Bonus",
        "Bonus": "Bonus",
        "Зарплата": "Salary",
        "Salary": "Salary",
        "Транспорт": "Transport",
        "Transport": "Transport",
        "Entertainment": "Entertainment",
        "Развлечения": "Entertainment",
    },
}


def get_text(language, key):
    translations = TRANSLATIONS.get(language, TRANSLATIONS["ru"])
    return translations.get(key, key)


def get_category_text(language, category):
    translations = CATEGORY_TRANSLATIONS.get(
        language,
        CATEGORY_TRANSLATIONS["ru"]
    )
    return translations.get(category, category)
