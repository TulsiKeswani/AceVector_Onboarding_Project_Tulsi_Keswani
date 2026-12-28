const baseUrl: string | undefined = import.meta.env.VITE_API_BASE_URL;
if (!baseUrl) throw new Error("VITE_API_BASE_URL is missing. Copy .env.example to .env.");

export class ApiError extends Error {
  constructor(
    readonly status: number,
    message: string,
  ) {
    super(message);
  }
}

/** The request never reached the server, so it is safe to try again. */
export class NetworkError extends Error {
  constructor() {
    super("We could not reach the server. Check your connection and try again.");
  }
}

/** One page of a longer list. */
export interface Page<T> {
  items: T[];
  total: number;
}

interface Payload<T> {
  data: T;
  meta?: { pagination?: { total: number } | null };
}

async function send<T>(
  method: string,
  path: string,
  body?: unknown,
  key?: string,
): Promise<Payload<T>> {
  const headers: Record<string, string> = {};
  if (body !== undefined) headers["Content-Type"] = "application/json";
  if (key) headers["Idempotency-Key"] = key;

  let response: Response;
  try {
    response = await fetch(`${baseUrl}${path}`, {
      method,
      headers,
      credentials: "include",
      body: body === undefined ? undefined : JSON.stringify(body),
    });
  } catch {
    throw new NetworkError();
  }
  if (response.status === 204) return { data: undefined as T };
  return read<T>(response);
}

async function read<T>(response: Response): Promise<Payload<T>> {
  const payload = await response.json().catch(() => null);
  if (!response.ok) {
    const message = payload?.error?.message ?? "Something went wrong. Please try again.";
    throw new ApiError(response.status, message);
  }
  if (!payload || !("data" in payload)) {
    throw new ApiError(response.status, "We received an unexpected reply. Please try again.");
  }
  return payload;
}

const request = async <T>(method: string, path: string, body?: unknown, key?: string) =>
  (await send<T>(method, path, body, key)).data;

async function page<T>(path: string): Promise<Page<T>> {
  const { data, meta } = await send<T[]>("GET", path);
  return { items: data, total: meta?.pagination?.total ?? data.length };
}

/** Where the browser can load a candidate's photo from. Only HR may open it. */
export const photoUrl = (id: string) => `${baseUrl}/hr/photos/${id}`;

async function upload<T>(path: string, key: string, file: File, paper?: string): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`${baseUrl}${path}`, {
      method: "POST",
      headers: {
        "Content-Type": "application/octet-stream",
        "Idempotency-Key": key,
        "X-File-Name": encodeURIComponent(file.name),
        ...(paper && { "X-Document-Name": encodeURIComponent(paper) }),
      },
      credentials: "include",
      body: file,
    });
  } catch {
    throw new NetworkError();
  }
  return (await read<T>(response)).data;
}

/** Fetched first, so a problem shows as a message and not as a broken page. */
async function download(path: string, name: string): Promise<void> {
  let response: Response;
  try {
    response = await fetch(`${baseUrl}${path}`, { credentials: "include" });
  } catch {
    throw new NetworkError();
  }
  if (!response.ok) await read(response);
  const address = URL.createObjectURL(await response.blob());
  const link = document.createElement("a");
  link.href = address;
  link.download = name;
  link.click();
  setTimeout(() => URL.revokeObjectURL(address), 10_000);
}

export const api = {
  upload,
  download,
  page,
  get: <T>(path: string) => request<T>("GET", path),
  post: <T>(path: string, body?: unknown) => request<T>("POST", path, body),
  change: <T>(method: "POST" | "DELETE", path: string, key: string, body?: unknown) =>
    request<T>(method, path, body, key),
};
