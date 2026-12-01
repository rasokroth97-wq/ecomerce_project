# Milestone 1 — Project Skeleton & Security Config

**Goal:** Initialize an isolated Python environment, create the `config` project and `store` app, configure `.env` secret management, and verify that the development server boots cleanly.

---

## 1. Initialize Workspace & Virtual Environment

Run these commands in your terminal to set up your project folder and install core dependencies:

```bash
mkdir django-ecommerce && cd django-ecommerce
python3 -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate

pip install django pillow django-environ
pip freeze > requirements.txt
```

---

## 2. Generate Project & Directory Layout

Create the Django project root (`config`), core app (`store`), and asset directories:

```bash
django-admin startproject config .
python manage.py startapp store
mkdir -p media/products templates/store static/css
```

Create empty placeholder files for `.env`, `.gitignore`, and `store/urls.py`:

```bash
touch .env .gitignore store/urls.py
```

---

## 3. Configure `.gitignore` & `.env`

### `.gitignore`
```gitignore
venv/
.venv/
__pycache__/
*.py[cod]
db.sqlite3
/media/
/staticfiles/
.env
.DS_Store
```

### `.env`
```env
SECRET_KEY=django-insecure-replace-with-50-char-random-string
DEBUG=True
ALLOWED_HOSTS=127.0.0.1,localhost
```

---

## 4. Update `config/settings.py`

Replace the top section and update `INSTALLED_APPS`, `TEMPLATES`, and media/session settings:

```python
import os
from pathlib import Path
import environ

BASE_DIR = Path(__file__).resolve().parent.parent

env = environ.Env(
    DEBUG=(bool, False),
    ALLOWED_HOSTS=(list, ['127.0.0.1', 'localhost']),
)
environ.Env.read_env(os.path.join(BASE_DIR, '.env'))

SECRET_KEY = env('SECRET_KEY')
DEBUG = env('DEBUG')
ALLOWED_HOSTS = env('ALLOWED_HOSTS')

INSTALLED_APPS = [
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    'store',
]

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [BASE_DIR / 'templates'],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.debug',
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
            ],
        },
    },
]

STATIC_URL = '/static/'
STATICFILES_DIRS = [BASE_DIR / 'static']

MEDIA_URL = '/media/'
MEDIA_ROOT = BASE_DIR / 'media'

CART_SESSION_ID = 'cart'
SESSION_COOKIE_AGE = 1209600  # 14 days
```

---

## 5. Wire Initial URL Routing

### `store/urls.py`
```python
from django.urls import path

app_name = 'store'

urlpatterns = []
```

### `config/urls.py`
```python
from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import path, include

urlpatterns = [
    path('admin/', admin.site.urls),
    path('', include('store.urls', namespace='store')),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
```

---

## 6. Verification Checklist

* [ ] Run `python manage.py migrate` without errors.
* [ ] Run `python manage.py runserver` and visit `http://127.0.0.1:8000/admin/`.
* [ ] Initialize Git (`git init && git add . && git commit -m "chore: milestone 1 project skeleton"`).