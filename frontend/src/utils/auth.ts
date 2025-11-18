/**
 * Token management utilities
 */


/**
 * Sets the access token and its expiry time in localStorage
 * @param token - The access token
 * @param expiresIn - The time in seconds until the token expires
 */
export function setToken(token: string, expiresIn: number): void {
  localStorage.setItem("accessToken", token);

  // Calculate expiry timestamp (current time + expiresIn seconds)
  const expiryTimestamp = Date.now() + (expiresIn * 1000);
  localStorage.setItem("expiresIn", expiryTimestamp.toString());
}


/**
 * Retrieves the access token from localStorage
 * @returns The access token or null if not found
 */
export function getToken(): string | null {
  return localStorage.getItem("accessToken");
}


/**
 * Checks if the current token is valid
 * @returns boolean indicating if token is valid
 */
export function isTokenValid(): boolean {
  const expiryTimestamp = parseInt(localStorage.getItem("expiresIn") || "", 10);
  if (!expiryTimestamp || isNaN(expiryTimestamp)) return false;

  // Add 5 second buffer to account for timing issues
  return Date.now() < expiryTimestamp - 5000;
}


/**
 * Checks if token needs immediate refresh (expired or about to expire)
 * @returns boolean indicating if immediate refresh is needed
 */
export function shouldRefreshImmediately(): boolean {
  const expiryTimestamp = parseInt(localStorage.getItem("expiresIn") || "", 10);
  if (!expiryTimestamp || isNaN(expiryTimestamp)) return false;

  // Refresh if token is expired or will expire in next 30 seconds
  return Date.now() >= expiryTimestamp - 30000;
}


/**
 * Clears all authentication data from localStorage
 */
export function clearAuthData(): void {
  localStorage.removeItem("accessToken");
  localStorage.removeItem("refreshToken");
  localStorage.removeItem("expiresIn");
  localStorage.removeItem("pendingMagicLink");
}


/**
 * Signs out the user by clearing auth data and making API call if needed
 * @returns Promise that resolves when signout is complete
 */
export async function signOutUser(): Promise<void> {
  const refreshToken = localStorage.getItem("refreshToken");

  // Optional: Call your backend to invalidate the refresh token
  if (refreshToken) {
    try {
      await fetch(`${process.env.NEXT_PUBLIC_API_URL}/api/auth/logout`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ refresh_token: refreshToken }),
      });
    } catch (error) {
      console.warn("Logout API call failed, but proceeding with local cleanup:", error);
    }
  }

  // Always clear local data regardless of API call success
  clearAuthData();
}


/**
 * Refreshes the access token using the refresh token
 * @returns Promise that resolves with the new token data or rejects with error
 */
export async function refreshAccessToken(): Promise<{
  access_token: string;
  expires_in: number;
  refresh_token?: string;
}> {
  const refreshToken = localStorage.getItem("refreshToken");
  if (!refreshToken) {
    throw new Error("No refresh token found");
  }

  const res = await fetch(`${process.env.NEXT_PUBLIC_API_URL}/api/auth/refresh-token`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ refresh_token: refreshToken }),
  });

  const data = await res.json();
  if (!res.ok) {
    throw new Error(data.error || "Failed to refresh token");
  }

  return data;
}


/**
 * Calculates the delay for the next token refresh
 * @returns The delay in milliseconds, or null if cannot calculate
 */
export function calculateRefreshDelay(): number | null {
  const expiryTimestamp = parseInt(localStorage.getItem("expiresIn") || "", 10);
  if (!expiryTimestamp || isNaN(expiryTimestamp)) {
    return null;
  }

  const refreshBuffer = 10 * 1000; // refresh 10s before expiry
  let delay = expiryTimestamp - Date.now() - refreshBuffer;

  // Ensure minimum delay of 1 second
  return Math.max(delay, 1000);
}


/**
 * Verifies a magic link with the server
 * @param oobCode - The out-of-band code from the magic link
 * @param email - The email address associated with the magic link
 * @returns Promise that resolves with the token data or rejects with error
 */
export async function verifyMagicLink(oobCode: string, email: string): Promise<{
  access_token: string;
  expires_in: number;
  refresh_token: string;
}> {
  const res = await fetch(`${process.env.NEXT_PUBLIC_API_URL}/api/auth/verify-link`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ oobCode, email }),
  });

  const data = await res.json();
  if (!res.ok) {
    throw new Error(data.error || "Magic link verification failed");
  }

  return data;
}


/**
 * Gets all authentication status information
 * @returns Object containing authentication status details
 */
export function getAuthStatus(): {
  hasToken: boolean;
  hasRefreshToken: boolean;
  tokenValid: boolean;
  needsImmediateRefresh: boolean;
  expiryTime: number | null;
} {
  const token = getToken();
  const refreshToken = localStorage.getItem("refreshToken");
  const expiryTimestamp = parseInt(localStorage.getItem("expiresIn") || "", 10);

  return {
    hasToken: !!token,
    hasRefreshToken: !!refreshToken,
    tokenValid: isTokenValid(),
    needsImmediateRefresh: shouldRefreshImmediately(),
    expiryTime: isNaN(expiryTimestamp) ? null : expiryTimestamp,
  };
}