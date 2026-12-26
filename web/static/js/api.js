// Every request from the page to the Python server goes through this file.

async function request(address, options) {
  let response;
  try {
    response = await fetch(address, options);
  } catch {
    throw new Error("The app has stopped. Run python run.py again, then reload this page.");
  }
  const body = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(body.error ?? "Something went wrong in the app. The terminal will show the details.");
  return body;
}

const send = (method, address, data) => request(address, {
  method,
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify(data),
});
const post = (address, data) => send("POST", address, data);

// Must match VERSION in web/server.py. See checkVersion in main.js.
export const VERSION = 5;

export const getSettings = () => request("/api/settings");
export const getSavedLocations = () => request("/api/locations");
export const getLocation = (id) => request(`/api/locations/${encodeURIComponent(id)}`);
export const searchPlaces = (text) => request(`/api/search?text=${encodeURIComponent(text)}`);
export const checkSize = (circle) => post("/api/check-size", circle);
export const deleteLocation = (id) => request(`/api/locations/${encodeURIComponent(id)}`, { method: "DELETE" });
export const downloadAgain = (id) => post(`/api/locations/${encodeURIComponent(id)}/download-again`, {});
export const downloadLocation = (circle, name) => post("/api/locations", { ...circle, name });

export const getDemand = (id) => request(`/api/locations/${encodeURIComponent(id)}/demand`);
export const changeDemand = (id, settings) => send("PUT", `/api/locations/${encodeURIComponent(id)}/demand/settings`, settings);
export const getZone = (id, number) => request(`/api/locations/${encodeURIComponent(id)}/demand/zones/${number}`);
