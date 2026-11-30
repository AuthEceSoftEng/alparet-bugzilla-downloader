from helpers import get_number_of
from logger.downloadlogger import Logger
from downloader.bugzilladownloader import BugzillaDownloader
from config import BugzillaAPI, BugzillaCredentials, BugzillaAPIKey, verbose, BugzillaWaitTimeInSeconds

if __name__ == "__main__":
	bd = BugzillaDownloader(BugzillaAPI, BugzillaCredentials, BugzillaAPIKey, wait_time_in_seconds=BugzillaWaitTimeInSeconds)
	lg = Logger(verbose)
	products = bd.download_object(BugzillaAPI + "product", {"type": "accessible"})["products"]
	lg.start_action("Retrieving the number of bugs for " + str(len(products)) + " products...", len(products))
	with open("projects.txt", 'w', encoding="utf-8") as outfile:
		for product in products:
			number_of_bugs = get_number_of(bd, BugzillaAPI + "bug", {"product": product["name"]})
			description = product["description"].replace("\n", " ").replace("\r", " ").replace(";", ",").strip()
			outfile.write(product["name"] + ";" + description + ";" + str(number_of_bugs) + "\n")
			outfile.flush()
			lg.step_action()
	lg.end_action()
