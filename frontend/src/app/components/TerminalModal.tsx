import React, { useEffect, useRef } from "react";

interface TerminalModalProps {
    isOpen: boolean;
    logs: string[];
    onClose: () => void;
}


const TerminalModal = ({ isOpen, onClose, logs }: TerminalModalProps) => {
    if (!isOpen) return null;

    return (
        <div className="fixed inset-0 bg-black/50 flex items-center justify-center z-50">
            <div className="bg-gray-900 text-green-400 font-mono rounded-lg shadow-lg w-full max-w-2xl h-96 flex flex-col border border-green-600">
                {/* Header */}
                <div className="flex justify-between items-center px-4 py-2 bg-gray-800 border-b border-green-600">
                    <h2 className="text-sm font-semibold">Upload Progress Terminal</h2>
                    <button
                        onClick={onClose}
                        className="text-green-400 hover:text-red-400 transition-colors text-lg"
                    >
                        ✖
                    </button>
                </div>

                {/* Log Area */}
                <div className="flex-1 overflow-y-auto p-3 text-sm">
                    {logs.length === 0 ? (
                        <p className="text-gray-500">Waiting for progress...</p>
                    ) : (
                        logs.map((log, idx) => (
                            <div key={idx} className="whitespace-pre-wrap">
                                {log}
                            </div>
                        ))
                    )}
                </div>
            </div>
        </div>
    );
};

export default TerminalModal;