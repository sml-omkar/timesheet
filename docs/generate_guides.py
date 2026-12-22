"""Build the deployment PDFs. Requires reportlab. Run from any directory."""
from pathlib import Path
from xml.sax.saxutils import escape
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.utils import simpleSplit
from reportlab.pdfgen import canvas
from reportlab.platypus import Paragraph

OUT = Path(__file__).resolve().parent
W, H = A4
INK = colors.HexColor("#24303F")
MUTED = colors.HexColor("#526173")
RED = colors.HexColor("#AC263E")
LINE = colors.HexColor("#DCE2E9")
PALE = colors.HexColor("#F2F5F8")

def p(title, text): return ("p", title, text)
def code(text): return ("code", text)
def note(text): return ("note", text)
def refs(items): return ("refs", items)

COMMON = [
    p("What is running", "Django serves the application through Waitress. A Node.js child process runs PGlite and its local PostgreSQL-compatible socket. The app starts that child automatically. Keep one Waitress process and one request thread for this example."),
    p("Before going live", "Use a test host first. PGlite has a single database connection internally and differs from a PostgreSQL server under concurrent workloads. Test simultaneous submissions, exports and recovery with your expected team size. This guide assumes one application host and one local data directory."),
    p("Plan the cutover", "Choose the public hostname, application release, service account, data location and maintenance window. Ask your operations team to provide the production environment values and an approved HTTPS entry point that forwards the original host to the local app. Confirm the app receives the expected public origin before accepting users."),
    note("Examples use timesheet.example.com and port 8000. Replace the hostname and paths with your own values. The application timezone is Asia/Kolkata in timesheet_site/settings.py. Review it before deployment."),
]

def ubuntu():
    return [
      ("Deployment overview", "Ubuntu Server 24.04 LTS | Single host", COMMON + [
        p("Guide map", "2  Prepare the host and release  |  3  Initialize the application  |  4  Run the service  |  5  Transfer and back up data  |  6  Update and troubleshoot")
      ]),
      ("Prepare the host", "01 / Install prerequisites and copy the release", [
        p("1. Install runtimes", "Install Python 3.12, its venv support, and a supported Node.js LTS release with npm. Node.js 24 is an example. Use your organization's approved package source for Node.js, then verify both commands are available to the service account."),
        code("sudo apt-get update\nsudo apt-get install python3 python3-venv\npython3 --version\nnode --version\nnpm --version"),
        p("2. Create application directories", "Create a dedicated service account and directories. The account needs to read the release and write the PGlite state directory. The example also lets it install dependencies in the release directory."),
        code("sudo adduser --system --group --home /opt/timesheet timesheet\nsudo install -d -o timesheet -g timesheet /opt/timesheet /var/lib/timesheet"),
        p("3. Copy the release", "Transfer the project to a staging directory on the server using your normal release process. Include manage.py, timesheet_site/, tracker/, database/, deploy/, requirements.txt, package.json, package-lock.json and application assets. Do not copy a local virtual environment, node_modules, staticfiles or an active .pglite directory."),
        code("sudo cp -a /path/to/staged-release/. /opt/timesheet/\nsudo chown -R timesheet:timesheet /opt/timesheet"),
        note("For a new installation, keep the production state separate from the release. For an existing local database, use the logical transfer on page 5.")
      ]),
      ("Initialize the application", "02 / Set the environment and prepare Django", [
        p("1. Provide application settings", "Have the deployment operator create /etc/timesheet.env with the values below. Supply DJANGO_SECRET_KEY through your approved environment management process. The service account needs the settings during management commands. Use shell-compatible quoting if sourcing the file."),
        code("DJANGO_DEBUG=0\nDJANGO_ALLOWED_HOSTS=timesheet.example.com,localhost,127.0.0.1\nPGLITE_STATE_DIR=/var/lib/timesheet\n# DJANGO_SECRET_KEY is supplied by the deployment operator"),
        p("2. Install dependencies", "Open a shell as the application account. Run the commands from the release directory. If Node.js is installed outside the normal PATH, make it available to this account and the service."),
        code("sudo -u timesheet -H bash\ncd /opt/timesheet\npython3 -m venv .venv\n.venv/bin/python -m pip install -r requirements.txt\nnpm ci"),
        p("3. Prepare the database and static files", "Load the same application settings used by the service. Run migrations before starting the service. collectstatic prepares files for WhiteNoise."),
        code("set -a\nsource /etc/timesheet.env\nset +a\n.venv/bin/python manage.py migrate --noinput\n.venv/bin/python manage.py collectstatic --noinput\n.venv/bin/python manage.py check"),
        p("4. Create the first administrator", "For a fresh database only, run createsuperuser. If transferring existing accounts, follow page 5 instead. Exit the service-account shell after setup."),
        code(".venv/bin/python manage.py createsuperuser\nexit")
      ]),
      ("Run the service", "03 / Start and verify the application", [
        p("1. Install the example service", "Review deploy/timesheet.service for your paths and account. It starts one Waitress process on the local loopback address. The launcher sets the public URL scheme to HTTPS, assuming the approved entry point terminates HTTPS. The service needs the same environment and Node.js runtime used during initialization."),
        code("sudo cp /opt/timesheet/deploy/timesheet.service /etc/systemd/system/\nsudo systemctl daemon-reload\nsudo systemctl enable --now timesheet\nsudo systemctl status timesheet --no-pager"),
        p("2. Check the local endpoint", "A redirect to the login page is normal. Check the service log if startup fails. The PGlite log is in /var/lib/timesheet/server.log."),
        code("curl -I http://127.0.0.1:8000/login/\nsudo journalctl -u timesheet -n 80 --no-pager"),
        p("3. Connect the public endpoint", "Have your operations team route the approved public hostname to 127.0.0.1:8000, preserving the original host and public request origin. Verify the public login page, static styling and logo. Sign in, create a team member, save a draft and export a selected day."),
        note("Do not start additional application workers against the same PGlite data directory. Run migrations and offline backups with the application service stopped.")
      ]),
      ("Transfer and protect data", "04 / Migrate existing records and back up", [
        p("Transfer from a local installation", "Stop local app writes. From the local project environment, export the application records. This includes account password hashes and timesheet data. Transfer the file using your approved data-transfer process."),
        code("python manage.py dumpdata auth.group auth.user tracker \\\n  --natural-foreign --natural-primary --indent 2 \\\n  --output timesheet-data.json"),
        p("Import into a clean target", "On the server, complete migrate first. Do not create a superuser before loading the fixture. With the application service stopped and the production environment loaded, import the file. Compare user and timesheet counts and test reporting lines. Sessions are intentionally excluded."),
        code(".venv/bin/python manage.py loaddata timesheet-data.json\n.venv/bin/python manage.py check"),
        p("Offline backup", "Stop the service and ensure the PGlite process has exited before copying the complete state directory. If PGLITE_DATA_DIR is set separately, back up that directory too. Keep the matching release and dependency lockfile with the backup."),
        code("sudo systemctl stop timesheet\nsudo cp -a /var/lib/timesheet /path/to/backups/timesheet-YYYYMMDD\nsudo systemctl start timesheet"),
        note("For recovery, stop the service and restore the backup into a separate directory. Point PGLITE_STATE_DIR to that directory, confirm ownership and start the matching release. Test the restore before changing the live service.")
      ]),
      ("Operate and troubleshoot", "05 / Update safely and verify recovery", [
        p("Release an update", "Announce a maintenance window. Stop the service, take an offline backup, and stage the new release. Retain the previous release. Install Python and npm dependencies, run migrate and collectstatic with the production environment, then start the service. Check login, editing and Excel export."),
        p("If startup fails", "Inspect journalctl and /var/lib/timesheet/server.log. Check that Node.js is on the service PATH, the state directory is writable, and the configured port is available. Confirm the environment file and release paths match the service."),
        code("sudo systemctl status timesheet --no-pager\nsudo journalctl -u timesheet -n 100 --no-pager"),
        p("If the page loads without styling", "Run collectstatic with the production environment and restart the service. Check the browser's public hostname and that the ingress forwards /static/ paths to the app."),
        p("Rollback", "Stop the service. If migrations changed the database, restore the pre-update state into a separate directory and use the matching previous release. Do not run an older release against an incompatible migrated database. Verify the restored instance before reopening access."),
        refs([("Django static files", "https://docs.djangoproject.com/en/5.2/howto/static-files/deployment/"), ("Waitress documentation", "https://docs.pylonsproject.org/projects/waitress/en/stable/"), ("PGlite Socket", "https://pglite.dev/docs/pglite-socket"), ("Ubuntu Server documentation", "https://ubuntu.com/server/docs/")])
      ])
    ]

def windows():
    return [
      ("Deployment overview", "Windows Server 2022 | Single host", COMMON + [
        p("Guide map", "2  Prepare the host and release  |  3  Initialize the application  |  4  Start at boot  |  5  Transfer and back up data  |  6  Update and troubleshoot")
      ]),
      ("Prepare the host", "01 / Install prerequisites and copy the release", [
        p("1. Install runtimes", "Install 64-bit Python 3.12 with the Python launcher and a supported Node.js LTS release with npm, such as Node.js 24. Use the approved installers for your organization. Open a new PowerShell session after installation."),
        code("py -3.12 --version\nnode --version\nnpm.cmd --version"),
        p("2. Create application directories", "Use C:\\Timesheet for the release and C:\\TimesheetData for persistent PGlite state. Arrange for the task account to read the application and write the data directory. Use a dedicated account managed by your organization."),
        code("New-Item -ItemType Directory -Force C:\\Timesheet, C:\\TimesheetData"),
        p("3. Copy the release", "Transfer manage.py, timesheet_site/, tracker/, database/, deploy/, requirements.txt, package.json, package-lock.json and application assets to C:\\Timesheet. Do not copy a local virtual environment, node_modules, staticfiles or an active .pglite directory."),
        code("Set-Location C:\\Timesheet\nGet-ChildItem"),
        note("The included deploy/start-windows.cmd uses these example paths and hostname. Edit them to match your host before starting the scheduled task.")
      ]),
      ("Initialize the application", "02 / Set the environment and prepare Django", [
        p("1. Provide application settings", "Have the deployment operator supply DJANGO_SECRET_KEY to both the setup session and the scheduled task through the organization's environment management process. The startup script sets the other values shown below. Ensure Node.js is on the task account's PATH."),
        code("$env:DJANGO_DEBUG = '0'\n$env:DJANGO_ALLOWED_HOSTS = 'timesheet.example.com,localhost,127.0.0.1'\n$env:PGLITE_STATE_DIR = 'C:\\TimesheetData'"),
        p("2. Install dependencies", "Run from the release directory in PowerShell. Use the same Python version and release on every deployment."),
        code("Set-Location C:\\Timesheet\npy -3.12 -m venv .venv\n& .\\.venv\\Scripts\\python.exe -m pip install -r requirements.txt\nnpm.cmd ci"),
        p("3. Prepare the database and static files", "Run migrations and collect static files with the production environment loaded. PGlite starts automatically for each command and closes when the command exits."),
        code("& .\\.venv\\Scripts\\python.exe manage.py migrate --noinput\n& .\\.venv\\Scripts\\python.exe manage.py collectstatic --noinput\n& .\\.venv\\Scripts\\python.exe manage.py check"),
        p("4. Create the first administrator", "For a fresh database only, run the command below. For existing accounts, follow page 5 instead."),
        code("& .\\.venv\\Scripts\\python.exe manage.py createsuperuser")
      ]),
      ("Start at boot", "03 / Configure the scheduled task and verify", [
        p("1. Review the launcher", "Open deploy\\start-windows.cmd. Update the hostname and paths if needed. The script starts one Waitress process with one request thread and sets the public URL scheme to HTTPS. It expects DJANGO_SECRET_KEY in the task's environment. Confirm the deployment process supplies it to the task account."),
        p("2. Register a startup task", "Open Task Scheduler and choose Create Task. Name it Timesheet. Select the dedicated task account and run whether the user is logged on or not. Add an At startup trigger. Add a Start a program action with the values below."),
        code("Program:    C:\\Windows\\System32\\cmd.exe\nArguments:  /c C:\\Timesheet\\deploy\\start-windows.cmd\nStart in:   C:\\Timesheet"),
        p("3. Set task behavior", "In Settings, enable restart on failure with a delay and ensure the task can run indefinitely. Avoid starting a second instance if one is already running. Save the task and use Run to start it. Check Last Run Result and Task History if it fails."),
        p("4. Verify the endpoint", "From the server, open the local login page. Have operations route the approved public hostname to 127.0.0.1:8000, preserving the original host and public request origin. Verify login, styling, logo, draft saving and Excel export through the public URL."),
        code("Invoke-WebRequest -Uri http://127.0.0.1:8000/login/ -UseBasicParsing"),
        note("PGlite logs are in C:\\TimesheetData\\server.log. Do not start multiple app instances against the same data directory.")
      ]),
      ("Transfer and back up data", "04 / Migrate existing records and back up", [
        p("Transfer from a local installation", "Stop local app writes. From the local project environment, export the application records. This includes account password hashes and timesheet data. Transfer the file using your approved data-transfer process."),
        code("python manage.py dumpdata auth.group auth.user tracker `\n  --natural-foreign --natural-primary --indent 2 `\n  --output timesheet-data.json"),
        p("Import into a clean target", "Complete migrate on the server first. Do not create a superuser before loading the fixture. With the scheduled task stopped and the production environment loaded, import the file. Compare user and timesheet counts and test reporting lines. Sessions are excluded."),
        code("& .\\.venv\\Scripts\\python.exe manage.py loaddata timesheet-data.json\n& .\\.venv\\Scripts\\python.exe manage.py check"),
        p("Offline backup", "End the scheduled task and confirm its PGlite child has exited before copying the entire state directory. If PGLITE_DATA_DIR is set separately, copy it too. Choose a new backup destination and retain the matching release and lockfile."),
        code("Copy-Item C:\\TimesheetData C:\\Backups\\Timesheet-YYYYMMDD -Recurse"),
        note("For recovery, stop the task and restore to a separate directory. Update PGLITE_STATE_DIR in the launcher to that directory. Start the matching release and verify records before reopening access.")
      ]),
      ("Operate and troubleshoot", "05 / Update safely and verify recovery", [
        p("Release an update", "Announce a maintenance window. End the task and confirm PGlite has exited. Take an offline backup and retain the previous release. Stage the new release, install Python and npm dependencies, then run migrate and collectstatic with the production environment. Start the task and verify login, editing and export."),
        p("If startup fails", "Check Task Scheduler history and C:\\TimesheetData\\server.log. Confirm the task account receives the application environment, can find node.exe, can write to the state directory and can use the configured port. Run the launcher in an equivalent operator session to see its output."),
        p("If the page loads without styling", "Run collectstatic with the production environment and restart the task. Confirm the public entry point forwards /static/ requests to the app."),
        p("Rollback", "End the task. If migrations changed the database, restore the pre-update state into a separate directory and use the matching previous release. Verify the restored instance before reopening access."),
        refs([("Python on Windows", "https://docs.python.org/3/using/windows.html"), ("Waitress documentation", "https://docs.pylonsproject.org/projects/waitress/en/stable/"), ("PGlite Socket", "https://pglite.dev/docs/pglite-socket"), ("Django static files", "https://docs.djangoproject.com/en/5.2/howto/static-files/deployment/")])
      ])
    ]

STYLE = ParagraphStyle("body", fontName="Helvetica", fontSize=10.3, leading=15, textColor=INK)
def draw_para(c, text, x, y, width, style):
    para = Paragraph(escape(text), style)
    _, h = para.wrap(width, H)
    para.drawOn(c, x, y-h)
    return y-h

def build(pages, filename, platform):
    c = canvas.Canvas(str(OUT / filename), pagesize=A4)
    c.setTitle("Timesheet | " + platform + " Production Deployment")
    c.setAuthor("Timesheet")
    for n, (title, subtitle, blocks) in enumerate(pages, 1):
        c.setFillColor(INK); c.rect(0, H-42, W, 42, fill=1, stroke=0)
        c.setFillColor(colors.white); c.setFont("Helvetica-Bold", 11)
        c.drawString(40, H-26, "TIMESHEET")
        c.setFont("Helvetica", 9); c.drawRightString(W-40, H-26, "DEPLOYMENT GUIDE / " + platform.upper())
        c.setFillColor(RED); c.rect(40, H-65, 23, 3, fill=1, stroke=0)
        c.setFillColor(INK); c.setFont("Helvetica-Bold", 25); c.drawString(40, H-96, title)
        c.setFillColor(MUTED); c.setFont("Helvetica", 11); c.drawString(40, H-115, subtitle)
        y = H-139
        for block in blocks:
            kind = block[0]
            if kind == "p":
                c.setFillColor(INK); c.setFont("Helvetica-Bold", 12)
                c.drawString(40, y-11, block[1]); y -= 18
                y = draw_para(c, block[2], 40, y, W-80, STYLE) - 14
            elif kind == "code":
                lines = block[1].splitlines()
                size = 8.3
                maxw = W-104
                for line in lines:
                    if c.stringWidth(line, "Courier", size) > maxw:
                        raise ValueError(f"Code line too wide on {platform} page {n}: {line}")
                h = 16 + 12*len(lines)
                c.setFillColor(PALE); c.roundRect(40, y-h, W-80, h, 5, fill=1, stroke=0)
                c.setFillColor(INK); c.setFont("Courier", size)
                for i, line in enumerate(lines): c.drawString(51, y-13-i*12, line)
                y -= h+14
            elif kind == "note":
                ns = ParagraphStyle("note", parent=STYLE, fontSize=9.7, leading=14)
                para = Paragraph(escape(block[1]), ns)
                _, ph = para.wrap(W-106, H)
                c.setFillColor(colors.HexColor("#F9EFF1")); c.roundRect(40, y-ph-18, W-80, ph+18, 5, fill=1, stroke=0)
                c.setFillColor(RED); c.rect(40, y-ph-18, 3, ph+18, fill=1, stroke=0)
                para.drawOn(c, 51, y-ph-9); y -= ph+30
            else:
                c.setFillColor(INK); c.setFont("Helvetica-Bold", 11); c.drawString(40, y-10, "Further reading"); y -= 18
                for label, url in block[1]:
                    c.setFillColor(RED); c.setFont("Helvetica", 9)
                    c.drawString(40, y-9, label)
                    c.linkURL(url, (40, y-11, 40+c.stringWidth(label, "Helvetica", 9), y+1), relative=0)
                    y -= 13
        if y < 48: raise ValueError(f"Page overflow: {platform} {n} y={y}")
        c.setStrokeColor(LINE); c.line(40, 35, W-40, 35)
        c.setFillColor(MUTED); c.setFont("Helvetica", 8)
        c.drawString(40, 22, "Timesheet / Operations")
        c.drawRightString(W-40, 22, f"{n} / {len(pages)}")
        c.showPage()
    c.save()

if __name__ == "__main__":
    build(ubuntu(), "Ubuntu-Production-Deployment.pdf", "Ubuntu")
    build(windows(), "Windows-Server-Production-Deployment.pdf", "Windows Server")
