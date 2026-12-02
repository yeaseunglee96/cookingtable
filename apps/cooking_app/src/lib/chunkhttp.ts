// HTTP side of the resumable upload, as written in request-service MEDIA_API.md (장효준, S15P31E109-280, MR !190):
//   POST {root}/v1/uploads               {size_bytes, sha256}      -> 201 {upload_id, chunk_bytes, part_count, parts: []}
//   GET  {root}/v1/uploads/{id}                                     -> {parts: [{index, offset, size_bytes, sha256}]}
//   PUT  {root}/v1/uploads/{id}/parts/{index}  body = piece, X-Part-Sha256 -> 201 stored / 200 same piece again
//   POST {root}/v1/uploads/{id}/finalize  (no body)                 -> {input_ref: "media:<upload_id>", input}
import type { ChunkTransport } from "./chunkcore";

export const PART_SHA_HEADER = "X-Part-Sha256";

type Call = (path: string, init?: RequestInit) => Promise<Response>;

async function json(r: Response) {
  if (!r.ok) throw Object.assign(new Error(`HTTP ${r.status}`), { status: r.status, code: await refusalCode(r) });
  return r.status === 204 ? {} : r.json();
}

// S15P31E109-882: the server answers a refusal with {"error": {"code": "media_too_large", ...}}. The code tells apart answers that share a status:
// 413 is either "this video is over 4 GiB" (media_too_large) or "this account already holds too much unfinished upload" (media_retained_quota)
async function refusalCode(r: Response): Promise<string | undefined> {
  try {
    const body = await r.json() as { error?: { code?: unknown } | string } | null;
    const code = typeof body?.error === "string" ? body.error : body?.error?.code;
    return typeof code === "string" ? code : undefined;
  } catch { return undefined; }
}

// the server lists pieces as objects ({index, ...}); plain numbers are accepted too
const parts = (j: { parts?: unknown }) =>
  Array.isArray(j.parts) ? j.parts.map((p) => Number(p && typeof p === "object" ? (p as { index: unknown }).index : p)).filter(Number.isInteger) : [];

export function httpTransport(call: Call): ChunkTransport {
  const at = (id: string) => `/v1/uploads/${encodeURIComponent(id)}`;
  return {
    create: async (size, sha256) => {
      const j = await json(await call("/v1/uploads", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ size_bytes: size, sha256 }) }));
      return { id: j.upload_id, chunk: Number(j.chunk_bytes) || 0, parts: parts(j) };
    },
    status: async (id) => parts(await json(await call(at(id)))),
    put: async (id, index, bytes, sha256) => {
      await json(await call(`${at(id)}/parts/${index}`, {
        method: "PUT",
        headers: { "Content-Type": "application/octet-stream", [PART_SHA_HEADER]: sha256 },
        body: bytes as unknown as BodyInit,
      }));
    },
    finalize: async (id) => json(await call(`${at(id)}/finalize`, { method: "POST" })),
  };
}
