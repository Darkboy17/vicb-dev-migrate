import { NextRequest, NextResponse } from 'next/server';
import axios from 'axios';

/**
 * Handles GET requests for settings - fetches banned brands or softwares from backend API
 */
export async function GET(req: NextRequest): Promise<NextResponse> {
    try {
        const url = new URL(req.url);
        const pathname = url.pathname;

        // Determine which endpoint to call based on the path
        let backendEndpoint: string;

        if (pathname.endsWith('/banned-brands')) {
            backendEndpoint = `${process.env.NEXT_PUBLIC_API_URL}/api/settings/banned-brands`;
        } else if (pathname.endsWith('/banned-softwares')) {
            backendEndpoint = `${process.env.NEXT_PUBLIC_API_URL}/api/settings/banned-softwares`;
        } else {
            return NextResponse.json({ error: 'Invalid settings endpoint' }, { status: 400 });
        }

        // Get token from request headers
        const authHeader = req.headers.get("authorization");

        // Make GET request to backend API
        const response = await axios.get(backendEndpoint, {
            headers: {
                Authorization: authHeader || "",
                'Content-Type': 'application/json',
            },
            timeout: 30000, // 30 seconds timeout
        });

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
        return NextResponse.json({ error: 'Failed to fetch settings' }, { status: 500 });
    }
}

/**
 * Handles POST requests for settings - updates banned brands or softwares on backend API
 */
export async function POST(req: NextRequest): Promise<NextResponse> {
    try {
        const url = new URL(req.url);
        const pathname = url.pathname;

        // Determine which endpoint to call based on the path
        let backendEndpoint: string;

        if (pathname.endsWith('/banned-brands')) {
            backendEndpoint = `${process.env.NEXT_PUBLIC_API_URL}/api/settings/banned-brands`;
        } else if (pathname.endsWith('/banned-softwares')) {
            backendEndpoint = `${process.env.NEXT_PUBLIC_API_URL}/api/settings/banned-softwares`;
        } else {
            return NextResponse.json({ error: 'Invalid settings endpoint' }, { status: 400 });
        }

        // Extract JSON data from the request
        const requestData = await req.json();

        // Validate request data
        if (!requestData) {
            return NextResponse.json({ error: 'No data provided' }, { status: 400 });
        }

        // Get token from request headers
        const authHeader = req.headers.get("authorization");

        // Make POST request to backend API
        const response = await axios.post(
            backendEndpoint,
            requestData,
            {
                headers: {
                    Authorization: authHeader || "",
                    'Content-Type': 'application/json',
                },
                timeout: 30000, // 30 seconds timeout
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
        return NextResponse.json({ error: 'Failed to update settings' }, { status: 500 });
    }
}

/**
 * Handle OPTIONS requests for CORS preflight
 */
export async function OPTIONS(): Promise<NextResponse> {
    return new NextResponse(null, {
        status: 200,
        headers: {
            'Access-Control-Allow-Origin': '*',
            'Access-Control-Allow-Methods': 'GET, POST, OPTIONS',
            'Access-Control-Allow-Headers': 'Content-Type, Authorization',
        },
    });
}