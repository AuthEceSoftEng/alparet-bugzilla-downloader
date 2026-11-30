import json

def extract_users(bugobject):
	"""
	Iterates over the fields of the given Bugzilla object (bug) and extracts the embedded user
	detail objects (e.g. creator_detail, assigned_to_detail, qa_contact_detail, or the cc_detail
	list). The embedded user dict(s) are replaced in-place by their numeric Bugzilla user id, and
	the found user objects are returned/yielded so that they can be stored separately (similarly
	to how alparet-jira-downloader extracts embedded user objects from Jira issues).

	Note: unlike Jira, Bugzilla's REST API only embeds full user detail on the bug object itself
	(creator/assigned_to/qa_contact/cc) - comments and history entries only include the user's
	plain email string (as "creator"/"who"), with no embedded detail, so those are left as-is.

	:param bugobject: the Bugzilla bug object from where the users are extracted.
	:returns: the found user objects.
	"""
	for key in list(bugobject.keys()):
		value = bugobject[key]
		if isinstance(value, dict) and "id" in value and "email" in value and "real_name" in value:
			user = value
			bugobject[key] = user["id"]
			yield user
		elif isinstance(value, list):
			replaced = False
			new_list = []
			for item in value:
				if isinstance(item, dict) and "id" in item and "email" in item and "real_name" in item:
					yield item
					new_list.append(item["id"])
					replaced = True
				else:
					new_list.append(item)
			if replaced:
				bugobject[key] = new_list

def get_size_of_json_object_in_KB(json_obj):
	"""
	Returns the size of a json object in KB. This is used to check that the relevant record can
	be stored to databases having a document size limitation.

	:param json_obj: the json object of which the size is measured.
	:returns: the size of the given json object in KB.
	"""
	return len(json.dumps(json_obj, indent = 4, default=str).encode("utf-8")) / 1024

def get_number_of(bdownloader, bug_api_address, parameters = None):
	"""
	Returns the number of bugs matching the given search parameters. Bugzilla's REST API does not
	return a total result count for searches, so this counts by paginating through all matching
	bugs, requesting only the "id" field to keep each page's payload minimal.

	:param bdownloader: an instance of BugzillaDownloader.
	:param bug_api_address: the address of the Bugzilla bug-search endpoint.
	:param parameters: the search parameters (e.g. {"product": "POI"}).
	:returns: the number of matching bugs as an absolute number.
	"""
	params = dict(parameters) if parameters else {}
	params["include_fields"] = "id"
	count = 0
	for _ in bdownloader.download_paginated_object(bug_api_address, params, limit = 200):
		count += 1
	return count

def read_file_in_lines(filename):
	"""
	Reads a file into lines. If the file is comma-separated with ';' then the first column is read.

	:param filename: the filename of the file to be read.
	:returns: a list with the lines of the file.
	"""
	with open(filename, encoding = "utf-8") as infile:
		lines = infile.readlines()
	return [line.strip().split(';')[0] for line in lines if line.strip()]

def print_usage():
	"""
	Prints the usage information of this python file.
	"""
	print("Usage: python bzdownloader.py arg")
	print("where arg can be one of the following:")
	print("   product name (e.g. POI)")
	print("   path to txt file containing product names")
