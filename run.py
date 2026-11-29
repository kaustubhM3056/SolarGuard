from backend.app import app, initialize_database, bootstrap_demo_data

if __name__ == "__main__":
    initialize_database()
    bootstrap_demo_data()
    app.run(host="127.0.0.1", port=5000, debug=True)
