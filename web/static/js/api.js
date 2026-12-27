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

// Must match VERSION in web/server.py. See start() in main.js.
export const VERSION = 14;

export const getSettings = () => request("/api/settings");
export const getSavedLocations = () => request("/api/locations");
export const getLocation = (id) => request(`/api/locations/${encodeURIComponent(id)}`);
export const searchPlaces = (text) => request(`/api/search?text=${encodeURIComponent(text)}`);
export const checkSize = (circle) => post("/api/check-size", circle);
export const deleteLocation = (id) => request(`/api/locations/${encodeURIComponent(id)}`, { method: "DELETE" });
export const downloadAgain = (id) => post(`/api/locations/${encodeURIComponent(id)}/download-again`, {});
export const downloadLocation = (circle, name) => post("/api/locations", { ...circle, name });

export const getDemand = (id) => request(`/api/locations/${encodeURIComponent(id)}/demand`);
export const getPlaceSettings = (id) => request(`/api/locations/${encodeURIComponent(id)}/settings`);
export const changePlaceSettings = (id, settings) => send("PUT", `/api/locations/${encodeURIComponent(id)}/settings`, settings);
export const getCalendar = (id) => request(`/api/locations/${encodeURIComponent(id)}/calendar`);
export const saveCalendar = (id, calendar) => send("PUT", `/api/locations/${encodeURIComponent(id)}/calendar`, calendar);
export const getZone = (id, number) => request(`/api/locations/${encodeURIComponent(id)}/demand/zones/${number}`);

const networks = (id) => `/api/locations/${encodeURIComponent(id)}/networks`;
const oneNetwork = (id, networkId) => `${networks(id)}/${encodeURIComponent(networkId)}`;
export const getNetworks = (id) => request(networks(id));
export const addNetwork = (id, name, copyOf) => post(networks(id), { name, copy_of: copyOf });
export const getNetwork = (id, networkId) => request(oneNetwork(id, networkId));
export const saveNetwork = (id, networkId, network) => send("PUT", oneNetwork(id, networkId), network);
export const getPassengers = (id, networkId) => request(`${oneNetwork(id, networkId)}/passengers`);
export const deleteNetwork = (id, networkId) => request(oneNetwork(id, networkId), { method: "DELETE" });
export const getWorld = (id, networkId) => request(`${oneNetwork(id, networkId)}/world`);
export const advanceWorld = (id, networkId, options) => post(`${oneNetwork(id, networkId)}/world/advance`, options);
export const lookAt = (id, networkId, what) => request(`${oneNetwork(id, networkId)}/world/look?${new URLSearchParams(what)}`);
export const restartWorld = (id, networkId) => request(`${oneNetwork(id, networkId)}/world`, { method: "DELETE" });
export const findStop = (id, networkId, point) => post(`${oneNetwork(id, networkId)}/stop-at`, point);
export const moveStop = (id, networkId, stop, point) => post(`${oneNetwork(id, networkId)}/move-stop`, { stop, ...point });
