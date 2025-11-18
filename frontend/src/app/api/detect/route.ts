import { NextRequest, NextResponse } from 'next/server';
import axios from 'axios';



/**
 * Handles video file upload to the backend API.
 * This function processes the incoming request,
 * extracts the form data, and forwards it to the Flask backend for processing.
 * @returns {Promise<NextResponse>} - The response from the backend API.
 */
export async function POST(req: NextRequest): Promise<NextResponse> {

    try {

        // Extract form data from the request
        const formData = await req.formData();


        // Convert formData to a plain object for axios
        const file = formData.get('file') as File;
        const status = formData.get('status') as string;

        if (!file) {
            return NextResponse.json({ error: 'No file provided' }, { status: 400 });
        }


        // Convert to Buffer for axios
        const fileBuffer = Buffer.from(await file.arrayBuffer());
        const axiosFormData = new FormData();
        axiosFormData.append('file', new Blob([fileBuffer]), file.name);
        axiosFormData.append('status', status);  // ✅ Send status too


        // Get token from request headers (sent from frontend)
        const authHeader = req.headers.get("authorization"); // "Bearer <token>"


        // Post the form data to the backend API
        const response = await axios.post(
            `${process.env.NEXT_PUBLIC_API_URL}/api/video/detect`,
            axiosFormData,
            {
                headers: {
                    Authorization: authHeader || "",
                    'Content-Type': axiosFormData.get('file') ? 'multipart/form-data' : undefined,
                },
                timeout: 10 * 60 * 1000, // 10 minutes timeout
            }
        );


        // Return the response from the backend API
        return NextResponse.json(response.data, { status: response.status });


    } catch (error: any) {

        // Handle errors and return appropriate response
        console.error('Error communicating with backend:', error);


        // If error.response exists, return its data and status
        if (error.response) {
            return NextResponse.json(error.response.data, { status: error.response.status });
        }


        // If error.response does not exist, return a generic error message
        return NextResponse.json({ error: 'Request failed' }, { status: 500 });
    }
}