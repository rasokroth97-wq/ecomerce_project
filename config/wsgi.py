import os
from django.core.wsgi import get_wsgi_application
from django.core.management import call_command

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')

application = get_wsgi_application()

# បង្កើត Database និងទិន្នន័យដោយស្វ័យប្រវត្តិពេលបើកលើ Vercel
if os.environ.get('VERCEL') and not os.path.exists('/tmp/db.sqlite3'):
    call_command('migrate', interactive=False)
    call_command('seed_products')

app = application
