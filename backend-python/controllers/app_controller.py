# app_controller.py
from flask_restx import Namespace, Resource

from services.app_service import get_hello

app_ns = Namespace('app', description='Basic App Routes', path="/app")


@app_ns.route("/hello")
class Hello(Resource):
    def get(self):
        """Returns a hello message"""
        return get_hello()
