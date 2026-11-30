# alparet-bugzilla-downloader

Downloads bug tracking data from the [Apache Bugzilla server](https://bz.apache.org/bugzilla/rest.cgi/) into MongoDB
(database `alparet-bugzilla`). Part of the ALPARET dataset (see [alparet](../alparet)).

## Setup
- `pip install -r requirements.txt`
- Copy `.env.example` to `.env` and fill in your Bugzilla account and API key (generate the key in your Bugzilla account
  preferences). `.env` is not meant to be shared or committed.
- A running MongoDB instance (default `mongodb://localhost:27017/`, no authentication).

## Usage
```
python bzdownloader.py <product_name_or_file_with_product_names>
```
The argument is a Bugzilla product name (e.g. `POI`) or a text file with one product per line (e.g. `projects.txt`, as
produced by `download_project_list.py`; only the first `;`-separated column is used). If a product already exists, only the
bugs changed since the last successful crawl are re-fetched (Bugzilla's `last_change_time` filter). Run
`python create_indexes.py` once to create the MongoDB indexes.

`python download_project_list.py` writes `projects.txt` (`name;description;bugcount`, active and inactive products).
Bugzilla products have no separate key: the product name is the identifier.

## Settings (`.env`)
| Variable | Meaning |
|---|---|
| `BUGZILLA_API` | API URL (`https://bz.apache.org/bugzilla/rest.cgi/`) |
| `BUGZILLA_USERNAME`, `BUGZILLA_PASSWORD` | account, kept for reference (the API key is what authenticates) |
| `BUGZILLA_API_KEY` | API key |
| `BUGZILLA_PROXY` | optional proxy for all requests, e.g. `socks5h://127.0.0.1:1080` (empty = direct) |
| `BUGZILLA_WAIT_TIME_IN_SECONDS` | pause between requests; keep >= 5 and run only one instance, or the IP gets banned |
| `UPDATE_EXISTING_PROJECTS` | `false` skips existing products |
| `VERBOSE` | 0 none, 1 simple messages, 2 progress bars |
| `ALWAYS_WRITE_TO_DISK` | write while downloading (`true`) or after a product is fully downloaded (`false`) |
| `USE_DATABASE`, `DATA_FOLDER_PATH` | `mongo` (default) or `disk` (debugging only) and its folder |
| `DATABASE_HOST_AND_PORT`, `DATABASE_NAME`, `NUM_BULK_OPERATIONS` | MongoDB connection and bulk size |

## Blocked IPs
`bz.apache.org` bans IPs it judges to be scraping, even with valid credentials. When that happens, relay the requests
through an SSH SOCKS tunnel to a server you control and set `BUGZILLA_PROXY` accordingly.

## Data model
- `projects`: one document per product (metadata plus `lastcrawled` / `lastcrawlcomplete`)
- `bugs`, `comments`: the bugs and their comments
- `events`: bug history (field changes). History entries have no id of their own, so one is built from the bug id and
  the entry's position in the history list.
- `users`: profiles taken from the user objects embedded in bugs (`creator_detail`, `assigned_to_detail`,
  `qa_contact_detail`, `cc_detail`). Comments and history only reference users by email, so users that never appear as
  creator/assignee/QA contact/CC have no profile.

There is no `worklogs` collection (Bugzilla has no equivalent).

## Behaviour
- Comments and history are requested in batches of `BUGS_PER_BATCH` bugs (25, constant in `bzdownloader.py`). A failed
  batch is split in halves and retried down to single bugs; a bug that still fails raises an error (never skipped silently).
- Requests are retried with exponential backoff (honouring `Retry-After`); if the site is unreachable the downloader
  waits instead of reporting wrong credentials.
- `lastcrawlcomplete` is set to `false` when a product's crawl starts and to `true` only when it finishes, so an
  interrupted product is fully re-crawled on the next run.
