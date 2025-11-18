"use client";

import { useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import {
  getToken,
  setToken,
  signOutUser,
  isTokenValid,
  shouldRefreshImmediately,
  refreshAccessToken as refreshTokenAPI,
  verifyMagicLink,
  calculateRefreshDelay
} from "@/utils/auth";
import VideoUploader from "../components/VideoUploader";
import { toast } from "react-toastify";
import Settings from "../components/Settings";
import SettingsParallel from "../components/SettingsParallel";

export default function Dashboard() {
  const router = useRouter();
  const [checkingAuth, setCheckingAuth] = useState(true);
  const [loggingOut, setLoggingOut] = useState(false);
  const [showSettings, setShowSettings] = useState(false);
  const [showLogoutConfirm, setShowLogoutConfirm] = useState(false);
  const [disableOverlay, setDisableOverlay] = useState(false);
  const [minimized, setMinimized] = useState(false);




  /** Ref to store the timeout ID for token refresh */
  /** This allows us to clear it later if needed */
  /** This is used to prevent memory leaks by ensuring we don't have multiple timeouts running */
  const refreshTimeoutId = useRef<ReturnType<typeof setTimeout> | null>(null);

  /**
   * Checks user authentication status on component mount.
   */
  useEffect(() => {
    const checkAuth = async () => {
      const stored = localStorage.getItem("pendingMagicLink");

      if (stored) {
        try {
          const { oobCode, email } = JSON.parse(stored);
          const data = await verifyMagicLink(oobCode, email);

          setToken(data.access_token, data.expires_in);
          localStorage.setItem("refreshToken", data.refresh_token);
          localStorage.removeItem("pendingMagicLink");

          scheduleTokenRefresh();
          setCheckingAuth(false);
          return;
        } catch (err) {
          console.error(err);
          router.push("/auth/login");
        }
      } else {
        const token = getToken();
        const refreshToken = localStorage.getItem("refreshToken");

        if (!token || !refreshToken) {
          router.push("/auth/login");
          return;
        }

        // Check if token needs immediate refresh
        if (shouldRefreshImmediately()) {
          try {
            console.log("Token needs immediate refresh, refreshing...");
            await refreshAccessToken();
          } catch (error) {
            console.error("Token refresh on load failed:", error);
            handleLogout({ expired: true });
            return;
          }
        } else if (isTokenValid()) {
          console.log("Token is valid, scheduling refresh...");
          scheduleTokenRefresh();
        } else {
          console.warn("Token is invalid and no refresh possible");
          handleLogout({ expired: true });
          return;
        }
      }
      setCheckingAuth(false);
    };

    checkAuth();
  }, [router]);


  /**
   * Handles user logout.
   */
  async function handleLogout({ expired = false } = {}) {
    setLoggingOut(true);

    // Stop any pending token refresh
    if (refreshTimeoutId.current) {
      clearTimeout(refreshTimeoutId.current);
      refreshTimeoutId.current = null;
    }

    try {
      await signOutUser();

      if (expired) {
        localStorage.setItem("sessionMsg", "Your session has expired. Please log in again.");
      } else {
        localStorage.setItem("sessionMsg", "You have successfully logged out.");
      }

      router.push("/auth/login");
    } catch (error) {
      console.error("Logout failed:", error);
    } finally {
      setLoggingOut(false);
    }
  }


  /** Initiates the logout process by showing the confirmation dialog */
  const handleLogoutClick = () => {
    setShowLogoutConfirm(true);
  };


  /** Confirms the logout process and proceeds to log the user out */
  const handleLogoutConfirm = (expired: boolean = false) => {
    setShowLogoutConfirm(false);
    handleLogout({ expired });
  };


  /** Cancels the logout process and closes the confirmation dialog */
  const handleLogoutCancel = () => {
    setShowLogoutConfirm(false);
  };


  /**
   * Refreshes the access token using the refresh token.
   * If the refresh token is not available,
   * it logs the user out.
   * @returns {Promi  se<void>}
   * @throws Will log an error if token refresh fails.
   */
  async function refreshAccessToken() {
    try {
      const data = await refreshTokenAPI();

      // Store new access token & updated expiry
      setToken(data.access_token, data.expires_in);
      console.log("Token refreshed successfully");

      // Schedule the next refresh
      scheduleTokenRefresh();
    } catch (err: any) {
      toast.error("Token refresh failed: " + err.message);
      handleLogout({ expired: true });
    }
  }


  /**
   * Schedules the next token refresh based on the expiry time.
   */
  function scheduleTokenRefresh() {
    const delay = calculateRefreshDelay();

    if (delay === null) {
      console.warn("Cannot calculate refresh delay");
      return;
    }

    // Clear any previous timeout
    if (refreshTimeoutId.current) {
      clearTimeout(refreshTimeoutId.current);
    }

    console.log(`Scheduling token refresh in ${Math.floor(delay / 1000)} seconds...`);
    refreshTimeoutId.current = setTimeout(refreshAccessToken, delay);
  }


  /** If still checking auth, show loading spinner */
  if (checkingAuth) {
    return (
      <div className="flex flex-col items-center justify-center min-h-screen text-gray-500">
        <div className="w-10 h-10 border-4 border-blue-500 border-t-transparent rounded-full animate-spin mb-4"></div>
        <p>Checking Authentication...</p>
      </div>
    );
  }


  /**
   * Handles saving settings from the Settings component.
   * Closes the settings modal and shows a success toast.
   */
  const handleSettingsSave = () => {
    toast.success("Settings saved successfully!");
    setShowSettings(false);
  };


  /** If still checking auth, show loading spinner */
  if (checkingAuth) {
    return (
      <div className="flex flex-col items-center justify-center min-h-screen text-gray-500">
        <div className="w-10 h-10 border-4 border-blue-500 border-t-transparent rounded-full animate-spin mb-4"></div>
        <p>Checking Authentication...</p>
      </div>
    );
  }


  /** Render the main dashboard content */
  return (
    <div className="overflow-hidden relative">

      {/* Logging Out Overlay */}
      {loggingOut && (
        <div className="absolute inset-0 bg-black bg-opacity-60 flex flex-col items-center justify-center z-50">
          <div className="w-10 h-10 border-4 border-white border-t-transparent rounded-full animate-spin mb-4"></div>
          <p className="text-white text-sm">Logging out...</p>
        </div>
      )}

      {/* Settings Modal */}
      {showSettings && (
        <>
          {/* Overlay only when NOT minimized */}
          {!minimized && (
            <div className="fixed inset-0 bg-black bg-opacity-50 z-40" />
          )}

          {/* Settings container */}
          <div
            className={`fixed z-50 transition-all ${minimized
              ? "bottom-4 right-4" // Move to bottom-right like chat bubble
              : "inset-0 flex items-center justify-center p-4"
              }`}
          >
            <div
              className={`bg-white rounded-lg shadow-lg transition-all ${minimized ? "w-72" : "max-w-2xl w-full max-h-[90vh] overflow-y-auto"
                }`}
            >
              <SettingsParallel
                minimized={minimized}
                onClose={() => setShowSettings(false)}
                onMinimize={() => setMinimized(true)}
                onRestore={() => setMinimized(false)}
              />
            </div>
          </div>
        </>
      )}




      {/* Logout Confirmation Modal */}
      {showLogoutConfirm && (
        <div className="fixed inset-0 bg-black bg-opacity-50 flex items-center justify-center z-50">
          <div className="bg-white rounded-lg p-6 max-w-sm mx-4">
            <h3 className="text-lg font-semibold mb-4">Confirm Logout</h3>
            <p className="text-gray-600 mb-6">Are you sure you want to logout?</p>
            <div className="flex gap-3 justify-end">
              <button
                onClick={handleLogoutCancel}
                className="px-4 py-2 border border-gray-300 rounded text-gray-700 hover:bg-gray-50"
              >
                Cancel
              </button>
              <button
                onClick={() => handleLogoutConfirm(false)}
                className="px-4 py-2 bg-red-500 text-white rounded hover:bg-red-600"
              >
                Logout
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Header */}
      <div className="flex items-center justify-between gap-4 p-2 shadow mb-1 sticky">
        <h1 className="text-md font-bold text-gray-400">
          Welcome to Video Inspection Conveyor Belt
        </h1>
        <div className="flex justify-end gap-2">
          {/* Logout Button */}
          <button
            className="text-xs px-3 py-2 bg-red-500 text-white rounded hover:bg-red-600 transition"
            onClick={handleLogoutClick}
          >
            Logout
          </button>
          {/* Settings Button */}
          <div >
            <button
              className="p-2 text-gray-600 hover:text-blue-600 hover:bg-blue-50 rounded-full transition"
              onClick={() => setShowSettings(true)}
              title="Settings"
            >

              <svg className="w-7 h-7" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2}
                  d="M10.325 4.317c.426-1.756 2.924-1.756 3.35 0a1.724 1.724 0 002.573 1.066c1.543-.94 3.31.826 2.37 2.37a1.724 1.724 0 001.065 2.572c1.756.426 1.756 2.924 0 3.35a1.724 1.724 0 00-1.066 2.573c.94 1.543-.826 3.31-2.37 2.37a1.724 1.724 0 00-2.572 1.065c-.426 1.756-2.924 1.756-3.35 0a1.724 1.724 0 00-2.573-1.066c-1.543.94-3.31-.826-2.37-2.37a1.724 1.724 0 00-1.065-2.572c-1.756-.426-1.756-2.924 0-3.35a1.724 1.724 0 001.066-2.573c-.94-1.543.826-3.31 2.37-2.37.996.608 2.296.07 2.572-1.065z" />
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2}
                  d="M15 12a3 3 0 11-6 0 3 3 0 016 0z" />
              </svg>


            </button>
          </div>
        </div>
      </div>

      {/* Main Content */}
      <div className="max-w mx-auto bg-white rounded">
        <VideoUploader />
      </div>
    </div>
  );
}