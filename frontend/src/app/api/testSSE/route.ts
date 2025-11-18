import { NextRequest } from 'next/server';

export const runtime = 'nodejs'; // Required for streaming support

export async function GET(req: NextRequest) {
    const backendUrl = `${process.env.NEXT_PUBLIC_API_URL}/api/video/test-sse`;

    const response = await fetch(backendUrl, {
        headers: {
            Accept: 'text/event-stream',
        },
    });

    const readableStream = response.body;
    return new Response(readableStream, {
        headers: {
            'Content-Type': 'text/event-stream',
            'Cache-Control': 'no-cache',
            Connection: 'keep-alive',
        },
    });
}
