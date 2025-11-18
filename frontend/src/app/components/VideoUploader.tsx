"use client";

import VideoUploadPanel from "../components/VideoUploadPanel";
import ResultPanel from "../components/ResultPanel";
import "react-toastify/dist/ReactToastify.css";
import { useRef, useState } from "react";
import { toast } from "react-toastify";



/**
 * VideoUploader component that handles video file upload, conversion, and analysis.
 * It includes a file input for selecting videos, a preview of the selected video,
 * and buttons for uploading and converting the video.
 * It also displays the results of the upload and analysis.
 */
export default function VideoUploader() {


  // State to manage preview URL, upload result, detection result, and loading states
  // These states are used to control the UI and display results to the user
  const [file, setFile] = useState<File | null>(null);
  const [previewURL, setPreviewURL] = useState<string | null>(null);
  const [uploadResult, setuploadResult] = useState<any>(null);
  const [detectionResult, setdetectionResult] = useState<any>(null);
  const [loading, setLoading] = useState(false);
  const [converting, setConverting] = useState(false);
  const [analyzed, setAnalyzed] = useState(false);
  const fileInputRef = useRef<HTMLInputElement>(null);
  const videoRef = useRef<HTMLVideoElement>(null); // Add video reference

  const [showFootageSeekbar, setShowFootageSeekbar] = useState(false);

  const [sellerId, setSellerId] = useState<string>('');
  const [inspectorId, setInspectorId] = useState<string>('');

  const [newHashes, setNewHashes] = useState<string[]>([]);
  const [status, setStatus] = useState<string>("");

  const handleHashesGenerated = (hashes: string[]) => {
    setNewHashes(hashes);
    console.log("✅ Hashes received in VideoUploader:", hashes);
  };

  const handleStatusChange = (statusValue: string) => {
    setStatus(statusValue);
  };


  // Function to handle file input change event
  // It checks the file type, sets the file state, and creates a preview URL
  const handleFileChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const selected = e.target.files?.[0];
    const allowedTypes = ["video/mp4", "video/quicktime"];

    if (!selected) return;

    if (!allowedTypes.includes(selected.type)) {
      toast.error("Invalid file type. Please upload only MP4 or MOV videos.");
      if (fileInputRef.current) fileInputRef.current.value = "";
      return;
    }

    setFile(selected);
    setPreviewURL(URL.createObjectURL(selected));
    setuploadResult(null);
    setAnalyzed(false);
  };


  // Function to handle video conversion for non-MP4 files
  // It sends the selected video file to the backend for conversion
  const handleConvert = async () => {
    if (!file) return;

    setConverting(true);
    const formData = new FormData();
    formData.append("file", file);

    try {
      const response = await fetch(`${process.env.NEXT_PUBLIC_API_URL}/api/video/convert`, {
        method: "POST",
        body: formData,
      });

      if (!response.ok) {
        const error = await response.json();
        toast.error("Conversion failed: " + error?.error || "Unknown error");
        return;
      }

      const blob = await response.blob();
      const convertedFile = new File([blob], file.name.replace(/\.\w+$/, ".mp4"), {
        type: "video/mp4",
      });

      // Create a new object URL for the converted video
      const convertedUrl = URL.createObjectURL(blob);

      // Clear the previous preview URL if it exists
      if (previewURL) {
        URL.revokeObjectURL(previewURL);
      }

      setPreviewURL(convertedUrl);
      setFile(convertedFile);
      toast.success("Video converted successfully!");

    } catch (error) {
      toast.error("Error during conversion");
      console.error("Conversion error:", error);
    } finally {
      setConverting(false);
    }
  };


  // Function to handle video upload and analysis
  const handleUpload = async (): Promise<void> => {
    if (!file) return;
    setLoading(true);
    setuploadResult(null);
    setdetectionResult(null);
    setAnalyzed(false);

    try {
      const formData = new FormData();
      formData.append("file", file);

      const token = localStorage.getItem("accessToken");

      const res = await fetch("/api/uploadAndAnalyze", {
        method: "POST",
        headers: {
          Authorization: `Bearer ${token}`,
        },
        body: formData,
      });

      const data = await res.json();

      setuploadResult(data);
      setAnalyzed(true);

      //console.log("Upload and analysis result:", data);

      // ✅ Now trigger detect only if status is "Pass"
      if (data?.status === "Pass" || data?.status === "Fail") {
        console.log("Video attributes validation done, proceeding with detection...", data);
        await handleDetect(data); // await if you want it to finish before UI updates
      }

    } catch (err) {
      toast.error("Failed to upload video. Please try again.");
    } finally {
      setLoading(false);
    }
  };


  // Function to handle video detection
  const handleDetect = async (uploadData: any): Promise<void> => {
    if (!file) return;
    setLoading(true);
    setdetectionResult(null);

    const token = localStorage.getItem("accessToken");

    try {
      const formData = new FormData();
      formData.append("file", file);

      // Append status from previous upload step
      formData.append("status", uploadData.status); // or whatever key you want

      const res = await fetch("/api/detect", {
        method: "POST",
        headers: {
          Authorization: `Bearer ${token}`,
        },
        body: formData,
      });

      const data = await res.json();
      setdetectionResult(data);
      setAnalyzed(true);
    } catch (err) {
      toast.error("Failed to upload video. Please try again.");
    } finally {
      setLoading(false);
    }
  };


  // Function to handle seeking in the video
  // It sets the current time of the video element to the specified time in seconds
  const handleSeek = (timeInSeconds: number) => {
    if (videoRef.current) {
      videoRef.current.currentTime = timeInSeconds;
    }
  };


  // Render the VideoUploader component
  return (
    <div className="flex h-screen w-full bg-zinc-50 text-gray-800 font-sans">
      <VideoUploadPanel
        onStatusChange={handleStatusChange}
        onHashesGenerated={handleHashesGenerated}
        file={file}
        previewURL={previewURL}
        loading={loading}
        analyzed={analyzed}
        onFileChange={handleFileChange}
        onUpload={handleUpload}
        onConvert={handleConvert}
        fileInputRef={fileInputRef}
        videoRef={videoRef}
        showFootageSeekbar={showFootageSeekbar}
        duplicateFootage={detectionResult?.policy_results?.duplicate_footage ?? []}
        onSellerIdChange={setSellerId}
        onInspectorIdChange={setInspectorId}
      />


      <ResultPanel
        hashes={newHashes}
        status={status}
        file={file}
        result={uploadResult}
        detection={detectionResult}
        onSeek={handleSeek}
        showFootageSeekbar={showFootageSeekbar}
        onToggleFootageSeekbar={() => setShowFootageSeekbar(prev => !prev)}
        sellerId={sellerId}
        inspectorId={inspectorId}
      />

    </div>
  );
}
