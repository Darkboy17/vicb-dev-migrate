"use client";


import { useState, useEffect } from "react";
import { toast } from "react-toastify";



/**
 * AuthForm component for passwordless sign-in using Firebase magic links.
 * Users enter their email to receive a sign-in link.
 * Displays loading state and error messages.
 */
export default function AuthForm() {


  // isLoading: tracks if the form submission is in progress
  // email: stores the user's email input
  // error: stores any error messages to display
  const [isLoading, setIsLoading] = useState(false);
  const [email, setEmail] = useState("");
  const [error, setError] = useState("");


  // Effect to check for session messages in localStorage
  // If a message exists, show it as a toast notification
  // and then remove it from localStorage to prevent repetition
  useEffect(() => {
    const msg = localStorage.getItem("sessionMsg");
    if (msg) {
      toast.error(msg); // show toast
      localStorage.removeItem("sessionMsg"); // cleanup so it doesn’t repeat
    }
  }, []);


  // Function to handle form submission
  // Prevents default form submission behavior
  // Sends a POST request to the backend to initiate the magic link sign-in
  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();

    setIsLoading(true);
    try {
      // Call your backend endpoint that sends Firebase magic link
      const res = await fetch(`${process.env.NEXT_PUBLIC_API_URL}/api/auth/login`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email }),
      });

      const data = await res.json();
      if (!res.ok) throw new Error(data.error || "Failed to send magic link");

      setError("📩 Magic link sent! Please check your email. This window will close in 10 seconds...");

      // Store email now so magic link tab can attach oobCode later
      localStorage.setItem("authEmail", email);
      localStorage.setItem("pendingMagicLink", JSON.stringify({ oobCode: null, email }));

      // Close the window after 10 seconds
      setTimeout(() => {
        window.close();
      }, 10000);
    } catch (err: any) {
      setError(err.message || "An error occurred while sending the magic link.");
    }
    setIsLoading(false);
  };


  // Render the authentication form
  return (
    <div className="min-h-screen flex flex-col items-center p-16">
      <h1 className="text-3xl md:text-4xl font-extrabold bg-gradient-to-r from-blue-600 to-purple-600 text-transparent bg-clip-text mb-6">
        Video Inspection Conveyor Belt
      </h1>
      <div className="max-w-auto mx-auto mt-5 bg-white p-6 shadow-lg rounded">
        <h2 className="text-2xl font-semibold text-center mb-6">
          Passwordless Sign-In
        </h2>

        {error && <p className="text-red-500 text-sm mb-4 text-center">{error}</p>}


        <form onSubmit={handleSubmit} className="space-y-6">
          <input
            type="email"
            name="email" // for browser to remember
            autoComplete="email" // enables email history suggestions
            className="w-full border px-3 py-2 rounded"
            placeholder="Enter your email to get a sign-in link"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            required
          />

          {isLoading ? (
            <button
              type="button"
              className="w-full bg-blue-600 text-white py-2 rounded opacity-50 flex items-center justify-center"
              disabled
            >
              <div className="w-5 h-5 border-2 border-white border-t-transparent rounded-full animate-spin"></div>
            </button>
          ) : (
            <button
              type="submit"
              className="w-full bg-blue-600 text-white py-2 rounded hover:bg-blue-700"
            >
              Get sign-in link
            </button>
          )}
        </form>

      </div>
    </div>
  );
}