import React, { useState, useRef } from "react";


/**
 * Detection Props
 * This interface defines the structure of a detection object
 * that contains information about detected items in a video.
 * It includes details such as source, timestamp, detection type,
 * description, text, logos, brand mentions, category, and score.
 */
type Detection = {
  source: string;
  timestamp: string;
  detection?: string | Record<string, any>;
  description?: {
    en?: string;
    ko?: string;
  };
  text?: string;
  logos?: string[];
  brand_mentions?: string[];
  category:
  | "logo"
  | "character"
  | "text"
  | "qr_code"
  | "mosaic_or_blur"
  | "parcel_label"
  | "border"
  | "keyword"
  | "static_image"
  | "watermark"
  | "minor";
  score?: number;
  keyword?: string; // Add keyword property
  context?: string; // Add context property
};


/**
 * TimelineProps interface defines the properties for the VideoTimeline component.
 * It includes policy results, processing metadata, a callback for seeking in the video,
 * and an optional reference to a video element.
 */
type TimelineProps = {
  video_duration: number;
  policy_results?: {
    logos?: {
      banned_logos_found: Detection[];
    };
    characters?: {
      banned_characters_found: Detection[];
    };
    texts?: {
      banned_text_found: Array<{
        source: string;
        timestamp: string;
        text: string;
        description: {
          en?: string;
          ko?: string;
        };
        brand_mentions: string[];
      }>;
    };
    qr_codes?: {
      detected_qr_codes: Detection[];
    };
    mosaics_or_blurs?: {
      detected_mosaics: Detection[];
    };
    parcel_labels?: {
      detected_labels: Detection[];
    };
    duplicate_footage?: Array<{
      original: {
        "start": number;
        "end": number;
      },
      repeats: Array<{
        "start": number;
        "end": number;
      }>;
    }>;
    borders?: {
      status: string;
      reason: string;
      flagged_ratio: number;
      detected_borders: Array<{
        frame: number;
        description: {
          en?: string;
          ko?: string;
        };
      }>;
    };
    keyword_restrictions?: Array<{
      keyword: string;
      context: string;
      description: {
        en?: string;
        ko?: string;
      };
      timestamp: string; // You might need to add this if not present
      source?: string; // You might need to add this if not present
    }>;

    static_images?: {
      detected_static_images: Detection[];
    };
    watermarks?: {
      status: string;
      reason: string;
      banned_watermarks: Array<{
        source: string;
        timestamp: string;
        detection: Record<string, any>;
      }>;
      banned_software_detected: Array<{

      }>;
    };
    minors_detected?: {
      status: string;
      reason: string;
      detected_minors: Array<{
        source: string;
        timestamp: string;
        detection?: Record<string, any>;
        score?: number;
      }>;
    };
  };
  processing_metadata?: {
    total_processing_time?: string;
    frames_processed?: number;
    frames_failed?: number;
  };


  onSeek?: (timeInSeconds: number) => void;
  videoRef?: React.RefObject<HTMLVideoElement | null>;
  showFootageSeekbar: boolean;
  onToggleFootageSeekbar: (show: boolean) => void;
};


/**
 * Colors object defines the background colors for different detection categories.
 * Each key corresponds to a category and its value is a Tailwind CSS class for styling
 * the timeline markers.
 * @property {string} logo - Background color for logo detections.
 * @property {string} character - Background color for character detections.
 * @property {string} text - Background color for text detections.
 * @property {string} qr_code - Background color for QR code detections.
 * @property {string} mosaic_or_blur - Background color for mosaic or blur detections.
 * @property {string} parcel_label - Background color for parcel label detections.
 * @property {string} static_image - Background color for static image detections.
 */

const colors = {
  logo: "bg-red-500",
  character: "bg-blue-500",
  text: "bg-green-500",
  qr_code: "bg-purple-500",
  mosaic_or_blur: "bg-yellow-400",
  parcel_label: "bg-pink-500",
  border: "bg-gradient-to-r from-blue-800 via-yellow-300 to-red-500",
  keyword: "bg-rose-300", // Add color for keyword
  static_image: "bg-gray-500",
  watermark: "bg-cyan-500",
  minor: "bg-amber-500",
};



/**
 * 
 * @param timestamp - A string representing a timestamp in the format "X" or "Xs" where X is a number.
 * This function extracts the number of seconds from the timestamp string.
 * If the string does not match the expected format, it returns 0.
 * @returns The number of seconds extracted from the timestamp.
 */
const getSeconds = (timestamp: string): number => {
  const match = timestamp.match(/^(\d+)(s)?$/);
  return match ? parseInt(match[1]) : 0;
};


/**
 * @param video_duration - The total duration of the video in seconds.
 * @param policy_results - An object containing policy results with various detections.
 * @param processing_metadata - Metadata about the video processing, including total processing time.
 * @param onSeek - A callback function to seek the video to a specific time in seconds.
 * @param videoRef - An optional reference to a video element for direct manipulation.
 * @returns A JSX element representing the video timeline.
 */
const VideoTimeline: React.FC<TimelineProps> = ({
  video_duration,
  policy_results,
  processing_metadata,
  onSeek,
  videoRef,
  showFootageSeekbar,
  onToggleFootageSeekbar
}) => {

  // State to manage the selected marker for displaying details
  // and a reference to the timeline element for click handling.
  const [selectedMarker, setSelectedMarker] = useState<Detection | null>(null);
  const timelineRef = useRef<HTMLDivElement>(null);


  // for debugging purposes
  //console.log("VideoTimeline policy_results:", policy_results);
  console.log("Processing Metadata:", processing_metadata);


  // Calculate the maximum time in seconds from all detections
  const maxTime = video_duration || 0;


  // Calculate appropriate tick interval based on video duration
  const getTickInterval = () => {
    if (maxTime <= 10) return 1; // Show every second for short videos
    if (maxTime <= 30) return 5; // Show every 5 seconds for medium videos
    if (maxTime <= 120) return 10; // Show every 10 seconds for longer videos
    return 20; // Show every 20 seconds for very long videos
  };


  // Calculate the number of ticks to display on the timeline
  const tickInterval = getTickInterval();
  const numberOfTicks = Math.ceil(maxTime / tickInterval) + 1;


  // Combine all detections from different categories into a single array
  // Each detection is mapped to include a description and category for easier handling.
  const allDetections: Detection[] = [
    ...(policy_results?.logos?.banned_logos_found ?? []).map((d) => ({
      ...d,
      description:
        typeof d.detection === "string"
          ? d.detection
          : d.detection?.description,
      category: "logo" as const,
    })),
    ...(policy_results?.characters?.banned_characters_found ?? []).map((d) => ({
      ...d,
      description:
        typeof d.detection === "string"
          ? d.detection
          : d.detection?.description,
      category: "character" as const,
    })),
    ...(policy_results?.texts?.banned_text_found ?? []).map((d) => ({
      source: d.source,
      timestamp: d.timestamp,
      description: d.description,
      text: d.text,
      brand_mentions: d.brand_mentions,
      category: "text" as const,
    })),
    ...(policy_results?.qr_codes?.detected_qr_codes ?? []).map((d) => ({
      ...d,
      description:
        typeof d.detection === "string"
          ? d.detection
          : d.detection?.description,
      category: "qr_code" as const,
    })),
    ...(policy_results?.mosaics_or_blurs?.detected_mosaics ?? []).map((d) => ({
      ...d,
      description:
        typeof d.detection === "string"
          ? d.detection
          : d.detection?.description,
      category: "mosaic_or_blur" as const,
    })),
    ...(policy_results?.parcel_labels?.detected_labels ?? []).map((d) => ({
      ...d,
      description:
        typeof d.detection === "string"
          ? d.detection
          : d.detection?.description,
      category: "parcel_label" as const,
    })),
    ...(policy_results?.borders?.detected_borders ?? []).map((d) => ({
      source: "Custom Algorithm",
      timestamp: `${d.frame}s`, // convert frame index to "Xs"
      category: "border" as const,
      description: d.description,
    })),
    // Add keyword detections
    ...((policy_results?.keyword_restrictions ?? []).map((d) => {
      // Convert MM:SS format to seconds format
      const convertToSeconds = (timeString: string): string => {
        if (timeString.includes(':')) {
          const [minutes, seconds] = timeString.split(':').map(Number);
          return `${minutes * 60 + seconds}s`;
        }
        // If already in seconds format, return as-is
        return timeString;
      };

      return {
        source: d.source || "audio",
        timestamp: convertToSeconds(d.timestamp),
        description: d.description,
        keyword: d.keyword,
        context: d.context,
        category: "keyword" as const,
      };
    })),


    ...(policy_results?.static_images?.detected_static_images ?? []).map((d) => ({
      ...d,
      description:
        typeof d.detection === "string"
          ? d.detection
          : d.detection?.description,
      category: "static_image" as const,
    })),

    // Add watermark detections
    ...(policy_results?.watermarks?.banned_watermarks ?? []).map((d) => ({
      source: d.source,
      timestamp: d.timestamp,
      detection: d.detection,
      category: "watermark" as const,
    })),
    // Add minor detections
    ...(policy_results?.minors_detected?.detected_minors ?? []).map((d) => ({
      source: d.source,
      timestamp: d.timestamp,
      detection: d.detection,
      score: d.score,
      category: "minor" as const,
    })),
  ];


  // Group detections by their timestamp for easier rendering of markers
  // This creates an object where each key is a timestamp and the value is an array of detections at that timestamp.
  const groupedByTimestamp: { [timestamp: string]: Detection[] } = {};


  // Populate the groupedByTimestamp object
  // Each detection is added to the array corresponding to its timestamp.
  allDetections.forEach((det) => {
    if (!groupedByTimestamp[det.timestamp]) {
      groupedByTimestamp[det.timestamp] = [];
    }
    groupedByTimestamp[det.timestamp].push(det);
  });


  // Handle marker click events
  // This function sets the selected marker and seeks the video to the corresponding time.
  const handleMarkerClick = (detection: Detection) => {

    const seconds = getSeconds(detection.timestamp);
    setSelectedMarker(detection);

    if (onSeek) {
      onSeek(seconds);
    } else if (videoRef?.current) {
      videoRef.current.currentTime = seconds;
      videoRef.current.play().catch((e) => console.error("Playback error:", e));
    }

  };


  // Handle clicks on the timeline bar
  // This function calculates the clicked position in seconds and seeks the video or calls the onSeek callback.
  const handleTimelineClick = (e: React.MouseEvent<HTMLDivElement>) => {

    if (!timelineRef.current) return;

    const rect = timelineRef.current.getBoundingClientRect();
    const clickPosition = e.clientX - rect.left;
    const percentage = clickPosition / rect.width;
    const seconds = Math.floor(percentage * maxTime);

    if (onSeek) {
      onSeek(seconds);
    } else if (videoRef?.current) {
      videoRef.current.currentTime = seconds;
    }

  };


  // Render the video timeline component
  // It includes a title, processing metadata, a timeline bar with markers,
  // a visual legend for detection categories, and details of the selected marker.
  return (
    <div className="w-full p-6 bg-gray-100 rounded-xl shadow-md">
      <div className="flex justify-between items-center mb-4">
        <h2 className="text-xl font-semibold">Video Timeline</h2>
        {processing_metadata && (
          <div className="text-sm text-gray-600">
            Processed in: {processing_metadata.total_processing_time}
          </div>
        )}
      </div>

      {/* Timeline Bar */}
      <div
        ref={timelineRef}
        className="relative h-24 bg-white w-full rounded-md shadow-inner overflow-x-auto border cursor-pointer"
        onClick={handleTimelineClick}
      >
        {/* Time ticks - now using the calculated interval */}
        <div className="absolute top-0 left-0 w-full h-full z-0 flex">
          {Array.from({ length: numberOfTicks }).map((_, i) => {
            const seconds = i * tickInterval;
            const leftPercent = (seconds / maxTime) * 100;

            return (
              <div
                key={i}
                className="absolute h-full"
                style={{
                  left: `${leftPercent}%`,
                  borderLeft: '1px solid #d1d5db', // gray-300
                }}
              >
                <span className="absolute -bottom-0 left-1/2 transform -translate-x-1/2 text-xs text-gray-500">
                  {seconds}s
                </span>
              </div>
            );
          })}
        </div>

        {/* Markers - keep the existing implementation */}
        <div className="absolute top-0 left-0 w-full h-full z-10">
          {Object.entries(groupedByTimestamp).map(([timestamp, detections]) => {
            const leftPercent = (getSeconds(timestamp) / maxTime) * 100;

            return detections.map((detection, index) => {
              const color = colors[detection.category];
              const title = `${detection.category} @ ${timestamp}\n${detection.description || detection.text || ""}`;

              return (
                <div
                  key={`${timestamp}-${index}`}
                  className={`absolute w-2 h-4 ${color} rounded-sm border-gray-500 cursor-pointer hover:scale-110 transition duration-150`}
                  style={{
                    left: `${leftPercent}%`,
                    top: `${10 + index * 15}px`,
                  }}
                  title={title}
                  onClick={(e) => {
                    e.stopPropagation();
                    handleMarkerClick(detection);
                  }}
                />
              );
            });
          })}
        </div>

      </div>

      {/* Visual Legend */}
      <div className="mt-4 flex flex-wrap gap-4 text-sm">
        <div className="flex items-center gap-2">
          <div className="w-3 h-3 rounded-full bg-red-500" />
          Banned Logos
        </div>
        <div className="flex items-center gap-2">
          <div className="w-3 h-3 rounded-full bg-blue-500" />
          Banned Characters
        </div>
        <div className="flex items-center gap-2">
          <div className="w-3 h-3 rounded-full bg-green-500" />
          Banned Text
        </div>
        <div className="flex items-center gap-2">
          <div className="w-3 h-3 rounded-full bg-purple-500" />
          QR Codes
        </div>
        <div className="flex items-center gap-2">
          <div className="w-3 h-3 rounded-full bg-yellow-400" />
          Mosaics / Blurs
        </div>
        <div className="flex items-center gap-2">
          <div className="w-3 h-3 rounded-full bg-pink-500" />
          Parcel Labels
        </div>
        {policy_results?.duplicate_footage && policy_results.duplicate_footage.length > 0 && (
          <div
            className="flex items-center gap-2 cursor-pointer hover:underline hover:border-1 p-1 hover:bg-gray-300 rounded-sm"
            onClick={() => onToggleFootageSeekbar(!showFootageSeekbar)}
          >
            <div className="w-3 h-3 rounded-full bg-fuchsia-800" />
            Duplicate Footages
          </div>)}
        <div className="flex items-center gap-2">
          <div className="w-3 h-3 rounded-full bg-gradient-to-r from-red-500 via-yellow-300 to-blue-500" />
          Borders
        </div>

        <div className="flex items-center gap-2">
          <div className="w-3 h-3 rounded-full bg-rose-300" />
          Banned Keywords
        </div>
        <div className="flex items-center gap-2">
          <div className="w-3 h-3 rounded-full bg-gray-500" />
          Static Images
        </div>
        <div className="flex items-center gap-2">
          <div className="w-3 h-3 rounded-full bg-cyan-500" />
          Banned Watermarks
        </div>
        <div className="flex items-center gap-2">
          <div className="w-3 h-3 rounded-full bg-amber-500" />
          Minors Detected
        </div>
      </div>

      {/* Selected Marker Details */}
      {selectedMarker && (
        <div className="mt-6 p-4 border-l-4 border-blue-600 bg-white rounded-md shadow shadow-blue-100">
          <h3 className="text-md font-semibold mb-3 text-blue-700">
            {selectedMarker.category.toUpperCase()} DETECTED @{" "}
            {selectedMarker.timestamp}
          </h3>

          <div className="grid grid-cols-2 gap-4">
            {/* Left Column */}
            <div>
              {selectedMarker.source && (
                <p className="text-sm text-gray-700 mb-2">
                  <span className="font-medium text-gray-600">Source:</span>{" "}
                  {selectedMarker.source}
                </p>
              )}

              {selectedMarker.timestamp && (
                <p className="text-sm text-gray-700 mb-2">
                  <span className="font-medium text-gray-600">Timestamp:</span>{" "}
                  {selectedMarker.timestamp}
                </p>
              )}

              {selectedMarker.score && (
                <p className="text-sm text-gray-700 mb-2">
                  <span className="font-medium text-gray-600">Confidence:</span>{" "}
                  {(selectedMarker.score * 100).toFixed(1)}%
                </p>
              )}
            </div>

            {/* Right Column */}
            <div>
              {selectedMarker.text && (
                <p className="text-sm text-gray-700 mb-2">
                  <span className="font-medium text-gray-600">Text:</span>{" "}
                  {selectedMarker.text}
                </p>
              )}

              {typeof selectedMarker.description === "object" ? (
                <div className="space-y-1 text-sm text-gray-700">
                  {selectedMarker.description.en && (
                    <p>
                      <span className="font-medium text-gray-600">EN:</span>{" "}
                      {selectedMarker.description.en}
                    </p>
                  )}
                  {selectedMarker.description.ko && (
                    <p>
                      <span className="font-medium text-gray-600">KO:</span>{" "}
                      {selectedMarker.description.ko}
                    </p>
                  )}
                </div>
              ) : (
                <p className="text-sm text-gray-700 mb-2">
                  <span className="font-medium text-gray-600">
                    Description:
                  </span>{" "}
                  {selectedMarker.description}
                </p>
              )}
            </div>
          </div>

          {/* Brand Mentions */}
          {selectedMarker.brand_mentions &&
            selectedMarker.brand_mentions.length > 0 && (
              <div className="mt-3">
                <p className="text-sm font-medium text-gray-600">
                  Banned Brands:
                </p>
                <div className="flex flex-wrap gap-2 mt-1">
                  {selectedMarker.brand_mentions.map((brand, index) => (
                    <span
                      key={index}
                      className="px-2 py-1 bg-red-100 text-red-800 text-xs rounded-full"
                    >
                      {brand}
                    </span>
                  ))}
                </div>
              </div>
            )}

          {/* Raw Detection Data (dev only) */}
          {selectedMarker.detection && (
            <div className="mt-4 text-xs">
              <p className="text-gray-600 font-semibold mb-1">
                Raw detection data:
              </p>
              <pre className="p-3 bg-gray-100 border border-gray-300 rounded-md text-gray-800 overflow-auto max-h-64 whitespace-pre-wrap">
                {JSON.stringify(selectedMarker.detection, null, 2)}
              </pre>
            </div>
          )}

        </div>
      )}

    </div>
  );
};

export default VideoTimeline;
