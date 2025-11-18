import { NextRequest } from "next/server";

export const runtime = "nodejs"; // Required for streaming

export async function POST(req: NextRequest) {
    try {
        // Extract Authorization header from incoming request
        const authHeader = req.headers.get("authorization");
        if (!authHeader) {
            return new Response(
                JSON.stringify({ error: "Missing Authorization header" }),
                { status: 401 }
            );
        }

        // Forward the same form-data to FastAPI backend
        const formData = await req.formData();

        const backendUrl = `${process.env.NEXT_PUBLIC_API_URL}/api/video/upload-to-gcs`;

        // Forward request with proper headers and duplex mode for streaming
        const response = await fetch(backendUrl, {
            method: "POST",
            body: formData,
            headers: {
                Accept: "text/event-stream",
                Authorization: authHeader, // 🔒 Forward token
            },
            // @ts-ignore — Required for Node streaming
            duplex: "half",
        });

        // If the backend fails immediately, return its error response
        if (!response.ok) {
            const errorText = await response.text();
            console.error("❌ Backend error:", errorText);
            return new Response(errorText, { status: response.status });
        }

        // Ensure backend returned a stream
        const readableStream = response.body;
        if (!readableStream) {
            return new Response("No stream returned by backend", { status: 500 });
        }

        // Stream the backend’s SSE directly to the client
        return new Response(readableStream, {
            headers: {
                "Content-Type": "text/event-stream",
                "Cache-Control": "no-cache",
                Connection: "keep-alive",
                "Transfer-Encoding": "chunked",
            },
        });
    } catch (error: any) {
        console.error("Proxy SSE error:", error);
        return new Response(
            JSON.stringify({
                error: "Failed to connect to backend SSE stream",
                detail: error.message,
            }),
            { status: 500 }
        );
    }
}
