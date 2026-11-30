"""Settings of the downloader, read from the environment and the .env file next to this file (see .env.example)."""
import os
from dotenv import load_dotenv

load_dotenv(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env"), interpolate=False)


def _str(name, default=""):
	return os.environ.get(name, default)


def _int(name, default):
	return int(os.environ.get(name, default))


def _bool(name, default):
	return os.environ.get(name, str(default)).strip().lower() in ("1", "true", "yes", "on")


def _list(name, default):
	return [x.strip() for x in os.environ.get(name, ",".join(default)).split(",") if x.strip()]


BugzillaAPI = _str('BUGZILLA_API', 'https://bz.apache.org/bugzilla/rest.cgi/')
BugzillaCredentials = (_str('BUGZILLA_USERNAME'), _str('BUGZILLA_PASSWORD'))
BugzillaAPIKey = _str('BUGZILLA_API_KEY')
BugzillaProxy = _str('BUGZILLA_PROXY', 'socks5h://127.0.0.1:1080')
BugzillaWaitTimeInSeconds = _int('BUGZILLA_WAIT_TIME_IN_SECONDS', 5)
update_existing_projects = _bool('UPDATE_EXISTING_PROJECTS', True)
verbose = _int('VERBOSE', 2)
always_write_to_disk = _bool('ALWAYS_WRITE_TO_DISK', True)
use_database = _str('USE_DATABASE', 'mongo')
dataFolderPath = _str('DATA_FOLDER_PATH', 'data')
database_host_and_port = _str('DATABASE_HOST_AND_PORT', 'mongodb://localhost:27017/')
database_name = _str('DATABASE_NAME', 'alparet-bugzilla')
num_bulk_operations = _int('NUM_BULK_OPERATIONS', 1000)
