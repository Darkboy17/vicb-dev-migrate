from flask_restx import Resource, Namespace, fields
from services.firebase_auth_service import FirebaseAuthService
from flask import request
from services.settings_service import SettingsService



# Initialize services
settings_service = SettingsService()
auth_service = FirebaseAuthService()

# Create Flask-RESTX namespace
settings_ns = Namespace('settings', description='Settings Management Routes', path="/settings")


# ===========================
# /settings/banned-brands
# ===========================
@settings_ns.route("/banned-brands")
class BannedBrands(Resource):
    def options(self):
        """Handle CORS preflight requests"""
        return {}, 200
    
    @settings_ns.response(200, 'Success')
    @settings_ns.response(401, 'Unauthorized - Missing or invalid token')
    def get(self):
        """Get all banned brands"""
        _, err, status = auth_service.verify_firebase_access_token()
        if err:
            return err, status

        try:
            brands = settings_service.get_banned_brands()
            return {"banned_brands": brands}, 200
        except Exception as e:
            return {"error": str(e)}, 500

    @settings_ns.expect(settings_ns.model('BannedBrands', {
        'brands': fields.List(fields.String, required=True, description='List of banned brands')
    }))
    @settings_ns.response(200, 'Update successful')
    @settings_ns.response(400, 'Invalid data')
    @settings_ns.response(401, 'Unauthorized - Missing or invalid token')
    def post(self):
        """Update banned brands"""
        _, err, status = auth_service.verify_firebase_access_token()
        if err:
            return err, status

        data = request.get_json()
        if not data or 'brands' not in data:
            return {"error": "Missing brands list"}, 400

        if not isinstance(data['brands'], list):
            return {"error": "Brands must be a list"}, 400

        try:
            settings_service.add_banned_brands(data['brands'])
            return {"message": "Banned brands updated successfully", "brands": data['brands']}, 200
        except Exception as e:
            return {"error": str(e)}, 500


# ===========================
# /settings/banned-softwares
# ===========================
@settings_ns.route("/banned-softwares")
class BannedSoftwares(Resource):
    @settings_ns.response(200, 'Success')
    @settings_ns.response(401, 'Unauthorized - Missing or invalid token')
    def get(self):
        """Get all banned editing softwares"""
        _, err, status = auth_service.verify_firebase_access_token()
        if err:
            return err, status

        try:
            softwares = settings_service.get_banned_softwares()
            return {"banned_editing_softwares": softwares}, 200
        except Exception as e:
            return {"error": str(e)}, 500

    @settings_ns.expect(settings_ns.model('BannedSoftwares', {
        'softwares': fields.List(fields.String, required=True, description='List of banned editing softwares')
    }))
    @settings_ns.response(200, 'Update successful')
    @settings_ns.response(400, 'Invalid data')
    @settings_ns.response(401, 'Unauthorized - Missing or invalid token')
    def post(self):
        """Update banned editing softwares"""
        _, err, status = auth_service.verify_firebase_access_token()
        if err:
            return err, status

        data = request.get_json()
        if not data or 'softwares' not in data:
            return {"error": "Missing softwares list"}, 400

        if not isinstance(data['softwares'], list):
            return {"error": "Softwares must be a list"}, 400

        try:
            settings_service.add_banned_softwares(data['softwares'])
            return {"message": "Banned editing softwares updated successfully", "softwares": data['softwares']}, 200
        except Exception as e:
            return {"error": str(e)}, 500