'use client';

import React, { useEffect, useState } from 'react';
import { Loader2 } from 'lucide-react';
import FootageSeekbar from './FootageSeekbar';
import CheckDuplicateDialog from './CheckDuplicateDialog';

interface Props {
    file: File | null;
    previewURL: string | null;
    loading: boolean;
    analyzed: boolean;
    onFileChange: (e: React.ChangeEvent<HTMLInputElement>) => void;
    onUpload: (criteria: { mode: 'days' | 'videos'; value: number; sellerId: string }) => void;
    onConvert: () => Promise<void>;
    fileInputRef: React.RefObject<HTMLInputElement | null>;
    videoRef: React.RefObject<HTMLVideoElement | null>;
    showFootageSeekbar: boolean;
    duplicateFootage?: Array<{
        original: { start: number; end: number };
        repeats: Array<{ start: number; end: number }>;
    }>;
    onSellerIdChange: (sellerId: string) => void;
    onInspectorIdChange: (inspectorId: string) => void;
    onHashesGenerated: (hashes: string[]) => void;
    onStatusChange: (status: string) => void;
}

export default function VideoUploadPanel({
    file,
    previewURL,
    loading,
    analyzed,
    onFileChange,
    onUpload,
    onConvert,
    fileInputRef,
    videoRef,
    showFootageSeekbar = false,
    duplicateFootage,
    onSellerIdChange,
    onInspectorIdChange,
    onHashesGenerated,
    onStatusChange,
}: Props) {
    const [converting, setConverting] = useState(false);
    const [sellerId, setSellerId] = useState('');
    const [criteriaMode, setCriteriaMode] = useState<'days' | 'videos'>('days');
    const [criteriaValue, setCriteriaValue] = useState<number>(7);
    const [showDialog, setShowDialog] = useState(false);
    const [newHashes, setNewHashes] = useState<string[]>([]);
    const [status, setStatus] = useState<string>("");

    const inspectorId =
        typeof window !== 'undefined' ? localStorage.getItem('authEmail') || '' : '';

    useEffect(() => {
        onInspectorIdChange(inspectorId);
    }, [inspectorId]);

    const getVideoMimeType = (file: File | null): string => {
        if (!file) return 'video/mp4';
        const type = file.type.toLowerCase();
        if (type === 'video/quicktime' || file.name.toLowerCase().endsWith('.mov'))
            return 'video/mp4';
        return type || 'video/mp4';
    };

    const canBrowserPlay = (file: File | null): boolean => {
        if (!file) return false;
        const video = document.createElement('video');
        return ['probably', 'maybe'].includes(video.canPlayType(getVideoMimeType(file)));
    };

    const handleConvertClick = async () => {
        setConverting(true);
        try {
            await onConvert();
        } catch (err) {
            console.error('Conversion error:', err);
        } finally {
            setConverting(false);
        }
    };

    const handleAnalyzeClick = () => {
        if (!file || !sellerId.trim()) return;
        setShowDialog(true);
    };

    const handleSellerChange = (e: React.ChangeEvent<HTMLInputElement>) => {
        const value = e.target.value.replace(/\D/g, '');
        setSellerId(value);
        onSellerIdChange(value);
    };

    const handleHashesGenerated = (hashes: string[]) => {
        setNewHashes(hashes);
        console.log("✅ Hashes received from CheckDuplicateDialog:", hashes);
        onHashesGenerated(hashes); // lift up to VideoUploader
    };

    const handleStatusChange = (statusValue: string) => {
        setStatus(statusValue);
        console.log("Status update from CheckDuplicateDialog:", statusValue);
        onStatusChange(statusValue); // send up to VideoUploader
    };

    const isPlayable = typeof window !== 'undefined' && canBrowserPlay(file);

    return (
        <div className="w-1/2 bg-white p-8 flex flex-col items-center justify-center shadow-lg border-r border-gray-200 relative">
            <h1 className="text-4xl font-extrabold bg-gradient-to-r from-blue-600 to-purple-600 text-transparent bg-clip-text mb-6">
                Video Inspection Conveyor Belt
            </h1>

            {/* Upload field */}
            <input
                ref={fileInputRef}
                type="file"
                accept="video/mp4,video/quicktime"
                onChange={onFileChange}
                className="mb-4 file:mr-4 file:py-2 file:px-4 file:rounded file:border-0 file:text-sm file:font-semibold file:bg-blue-50 file:text-blue-700 hover:file:bg-blue-100"
            />

            {/* Preview */}
            {previewURL && isPlayable && (
                <>
                    <video
                        ref={videoRef}
                        controls
                        src={previewURL}
                        className="max-w-full max-h-[600px] mb-2 rounded shadow-lg"
                        key={previewURL}
                    />
                    {showFootageSeekbar && (
                        <FootageSeekbar
                            videoRef={videoRef}
                            duplicateFootage={duplicateFootage || []}
                            duration={videoRef.current?.duration}
                        />
                    )}
                </>
            )}

            {/* Seller ID & Criteria */}
            {file && (
                <div className="mt-4 flex flex-col items-center gap-4 w-full max-w-md">
                    <div className="flex flex-col items-left justify-between gap-4 w-full">
                        {/* Seller ID */}
                        <div className="flex items-center gap-2 flex-1">
                            <label htmlFor="sellerId" className="font-semibold text-gray-700 whitespace-nowrap">
                                Seller ID
                            </label>
                            <input
                                required
                                id="sellerId"
                                type="text"
                                inputMode="numeric"
                                pattern="[0-9]*"
                                value={sellerId}
                                onChange={handleSellerChange}
                                className="w-full border border-gray-300 rounded px-2 py-1 focus:outline-none focus:ring-2 focus:ring-blue-500"
                            />
                        </div>

                        {/* Criteria */}
                        <div className="flex items-center gap-2 flex-1">
                            <label className="font-semibold text-gray-700 whitespace-nowrap">
                                Duplicate Check Criteria
                            </label>
                            <select
                                value={criteriaMode}
                                onChange={(e) =>
                                    setCriteriaMode(e.target.value as 'days' | 'videos')
                                }
                                className="border border-gray-300 rounded px-2 py-1 focus:outline-none focus:ring-2 focus:ring-blue-500"
                            >
                                <option value="days">Days</option>
                                <option value="videos">Videos</option>
                            </select>
                            <input
                                id="criteriaValue"
                                type="number"
                                min={0}
                                value={criteriaValue}
                                onChange={(e) => setCriteriaValue(Number(e.target.value))}
                                className="w-20 border border-gray-300 rounded px-2 py-1 text-center focus:outline-none focus:ring-2 focus:ring-blue-500"
                            />
                        </div>
                    </div>

                    {/* Analyze Button */}
                    <button
                        onClick={handleAnalyzeClick}
                        disabled={
                            !file || !sellerId.trim() || criteriaValue < 0 || loading || analyzed
                        }
                        className="bg-blue-600 text-white px-6 py-2 rounded hover:bg-blue-700 disabled:bg-gray-400 flex items-center gap-2"
                    >
                        {loading ? (
                            <>
                                <Loader2 className="animate-spin h-5 w-5" />
                                <span>Analyzing...</span>
                            </>
                        ) : (
                            'Analyze Video'
                        )}
                    </button>
                </div>
            )}

            {/* Duplicate Check Dialog */}
            {showDialog && (
                <CheckDuplicateDialog
                    onHashesGenerated={handleHashesGenerated}
                    onStatusChange={handleStatusChange}
                    file={file}
                    inspectorId={inspectorId}
                    sellerId={sellerId}
                    days={criteriaMode === 'days' ? criteriaValue : 'undefined'}
                    video_count={criteriaMode === 'videos' ? criteriaValue : 'undefined'}
                    onClose={() => setShowDialog(false)}
                    onManualPass={() => {
                        setShowDialog(false);
                        onUpload({ mode: criteriaMode, value: criteriaValue, sellerId });
                    }}
                    onSuccess={() => {
                        onUpload({ mode: criteriaMode, value: criteriaValue, sellerId });
                        setShowDialog(false);
                    }}
                />
            )}
        </div>
    );
}
