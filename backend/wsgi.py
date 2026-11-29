
from backend.app import app, initialize_database, bootstrap_demo_data

# Initialize database tables before serving requests
initialize_database()

# Ensure demo source data exists
bootstrap_demo_data()
