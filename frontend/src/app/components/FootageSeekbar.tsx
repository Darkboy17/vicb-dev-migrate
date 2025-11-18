import React, { useEffect, useState } from "react";

interface FootageMarker {
  start: number;
  end: number;
  label: string;
  color: string;
}

interface FootageSeekbarProps {
  videoRef: React.RefObject<HTMLVideoElement | null>;
  duplicateFootage: Array<{
    original: { start: number; end: number };
    repeats: Array<{ start: number; end: number }>;
  }>;
  duration?: number; // 👈 external duration override
}

const FootageSeekbar: React.FC<FootageSeekbarProps> = ({
  videoRef,
  duplicateFootage,
  duration,
}) => {
  // 👇 internal fallback for duration if not provided
  const [internalDuration, setInternalDuration] = useState<number>(0);
  const [markers, setMarkers] = useState<FootageMarker[]>([]);

  const effectiveDuration = duration ?? internalDuration;

  // ✅ sync duration when metadata is loaded
  useEffect(() => {
    const v = videoRef?.current;
    if (!v) return;

    const handleLoaded = () => {
      if (!duration) {
        setInternalDuration(v.duration || 0);
      }
    };

    v.addEventListener("loadedmetadata", handleLoaded);
    return () => v.removeEventListener("loadedmetadata", handleLoaded);
  }, [videoRef, duration]);

  // ✅ build markers whenever data changes
  useEffect(() => {
    if (!duplicateFootage || effectiveDuration <= 0) return;

    const built: FootageMarker[] = [];
    duplicateFootage.forEach((f) => {
      built.push({
        start: f.original.start,
        end: f.original.end,
        label: "Original Clip",
        color: "bg-blue-500",
      });

      f.repeats.forEach((r) => {
        built.push({
          start: r.start,
          end: r.end,
          label: "Duplicate Clip",
          color: "bg-red-500",
        });
      });
    });

    setMarkers(built);
  }, [duplicateFootage, effectiveDuration]);


  // jump video to time
  const handleSeek = (time: number) => {
    if (videoRef?.current) {
      videoRef.current.currentTime = time;
      videoRef.current.pause(); // ensure it does not autoplay
    }
  };


  return (
    <div className="relative w-full h-6 bg-gray-300 rounded mt-5">
      {effectiveDuration > 0 &&
        markers.map((m, idx) => {
          const left = `${(m.start / effectiveDuration) * 100}%`;
          const width = `${((m.end - m.start) / effectiveDuration) * 100}%`;

          return (
            <div
              key={idx}
              className={`absolute top-0 h-full ${m.color} rounded cursor-pointer`}
              style={{ left, width }}
              title={`${m.label}: ${m.start}s - ${m.end}s`}
            >
              {/* Label */}
              <span
                className="absolute -top-6 text-xs text-black bg-white rounded px-1 shadow whitespace-nowrap"
                style={{ left: "50%", transform: "translateX(-50%)" }}
              >
                {m.label}
              </span>

              {/* Seek start */}
              <div
                className="absolute top-0 left-0 w-2 h-full bg-black/40 cursor-pointer"
                onClick={() => handleSeek(m.start)}
                title={`Jump to ${m.start}s`}
              />
              {/* Seek end */}
              <div
                className="absolute top-0 right-0 w-2 h-full bg-black/40 cursor-pointer"
                onClick={() => handleSeek(m.end)}
                title={`Jump to ${m.end}s`}
              />
            </div>
          );
        })}
    </div>
  );
};

export default FootageSeekbar;
