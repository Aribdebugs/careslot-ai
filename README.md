# CareSlot AI

A smart clinic appointment and booking platform with no-show prediction.
Practicum project, BCSE, IUBAT · host organization: Source Exper, Uttara, Dhaka.

> Work in progress — built step by step. See the commit history for progress.

## Run it locally

```bash
python -m venv .venv
.venv\Scripts\activate          # macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
copy .env.example .env          # macOS/Linux: cp .env.example .env
python manage.py migrate
python manage.py runserver
```

Author: [@Aribdebugs](https://github.com/Aribdebugs)
