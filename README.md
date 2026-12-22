# Timesheet

A Python and Django daily timesheet workspace with a persistent PGlite database. PGlite runs in a local Node.js process that Django connects to through its PostgreSQL backend.

## Run locally

Install Python 3.12 and a supported Node.js LTS release (for example, Node.js 24).

```sh
python3 -m venv .venv
source .venv/bin/activate
python3 -m pip install -r requirements.txt
npm ci
python3 manage.py migrate
python3 manage.py createsuperuser
python3 manage.py runserver
```

Open http://127.0.0.1:8000 and sign in with the superuser account. In **Team members**, select **Add user** to create accounts. Set each role, designation and reporting manager.

Django starts the local PGlite process automatically for management commands and the development server. Data is stored in `.pglite/data`. Set `PGLITE_DATA_DIR` to change the data directory and `PGLITE_PORT` to change the local socket server port. The default port is 55432. Startup logs are in `.pglite/server.log`.

The previous SQLite database is retained as `db.sqlite3`. Existing accounts and timesheets were imported into the local PGlite database during the conversion. A local export is retained in `.pglite/legacy-data.json`.

## Run with Docker Compose

Docker Engine with the Compose plugin is required. From the project directory:

```sh
cp .env.example .env
# Replace DJANGO_SECRET_KEY with a long random value, and edit the other
# settings if you need a different host port or public hostname/IP.
docker compose up --build -d
```

Open http://localhost:8000 (or the port in `APP_PORT`). Create the first administrator account with:

```sh
docker compose exec web python manage.py createsuperuser
```

The Compose file runs Waitress with one request thread and automatically applies migrations at startup. PGlite data and logs are stored in the `timesheet_data` named volume. `DJANGO_SECRET_KEY` is required; use a long random value and keep `.env` private. Set `DJANGO_ALLOWED_HOSTS` to the hostname or IP address users will access; the default only allows local access.

Run `docker compose logs -f web` to inspect startup, and `docker compose down` to stop the app. Stopping Compose does not delete the data volume. Keep one application replica: PGlite is a local, single-writer database and multiple containers must not share its data directory.

## Timesheets

- **Administrator** manages accounts, designations and reporting lines and can view all timesheets.
- **Manager** views direct reports’ submitted timesheets.
- **Team member** records daily activities and saves drafts or submits timesheets.

In **My timesheets**, choose **Edit** for a day to update cells and add or remove activity rows. Choose **New timesheet** to enter a new day in the same table format. Select days using the checkboxes and choose **Download Excel** to export them.

Assigning a team member as someone’s manager gives that person manager access. Each user has one timesheet per day. Breaks are excluded from logged hours.

## Optional demo data

Use a separate PGlite data directory for a local demonstration.

```sh
export PGLITE_STATE_DIR=/tmp/timesheet-demo
python3 manage.py migrate
python3 manage.py seed_demo --password 'ChooseYourDemoPassword'
python3 manage.py runserver
```

Sign in as `demo_admin`, `demo_manager` or `demo_priya` using the supplied password. Stop the server and unset `PGLITE_STATE_DIR` to return to the default database.

## Database notes

PGlite uses a single database connection internally. The socket adapter can multiplex connections, but its behavior and capacity differ from a PostgreSQL server. This setup is intended for local use. Plan database hosting, backups and application deployment for the team's expected usage before putting it into service.

The local development server is intended for development.

## Production deployment

See the guides in [docs](docs/) for Ubuntu and Windows Server. They cover installation, startup, data transfer, backups and operational checks. Example startup files are in [deploy](deploy/).

The supplied production examples use one Waitress process and one request thread with PGlite. Validate capacity and recovery against your team's workload before going live.
