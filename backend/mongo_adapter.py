"""
Optional MongoDB adapter for DVL MongoDB/PyMongo experiments.
Not required by the core dashboard. Configure MONGODB_URI and install pymongo.
"""
import os
from pymongo import MongoClient

def get_collection(name="raw_telemetry"):
    uri=os.getenv("MONGODB_URI")
    if not uri:
        raise RuntimeError("Set MONGODB_URI in .env before using MongoDB adapter.")
    client=MongoClient(uri, serverSelectionTimeoutMS=5000)
    db=client[os.getenv("MONGODB_DATABASE","solarguard")]
    return db[name]

def insert_raw_document(payload, collection_name="raw_telemetry"):
    collection=get_collection(collection_name)
    result=collection.insert_one(payload)
    return str(result.inserted_id)

def list_documents(limit=50, collection_name="raw_telemetry"):
    collection=get_collection(collection_name)
    docs=list(collection.find({},{"_id":0}).limit(limit))
    return docs
