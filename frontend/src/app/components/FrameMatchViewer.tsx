import React from "react";

interface MatchedFrame {
  new_frame_index: number;
  old_video_id: string;
  old_frame_index: number;
  similarity: number;
  new_video_url: string; // should be a public URL
  old_video_url: string;
}

interface FrameMatchViewerProps {
  matchedFrames: MatchedFrame[];
  onClose: () => void;
}

const FrameMatchViewer: React.FC<FrameMatchViewerProps> = ({
  matchedFrames,
  onClose,
}) => {
  return (
    <div className="fixed inset-0 z-[9999] flex items-center justify-center bg-black/30">
      <div className="relative w-full max-w-5xl max-h-[95vh] bg-white rounded-2xl shadow-2xl overflow-hidden flex flex-col m-4">
        {/* Header */}
        <div className="flex justify-between items-center p-4 border-b bg-gray-100">
          <h2 className="text-xl font-semibold text-gray-800">
            Frame Match Viewer
          </h2>
          <button
            onClick={onClose}
            className="text-gray-600 hover:text-red-500 text-3xl font-bold leading-none"
          >
            &times;
          </button>
        </div>

        {/* Body */}
        <div className="flex-1 overflow-y-auto p-4">
          {matchedFrames.length === 0 ? (
            <p className="text-gray-500 text-center py-10">
              No matched frames available.
            </p>
          ) : (
            <div className="space-y-6">
              {matchedFrames.map((frame, idx) => (
                frame.similarity > 0 && (
                <div
                  key={idx}
                  className="grid grid-cols-1 md:grid-cols-2 gap-4 p-4 border rounded-lg bg-gray-50 shadow-sm"
                >
                  {/* New Video Frame */}
                  <div className="flex flex-col items-center w-full max-h-screen">
                    <h3 className="font-medium text-gray-700 mb-2 text-center">
                      New Video — Frame {frame.new_frame_index}
                    </h3>
                    <div className="w-full aspect-video bg-gray-200 flex items-center justify-center rounded-lg overflow-hidden">
                      {frame.new_video_url ? (
                        <img
                          src={frame.new_video_url}
                          alt={`New frame ${frame.new_frame_index}`}
                          className="w-full h-full object-contain"
                          loading="lazy"
                        />
                      ) : (
                        <span className="text-sm text-gray-500">
                          Frame preview unavailable
                        </span>
                      )}
                    </div>
                  </div>

                  {/* Old Video Frame */}
                  <div className="flex flex-col items-center w-full">
                    <h3 className="font-medium text-gray-700 mb-2 text-center">
                      Old Video ({frame.old_video_id}) — Frame{" "}
                      {frame.old_frame_index}
                    </h3>
                    <div className="w-full aspect-video bg-gray-200 flex items-center justify-center rounded-lg overflow-hidden">
                      {frame.old_video_url ? (
                        <img
                          src={frame.old_video_url}
                          alt={`Old frame ${frame.old_frame_index}`}
                          className="w-full h-full object-contain"
                          loading="lazy"
                        />
                      ) : (
                        <span className="text-sm text-gray-500">
                          Frame preview unavailable
                        </span>
                      )}
                    </div>
                  </div>

                  {/* Similarity Info */}
                  <div className="md:col-span-2 text-center mt-3">
                    <p className="text-gray-600 text-sm">
                      Similarity:{" "}
                      <span
                        className={`font-semibold ${
                          frame.similarity >= 0.8
                            ? "text-green-600"
                            : frame.similarity >= 0.6
                            ? "text-yellow-600"
                            : "text-red-600"
                        }`}
                      >
                        {frame.similarity}%
                      </span>
                    </p>
                  </div>
                </div>)
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  );
};

export default FrameMatchViewer;
