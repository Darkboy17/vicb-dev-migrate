"use client";


import React, { JSX } from "react";
import CheckItem from "./CheckItem";
import VideoTimeline from "./VideoTimeline";
import TextTimeline from "./DetectedTextsTimeline";
import SaveButton from "./SaveButton";


/**
 * Props for ResultPanel component.
 * @property {any} result - The result object containing validation data.
 * @property {function} [onSeek] - Optional callback function to handle seeking in the video.
 * @property {any} detection - The detection object containing video processing metadata.
 */
interface Props {
  hashes: string[];
  status: string;
  file: File | null;
  result: any;
  onSeek?: (timeInSeconds: number) => void;
  detection: any;
  showFootageSeekbar: boolean;
  onToggleFootageSeekbar: () => void;

  // ✅ New
  sellerId: string;
  inspectorId: string;
}


/**
 * @param result
 * @param detection
 * @param onSeek
 * @returns JSX.Element - The rendered ResultPanel component.
 */
export default function ResultPanel({
  hashes,
  status,
  file,
  result,
  detection,
  onSeek,
  showFootageSeekbar,
  onToggleFootageSeekbar,
  sellerId,
  inspectorId,
}: Props): JSX.Element {


  // Define supported resolutions for validation
  const supportedResolutions = ["1080x1920", "1440x2560", "2160x3840"];

  // Debugging logs to trace the values of result and detection
  //console.log("Rendering ResultPanel with result:", result);
  //console.log("Rendering ResultPanel with detection:", detection);


  // If no result is provided, show a message prompting the user to upload a video
  // This is useful for guiding users who haven't uploaded a video yet
  if (!result) {
    return (
      <div className="w-1/2 p-10 flex items-center justify-center text-gray-500 text-lg">
        Upload a video to inspect its quality.
      </div>
    );
  }


  // If detection is not available, show a loading message
  // This can happen if the video is still being processed
  if (!detection) {
    return (
      <div className="w-1/2 p-10 flex items-center justify-center text-gray-500 text-lg animate-fade-in-out">
        Processing & Inspecting video, please wait...
      </div>

    );
  }


  // Render the result panel with validation checks and video timeline
  // The panel displays the validation results, including pass/fail status,
  // duration, resolution, frame rate, aspect ratio, and detection results
  // A button to save the results to the server is also provided
  return (
    <div className="w-1/2 p-10 overflow-y-auto">

      <div className="bg-white p-6 rounded-lg shadow-lg border">
        <h2
          className={`text-2xl font-bold mb-4 ${result.status === "Pass" && detection?.policy_results?.detections === false ? "text-green-600" : "text-red-600"
            }`}
        >
          🧠 Result: {(result.status === "Pass" && detection?.policy_results?.detections === false) ? "Pass" : "Fail"}
        </h2>

        <div className="space-y-3">
          <h3 className="text-lg font-semibold text-gray-700">
            Validation Checklist
          </h3>
          <ul className="space-y-2">
            <CheckItem
              condition={
                parseFloat(result.duration) >= 10 &&
                parseFloat(result.duration) <= 60
              }
              label={`Duration between 10–60 secs (${result.duration} secs)`}
            />
            <CheckItem
              condition={result.sizeInMB <= 200}
              label={`File size ≤ 200 MB (${result.sizeInMB} MB)`}
            />
            <CheckItem
              condition={result.audio.status === "Pass"}
              label={`Audio: ${result.audio.status}`}
            />
            <CheckItem
              condition={supportedResolutions.includes(result.resolution)}
              label={`Resolution: one of ${supportedResolutions.join(", ")} (got ${result.resolution})`}
            />
            <CheckItem
              condition={parseFloat(result.frameRate) >= 30}
              label={`Frame rate ≥ 30 FPS (${result.frameRate})`}
            />
            <CheckItem
              condition={
                Math.abs(parseFloat(result.aspectRatio) - 0.5625) < 0.05
              }
              label={`Aspect ratio ≈ 9:16 (${result.aspectRatio})`}
            />
            <CheckItem
              condition={!detection.policy_results?.total_detections}
              label={`Detections (${detection.policy_results?.total_detections ?? 0} found)`}
            />
          </ul>
        </div>
      </div>

      <div className="flex-1 p-1 bg-gray-100 mt-6">
        {detection && <VideoTimeline
          video_duration={result.duration}
          policy_results={detection.policy_results}
          processing_metadata={detection.processing_metadata}
          onSeek={onSeek}
          showFootageSeekbar={showFootageSeekbar}
          onToggleFootageSeekbar={onToggleFootageSeekbar}
        />}
      </div>
      <div className="flex-1 p-1 bg-gray-100 mt-6">
        {detection && <TextTimeline
          video_duration={result.duration}
          detected_texts={detection.detected_texts}
          processing_metadata={detection.processing_metadata}
          onSeek={onSeek}
        />}
      </div>
      <div className="flex justify-center p-1 mt-3">
        {detection &&
          <SaveButton
            hashes={hashes}
            status={status}
            file={file}
            sellerId={sellerId}
            inspectorId={inspectorId}
          />
        }
      </div>
    </div>
  );
}