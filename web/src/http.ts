export class ApiError extends Error {}

export async function call<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`/api${path}`, init);
  } catch {
    throw new ApiError("LibraryCard is not answering. Check that it is still running in your terminal.");
  }
  if (response.status === 204) return undefined as T;
  const body: unknown = await response.json().catch(() => null);
  if (!response.ok) {
    const message = (body as { error?: { message?: string } } | null)?.error?.message;
    throw new ApiError(message ?? `The request failed with status ${response.status}`);
  }
  return body as T;
}

export const send = <T,>(path: string, body?: unknown, method = "POST") =>
  call<T>(path, {
    method,
    ...(body === undefined ? {} : { headers: { "content-type": "application/json" }, body: JSON.stringify(body) }),
  });

/** Reads a picked file as base64. It goes only to the app on this computer. */
export async function readFile(file: File, limitMb = 10): Promise<{ name: string; content: string }> {
  if (file.size > limitMb * 1024 * 1024) throw new Error(`${file.name} is too large. The limit is ${limitMb} MB.`);
  const url = await new Promise<string>((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result));
    reader.onerror = () => reject(new Error(`${file.name} could not be read.`));
    reader.readAsDataURL(file);
  });
  return { name: file.name, content: url.slice(url.indexOf(",") + 1) };
}
