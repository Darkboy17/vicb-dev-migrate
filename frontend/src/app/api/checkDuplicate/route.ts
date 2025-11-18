import { NextRequest, NextResponse } from 'next/server';
import axios from 'axios';

/**
 * Handles duplicate video check by forwarding the request to the Flask backend.
 * Accepts form data including video file, inspector_id, seller_id, and days.
 * @returns {Promise<NextResponse>} - The response from the backend API.
 */
export async function POST(req: NextRequest): Promise<NextResponse> {
    try {
        // Extract form data from the incoming request
        const formData = await req.formData();

        // Get file and other form fields
        const file = formData.get('file') as File;
        const inspector_id = formData.get('inspector_id') as string;
        const seller_id = formData.get('seller_id') as string;
        const days = formData.get('days') as string; // days from the frontend dropdown/input
        const video_count = formData.get('video_count') as string; // video_count from the frontend dropdown/input

        if (!file) {
            return NextResponse.json({ error: 'No file provided' }, { status: 400 });
        }

        // Convert file to Buffer
        const fileBuffer = Buffer.from(await file.arrayBuffer());

        // Create new FormData for Axios (Node environment)
        const axiosFormData = new FormData();
        axiosFormData.append('file', new Blob([fileBuffer]), file.name);

        // Append other form fields
        if (inspector_id) axiosFormData.append('inspector_id', inspector_id);
        if (seller_id) axiosFormData.append('seller_id', seller_id);
        if (days) axiosFormData.append('days', days);
        if (video_count) axiosFormData.append('video_count', video_count);

        // Get Firebase token from headers
        const authHeader = req.headers.get("authorization"); // "Bearer <token>"

        // Forward request to Flask backend
        const response = await axios.post(
            `${process.env.NEXT_PUBLIC_API_URL}/api/video/check-duplicate`,
            axiosFormData,
            {
                headers: {
                    Authorization: authHeader || "",
                    'Content-Type': 'multipart/form-data',
                },
                timeout: 10 * 60 * 1000, // 10 minutes timeout
            }
        );

        // Return backend response
        return NextResponse.json(response.data, { status: response.status });

    } catch (error: any) {
        console.error('Error communicating with backend (checkDuplicate):', error);

        if (error.response) {
            return NextResponse.json(error.response.data, { status: error.response.status });
        }

        return NextResponse.json({ error: 'Request failed' }, { status: 500 });
    }
}