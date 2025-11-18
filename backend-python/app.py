from flask import Flask, jsonify, Blueprint, send_from_directory, request
from flask_restx import Api, Namespace, Resource
from controllers.settings_controller import settings_ns
from controllers.video_controller import video_ns
from controllers.auth_controller import auth_ns
from controllers.logging_controller import logging_ns
from services.app_service import get_hello
from flask_httpauth import HTTPBasicAuth
from flask_cors import CORS

import os


# Create Flask application and enable CORS
app = Flask(__name__)

# Enable CORS for all routes
CORS(app, supports_credentials=True)


# Configure Swagger authorizations
authorizations = {
    'Bearer': {
        'type': 'apiKey',
        'in': 'header',
        'name': 'Authorization',
        'description': 'Enter your bearer token like: **Bearer <JWT>**',
    }
}


# Initialize HTTP Basic Auth
auth = HTTPBasicAuth()


# Load credentials from environment variables for Swagger UI authentication
ID = os.environ.get("SWAGGER_ID", )
PASSWORD = os.environ.get("SWAGGER_PASS")


# Verify credentials for Swagger UI
@auth.verify_password
def verify(id, password):
    return id == ID and password == PASSWORD


# Protect the Swagger UI documentation with authentication
@app.before_request
def protect_docs():
    if request.path.startswith("/api/docs"):
        return auth.login_required(lambda: None)()


# Mount API at /api
api_bp = Blueprint("api", __name__, url_prefix="/api")


# Create the API object with the blueprint
api = Api(
    api_bp,
    doc="/docs",
    title="Video Inspection Conveyor Belt API",
    description="Upload and process videos",
    authorizations=authorizations,
    security='Bearer', # Apply to all endpoints by default
)


# Register namespaces
api.add_namespace(video_ns)     # Register video upload Swagger
api.add_namespace(auth_ns)      # Register auth Swagger
api.add_namespace(settings_ns)  # Register settings Swagger
api.add_namespace(logging_ns)    # Register logging Swagger



# Register the API blueprint
app.register_blueprint(api_bp)


# Root welcome
@app.route("/", methods=["GET"])
def root():
    return jsonify(get_hello())


# Deploying Purpose: Serve the ACME challenge files for Let's Encrypt Certification
@app.route('/.well-known/acme-challenge/<filename>')
def acme_challenge(filename):
    # This path matches what you mounted in Docker
    directory = os.path.join(app.root_path, '.well-known', 'acme-challenge')
    return send_from_directory(directory, filename)


# This is the main entry point for the application
if __name__ == "__main__":
    app.run(host="0.0.0.0", port=7000, debug=True)