from flask import request
from flask_restx import Namespace, Resource, fields
from services.firebase_auth_service import FirebaseAuthService
from services.logging_service import ProcessingLogService


logging_ns = Namespace("logging", description="Logging analytics and performance data")

# Input model for documentation (optional)
topk_model = logging_ns.model("TopKRequest", {
    "top_k": fields.Integer(required=True, description="Number of top entries to return"),
    "emailID": fields.String(required=True, description="User email to filter logs")
})

error_model = logging_ns.model("ErrorFetchModel", {
    "emailID": fields.String(required=True, description="User email"),
    "date": fields.String(
        required=False,
        description="Date to filter (YYYY-MM-DD)",
        example="2025-11-17",
        format="date"
    )
})


auth_service = FirebaseAuthService()

processing_log_service = ProcessingLogService()

@logging_ns.route("/top-processing-times")
class TopProcessingTimes(Resource):
    @logging_ns.expect(topk_model)
    @logging_ns.response(200, "Top processing times fetched successfully")
    @logging_ns.response(400, "Missing or invalid parameters")
    @logging_ns.response(401, "Unauthorized - Missing or invalid token")
    def post(self):
        """Fetch top K longest video processing times for a given user"""

        # 🔐 Verify Firebase token
        decoded_token, err, status = auth_service.verify_firebase_access_token()
        if err:
            return err, status

        # Extract email from token for verification
        token_email = decoded_token.get("email")
        data = request.get_json() or {}

        top_k = data.get("top_k")
        emailID = data.get("emailID")

        if top_k < 1 or not emailID:
            return {"error": "Missing top_k or emailID"}, 400


        try:
            results = processing_log_service.get_top_processing_times(emailID, top_k)
            return {"results": results}, 200
        except Exception as e:
            return {"error": str(e)}, 500


        
# ===========================
# /logging/errors
# ===========================
@logging_ns.route("/errors")
class FetchErrors(Resource):
    #@logging_ns.expect(error_model)   # use a minimal model or create a new one
    
    @logging_ns.param("emailID", "User Email", _in="query", type="string")
    @logging_ns.param("date", "Date (YYYY-MM-DD)", _in="query", type="string", format="date")
    
    @logging_ns.response(200, "Errors fetched successfully")
    @logging_ns.response(400, "Missing or invalid parameters")
    @logging_ns.response(401, "Unauthorized - Missing or invalid token")
    def post(self):
        """Fetch stored error logs for a given user"""

        # 🔐 Verify Firebase token
        _, err, status = auth_service.verify_firebase_access_token()
        if err:
            return err, status

        emailID = request.args.get("emailID")
        date = request.args.get("date")

        if not emailID:
            return {"error": "Missing emailID"}, 400

        try:
            logs = processing_log_service.get_errors(emailID, date)
            return {"emailID": emailID, "logs": logs}, 200

        except Exception as e:
            return {"error": str(e)}, 500



