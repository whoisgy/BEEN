// =====================================================================
// api.js — the ONLY place the frontend talks to the backend.
//
// Every page calls e.g.  await api.get("/api/tutors?q=python")
// and gets back plain JavaScript objects (parsed from JSON).
// If the server answers with an error, this throws an ApiError whose
// .message is the server's human-readable explanation.
// =====================================================================

export class ApiError extends Error {
  constructor(status, message) {
    super(message);
    this.status = status;
  }
}

async function request(method, url, data) {
  const options = {
    method,
    credentials: "same-origin",                 // send the session cookie
    headers: { "X-Requested-With": "BEEN" },     // our CSRF guard (see backend/__init__.py)
  };
  if (data instanceof FormData) {
    options.body = data;                         // file upload: browser sets Content-Type itself
  } else if (data !== undefined) {
    options.headers["Content-Type"] = "application/json";
    options.body = JSON.stringify(data);
  }

  let response;
  try {
    response = await fetch(url, options);
  } catch {
    throw new ApiError(0, "Can't reach BEEN. Check your connection and try again.");
  }

  const payload = await response.json().catch(() => ({}));
  if (!response.ok) {
    throw new ApiError(response.status, payload.error || `Request failed (${response.status}).`);
  }
  return payload;
}

export const api = {
  get: (url) => request("GET", url),
  post: (url, data = {}) => request("POST", url, data),
  put: (url, data = {}) => request("PUT", url, data),
  del: (url) => request("DELETE", url),
  upload: (url, formData) => request("POST", url, formData),
};
