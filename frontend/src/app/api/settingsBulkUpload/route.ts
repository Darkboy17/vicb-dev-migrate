import { NextRequest } from "next/server";

export const runtime = "nodejs"; // Required for streaming in Next.js

export async function POST(req: NextRequest) {
    try {
        const backendUrl = `${process.env.NEXT_PUBLIC_API_URL}/api/video/settings-bulk-upload`;

        const headers = new Headers(req.headers);
        headers.set("Accept", "text/event-stream");

        // Forward request to Flask backend (with streaming enabled)
        const response = await fetch(backendUrl, {
            method: "POST",
            headers,
            body: req.body,
            duplex: "half", //`duplex` not in TS types but required for Node streaming
        } as RequestInit);

        if (!response.ok) {
            const text = await response.text();
            return new Response(text, { status: response.status });
        }

        if (!response.body) {
            return new Response("No stream returned by backend", { status: 500 });
        }

        // Stream Flask SSE to the browser
        const encoder = new TextEncoder();
        const decoder = new TextDecoder();
        const reader = response.body.getReader();

        const stream = new ReadableStream({
            async start(controller) {
                try {
                    while (true) {
                        const { done, value } = await reader.read();
                        if (done) break;
                        controller.enqueue(encoder.encode(decoder.decode(value, { stream: true })));
                    }
                } catch (err) {
                    controller.enqueue(encoder.encode(`event: error\ndata: ${err}\n\n`));
                } finally {
                    controller.close();
                }
            },
        });

        return new Response(stream, {
            headers: {
                "Content-Type": "text/event-stream",
                "Cache-Control": "no-cache",
                Connection: "keep-alive",
            },
        });
    } catch (error: any) {
        return new Response(
            JSON.stringify({
                error: "Failed to connect to backend SSE stream",
                detail: error.message,
            }),
            { status: 500 }
        );
    }
}
