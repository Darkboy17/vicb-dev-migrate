from firebase_admin import auth, credentials, firestore
from dotenv import load_dotenv
from flask import request
from flask import abort
import firebase_admin
import requests
import os
import re


# Load environment variables from .env file
load_dotenv()

# Initialize Firebase Admin SDK (once per application)
FIREBASE_SERVICE_ACCOUNT_KEY = os.environ.get("FIREBASE_SERVICE_ACCOUNT_KEY")
cred = credentials.Certificate(FIREBASE_SERVICE_ACCOUNT_KEY)
firebase_admin.initialize_app(cred)


# Get the continue URL for Firebase magic link
APP_CONTINUE_URL = os.environ.get("APP_CONTINUE_URL")


class FirebaseAuthService:

    # Initialize the FirebaseAuthService class
    def __init__(self):

        # Allow registration for emails matching the allowed domain pattern
        self.allowed_domain_pattern = re.compile(r".+@queenlive\.co\.kr$")

        # Collection name for whitelisted emails
        self.whitelist_collection = "whitelisted_emails"

        # Initialize Firestore client
        self.db = firestore.client()

        # Firebase API Key for client-side operations
        self.firebase_api_key = os.environ.get("FIREBASE_API_KEY")

        # Firebase REST API for signing up and signing in users
        self.sign_up_url = f"https://identitytoolkit.googleapis.com/v1/accounts:signUp?key={self.firebase_api_key}"

        # Firebase REST API for sending verification email
        self.sign_in_link_url = f"https://identitytoolkit.googleapis.com/v1/accounts:sendOobCode?key={self.firebase_api_key}"

        # Firebase REST API for verifying email via OOB (Out of Band) URL
        # This URL is used to verify the email after the user clicks the link in the verification email
        self.verify_oob_url = f"https://identitytoolkit.googleapis.com/v1/accounts:update?key={self.firebase_api_key}"


    # Function to check if an email is whitelisted
    def is_whitelisted(self, email):
        # if self.allowed_domain_pattern.match(email):
        #     return True

        doc_ref = self.db.collection(
            self.whitelist_collection).document(email).get()
        return doc_ref.exists


    # Function to get all whitelisted emails
    def get_whitelisted_emails(self):
        whitelist_ref = self.db.collection(self.whitelist_collection)
        docs = whitelist_ref.stream()
        emails = [doc.id for doc in docs]
        return emails


    # Function to send a passwordless login link to the user's email
    def send_login_link(self, email: str):

        try:
            # Firebase API endpoint for sending passwordless login link
            send_link_url = f"https://identitytoolkit.googleapis.com/v1/accounts:sendOobCode?key={self.firebase_api_key}"

            payload = {
                "requestType": "EMAIL_SIGNIN",  # Passwordless magic link
                "email": email,
                # URL to redirect after clicking the link
                "continueUrl": f'{APP_CONTINUE_URL}/magic-link-landing',
            }

            resp = requests.post(send_link_url, json=payload)
            if resp.status_code != 200:
                raise Exception(f"Failed to send login link: {resp.json()}")

            return {
                "message": "Sign-in link sent to your email. Please check your inbox.",
                "email": email
            }

        except Exception as e:
            raise RuntimeError(f"{str(e.error if hasattr(e, 'error') else e)}")


    # Function to verify the magic link and return user tokens/info
    def verify_login_link(self, oob_code: str, email: str):
        """
        Verifies the magic link from Firebase and returns user tokens/info.
        """
        try:
            verify_url = f"https://identitytoolkit.googleapis.com/v1/accounts:signInWithEmailLink?key={self.firebase_api_key}"

            payload = {
                "oobCode": oob_code,
                "email": email  # Optional if included in link; otherwise pass explicitly
            }

            resp = requests.post(verify_url, json=payload)
            data = resp.json()

            if resp.status_code != 200:
                raise RuntimeError(f"Firebase verification failed: {data}")

            return {
                "access_token": data.get("idToken"),
                "refresh_token": data.get("refreshToken"),
                "email": data.get("email"),
                "expires_in": data.get("expiresIn")
            }

        except Exception as e:
            raise RuntimeError(f"Error verifying magic link: {str(e)}")


    # Function to sign out a user by revoking their refresh tokens
    def sign_out_user(self, token: str):

        # Check if the token is provided
        if not token:
            return {"error": "Missing ID token"}, 400

        # Verify the token and get the user ID
        uid = self.verify_token_and_get_uid(token)

        # If the user ID is not found, return an error
        if not uid:
            return {"error": "Missing user ID"}, 400

        # Revoke the user's refresh tokens
        # This will effectively sign out the user by invalidating their session
        auth.revoke_refresh_tokens(uid)

        # Check if the token is revoked
        # If the token is revoked, return a success message
        # If the token is not revoked, return an error
        if self.is_token_revoked(token):
            return {"message": "User signed out (tokens revoked)."}
        else:
            return {"error": "Failed to revoke tokens."}, 500


    # Function to verify the ID token and return the user ID
    def verify_token_and_get_uid(self, token: str):
        try:
            # Verify the ID token and decode it
            decoded_token = auth.verify_id_token(token)
            return decoded_token["uid"]
        except Exception as e:
            print(f"Error verifying token: {e}")
            # If verification fails, abort with a 401 Unauthorized error
            abort(401, description="Invalid or expired token")


    # Function to verify Firebase access token from the Authorization header
    def verify_firebase_access_token(self):
        """
        Verify the Firebase access token from the Authorization header.
        Also checks if the token has been revoked.
        Returns:
            tuple: (decoded_token or None, error_dict or None, http_status or None)
        """
        auth_header = request.headers.get("Authorization", None)
        if not auth_header or not auth_header.startswith("Bearer "):
            return None, {"error": "Missing or invalid Authorization header"}, 401

        token = auth_header.split(" ")[1]

        try:
            # Verify the token and check if it has been revoked
            decoded_token = auth.verify_id_token(token, check_revoked=True)
            return decoded_token, None, None
        except auth.RevokedIdTokenError:
            return None, {"error": "Token has been revoked. Please log in again."}, 401
        except auth.ExpiredIdTokenError:
            return None, {"error": "Token has expired. Please log in again."}, 401
        except auth.InvalidIdTokenError:
            return None, {"error": "Invalid token. Please log in again."}, 401
        except Exception as e:
            return None, {"error": f"Authentication failed: {str(e)}"}, 401


    # Function to refresh the Firebase ID token using the refresh token
    def refresh_id_token(self, refresh_token):
        """Refresh Firebase ID token using refresh token"""
        url = f"https://securetoken.googleapis.com/v1/token?key={self.firebase_api_key}"
        payload = {
            "grant_type": "refresh_token",
            "refresh_token": refresh_token
        }
        headers = {"Content-Type": "application/x-www-form-urlencoded"}

        resp = requests.post(url, data=payload, headers=headers)
        data = resp.json()

        if resp.status_code != 200:
            raise PermissionError(data.get("error", {}).get(
                "message", "Token refresh failed"))

        return {
            "access_token": data["access_token"],
            "refresh_token": data["refresh_token"],
            "expires_in": data["expires_in"],
            "user_id": data["user_id"]
        }


    # Function to check if the token is revoked
    def is_token_revoked(self, id_token: str) -> bool:
        try:
            # Verify and decode the token
            auth.verify_id_token(id_token, check_revoked=True)
            return False  # Token is valid and not revoked
        except auth.RevokedIdTokenError:
            return True  # Token has been revoked
        except auth.InvalidIdTokenError:
            return True  # Token is invalid or expired


    # Function to validate admin credentials before allowing email whitelisting
    def validate_admin_credentials(self, admin_id, admin_pass):
        # Always validate admin credentials first
        admins_ref = self.db.collection("admins_allowed_to_whitelist")
        query = admins_ref.where("id", "==", admin_id).limit(1).get()

        # Check if admin ID exists
        if not query:
            raise PermissionError(
                "Admin not authorized to perform this action.")

        # Check if admin password matches
        admin_data = query[0].to_dict()
        if admin_data.get("pass") != admin_pass:
            raise PermissionError("Invalid admin password.")

        return True  # Credentials are valid
    
    
    # Function to add an email to the whitelist
    def add_email_to_whitelist(self, email: str):

        # Check if the email is whitelisted
        if self.is_whitelisted(email):
            raise ValueError(f"{email} is already whitelisted.")

        try:
            doc_ref = self.db.collection(self.whitelist_collection).document(
                email)  # Create a document with the email as the ID
            # Set the document with a timestamp
            doc_ref.set({"created_at": firestore.SERVER_TIMESTAMP})
            # Return a success message
            return {"message": f"{email} has been added to the whitelist."}
        except Exception as e:
            raise RuntimeError(f"Failed to add email to whitelist: {str(e)}")


    # Function to remove an email from the whitelist
    def remove_email_from_whitelist(self, email: str) -> dict:

        # Check if the email is valid
        if not email:
            return {"error": "Invalid email address."}

        try:
            # Get the document reference for the email in the whitelist collection
            whitelist_ref = self.db.collection(
                self.whitelist_collection).document(email)

            # Check if the document exists
            # If it exists, delete it; otherwise, return an error message
            if whitelist_ref.get().exists:
                whitelist_ref.delete()
                return {"message": f"{email} has been removed from the whitelist."}
            else:
                return {"error": f"{email} is not in the whitelist."}

        except Exception as e:
            # Log the error for debugging
            print(f"Error removing user from whitelist: {e}")
            # Return a generic error message
            return {"error": "Failed to remove email from whitelist."}
