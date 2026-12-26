/** Every API call goes through here: same-origin cookies, the CSRF header, readable errors. */
export class ApiError extends Error {
  constructor(public status: number, message: string, public retryAfter?: number) {
    super(message);
  }
}

function readDetail(body: unknown, status: number): string {
  const d = (body as { detail?: unknown })?.detail;
  if (typeof d === "string") return d;
  if (Array.isArray(d) && d.length) {
    const first = d[0] as { msg?: string };
    return (first.msg ?? "Please check what you entered.").replace(/^Value error, /, "");
  }
  return status >= 500 ? "Something went wrong on our side. Please try again." : "Request failed.";
}

export async function http<T>(method: string, path: string, body?: unknown): Promise<T> {
  let res: Response;
  try {
    res = await fetch(path, {
      method,
      credentials: "same-origin",
      headers: { "x-lifethread": "1", ...(body === undefined ? {} : { "content-type": "application/json" }) },
      body: body === undefined ? undefined : JSON.stringify(body),
    });
  } catch {
    throw new ApiError(0, "Can't reach LifeThread. Is the API running on port 8000?");
  }
  const text = await res.text();
  const data = text ? JSON.parse(text) : null;
  if (!res.ok) {
    const retry = Number(res.headers.get("retry-after")) || undefined;
    throw new ApiError(res.status, readDetail(data, res.status), retry);
  }
  return data as T;
}

export const get = <T>(p: string) => http<T>("GET", p);
export const post = <T>(p: string, b: unknown = {}) => http<T>("POST", p, b);
export const put = <T>(p: string, b: unknown = {}) => http<T>("PUT", p, b);
export const patch = <T>(p: string, b: unknown = {}) => http<T>("PATCH", p, b);
export const del = <T>(p: string) => http<T>("DELETE", p);
