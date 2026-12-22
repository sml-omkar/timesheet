import os
from database.runtime import start_pglite
from django.core.wsgi import get_wsgi_application

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "timesheet_site.settings")
start_pglite()
application = get_wsgi_application()
