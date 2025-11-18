import { NextRequest } from "next/server";

export const runtime = "nodejs"; // Required for streaming in Next.js

export async function POST(req: NextRequest) {
    try {
        // 🔥 POINT TO PARALLEL BACKEND ENDPOINT
        const backendUrl = `${process.env.NEXT_PUBLIC_API_URL}/api/video/upload-multiple-to-gcs`;

        const headers = new Headers(req.headers);
        headers.set("Accept", "text/event-stream");

        // Forward client → backend, including the file FormData stream
        const response = await fetch(backendUrl, {
            method: "POST",
            headers,
            body: req.body,
            // Needed to stream request body through Node
            duplex: "half", 
        } as RequestInit);

        if (!response.ok) {
            const text = await response.text();
            return new Response(text, { status: response.status });
        }

        if (!response.body) {
            return new Response("No stream returned by backend", { status: 500 });
        }

        const encoder = new TextEncoder();
        const decoder = new TextDecoder();
        const reader = response.body.getReader();

        // Pipe backend SSE → browser
        const stream = new ReadableStream({
            async start(controller) {
                try {
                    while (true) {
                        const { done, value } = await reader.read();
                        if (done) break;

                        controller.enqueue(
                            encoder.encode(decoder.decode(value, { stream: true }))
                        );
                    }
                } catch (err) {
                    controller.enqueue(
                        encoder.encode(`event: error\ndata: ${err}\n\n`)
                    );
                } finally {
                    controller.close();
                }
            },
        });

        return new Response(stream, {
            headers: {
                "Content-Type": "text/event-stream",
                "Cache-Control": "no-cache, no-transform",
                Connection: "keep-alive",
            },
        });
    } catch (error: any) {
        return new Response(
            JSON.stringify({
                error: "Failed to connect to parallel backend SSE stream",
                detail: error.message,
            }),
            { status: 500 }
        );
    }
}
