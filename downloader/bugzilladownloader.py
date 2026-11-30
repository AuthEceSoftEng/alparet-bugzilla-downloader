import sys
import json
import time
import requests
from urllib3.exceptions import TimeoutError
from requests.exceptions import ConnectionError

class BugzillaDownloader:
	"""
	Class that implements a downloader for the Bugzilla REST API (v1), as used by the
	Apache Software Foundation's Bugzilla installation (https://bz.apache.org/bugzilla/rest.cgi/).

	Unlike the Jira/GitHub APIs, Bugzilla's REST API:
	- authenticates via a simple api_key query parameter (no Authorization header/basic auth needed
	  once an API key is issued for the account),
	- does not return a total result count for searches, so pagination must stop once a page
	  returns fewer results than the requested limit, rather than comparing against a known total.
	"""
	def __init__(self, bugzilla_url, credentials, api_key, wait_time_in_seconds=1):
		"""
		Initializes this Bugzilla API Downloader.

		:param bugzilla_url: the API URL where Bugzilla is set up.
		:param credentials: the Bugzilla username and password as a tuple (kept for reference/future use,
		                     not required for authenticated requests since the api_key is used instead).
		:param api_key: the Bugzilla API key of the account.
		:param wait_time_in_seconds: the time to wait until the next request.
		"""
		self.bugzilla_url = bugzilla_url
		self.credentials = credentials
		self.api_key = api_key
		self.wait_time_in_seconds = wait_time_in_seconds
		# Optional proxy (e.g. "socks5h://127.0.0.1:1080" for an SSH tunnel), set via BUGZILLA_PROXY in .env
		from config import BugzillaProxy
		self.proxies = {"http": BugzillaProxy, "https": BugzillaProxy} if BugzillaProxy else None
		if not self.check_credentials():
			sys.stdout.write("Wrong Credentials!\n")
			exit()

	def wait_after_request(self):
		"""
		Waits the specified amount of seconds after every request.
		"""
		time.sleep(self.wait_time_in_seconds)

	def check_credentials(self):
		"""
		Checks whether the configured API key is correct.

		:returns: True if the credentials are correct, or False otherwise.
		"""
		# Connection problems (e.g. a temporary IP ban by the server's firewall) are not wrong credentials:
		# wait (with exponential backoff, capped at 15 minutes) until the server is reachable again.
		delay = 30
		while True:
			try:
				r = requests.get(self.bugzilla_url + "product", params = {"type": "accessible", "api_key": self.api_key}, timeout = 60, proxies = self.proxies)
			except requests.exceptions.RequestException as e:
				sys.stdout.write("Cannot reach Bugzilla (" + type(e).__name__ + "). Possibly blocked; retrying in " + str(delay) + "s...\n")
				sys.stdout.flush()
				time.sleep(delay)
				delay = min(delay * 2, 900)
				continue
			if r.status_code == 200:
				self.wait_after_request()
				return True
			if r.status_code == 429 or r.status_code >= 500:
				sys.stdout.write("Bugzilla returned HTTP " + str(r.status_code) + "; retrying in " + str(delay) + "s...\n")
				sys.stdout.flush()
				time.sleep(self.retry_after(r, delay))
				delay = min(delay * 2, 900)
				continue
			return False

	@staticmethod
	def retry_after(response, default):
		"""
		Returns the number of seconds to wait according to the Retry-After header of a response
		(only the delay-in-seconds form is supported), or the default if it is missing or invalid.
		"""
		try:
			return max(int(response.headers.get("Retry-After")), 1)
		except (TypeError, ValueError):
			return default

	def download_request(self, address, parameters = None, headers = None):
		"""
		Implements a download request.

		:param address: the URL of the request.
		:param parameters: the parameters of the request, as a dict (unlike the Jira downloader, Bugzilla
		                    parameters are simple key=value pairs - some with list values, e.g. "names" -
		                    so a dict is used here and passed straight to requests, which handles encoding).
		:param headers: the headers of the request.
		:returns: the response of the request.
		"""
		params = dict(parameters) if parameters else {}
		params["api_key"] = self.api_key
		requestheaders = {headers.split(':')[0].strip(): headers.split(':')[1].strip()} if headers else {}
		# Retry with exponential backoff (30s, 60s, 120s, ... capped at 15 minutes). Connection failures
		# (e.g. a temporary IP ban) are retried for a long time instead of giving up and losing data.
		delay = 30
		r = None
		for attempt in range(12):
			try:
				r = requests.get(address, params = params, headers = requestheaders, timeout = 120, proxies = self.proxies)
				self.wait_after_request()
				if r.status_code == 429 or r.status_code >= 500:
					# throttling / transient server error: honour Retry-After if present
					time.sleep(self.retry_after(r, delay))
					delay = min(delay * 2, 900)
					continue
				return r
			except (TimeoutError, requests.exceptions.RequestException):
				r = None
				time.sleep(delay)
				delay = min(delay * 2, 900)
		return r

	def download_object(self, address, parameters = None):
		"""
		Downloads an object of the Bugzilla API (a single, non-paginated request).

		:param address: the URL of the Bugzilla request.
		:param parameters: the parameters of the Bugzilla request.
		:returns: the contents of the response of the request.
		"""
		r = self.download_request(address, parameters)
		if r != None and r.ok:
			content = json.loads(r.text or r.content) if r.status_code != 204 else {}
			return content

	def download_paginated_object(self, address, parameters = None, limit = 100):
		"""
		Downloads a paginated list of bugs from the Bugzilla API (GET .../bug). Bugzilla's REST API does
		not return a total result count, so this keeps requesting consecutive pages (using limit/offset)
		until a page is returned with fewer results than the requested limit.

		:param address: the URL of the Bugzilla bug-search request.
		:param parameters: the parameters of the Bugzilla request (e.g. {"product": "POI"}).
		:param limit: the number of bugs requested per page.
		:returns: a generator containing all the matching bugs.
		"""
		params = dict(parameters) if parameters else {}
		params["limit"] = limit
		offset = 0
		while True:
			params["offset"] = offset
			r = self.download_request(address, params)
			if r == None or r.status_code == 429 or r.status_code >= 500:
				# do not silently end the listing (it would be recorded as a complete crawl)
				raise RuntimeError("Bugzilla request failed after retries: " + address)
			if not r.ok:
				break
			data = json.loads(r.text or r.content)
			bugs = data.get("bugs", [])
			for bug in bugs:
				yield bug
			if len(bugs) < limit:
				break
			offset += limit
