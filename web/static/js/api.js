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

const post = (address, data) => request(address, {
  method: "POST",
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify(data),
});

export const getSettings = () => request("/api/settings");
export const getSavedLocations = () => request("/api/locations");
export const getLocation = (id) => request(`/api/locations/${encodeURIComponent(id)}`);
export const searchPlaces = (text) => request(`/api/search?text=${encodeURIComponent(text)}`);
export const checkSize = (circle) => post("/api/check-size", circle);
export const downloadLocation = (circle, name) => post("/api/locations", { ...circle, name });
