from flask_restx import Namespace, Resource, fields
from services.firebase_auth_service import FirebaseAuthService


# Create a new Namespace for authentication routes
auth_ns = Namespace('auth', description='Authentication routes', path="/auth")


# Define login model for Request payload validation
login_model = auth_ns.model("Login", {
    "email": fields.String(required=True, description="User's email address"),
    "password": fields.String(required=True, description="User's password")
})


# Define admin model for Request payload validation
admin_model = auth_ns.model("Admin", {
    "id": fields.String(required=True, description="Admin ID"),
    "pass": fields.String(required=True, description="Admin Password"),
    "email_to_whitelist": fields.String(required=True, description="Email to whitelist")
})


# Define verify token model for Request payload validation
verify_model = auth_ns.model("VerifyToken", {
    "access_token": fields.String(required=True, description="Firebase access token")
})


# Define email model for Request payload validation
email_model = auth_ns.model("Email", {
    "id": fields.String(required=True, description="Admin ID"),
    "pass": fields.String(required=True, description="Admin Password"),
    "email_to_remove": fields.String(required=True, description="Email address to remove from whitelist")
})


# Initialize a FirebaseAuthService instance
auth_service = FirebaseAuthService()


# ===========================
# /auth/login (Passwordless Email Sign-In)
# ===========================
@auth_ns.route("/login")
class Login(Resource):
    @auth_ns.expect(auth_ns.model("Login", {
        "email": fields.String(required=True, description="User's email address")
    }))
    def post(self):
        """
        Initiate passwordless login by sending an authentication link to the user's email.
        """
        data = auth_ns.payload
        email = data.get("email")

        if not email:
            return {"error": "Email is required"}, 400

        try:
            # ✅ Step 1: Check whitelist before sending link
            if not auth_service.is_whitelisted(email):
                return {"error": "So sorry, you are not authorized to access this service."}, 403

            # ✅ Step 2: Send sign-in link via Firebase
            result = auth_service.send_login_link(email)

            if "error" in result:
                return result, 500

            return {"message": result}, 200

        except PermissionError as e:
            return {"error": str(e)}, 403
        except Exception as e:
            return {"error": str(e)}, 500
   
     
# ===========================
# /auth/logout
# ===========================
@auth_ns.route("/logout")
class SignOut(Resource):
    @auth_ns.expect(auth_ns.model("Logout", {
        "token": fields.String(required=True, description="Firebase ID token")
    }))
    def post(self):
        """Logout user and revoke token"""
        data = auth_ns.payload
        token = data.get('token')

        try:
            result = auth_service.sign_out_user(token)
            return result, 200
        except Exception as e:
            return {"error": str(e)}, 400  # ✅ return plain dict


# ===========================
# /auth/verify-token
# ===========================
@auth_ns.route("/verify-token")
class VerifyToken(Resource):
    @auth_ns.expect(verify_model)
    def post(self):
        """Verify access token is valid"""

        try:
            decoded = auth_service.verify_firebase_access_token()
            return {"message": "Token verified", "response": decoded}, 200
        except PermissionError as e:
            return {"error": str(e)}, 403
        except Exception as e:
            return {"error": str(e)}, 401


# ===========================
# /auth/whitelist/add
# ===========================
@auth_ns.route("/whitelist/add")
class WhitelistEmail(Resource):
    @auth_ns.expect(admin_model)
    def post(self):
        """
        Add an email to the whitelist (admin-only).
        """
        data = auth_ns.payload
        admin_id = data.get('id')
        admin_pass = data.get('pass')
        email_to_whitelist = data.get('email_to_whitelist')

        if not admin_id or not admin_pass or not email_to_whitelist:
            return {"message": "All fields (id, pass, email) are required."}, 400

        try:
            # Will raise exceptions if not valid
            auth_service.validate_admin_credentials(admin_id, admin_pass)

            # Only reached if admin credentials are valid and email not already whitelisted
            res = auth_service.add_email_to_whitelist(email_to_whitelist)
            return {"data": res}, 200

        except PermissionError as pe:
            return {"message": str(pe)}, 403

        except ValueError as ve:
            return {"message": str(ve)}, 400

        except Exception as e:
            return {"message": "Something went wrong", "error": str(e)}, 500


# ===========================
# /auth/peek
# ===========================
@auth_ns.route("/whitelist/peek")
class WhitelistedEmails(Resource):
    def get(self):
        """Retrieve all whitelisted email addresses"""
        try:
            emails = auth_service.get_whitelisted_emails()
            return {"message": "Whitelisted emails retrieved successfully", "data": emails}, 200
        except Exception as e:
            return {"error": str(e)}, 500 
 
 
# ===========================
# /auth/whitelist/remove
# ===========================        
@auth_ns.route("/whitelist/remove")
class RemoveFromWhitelist(Resource):
    @auth_ns.expect(email_model)
    def delete(self):
        data = auth_ns.payload
        admin_id = data.get('id')
        admin_pass = data.get('pass')
        email = data.get("email_to_remove")

        try:
            
            #Will raise exceptions if not valid
            auth_service.validate_admin_credentials(admin_id, admin_pass)
            
            result = auth_service.remove_email_from_whitelist(email)
            if result.get("message"):
                return {"message": result["message"]}, 200
            else:
                return {"error": result.get("error")}, 404

        except PermissionError as pe:
            return {"error": str(pe)}, 403
        except ValueError as ve:
            return {"error": str(ve)}, 400
        except Exception as e:
            return {"error": str(e)}, 500


# ===========================
# /auth/verify-link
# ===========================
@auth_ns.route("/verify-link")
class VerifyLink(Resource):
    @auth_ns.expect(auth_ns.model("VerifyLink", {
        "oobCode": fields.String(required=True, description="Out-of-band code from Firebase sign-in link"),
        "email": fields.String(required=True, description="User's email address")
    }))
    def post(self):
        """Verify Firebase email sign-in link and return user info"""
        data = auth_ns.payload
        oob_code = data.get('oobCode')
        email = data.get('email')
        if not email:
            return {"error": "Email is required"}, 400

        if not oob_code:
            return {"error": "Missing oobCode"}, 400

        try:
            result = auth_service.verify_login_link(oob_code, email)
            return result, 200
        except Exception as e:
            return {"error": str(e)}, 500
        

# ===========================
# /auth/refresh-token
# ===========================
@auth_ns.route("/refresh-token")
class RefreshToken(Resource):
    # Use expect to define the expected payload structure
    @auth_ns.expect(auth_ns.model("RefreshToken", {
        "refresh_token": fields.String(required=True, description="Firebase refresh token")
    }))
    def post(self):
        """Refresh Firebase ID (access) token"""
        data = auth_ns.payload
        refresh_token = data.get("refresh_token")

        if not refresh_token:
            return {"error": "Refresh token is required"}, 400

        try:
            refreshed = auth_service.refresh_id_token(refresh_token)
            return refreshed, 200
        except PermissionError as e:
            return {"error": str(e)}, 401
        except Exception as e:
            return {"error": str(e)}, 500
