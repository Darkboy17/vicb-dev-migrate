// Modal.js
'use client';
import React from 'react';

interface ModalProps {
    title: string;
    show: boolean;
    onClose: () => void;
    isMinimized: boolean;
    onMinimize: (minimized: boolean) => void;
    children: React.ReactNode;
}

export default function Modal({
    title,
    show,
    onClose,
    isMinimized,
    onMinimize,
    children,
}: ModalProps) {
    if (!show) return null;

    return (
        <div
            className={`fixed inset-0 z-50 flex items-center justify-center p-4 transition-all duration-300 ${isMinimized ? 'bg-transparent pointer-events-none' : 'bg-black bg-opacity-50'
                }`}
        >
            <div
                className={`bg-white rounded-lg shadow-lg transition-all duration-300 ${isMinimized
                        ? 'fixed bottom-4 right-4 w-64 h-12 cursor-pointer'
                        : 'max-w-2xl w-full max-h-[90vh] overflow-y-auto'
                    }`}
                onClick={() => isMinimized && onMinimize(false)}
            >
                <div className="flex items-center justify-between p-4 border-b">
                    <h2 className="text-lg font-semibold truncate">
                        {isMinimized ? `${title} (Minimized)` : title}
                    </h2>
                    <div className="flex items-center space-x-3">
                        {/* Minimize Button */}
                        <button
                            onClick={(e) => {
                                e.stopPropagation();
                                onMinimize(!isMinimized);
                            }}
                            className="text-gray-400 hover:text-gray-600 text-xl"
                            title={isMinimized ? 'Restore' : 'Minimize'}
                        >
                            {isMinimized ? '▢' : '–'}
                        </button>

                        {/* Close Button */}
                        <button
                            onClick={(e) => {
                                e.stopPropagation();
                                onClose();
                            }}
                            className="text-gray-400 hover:text-gray-600 text-xl"
                            title="Close"
                        >
                            ×
                        </button>
                    </div>
                </div>

                {!isMinimized && <div className="p-6">{children}</div>}
            </div>
        </div>
    );
}
