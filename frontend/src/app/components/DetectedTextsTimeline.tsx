import React, { useState, useRef } from "react";

/**
 * Text Detection Props
 * This interface defines the structure of a text detection object
 * that contains information about detected texts in a video.
 */
type TextDetection = {
    source: string;
    timestamp: string;
    detection: {
        text: string;
        brand_mentions: string[];
        description: {
            en?: string;
            ko?: string;
        };
    };
};


/**
 * TimelineProps interface defines the properties for the TextTimeline component.
 */
type TimelineProps = {
    video_duration: number;
    detected_texts?: TextDetection[];
    processing_metadata?: {
        total_processing_time?: string;
        frames_processed?: number;
        frames_failed?: number;
    };
    onSeek?: (timeInSeconds: number) => void;
    videoRef?: React.RefObject<HTMLVideoElement | null>;
};


/**
 * Color for text detections
 */
const textColor = "bg-green-500";


/**
 * Extracts seconds from timestamp string
 */
const getSeconds = (timestamp: string): number => {
    const match = timestamp.match(/^(\d+)(s)?$/);
    return match ? parseInt(match[1]) : 0;
};

/**
 * Text Timeline Component
 */
const TextTimeline: React.FC<TimelineProps> = ({
    video_duration,
    detected_texts = [],
    onSeek,
    videoRef,
}) => {
    const [selectedMarker, setSelectedMarker] = useState<TextDetection | null>(null);
    const timelineRef = useRef<HTMLDivElement>(null);

    // Calculate the maximum time in seconds
    const maxTime = video_duration || 0;

    // Filter out empty detections (text is empty string)
    const nonEmptyDetections = detected_texts.filter(detection =>
        detection.detection.text && detection.detection.text.trim() !== ""
    );

    // Calculate appropriate tick interval based on video duration
    const getTickInterval = () => {
        if (maxTime <= 10) return 1;
        if (maxTime <= 30) return 5;
        if (maxTime <= 120) return 10;
        return 20;
    };

    const tickInterval = getTickInterval();
    const numberOfTicks = Math.ceil(maxTime / tickInterval) + 1;

    // Group detections by timestamp
    const groupedByTimestamp: { [timestamp: string]: TextDetection[] } = {};

    nonEmptyDetections.forEach((det) => {
        if (!groupedByTimestamp[det.timestamp]) {
            groupedByTimestamp[det.timestamp] = [];
        }
        groupedByTimestamp[det.timestamp].push(det);
    });

    // Handle marker click events
    const handleMarkerClick = (detection: TextDetection) => {
        const seconds = getSeconds(detection.timestamp);
        setSelectedMarker(detection);

        if (onSeek) {
            onSeek(seconds);
        } else if (videoRef?.current) {
            videoRef.current.currentTime = seconds;
            videoRef.current.play().catch((e) => console.error("Playback error:", e));
        }
    };

    // Handle timeline click events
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

    return (
        <div className="w-full p-6 bg-gray-100 rounded-xl shadow-md">
            <div className="flex justify-between items-center mb-4">
                <h2 className="text-xl font-semibold">Detected Texts</h2>
            </div>

            {/* Timeline Bar */}
            <div
                ref={timelineRef}
                className="relative h-24 bg-white w-full rounded-md shadow-inner overflow-x-auto border cursor-pointer"
                onClick={handleTimelineClick}
            >
                {/* Time ticks */}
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
                                    borderLeft: '1px solid #d1d5db',
                                }}
                            >
                                <span className="absolute -bottom-0 left-1/2 transform -translate-x-1/2 text-xs text-gray-500">
                                    {seconds}s
                                </span>
                            </div>
                        );
                    })}
                </div>

                {/* Text detection markers */}
                <div className="absolute top-0 left-0 w-full h-full z-10">
                    {Object.entries(groupedByTimestamp).map(([timestamp, detections]) => {
                        const leftPercent = (getSeconds(timestamp) / maxTime) * 100;

                        return detections.map((detection, index) => {
                            const title = `Text @ ${timestamp}\n${detection.detection.text}`;

                            return (
                                <div
                                    key={`${timestamp}-${index}`}
                                    className={`absolute w-2 h-4 ${textColor} rounded-sm border-gray-500 cursor-pointer hover:scale-110 transition duration-150`}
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
                    <div className="w-3 h-3 rounded-full bg-green-500" />
                    Detected Text
                </div>
            </div>

            {/* Selected Marker Details */}
            {selectedMarker && (
                <div className="mt-6 p-4 border-l-4 border-blue-600 bg-white rounded-md shadow shadow-blue-100">
                    <h3 className="text-md font-semibold mb-3 text-blue-700">
                        TEXT DETECTED @ {selectedMarker.timestamp}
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
                        </div>

                        {/* Right Column */}
                        <div>
                            {selectedMarker.detection.text && (
                                <p className="text-sm text-gray-700 mb-2">
                                    <span className="font-medium text-gray-600">Text:</span>{" "}
                                    {selectedMarker.detection.text}
                                </p>
                            )}

                            {selectedMarker.detection.description && (
                                <div className="space-y-1 text-sm text-gray-700">
                                    {selectedMarker.detection.description.en && (
                                        <p>
                                            <span className="font-medium text-gray-600">EN:</span>{" "}
                                            {selectedMarker.detection.description.en}
                                        </p>
                                    )}
                                    {selectedMarker.detection.description.ko && (
                                        <p>
                                            <span className="font-medium text-gray-600">KO:</span>{" "}
                                            {selectedMarker.detection.description.ko}
                                        </p>
                                    )}
                                </div>
                            )}
                        </div>
                    </div>

                    {/* Brand Mentions */}
                    {selectedMarker.detection.brand_mentions.length &&
                        selectedMarker.detection.brand_mentions.length > 0 && (
                            <div className="mt-3">
                                <p className="text-sm font-medium text-gray-600">
                                    Brand Mentions:
                                </p>
                                <div className="flex flex-wrap gap-2 mt-1">
                                    {selectedMarker.detection.brand_mentions.map((brand, index) => (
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

                    {/* Raw Detection Data */}
                    <div className="mt-4 text-xs">
                        <p className="text-gray-600 font-semibold mb-1">
                            Raw detection data:
                        </p>
                        <pre className="p-3 bg-gray-100 border border-gray-300 rounded-md text-gray-800 overflow-auto max-h-64 whitespace-pre-wrap">
                            {JSON.stringify(selectedMarker.detection, null, 2)}
                        </pre>
                    </div>
                </div>
            )}
        </div>
    );
};

export default TextTimeline;