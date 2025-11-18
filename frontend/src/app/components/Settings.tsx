"use client";

import { shouldRefreshImmediately, refreshAccessToken, setToken } from "@/utils/auth";
import { useState, useEffect } from "react";
import { toast } from "react-toastify";

interface SettingsProps {
    onClose?: () => void;
    onSave?: () => void;
    onMinimize?: () => void;
    onRestore?: () => void;
    minimized?: boolean;
}

interface SettingsData {
    bannedEditingSoftwares: string[];
    bannedBrands: string[];
}

export default function Settings({ onClose, onMinimize, onRestore, minimized }: SettingsProps) {
    const [activeTab, setActiveTab] = useState<"softwares" | "brands" | "videoUpload">("softwares");
    const [loading, setLoading] = useState(true);
    const [saving, setSaving] = useState(false);
    const [settings, setSettings] = useState<SettingsData>({
        bannedEditingSoftwares: [],
        bannedBrands: []
    });
    const [softwareInput, setSoftwareInput] = useState("");
    const [brandInput, setBrandInput] = useState("");
    const [saveStatus, setSaveStatus] = useState<{ [key: string]: 'idle' | 'saving' | 'success' | 'error' }>({
        softwares: 'idle',
        brands: 'idle'
    });
    const [selectedFiles, setSelectedFiles] = useState<File[]>([]);
    const [fileErrors, setFileErrors] = useState<Record<string, string>>({});

    const [uploadProgress, setUploadProgress] = useState<number>(0);
    const [uploading, setUploading] = useState(false);
    const [sellerIds, setSellerIds] = useState<Record<number, string>>({});
    const [logs, setLogs] = useState<string[]>([]);
    const [saved, setSaved] = useState(false);





    const inspectorId = typeof window !== 'undefined' ? localStorage.getItem('authEmail') || '' : '';

    const allSellerIdsFilled =
        selectedFiles &&
        Array.from(selectedFiles).every((_, index) => sellerIds[index] && sellerIds[index].trim() !== "");



    // Fetch settings from backend
    useEffect(() => {
        fetchSettings();
    }, []);

    const fetchSettings = async () => {
        try {
            setLoading(true);
            const token = localStorage.getItem('accessToken');

            const response = await fetch(`${process.env.NEXT_PUBLIC_API_URL}/api/settings/banned-softwares`, {
                headers: {
                    'Authorization': `Bearer ${token}`
                }
            });

            if (!response.ok) {
                throw new Error('Failed to fetch softwares');
            }

            const softwaresData = await response.json();

            // Fetch brands
            const brandsResponse = await fetch(`${process.env.NEXT_PUBLIC_API_URL}/api/settings/banned-brands`, {
                headers: {
                    'Authorization': `Bearer ${token}`
                }
            });

            if (!brandsResponse.ok) {
                throw new Error('Failed to fetch brands');
            }

            const brandsData = await brandsResponse.json();

            setSettings({
                bannedEditingSoftwares: softwaresData.banned_editing_softwares || [],
                bannedBrands: brandsData.banned_brands || []
            });

            setSoftwareInput(softwaresData.banned_editing_softwares?.join(", ") || "");
            setBrandInput(brandsData.banned_brands?.join(", ") || "");
        } catch (error) {
            console.error('Error fetching settings:', error);
            toast.error('Failed to load settings');
        } finally {
            setLoading(false);
        }
    };

    const handleSaveSoftwares = async () => {
        await saveSettings('softwares', softwareInput, "Editing softwares");
    };

    const handleSaveBrands = async () => {
        await saveSettings('brands', brandInput, "Brands");
    };

    const appendLog = (message: string) => {
        setLogs((prev) => [...prev, message]);
        console.log(message);
    };


    const handleBulkVideoUpload = async () => {
        if (!selectedFiles || selectedFiles.length === 0) {
            toast.error("No files selected!");
            return;
        }

        if (saving) return;
        if (!allSellerIdsFilled) {
            toast.warning("Please fill all Seller IDs before uploading.");
            return;
        }

        setUploading(true);
        setLogs(["🚀 Starting bulk upload process..."]);
        setUploadProgress(0);

        try {
            // 1. Freeze token
            const frozenToken = await prepareValidToken(appendLog);

            const totalFiles = selectedFiles.length;

            // 2. Serial upload each file using modular functions
            for (let i = 0; i < totalFiles; i++) {
                const file = selectedFiles[i];
                const sellerId = sellerIds[i];

                await uploadSingleFile(
                    file,
                    sellerId,
                    inspectorId,
                    i,
                    totalFiles,
                    frozenToken,
                    appendLog,
                    setUploadProgress,
                    setFileErrors
                );
            }

            appendLog("✅ All uploads completed!");
            toast.success("All files uploaded successfully!");

        } catch (error: any) {
            console.error("Stream error:", error);
            appendLog(`❌ Stream error: ${error.message || error}`);
            toast.error("Failed to connect to backend stream");
        } finally {
            setSaving(false);
            setSaved(true);
            setUploading(false);
        }
    };

    // ================================================================
    // PROCESS STREAM CHUNKS (SSE-LIKE)
    // ================================================================
    const processStream = async (
        reader: ReadableStreamDefaultReader,
        decoder: TextDecoder,
        file: File,
        index: number,
        totalFiles: number,
        appendLog: any,
        setUploadProgress: any,
        setFileErrors: any
    ) => {
        let isDuplicate = false;

        while (true) {
            const { value, done } = await reader.read();
            if (done) break;

            const chunk = decoder.decode(value, { stream: true });
            const matches = chunk.match(/data:\s*(.*)/g);

            if (matches) {
                for (const line of matches) {
                    const json = line.replace("data:", "").trim();

                    try {
                        const data = JSON.parse(json);

                        // Duplicate detection
                        if (data.status === "duplicate") {
                            appendLog(`⚠️ Duplicate detected for ${file.name}`);
                            setFileErrors((prev: any) => ({
                                ...prev,
                                [file.name]: data.message,
                            }));

                            isDuplicate = true;
                            reader.cancel();
                            break;
                        }

                        // Update progress
                        if (data.percent !== undefined) {
                            const overallPercent = Number(
                                (((index + data.percent / 100) / totalFiles) * 100).toFixed(2)
                            );
                            setUploadProgress(overallPercent);
                        }

                        if (data.message) appendLog(`🟢 ${data.message}`);

                        if (data.file && data.percent === 100) {
                            appendLog(`✅ Completed upload for ${data.file}`);
                        }
                    } catch {
                        appendLog(`⚙️ ${json}`);
                    }
                }
            } else {
                appendLog(`🌀 Stream chunk received: ${chunk}`);
            }

            if (isDuplicate) break;
        }

        if (!isDuplicate) appendLog(`🎉 Finished processing ${file.name}`);

        return isDuplicate;
    };

    // ================================================================
    // UPLOAD A SINGLE FILE
    // ================================================================
    const uploadSingleFile = async (
        file: File,
        sellerId: string,
        inspectorId: string,
        index: number,
        totalFiles: number,
        frozenToken: string,
        appendLog: any,
        setUploadProgress: any,
        setFileErrors: any
    ) => {
        appendLog(`📦 Uploading file ${index + 1}/${totalFiles}: ${file.name}`);

        const formData = new FormData();
        formData.append("file", file);
        formData.append("seller_id", sellerId);
        formData.append("inspector_id", inspectorId);

        // Call backend
        const response = await fetch(`/api/settingsBulkUpload`, {
            method: "POST",
            headers: { Authorization: `Bearer ${frozenToken}` },
            body: formData,
        });

        if (!response.body) {
            throw new Error(`No stream found from backend for ${file.name}`);
        }

        appendLog(`📡 Connected to backend stream for ${file.name}`);
        const reader = response.body.getReader();
        const decoder = new TextDecoder();

        // Stream reading
        return await processStream(
            reader,
            decoder,
            file,
            index,
            totalFiles,
            appendLog,
            setUploadProgress,
            setFileErrors
        );
    };

    // ================================================================
    // PREPARE & FREEZE TOKEN
    // ================================================================
    const prepareValidToken = async (appendLog: any) => {
        appendLog("🔐 Preparing token...");

        let token = localStorage.getItem("accessToken");

        if (!token || shouldRefreshImmediately()) {
            appendLog("🔁 Token expiring soon — refreshing once before uploads...");
            const data = await refreshAccessToken();
            setToken(data.access_token, data.expires_in);

            if (data.refresh_token) {
                localStorage.setItem("refreshToken", data.refresh_token);
            }

            token = data.access_token;
            appendLog("✅ Token refreshed — freezing token for all uploads");
        }

        // ❄️ FROZEN TOKEN — NO CHANGES DURING STREAMS
        return token;
    };



    const saveSettings = async (type: 'softwares' | 'brands', input: string, displayName: string) => {
        try {
            setSaveStatus(prev => ({ ...prev, [type]: 'saving' }));
            const token = localStorage.getItem('accessToken');
            const items = input.split(',').map(item => item.trim()).filter(Boolean);

            const endpoint = type === 'softwares'
                ? `${process.env.NEXT_PUBLIC_API_URL}/api/settings/banned-softwares`
                : `${process.env.NEXT_PUBLIC_API_URL}/api/settings/banned-brands`;

            const body = type === 'softwares'
                ? { softwares: items }
                : { brands: items };

            const response = await fetch(endpoint, {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json',
                    'Authorization': `Bearer ${token}`
                },
                body: JSON.stringify(body)
            });

            if (!response.ok) {
                const errorData = await response.json();
                throw new Error(errorData.error || 'Failed to save settings');
            }

            const result = await response.json();

            // Update local state
            if (type === 'softwares') {
                setSettings(prev => ({
                    ...prev,
                    bannedEditingSoftwares: result.banned_editing_softwares || items
                }));
            } else {
                setSettings(prev => ({
                    ...prev,
                    bannedBrands: result.banned_brands || items
                }));
            }

            // Set success status
            setSaveStatus(prev => ({ ...prev, [type]: 'success' }));

            // Reset success status after 2 seconds
            setTimeout(() => {
                setSaveStatus(prev => ({ ...prev, [type]: 'idle' }));
            }, 2000);

            //onSave?.();

        } catch (error: any) {
            console.error('Error saving settings:', error);
            setSaveStatus(prev => ({ ...prev, [type]: 'error' }));

            // Reset error status after 3 seconds
            setTimeout(() => {
                setSaveStatus(prev => ({ ...prev, [type]: 'idle' }));
            }, 3000);
        }
    };

    const formatInput = (input: string) => {
        return input.split(',')
            .map(item => item.trim())
            .filter(Boolean)
            .join(', ');
    };

    const handleInputBlur = (type: 'softwares' | 'brands') => {
        if (type === 'softwares') {
            setSoftwareInput(formatInput(softwareInput));
        } else {
            setBrandInput(formatInput(brandInput));
        }
    };

    const handleSellerIdChange = (index: any, value: string) => {
        setSellerIds((prev) => ({
            ...prev,
            [index]: value,
        }));
    };

    const handleFileChange = (e: React.ChangeEvent<HTMLInputElement>) => {
        const files = Array.from(e.target.files || []); // Convert FileList to Array
        if (!files.length) return;
        setSelectedFiles(files);

        // Reset all upload session states
        setUploading(false);
        setUploadProgress(0);
        setLogs([]);
        setSaving(false);
        setSaved(false);

        // Update selected files for new upload
        setSelectedFiles(files);
        setSellerIds(new Array(files.length).fill("")); // Reset seller IDs if needed
    };


    if (loading) {
        return (
            <div className="flex items-center justify-center p-8">
                <div className="w-6 h-6 border-2 border-blue-500 border-t-transparent rounded-full animate-spin"></div>
                <span className="ml-2 text-gray-600">Loading settings...</span>
            </div>
        );
    }


    return (
        <>
            {!minimized ? (
                <div className="relative bg-white rounded-lg shadow mt-1  overflow-hidden">
                    <div className="flex items-center justify-between p-6 border-b">
                        <h2 className="text-lg font-semibold">Settings</h2>
                        <div className="flex items-center justify-center space-x-3">

                            {/* Minimize button */}
                            <button
                                onClick={() => {
                                    onMinimize?.(); // delegate to parent
                                }}
                                className="mt-2 text-gray-400 hover:text-gray-600"
                                title="Minimize"
                            >

                                <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                                    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M20 12H4" />
                                </svg>
                            </button>
                            <button
                                onClick={onClose}
                                className="text-gray-400 hover:text-gray-600 text-3xl"
                            >
                                ×
                            </button>
                        </div>
                    </div>


                    {/* Original Settings Content */}
                    <div className="bg-white rounded-lg shadow">
                        {/* Tabs */}
                        <div className="border-b border-gray-200">
                            <nav className="flex -mb-px">
                                <button
                                    onClick={() => setActiveTab("softwares")}
                                    className={`py-4 px-6 font-medium text-sm border-b-2 transition-colors ${activeTab === "softwares"
                                        ? "border-blue-500 text-blue-600"
                                        : "border-transparent text-gray-500 hover:text-gray-700 hover:border-gray-300"
                                        }`}
                                >
                                    Banned Editing Softwares
                                </button>
                                <button
                                    onClick={() => setActiveTab("brands")}
                                    className={`py-4 px-6 font-medium text-sm border-b-2 transition-colors ${activeTab === "brands"
                                        ? "border-blue-500 text-blue-600"
                                        : "border-transparent text-gray-500 hover:text-gray-700 hover:border-gray-300"
                                        }`}
                                >
                                    Banned Brands
                                </button>

                                <button
                                    onClick={() => setActiveTab("videoUpload")}
                                    className={`py-4 px-6 font-medium text-sm border-b-2 transition-colors ${activeTab === "videoUpload"
                                        ? "border-blue-500 text-blue-600"
                                        : "border-transparent text-gray-500 hover:text-gray-700 hover:border-gray-300"
                                        }`}
                                >
                                    Bulk Video Upload
                                </button>
                            </nav>
                        </div>

                        {/* Tab Content */}
                        <div className="p-6">
                            {activeTab === "softwares" && (
                                <div>
                                    <div className="flex items-center justify-between mb-4">
                                        <label htmlFor="software-input" className="block text-sm font-medium text-gray-700">
                                            Banned Editing Softwares (comma-separated)
                                        </label>
                                        <button
                                            onClick={() => setSoftwareInput("Adobe Premiere Pro, Final Cut Pro, DaVinci Resolve, After Effects, iMovie, Windows Movie Maker, Sony Vegas Pro, Blender, OBS Studio, Camtasia")}
                                            className="text-xs px-3 py-1 bg-gray-100 text-gray-600 rounded hover:bg-gray-200 transition"
                                        >
                                            Load Example
                                        </button>
                                    </div>

                                    <textarea
                                        id="software-input"
                                        value={softwareInput}
                                        onChange={(e) => setSoftwareInput(e.target.value)}
                                        onBlur={() => handleInputBlur('softwares')}
                                        placeholder="Adobe Premiere Pro, Final Cut Pro, DaVinci Resolve, After Effects, iMovie..."
                                        rows={8}
                                        className="w-full px-3 py-2 border border-gray-300 rounded-md focus:outline-none focus:ring-2 focus:ring-blue-500 focus:border-blue-500 resize-none font-mono text-sm"
                                    />

                                    <div className="mt-2 text-sm text-gray-500">
                                        {softwareInput.split(',').filter(item => item.trim()).length} softwares entered
                                        {settings.bannedEditingSoftwares.length > 0 && (
                                            <span className="ml-2 text-green-600">
                                                ({settings.bannedEditingSoftwares.length} currently active on server)
                                            </span>
                                        )}
                                    </div>

                                    <button
                                        onClick={handleSaveSoftwares}
                                        disabled={saving || !softwareInput.trim() || saveStatus.softwares === 'success' || saveStatus.softwares === 'saving'}
                                        className="mt-4 px-6 py-2 bg-blue-500 text-white rounded-md hover:bg-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-500 focus:ring-offset-2 disabled:opacity-50 disabled:cursor-not-allowed transition-colors flex items-center gap-2"
                                    >
                                        {saveStatus.softwares === 'saving' ? (
                                            <>
                                                <span className="inline-block w-4 h-4 border-2 border-white border-t-transparent rounded-full animate-spin"></span>
                                                Saving...
                                            </>
                                        ) : saveStatus.softwares === 'success' ? (
                                            <>
                                                <svg className="w-5 h-5 text-green-400" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                                                    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M5 13l4 4L19 7" />
                                                </svg>
                                                Saved!
                                            </>
                                        ) : saveStatus.softwares === 'error' ? (
                                            <>
                                                <svg className="w-5 h-5 text-red-400" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                                                    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M6 18L18 6M6 6l12 12" />
                                                </svg>
                                                Failed
                                            </>
                                        ) : (
                                            'Save Editing Softwares'
                                        )}
                                    </button>
                                </div>
                            )}

                            {activeTab === "brands" && (
                                <div>
                                    <div className="flex items-center justify-between mb-4">
                                        <label htmlFor="brand-input" className="block text-sm font-medium text-gray-700">
                                            Banned Brands (comma-separated)
                                        </label>
                                        <button
                                            onClick={() => setBrandInput("Nike, Adidas, Apple, Samsung, Sony, Microsoft, Google, Amazon, Coca-Cola, McDonald's")}
                                            className="text-xs px-3 py-1 bg-gray-100 text-gray-600 rounded hover:bg-gray-200 transition"
                                        >
                                            Load Example
                                        </button>
                                    </div>

                                    <textarea
                                        id="brand-input"
                                        value={brandInput}
                                        onChange={(e) => setBrandInput(e.target.value)}
                                        onBlur={() => handleInputBlur('brands')}
                                        placeholder="Nike, Adidas, Apple, Samsung, Sony, Microsoft..."
                                        rows={8}
                                        className="w-full px-3 py-2 border border-gray-300 rounded-md focus:outline-none focus:ring-2 focus:ring-blue-500 focus:border-blue-500 resize-none font-mono text-sm"
                                    />

                                    <div className="mt-2 text-sm text-gray-500">
                                        {brandInput.split(',').filter(item => item.trim()).length} brands entered
                                        {settings.bannedBrands.length > 0 && (
                                            <span className="ml-2 text-green-600">
                                                ({settings.bannedBrands.length} currently active on server)
                                            </span>
                                        )}
                                    </div>


                                    {/* For brands tab */}
                                    <button
                                        onClick={handleSaveBrands}
                                        disabled={saving || !brandInput.trim() || saveStatus.brands === 'success' || saveStatus.brands === 'saving'}
                                        className="mt-4 px-6 py-2 bg-blue-500 text-white rounded-md hover:bg-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-500 focus:ring-offset-2 disabled:opacity-50 disabled:cursor-not-allowed transition-colors flex items-center gap-2"
                                    >
                                        {saveStatus.brands === 'saving' ? (
                                            <>
                                                <span className="inline-block w-4 h-4 border-2 border-white border-t-transparent rounded-full animate-spin"></span>
                                                Saving...
                                            </>
                                        ) : saveStatus.brands === 'success' ? (
                                            <>
                                                <svg className="w-5 h-5 text-green-400" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                                                    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M5 13l4 4L19 7" />
                                                </svg>
                                                Saved!
                                            </>
                                        ) : saveStatus.brands === 'error' ? (
                                            <>
                                                <svg className="w-5 h-5 text-red-400" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                                                    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M6 18L18 6M6 6l12 12" />
                                                </svg>
                                                Failed
                                            </>
                                        ) : (
                                            'Save Brands'
                                        )}
                                    </button>
                                </div>
                            )}

                            {activeTab === "videoUpload" && (
                                <div>

                                    <label className="block text-sm font-medium text-gray-700 mb-2">
                                        Select Videos to Upload
                                    </label>

                                    <input
                                        type="file"
                                        multiple
                                        accept="video/*"
                                        onChange={(e) => handleFileChange(e)}
                                        className="block w-full text-sm text-gray-700 border border-gray-300 rounded-md cursor-pointer bg-white focus:outline-none p-2"
                                    />
                                    <div className="overflow-y-auto max-h-[400px] p-3 mt-4">
                                        {selectedFiles && selectedFiles.length > 0 && (
                                            <div className="mt-3 text-sm text-gray-700">
                                                {/* <p className="font-medium mb-2">{selectedFiles.length} file(s) selected:</p> */}

                                                {selectedFiles.map((file: any, index: number) => (
                                                    <div key={index} className="border-b last:border-0 pb-3 mb-2 flex flex-col">
                                                        <li className="flex justify-between items-center">
                                                            <span className=" max-w-[80%] font-light text-gray-800">{file.name}</span>
                                                            <span className="text-gray-400 text-xs">
                                                                {(file.size / (1024 * 1024)).toFixed(2)} MB
                                                            </span>

                                                        </li>
                                                        {fileErrors[file.name] && (
                                                            <p className="text-red-500 text-sm mt-1">{fileErrors[file.name]}</p>
                                                        )}

                                                        <input
                                                            type="text"
                                                            placeholder="Enter Seller ID"
                                                            value={sellerIds[index] || ""}
                                                            onChange={(e) => handleSellerIdChange(index, e.target.value)}
                                                            required
                                                            className="mt-2 p-1 border border-gray-300 rounded-md w-full focus:outline-none focus:ring-2 focus:ring-blue-500"
                                                        />
                                                    </div>
                                                ))}
                                            </div>
                                        )}


                                        {uploading && (
                                            <div className="mt-4 transition-opacity duration-700">
                                                {/* Progress bar */}
                                                <div className="w-full bg-gray-200 rounded-full h-3 overflow-hidden">
                                                    <div
                                                        className="bg-blue-500 h-3 transition-all duration-300"
                                                        style={{ width: `${uploadProgress}%` }}
                                                    />
                                                </div>
                                                <p className="text-sm text-gray-600 mt-1 text-center">
                                                    Uploading... {uploadProgress}%
                                                </p>

                                                {/* Smooth log list */}
                                                <div className="mt-4 h-24 overflow-hidden relative">
                                                    <ul className="absolute bottom-0 w-full flex flex-col items-center space-y-1 transition-all duration-700 ease-in-out">
                                                        {logs.slice(-4).map((log, index) => (
                                                            <li
                                                                key={index}
                                                                className={`
              text-xs text-gray-800 bg-gray-100 px-3 py-1 rounded-full shadow-sm
              transition-all duration-700 ease-in-out
              ${index === logs.slice(-4).length - 1
                                                                        ? 'opacity-100 translate-y-0'
                                                                        : 'opacity-70 -translate-y-2'
                                                                    }
            `}
                                                            >
                                                                {log}
                                                            </li>
                                                        ))}
                                                    </ul>
                                                </div>
                                            </div>
                                        )}
                                    </div>

                                    <div>
                                        <button
                                            onClick={handleBulkVideoUpload}
                                            disabled={!allSellerIdsFilled || uploading || !selectedFiles || selectedFiles.length === 0 || saved}
                                            className="mt-4 px-6 py-2 bg-blue-500 text-white rounded-md hover:bg-blue-600 
                       focus:outline-none focus:ring-2 focus:ring-blue-500 focus:ring-offset-2 
                       disabled:opacity-50 disabled:cursor-not-allowed flex items-center gap-2"
                                        >
                                            {uploading ? (
                                                <>
                                                    <span className="inline-block w-4 h-4 border-2 border-white border-t-transparent rounded-full animate-spin"></span>
                                                    Saving To Cloud...
                                                </>
                                            ) : (
                                                "Save Videos"
                                            )}
                                        </button>
                                    </div>

                                </div>
                            )}
                        </div>

                        {/* Current Settings Summary */}
                        <div className="bg-gray-50 px-6 py-4 border-t border-gray-200">
                            <h3 className="text-sm font-medium text-gray-700 mb-2">Current Active Settings</h3>
                            <div className="grid grid-cols-2 gap-4 text-xs">
                                <div>
                                    <span className="font-medium">Softwares:</span> {settings.bannedEditingSoftwares.length}
                                </div>
                                <div>
                                    <span className="font-medium">Brands:</span> {settings.bannedBrands.length}
                                </div>
                                {/* <div>
                        <span className="font-medium">Videos Uploaded:</span> {0}
                    </div> */}
                            </div>
                        </div>
                    </div>
                </div>
            ) : (
                // Mini toolbar when minimized
                <div
                    className="fixed bottom-4 right-4 bg-white shadow-lg rounded-full px-4 py-2 flex items-center gap-3 border border-gray-200 cursor-pointer transition-all hover:shadow-xl"
                    onClick={() => onRestore?.()}

                >
                    {/* Mini toolbar contents */}
                    <div className="flex items-center gap-2">
                        {/* Status indicator */}
                        {uploading ? (
                            <div className="relative w-10 h-10">
                                <div className="p-1 absolute inset-0 border-2 border-blue-500 border-t-transparent rounded-full animate-spin"></div>
                                <div className="mx-2 absolute inset-0 flex items-center justify-center text-[11px] font-bold text-gray-800">
                                    {Math.floor(uploadProgress)}%
                                </div>
                            </div>
                        ) : (
                            <svg
                                className="w-5 h-5 text-blue-500"
                                fill="none"
                                stroke="currentColor"
                                viewBox="0 0 24 24"
                            >
                                <path
                                    strokeLinecap="round"
                                    strokeLinejoin="round"
                                    strokeWidth={2}
                                    d="M12 6v6l4 2"
                                />
                            </svg>
                        )}

                        {/* Mini info */}
                        <span className="text-sm text-gray-700 font-medium">
                            {uploading
                                ? "Uploading..."
                                : activeTab === "videoUpload"
                                    ? "Bulk Upload"
                                    : activeTab === "brands"
                                        ? "Brands"
                                        : "Softwares"}
                        </span>
                    </div>

                    {/* Settings icon */}
                    <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                        <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2}
                            d="M10.325 4.317c.426-1.756 2.924-1.756 3.35 0a1.724 1.724 0 002.573 1.066c1.543-.94 3.31.826 2.37 2.37a1.724 1.724 0 001.065 2.572c1.756.426 1.756 2.924 0 3.35a1.724 1.724 0 00-1.066 2.573c.94 1.543-.826 3.31-2.37 2.37a1.724 1.724 0 00-2.572 1.065c-.426 1.756-2.924 1.756-3.35 0a1.724 1.724 0 00-2.573-1.066c-1.543.94-3.31-.826-2.37-2.37a1.724 1.724 0 00-1.065-2.572c-1.756-.426-1.756-2.924 0-3.35a1.724 1.724 0 001.066-2.573c-.94-1.543.826-3.31 2.37-2.37.996.608 2.296.07 2.572-1.065z" />
                        <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2}
                            d="M15 12a3 3 0 11-6 0 3 3 0 016 0z" />
                    </svg>
                </div>
            )}
        </>
    );

}