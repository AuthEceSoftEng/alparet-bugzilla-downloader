import pymongo
from config import database_host_and_port, database_name

if __name__ == "__main__":
	client = pymongo.MongoClient(database_host_and_port)
	db = client[database_name]
	db["bugs"].create_index('projectname')
	db["users"].create_index('projectname')
	db["comments"].create_index('bug_id')
	db["comments"].create_index('projectname')
	db["events"].create_index('bug_id')
	db["events"].create_index('projectname')
