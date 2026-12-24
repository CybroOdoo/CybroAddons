/**
 * @param {string[]} chunks text pieces delivered one read at a time
 */
export function streamResponse(chunks, status = 200) {
    const encoder = new TextEncoder();
    const body = new ReadableStream({
        start(controller) {
            for (const chunk of chunks) {
                controller.enqueue(encoder.encode(chunk));
            }
            controller.close();
        },
    });
    return new Response(body, { status });
}
