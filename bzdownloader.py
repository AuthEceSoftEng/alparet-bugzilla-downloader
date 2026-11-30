import os
import sys
import traceback
from datetime import datetime, timezone
from logger.downloadlogger import Logger
from datamanager.dbmanager import DBManager
from datamanager.mongomanager import MongoDBManager
from downloader.bugzilladownloader import BugzillaDownloader
from helpers import get_number_of, print_usage, read_file_in_lines, extract_users
from config import BugzillaAPI, BugzillaCredentials, BugzillaAPIKey, BugzillaWaitTimeInSeconds, \
	update_existing_projects, verbose, use_database

# Initialize all required objects
db = MongoDBManager() if use_database == 'mongo' else DBManager()
lg = Logger(verbose)
bd = BugzillaDownloader(BugzillaAPI, BugzillaCredentials, BugzillaAPIKey, wait_time_in_seconds=BugzillaWaitTimeInSeconds)

BUG_API = BugzillaAPI + "bug"
BUGS_PER_BATCH = 25 # the number of bugs whose comments and history are retrieved together in a single request

def chunks(iterable, size):
	"""
	Splits an iterable (e.g. a generator) into lists of at most the given size.

	:param iterable: the iterable to be split.
	:param size: the maximum size of each list.
	:returns: a generator of lists.
	"""
	chunk = []
	for item in iterable:
		chunk.append(item)
		if len(chunk) == size:
			yield chunk
			chunk = []
	if chunk:
		yield chunk

def download_comments_and_history(bug_ids):
	"""
	Downloads the comments and the history of the given bugs. The Bugzilla API can return these for several
	bugs in a single request (the first bug is given in the path and the rest in the ids parameter), which is
	much faster than retrieving them with two requests per bug. If a request fails, then the bugs are split in
	two halves that are retrieved separately, down to single bugs, so that no data are ever skipped silently.

	:param bug_ids: the ids of the bugs (a non-empty list).
	:returns: a tuple of two dicts, with the comments and the history of each bug, having the bug id as key.
	"""
	params = {"ids": bug_ids[1:]} if len(bug_ids) > 1 else None
	comments_response = bd.download_object(BUG_API + "/" + str(bug_ids[0]) + "/comment", params)
	history_response = bd.download_object(BUG_API + "/" + str(bug_ids[0]) + "/history", params)
	if comments_response is not None and history_response is not None:
		comments = {int(bug_id): data["comments"] for bug_id, data in comments_response["bugs"].items()}
		history = {entry["id"]: entry["history"] for entry in history_response["bugs"]}
		if all(bug_id in comments and bug_id in history for bug_id in bug_ids):
			return comments, history
	if len(bug_ids) == 1:
		raise RuntimeError("Could not download the comments and the history of bug " + str(bug_ids[0]))
	middle = len(bug_ids) // 2
	comments, history = download_comments_and_history(bug_ids[:middle])
	more_comments, more_history = download_comments_and_history(bug_ids[middle:])
	comments.update(more_comments)
	history.update(more_history)
	return comments, history

def download_project(project_name):
	"""
	Downloads all the data of a project (Bugzilla product) given its name.

	:param project_name: the name of the product of which the data are downloaded.
	"""
	product_api_address = BugzillaAPI + "product"
	bug_api_address = BugzillaAPI + "bug"

	lg.log_action("Downloading project " + project_name)
	project_update = db.project_exists(project_name)
	if project_update:
		if update_existing_projects:
			lg.log_action("Project already exists! Updating...")
		else:
			lg.log_action("Project already exists! Skipping...")
			return

	db.initialize_write_to_disk(project_name)

	project = db.read_project_from_disk(project_name)
	if project_update:
		last_crawled = project.last_crawled()
		last_crawl_complete = project.last_crawl_complete()
		print("Project last crawled: " + (str(last_crawled) if last_crawled else "never") + " (crawl " + ("successful" if last_crawl_complete else "unsuccesful") + ")")
		print("Project last updated: " + (str(project.last_updated()) if project.last_updated() else "never"))

	crawldatetime = datetime.now(timezone.utc).replace(microsecond=0)
	try:
		product_info = bd.download_object(product_api_address, {"names": project_name})["products"][0]
		project.add_info(product_info)
		# Mark the crawl as incomplete right away, so that a process that is killed (and thus never reaches
		# the finally block below) cannot leave a stale "complete" flag from a previous crawl behind.
		project["info"]["lastcrawlcomplete"] = False
		db.write_project_info_to_disk(project_name, project["info"])

		bug_params = {"product": project_name}
		if project_update and last_crawl_complete and last_crawled:
			bug_params["last_change_time"] = last_crawled.strftime("%Y-%m-%dT%H:%M:%SZ")

		number_of_bugs = get_number_of(bd, bug_api_address, bug_params)

		lg.start_action("Retrieving " + str(number_of_bugs) + " bugs, including their events and comments...", number_of_bugs)
		for batch in chunks(bd.download_paginated_object(bug_api_address, bug_params), BUGS_PER_BATCH):
			# Retrieve the comments and the history of all the bugs of the batch with only two requests
			batch_comments, batch_history = download_comments_and_history([bug["id"] for bug in batch])
			for bug in batch:
				# Extract embedded users (creator_detail, assigned_to_detail, qa_contact_detail, cc_detail)
				for user in extract_users(bug):
					if not project.user_exists(user):
						project.add_user(user)
						db.write_project_user_to_disk(project_name, user)

				# Comments
				for comment in batch_comments[bug["id"]]:
					if not project.comment_exists(comment):
						project.add_comment(comment)
						db.write_project_comment_to_disk(project_name, comment)

				# History (events). Bugzilla history entries have no unique id of their own, so
				# one is synthesized here from the bug id and the entry's position (history is append-only
				# and always returned in full/chronological order, so this is a stable identifier).
				for index, event in enumerate(batch_history[bug["id"]]):
					event["id"] = str(bug["id"]) + "_" + str(index)
					event["bug_id"] = bug["id"]
					if not project.event_exists(event):
						project.add_event(event)
						db.write_project_event_to_disk(project_name, event)

				project.add_bug(bug)
				db.write_project_bug_to_disk(project_name, bug)
				lg.step_action()
		lg.end_action()
		lastcrawlcomplete = True
	except Exception:
		# Catch any exception and print it before exiting
		lastcrawlcomplete = False
		sys.exit(traceback.format_exc())
	finally:
		# This line of code is always executed even if an exception occurs
		db.finalize_write_to_disk(project_name, project, crawldatetime, lastcrawlcomplete)

if __name__ == "__main__":
	if ((not sys.argv) or len(sys.argv) <= 1):
		print_usage()
	elif(os.path.exists(sys.argv[1])):
		projects = read_file_in_lines(sys.argv[1])
		for project in projects:
			download_project(project)
	elif(len(sys.argv[1]) > 0):
		download_project(sys.argv[1])
	else:
		print_usage()
