"use client";

import { useSearchParams } from "next/navigation";
import { useEffect, useState } from "react";
import { Suspense } from 'react'


/**
 * MagicLinkLanding component that handles the landing page for magic links.
 * It reads the oobCode and email from the URL and localStorage,
 * displays a confirmation message, and allows the user to return to the app.
 */
export default function MagicLinkLanding() {

  // useSearchParams is used to read URL parameters
  // This is useful for reading the oobCode and other parameters from the magic link
  const searchParams = useSearchParams();


  // State to hold email and oobCode
  // These states are used to display the signed-in email and oobCode on the landing page
  const [email, setEmail] = useState<string | null>(null);
  const [oobCode, setOobCode] = useState<string | null>(null);


  // The app url to return to (set NEXT_PUBLIC_APP_URL in .env), fallback to /
  const APP_URL = process.env.NEXT_PUBLIC_APP_URL || "/";


  // useEffect to read the oobCode and email from the URL and localStorage
  useEffect(() => {

    // Read common firebase link params if present
    const o = searchParams.get("oobCode") || searchParams.get("oobcode") || null;


    // Read email from localStorage if it exists
    const e = localStorage.getItem("pendingMagicLink");

    // Parse the email from the stored data
    let email = null;
    if (e) {
      try {
        const data = JSON.parse(e);
        email = data.email || null;
      } catch {
        email = null;
      }
    }
    setEmail(email);


    // If oobCode is present in the URL, store it in localStorage
    // This allows the app to use it later for verification or other purposes
    if (o) {
      // Update only oobCode in pendingMagicLink if it exists, otherwise create it
      const existing = localStorage.getItem("pendingMagicLink");
      let data = {};
      if (existing) {
        try {
          data = JSON.parse(existing) || {};
        } catch {
          data = {};
        }
      }
      data = { ...data, oobCode: o };
      localStorage.setItem("pendingMagicLink", JSON.stringify(data));
    }
    setOobCode(o);  

  }, [searchParams]);


  // Function to handle closing the magic link tab
  const handleClose = () => {
    try {
      window.close();
      // Some browsers will block close() if the tab wasn't opened by script.
      // If close didn't work, fallback to redirecting to APP_URL.
      setTimeout(() => {
        if (!window.closed) {
          window.location.href = APP_URL;
        }
      }, 300);
    } catch {
      window.location.href = APP_URL;
    }
  };


  // Function to handle returning to the app
  // This function is called when the user clicks the "Return to app" button
  const handleReturnToApp = () => {
    // Navigate to app; open in same tab for simplicity.
    window.location.href = APP_URL;
  };


  // Render the magic link landing page
  return (
    <Suspense fallback={<div>Loading...</div>}>
      <main className="min-h-screen bg-slate-50 flex items-center justify-center p-6">
        <div className="max-w-xl w-full bg-white rounded-2xl shadow-lg p-8 text-center">
          <div className="inline-flex items-center justify-center w-20 h-20 rounded-full bg-green-100 mx-auto mb-4">
            <svg
              className="w-10 h-10 text-green-600"
              fill="none"
              stroke="currentColor"
              viewBox="0 0 24 24"
            >
              <path strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" d="M5 13l4 4L19 7" />
            </svg>
          </div>

          <h1 className="text-2xl font-semibold text-slate-800 mb-2">You're signed in</h1>
          <p className="text-sm text-slate-500 mb-4">
            ✅ Authentication link verified. You can close this window and return to the app.
          </p>

          {email && (
            <div className="bg-slate-50 border rounded px-4 py-2 text-left text-sm text-slate-700 mb-3">
              <div className="text-xs text-slate-400">Signed-in email</div>
              <div className="mt-1 font-medium break-all">{email}</div>
            </div>
          )}

          {oobCode && (
            <div className="text-xs text-slate-400 mb-4">
              <span className="break-all">oobCode: {oobCode}</span>
            </div>
          )}

          <div className="flex flex-col sm:flex-row gap-3 justify-center">

            <button
              onClick={handleReturnToApp}
              className="w-full sm:w-auto px-5 py-2 rounded-md border border-slate-200 bg-green-600 hover:bg-green-700 text-white"
            >
              Return to app
            </button>
          </div>
        </div>
      </main>
    </Suspense>
  );
}
