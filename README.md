# Monte Carlo equity simulator

Оценивает шанс пройти челлендж проп-фирмы по статистике стратегии.

## Запуск

Нужен Python 3.9+.

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn app:app --reload
```

Откройте http://127.0.0.1:8000.

### Через Live Server

Оставьте uvicorn запущенным на порту 8000 (он считает симуляцию) и откройте `app_interface/index.html` через Live Server (порт 5500). Без uvicorn страница откроется, но расчёт работать не будет.

## Тесты

```bash
python -m pytest
```

## Пока не реализовано

Импорт сделок из CSV и модель bootstrap.
