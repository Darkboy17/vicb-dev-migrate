'use client';

import React, { useEffect, useState, useRef } from 'react';
import { Loader2 } from 'lucide-react';
import FrameMatchViewer from './FrameMatchViewer';

interface Props {
    onHashesGenerated: (hashes: string[]) => void;  // callback to parent
    onStatusChange: (status: string) => void;
    file: File | null;
    inspectorId: string;
    sellerId: string;
    days?: number | 'undefined';     // ⬅️ make optional
    video_count?: number | 'undefined';    // ⬅️ new prop
    onClose: () => void;
    onManualPass: () => void;
    onSuccess: () => void;
}

/**
 * Displays an overlay dialog that checks for duplicate videos.
 * Shows a spinner while checking and handles "failed" cases with a manual pass option.
 */
export default function CheckDuplicateDialog({
    onHashesGenerated,
    onStatusChange,
    file,
    inspectorId,
    sellerId,
    days,
    video_count,
    onClose,
    onManualPass,
    onSuccess,
}: Props) {
    const [loading, setLoading] = useState(true);
    const [status, setStatus] = useState<string>("");
    const [description, setDescription] = useState('');
    const [localHashes, setLocalHashes] = useState<string[]>([]);
    const [showFrameViewer, setShowFrameViewer] = useState(false);
    const [matchedFrames, setMatchedFrames] = useState<Array<any>>([]);
    const hasRunRef = useRef(false);

    useEffect(() => {
        if (localHashes.length > 0) {
            // send hashes up whenever they change
            onHashesGenerated(localHashes);
        }
    }, [localHashes, onHashesGenerated]);


    useEffect(() => {
        if (status) onStatusChange(status);
    }, [status, onStatusChange]);

    useEffect(() => {
        if (hasRunRef.current) return; // prevent double run in React Strict Mode
        hasRunRef.current = true;

        if (!file) return;

        const checkDuplicate = async () => {
            try {
                const formData = new FormData();
                formData.append('file', file);
                formData.append('inspector_id', inspectorId);
                formData.append('seller_id', sellerId);

                console.log('Checking duplicate with criteria:', { days, video_count });

                // Send only the relevant criterion
                if (days !== undefined) formData.append('days', days.toString());
                if (video_count !== undefined) formData.append('video_count', video_count.toString());

                console.log("FormData entries:");
                formData.forEach((value, key) => {
                    console.log(` - ${key}: ${value}`);
                });

                const token = localStorage.getItem("accessToken");

                const response = await fetch('/api/checkDuplicate', {
                    method: 'POST',
                    headers: {
                        Authorization: `Bearer ${token}`,
                    },
                    body: formData,
                });

                const result = await response.json();
                console.log('Duplicate check result:', result);

                setDescription(result.description || '');
                setLocalHashes(result.new_hashes || []);
                setMatchedFrames(result.matched_pairs || []);
                setStatus(result.status);

                if (result.status === 'failed') {
                    setStatus('failed');
                } else {
                    setStatus('passed');
                }
            } catch (error) {
                console.error('Error checking duplicate:', error);
                setStatus('failed');
            } finally {
                setLoading(false);
            }
        };

        checkDuplicate();
    }, [file, inspectorId, sellerId, days, video_count]);

    const handleCloseViewer = () => {
        setShowFrameViewer(false);  
    };

    const handleClose = () => {
        setMatchedFrames([]); // clear old frames
        onClose();            // call parent callback
    };

    const handleManualPass = () => {
        setMatchedFrames([]); // clear old frames
        onManualPass();       // call parent callback
    };

    return (
        <div className="fixed inset-0 bg-black bg-opacity-60 flex items-center justify-center z-50">
            <div className="bg-white p-8 rounded-2xl shadow-xl w-[420px] text-center transform transition-all scale-100">
                {loading || status === 'checking' ? (
                    <>
                        <Loader2 className="animate-spin h-10 w-10 text-blue-600 mx-auto mb-4" />
                        <p className="text-gray-700 font-medium text-lg">
                            Checking if video was already analyzed in the past…
                        </p>
                    </>
                ) : status && (
                    <>
                        <p className={`${status === 'failed' ? 'text-red-600' : 'text-green-600'} font-semibold text-md mb-3`}>
                            {description}
                        </p>
                        {status === 'failed' && (
                            <p
                                className="text-blue-600 underline cursor-pointer hover:text-blue-800 transition-colors"
                                role="button"
                                title="Open FrameMatchViewer"
                                onClick={() => setShowFrameViewer(!showFrameViewer)}
                            >
                                Details
                            </p>
                        )}

                        <p className="text-gray-900 font-semibold mb-6">
                            {`${status === 'failed' ? 'Do you want to continue analyzing anyway?' : 'Do you want to proceed with analysis?'} `}
                        </p>
                        <div className="flex justify-center gap-4">
                            <button
                                onClick={handleManualPass}
                                className="bg-blue-600 text-white px-6 py-2 rounded-lg hover:bg-blue-700 transition-all shadow-md"
                            >
                                Yes
                            </button>
                            <button
                                onClick={handleClose}
                                className="bg-gray-200 text-gray-800 px-6 py-2 rounded-lg hover:bg-gray-300 transition-all shadow-sm"
                            >
                                No
                            </button>
                        </div>
                    </>
                )}
            </div>
            {showFrameViewer && (
                            <div className="mt-4">
                                <FrameMatchViewer matchedFrames={matchedFrames}
                                  onClose={handleCloseViewer}
                                 />
                            </div>
                        )}
        </div>
    );
}