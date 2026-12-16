function createApiClient({ baseUrl, getAccessToken = null, onUnauthorized = null, fetchRequest = (...args) => fetch(...args) }) {
  return async function api(path, options = {}) {
    async function send(forceRefresh = false) {
      const headers = new Headers(options.headers);
      const isFormData = typeof FormData !== "undefined" && options.body instanceof FormData;
      if (options.body != null && !isFormData && !headers.has("Content-Type")) {
        headers.set("Content-Type", "application/json");
      }
      if (getAccessToken) {
        const token = await getAccessToken({ forceRefresh });
        if (!token) {
          throw Object.assign(new Error("Your session has ended. Please log in again."), { status: 401 });
        }
        headers.set("Authorization", `Bearer ${token}`);
      }
      return fetchRequest(`${baseUrl.replace(/\/+$/, "")}${path}`, { ...options, headers });
    }

    try {
      let response = await send();
      if (response.status === 401 && getAccessToken) {
        response = await send(true);
      }
      const body = await response.json().catch(() => {
        if (!response.ok) return {};
        throw new Error("Unexpected response from the API. Check the server address.");
      });
      if (!response.ok) {
        const message = Array.isArray(body?.detail)
          ? body.detail.map((item) => [item.loc?.at(-1), item.msg].filter(Boolean).join(" — ")).join(". ")
          : body?.detail ?? body?.message ?? `Request failed: ${response.status}`;
        throw Object.assign(new Error(message), { status: response.status, data: body });
      }
      return body;
    } catch (error) {
      if (error.status === 401 && getAccessToken) {
        onUnauthorized?.();
      }
      throw error;
    }
  };
}

export { createApiClient };

export function friendlyErrorMessage(error) {
  if (String(error.message).includes("fetch")) {
    return "Could not reach the server. Check your connection and try again.";
  }
  if (error.status === 401) {
    return "Sign in again to continue.";
  }
  if (error.status === 403) {
    return "This account cannot access that saved profile. Save a new profile for the current account.";
  }
  return error.message || "Something went wrong. Try again.";
}
