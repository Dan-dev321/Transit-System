# Using live OpenStreetMap data

The code for this is already written, in `transit/openstreetmap.py`. The code has been tested on real OpenStreetMap extracts of Helsinki and Monaco, but not with live downloads, so try a small area first after each update.

You don't need an account, a key or any payment. You do need an internet connection.

## The first live run

1. Install the requirements: `pip install -r requirements.txt`
2. Run `python tools/try_openstreetmap.py`. It searches for Kilkenny, counts what is within 1 km, then downloads it, printing the result of each step.
3. Check the answer makes sense. The three steps should finish without stopping, and you should see neighbourhoods, shops, a river and some one-way roads.
4. Run `python run.py`, search for a small town, keep the radius at 2 km and press **Download**.
5. Compare it with openstreetmap.org. Do the roads match? Do the one-way streets look right?
6. Try somewhere different, such as a town in Japan or Brazil. This tests non-English names and less detailed mapping.

Only move on to a large radius when those work.

## If something goes wrong

| Message | What it means | What to do |
|---|---|---|
| Could not reach OpenStreetMap | No connection, or a network that blocks it | Try another network. University Wi-Fi sometimes blocks services |
| OpenStreetMap is busy (429 or 504) | Too many requests, or a busy server | Wait a minute or two. Don't press the button repeatedly |
| Refused the request (error 403 or 406) | The service didn't accept how the app identified itself | Check `HEADERS` in `openstreetmap.py` still names your project |
| Refused the request (error 400) | A mistake in the question we send | This is a bug. Look at `_build_query` |
| This area is too big | It ran out of time | Use a smaller radius |

To see exactly what is being asked, print the result of `_build_query(52.65, -7.25, 1000, "count", False)` and paste it into [overpass-turbo.eu](https://overpass-turbo.eu), which runs queries in your browser.

## The three services and their rules

These are free and run by volunteers or a small foundation. Checked on 24 December 2026.

**Nominatim** finds places by name ([policy](https://operations.osmfoundation.org/policies/nominatim/))
- At most one request a second, and the app must identify itself
- No searching as you type, which is why the page has a Search button
- Repeated searches should be remembered, which `search` does while the app is open

**Overpass** supplies roads and buildings ([documentation](https://wiki.openstreetmap.org/wiki/Overpass_API))
- The main server is meant for occasional use, and it strongly discourages apps that rely on it only as a data source
- Running this on your own computer, downloading a few places and saving them, keeps use light
- **If you ever put the app online for other people, change this first.** `OVERPASS_URL` can point to another provider, or you can use downloaded extracts from [Geofabrik](https://download.geofabrik.de)

**Map tiles** are the world map shown while you pick a location ([policy](https://operations.osmfoundation.org/policies/tiles/))
- The "© OpenStreetMap contributors" credit must stay visible on the map
- No downloading tiles in bulk or for offline use

## Licence

The data is under the Open Database Licence. You can use and share it, including in this repository, if you credit OpenStreetMap contributors. If you publish an adapted version of the data itself, it must keep the same licence.
