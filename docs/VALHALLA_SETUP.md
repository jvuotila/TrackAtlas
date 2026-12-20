# Set up Valhalla for TrackAtlas on Home Assistant OS

Valhalla matches GPX positions to roads using OpenStreetMap data on your Home
Assistant machine. TrackAtlas sends coordinates to the local service when you
start matching. Start with a synthetic GPX while TrackAtlas is in development.

## Install the app

1. Open TrackAtlas and unlock your vault. Go to **Integration settings →
   Local road matching → Set up road matching**.
2. Select the countries you need (Finland, Sweden, Norway, Estonia) and
   select **Download Valhalla app**. Unzip it. You should have one folder
   named `valhalla_finland` containing `config.yaml`, `Dockerfile`, and
   `run.sh`.
3. If you have not already done so, install and start **Samba share** in
   Home Assistant. On a Mac, press **⌘K** in Finder and enter
   `smb://homeassistant.local` (or use your HA host's address). Open
   **local_apps**, called **addons** on older versions. Copy the entire
   `valhalla_finland` folder into that share. The Home Assistant
   [local app guide](https://contributors.home-assistant.io/apps/first-app/#1-get-access-to-the-local-apps-folder)
   also explains how to reach the folder with Terminal & SSH.
4. In Home Assistant, open **Settings → Apps → Install app** (older versions
   say **Add-ons → Add-on Store**). In the store menu, choose **Check for
   updates**. Under **Local apps**, open **Valhalla for TrackAtlas**, select
   **Install**, then **Start**.
5. Open the app's **Log** tab. Wait for the road downloads and graph build
   to complete. Large selections need more disk space and memory. If this
   is your first install, start with the country where you will test. The
   app keeps built graphs for reuse on later starts.

Home Assistant Core and the Supervisor have separate filesystems. TrackAtlas
prepares the ZIP and can’t normally write into the Supervisor’s local app
folder. You only need to copy the app folder when installing or updating its
files.

## Connect TrackAtlas and try a match

Add this to Home Assistant's `configuration.yaml` and restart Home Assistant.
If you already have a `trackatlas:` section, add the port inside it.

```yaml
trackatlas:
  road_match_port: 8002
```

Open TrackAtlas, filter to a fresh synthetic GPX on a road in a loaded country,
and open **Integration settings → Local road matching**. Enable **Use
road-matched geometry**, choose the travel profile, then click **Match new
filtered tracks**.

- **Saved matches** have accepted geometry for the selected travel profile.
- **No reliable match** means Valhalla did not return an acceptable match.
  Those routes keep their recorded geometry. Use **Retry unmatched** after
  changing coverage or fixing the Valhalla setup.
- **Not checked** includes newly imported GPX files. Import does not run
  matching. Click **Match new filtered tracks** after importing when you
  want the new tracks matched. Earlier rejected attempts from builds that
  did not save outcomes may initially appear here.

The summary applies to the activities loaded by the current map filters.
A batch runs from the open panel, one activity at a time. If you reload or
close the panel, completed results are kept and you can continue with
the remaining tracks. Original exports and activity measurements use the
recorded GPX.

## Update the app or add countries

If you installed the earlier **Valhalla Finland** package, copy the new
`valhalla_finland` folder over the earlier app files. It uses the same app
identifier. In the app store, check for updates, then update the app.

Once the updated app is installed, open its **Configuration** tab. Add or
remove countries there, save and restart the app. A new combination builds a
new graph. In TrackAtlas, use **Retry unmatched** to try previously rejected
tracks with the expanded coverage. The app combines country extracts into one
input when their [snapshot timestamps agree](https://docs.osmcode.org/osmium/latest/osmium-merge.html).
If its log reports different snapshots, retry later after Geofabrik finishes
publishing updates.

## Troubleshoot

- **The app doesn’t appear in Local apps.** Check that the copied folder is
  directly inside the `local_apps` or `addons` share, with `config.yaml`
  directly inside `valhalla_finland`. Refresh the app store.
- **TrackAtlas only shows setup instructions.** Make sure the port is under
  `trackatlas:` in `configuration.yaml` and restart Home Assistant.
- **The app starts but matching fails.** First check the app log. From the
  HA OS host shell, run `curl -fsS --max-time 5 http://127.0.0.1:8002/status`.
  Valhalla version JSON confirms the service responds. A terminal in a
  container with a separate network may see a different loopback address.
  Verify road coverage with a fresh synthetic match. See the
  [Valhalla status API](https://valhalla.github.io/valhalla/api/status/).
- **You already run Valhalla.** Use its configured port. TrackAtlas expects
  the service on IPv4 loopback from Home Assistant Core. Keep the listener
  on loopback and turn off request-body logging. Valhalla’s
  [container documentation](https://github.com/valhalla/valhalla/blob/master/docker/README.md)
  covers other regions and deployment methods.
