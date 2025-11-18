"use client";
import React, { useState, useEffect, useRef } from "react";
import { toast } from "react-toastify";
import TerminalModal from "./TerminalModal";
import "react-toastify/dist/ReactToastify.css";

interface SaveButtonProps {
  file: File | null;
  inspectorId: string;
  sellerId: string;
  status: string;
  hashes?: string[];
}

export default function SaveButton({ file, inspectorId, sellerId, status, hashes }: SaveButtonProps) {
  const [progress, setProgress] = useState(0);
  const [isSaving, setIsSaving] = useState(false);
  const [isSaved, setIsSaved] = useState(false);
  const [isTerminalOpen, setIsTerminalOpen] = useState(false);
  const [logs, setLogs] = useState<string[]>([]);
  const logsEndRef = useRef<HTMLDivElement>(null);

  // Auto-scroll to the latest log
  useEffect(() => {
    logsEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [logs]);

  const appendLog = (message: string) => {
    setLogs((prev) => [...prev, message]);
    // console.log(message);
  };

  const handleClick = async () => {
    if (!file) {
      toast.error("No file selected!");
      return;
    }

    if (isSaving || isSaved) return; // ⛔ Prevent multiple clicks

    const formData = new FormData();
    formData.append("file", file);
    formData.append("inspector_id", inspectorId);
    formData.append("seller_id", sellerId);
    formData.append("status", status);
    if (hashes && hashes.length > 0) {
      hashes.forEach((h) => formData.append("new_hashes", JSON.stringify(h)));
    }

    setIsSaving(true);
    setIsTerminalOpen(true);
    setProgress(0);
    setLogs(["🚀 Starting upload process..."]);

    try {
      const token = localStorage.getItem("accessToken");
      appendLog("🔐 Retrieving access token...");

      const response = await fetch("/api/saveToServer", {
        method: "POST",
        headers: { Authorization: token ? `Bearer ${token}` : "" },
        body: formData,
      });

      if (!response.body) {
        throw new Error("No stream found from backend");
      }

      appendLog("📡 Connected to backend stream.");

      const reader = response.body.getReader();
      const decoder = new TextDecoder();

      while (true) {
        const { value, done } = await reader.read();
        if (done) break;

        const chunk = decoder.decode(value, { stream: true });
        const matches = chunk.match(/data:\s*(.*)/g);

        if (matches) {
          matches.forEach((line) => {
            const json = line.replace("data:", "").trim();
            try {
              const data = JSON.parse(json);
              if (data.percent !== undefined) setProgress(data.percent);
              if (data.message) appendLog(`🟢 ${data.message}`);
            } catch {
              appendLog(`⚙️ ${json}`);
            }
          });
        } else {
          appendLog(`🌀 Stream chunk received: ${chunk}`);
        }
      }

      appendLog("✅ Upload completed successfully!");
      toast.success("Upload completed successfully!");
      setIsSaved(true); // ✅ Disable Save button after success
    } catch (error: any) {
      console.error("Stream error:", error);
      appendLog(`❌ Stream error: ${error.message || error}`);
      toast.error("Failed to connect to backend stream");
    } finally {
      setIsSaving(false);
    }
  };


  // Warn user before leaving mid-upload
  useEffect(() => {
    const handleBeforeUnload = (event: BeforeUnloadEvent) => {
      if (isSaving) {
        event.preventDefault();
        event.returnValue = "Upload in progress — are you sure you want to leave?";
      }
    };
    if (isSaving) window.addEventListener("beforeunload", handleBeforeUnload);
    return () => window.removeEventListener("beforeunload", handleBeforeUnload);
  }, [isSaving]);

  return (
    <>
      {/* Upload Button */}
      <div className="flex-1 p-1 bg-gray-100 mt-1 flex justify-center">
        <button
          onClick={handleClick}
          disabled={isSaving || isSaved}
          className={`relative w-48 py-2 text-lg font-semibold rounded-xl shadow-lg overflow-hidden transition-all 
            ${isSaving || isSaved
              ? "bg-gray-300 text-gray-700 cursor-not-allowed"
              : "bg-blue-600 hover:bg-blue-700 text-white"}
`}
        >
          <span className="relative z-10">
            {isSaving ? `Saving... ${progress}%` : isSaved ? "Saved ✅" : "Save to Server"}
          </span>

          {/* Progress overlay */}
          <div
            className="absolute top-0 left-0 h-full transition-all ease-linear duration-300"
            style={{
              width: `${progress}%`,
              background: "linear-gradient(135deg, #2563eb 0%, #22d3ee 100%)",
            }}
          ></div>
        </button>
      </div>

      {/* Terminal Modal */}
      <TerminalModal
        isOpen={isTerminalOpen}
        logs={[...logs, ""]}
        onClose={() => setIsTerminalOpen(false)}
      />
      <div ref={logsEndRef} />
    </>
  );
}
