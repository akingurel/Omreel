<p align="center">
  <img src="assets/logo-512.png" width="104" alt="Omreel logo: a perforated film strip draws an O and flows down into an arrow">
</p>

<h1 align="center">Omreel</h1>

<p align="center">
  Grab the video playing in your browser with one click: save it to your PC, or stream it straight to Google Drive without touching your disk.
</p>

<p align="center">
  <a href="CHANGELOG.md"><img src="https://img.shields.io/badge/version-0.7.1-F28C38?style=flat-square" alt="Version 0.7.1"></a>
  <img src="https://img.shields.io/badge/Windows-10%20%7C%2011-0E1216?style=flat-square&logo=windows11&logoColor=white" alt="Windows 10 and 11">
  <img src="https://img.shields.io/badge/Python-3.12%2B-0E1216?style=flat-square&logo=python&logoColor=white" alt="Python 3.12 or newer">
  <img src="https://img.shields.io/badge/yt--dlp-self--updating-0E1216?style=flat-square" alt="yt-dlp updates itself">
  <img src="https://img.shields.io/badge/license-MIT-F28C38?style=flat-square" alt="MIT license">
</p>

<p align="center">
  <a href="README.md">Türkçe</a> · <b>English</b>
</p>

<p align="center">
  <img src="docs/screenshots/en/01-download.png" alt="Download screen: Spring is downloading and the window takes on the film's colours" width="900">
</p>

> The app's interface is in Turkish.

Omreel is a Chrome/Edge extension paired with a Windows app. The extension picks up the video on the page you are browsing from its network traffic and puts a **Download** button on top of it. One click hands the job to the app, which queues it, downloads it in the quality you choose and, if you like, uploads it directly to Google Drive without saving it to your computer first.

Under the hood it runs [yt-dlp](https://github.com/yt-dlp/yt-dlp), so it supports everything from YouTube, X, Instagram and Vimeo to hundreds of other sites. On sites yt-dlp doesn't know, it uses the stream the extension captured (HLS, DASH or a direct file).

## Highlights

**Works on any site.** A Download button appears when you hover over a video, embedded players included. The referer and cookies that protected servers expect are passed along, so you don't hit "403 Forbidden".

**Name it before it downloads.** Clicking Download opens a small naming popup. On course and series sites where the page title stays the same, the number in your last file name is bumped for you: name one "Episode 09" and the next one is suggested as "Episode 10". If a file with the same name already exists, the new one is saved with a "(2)" suffix, so no episode is ever silently skipped.

**Straight to Drive, no disk.** With Drive as the target, the video is streamed piece by piece through `yt-dlp → rclone` directly into your Drive; not even a temporary file is written to your computer. If the source is already a Drive link, the file is copied inside Drive and nothing is downloaded at all. Switch the default target from the status bar in one click, or pick it for a single download in the browser popup.

**You pick the quality.** Choose the default format in Settings: maximum resolution (4K down to 360p), MP4 or MKV, or audio only (MP3 / M4A). The default is 1080p MP4, which plays everywhere and downloads quickly even for long videos. Want something different for a single video? Pick it from the list in the preview.

**English and Turkish.** The interface, error messages and browser extension follow the language you choose in Settings.

**Files view.** Everything you have downloaded is listed with its cover art, and numbered episodes are grouped under a single series. Play, rename or send files to the Recycle Bin from here. "Move to Drive" uploads a file and then removes it from your computer to free up space.

**Keeps itself up to date.** Sites change often, so once a day the app checks for a new official yt-dlp release. It verifies the download with SHA-256, makes sure it runs, and switches to it on the next launch.

<table>
  <tr>
    <td width="68%"><img src="docs/screenshots/en/02-files.png" alt="Files view: episodes grouped into a series, plus single films"></td>
    <td width="32%"><img src="docs/screenshots/en/04-extension.png" alt="Naming popup over a video in the browser, with the episode number bumped and Drive selected as the target"></td>
  </tr>
  <tr>
    <td align="center"><sub>Files: series, covers and moving to Drive</sub></td>
    <td align="center"><sub>Naming popup and target choice in the browser</sub></td>
  </tr>
</table>

<p align="center">
  <img src="docs/screenshots/en/05-settings.png" alt="Settings screen: language, download folder, default target, maximum resolution and format, Drive folder, yt-dlp updates" width="900">
  <br><sub>Settings: language, default quality and format, folders and updates</sub>
</p>

## How it works

```mermaid
flowchart LR
    A["Chrome / Edge extension<br/>captures the video"] -- "URL, referer, cookies<br/>127.0.0.1:47613" --> B["Omreel<br/>queue and UI"]
    B --> C["yt-dlp"]
    C -- "to PC" --> D["Download folder"]
    C -- "streamed, no disk" --> E["rclone"] --> F["Google Drive"]
```

The extension and the app only talk to each other on your own machine, over `127.0.0.1`. Only browser extensions and the app itself can submit jobs there; the websites you visit cannot.

## Installation

### Requirements

| | What for | How |
|---|---|---|
| Windows 10 / 11 | The UI is rendered with Windows' built-in WebView2 | Preinstalled |
| Python 3.12+ | To build the app | [python.org](https://www.python.org/downloads/) |
| FFmpeg | Merging high-resolution video with audio, generating covers | `winget install Gyan.FFmpeg` |
| Node.js *(recommended)* | All YouTube formats | `winget install OpenJS.NodeJS` |
| rclone *(optional)* | Google Drive | `winget install Rclone.Rclone` |

### 1. The app

```powershell
git clone https://github.com/akingurel/Omreel.git
cd Omreel
pip install pywebview pillow yt-dlp pyinstaller
powershell -ExecutionPolicy Bypass -File install.ps1 -Build
```

The last command builds the app and installs it to `%LOCALAPPDATA%\Programs\Omreel`. It adds Start menu and desktop shortcuts and registers the `videoindirici://` protocol so the extension can launch the app. To update, run the same command again.

### 2. The browser extension

1. Open `chrome://extensions` in Chrome or `edge://extensions` in Edge.
2. Turn on **Developer mode**.
3. Click **Load unpacked** and select the `browser_extension` folder.

If the app isn't running, the browser asks "Open Omreel?" the first time. Tick "Always allow" and it won't ask again.

### 3. Google Drive *(optional)*

Install rclone, click **Drive'a bağlan** ("Connect to Drive") in the app's status bar, and finish the Google sign-in that opens in your browser. Videos go to an `Omreel` folder in your Drive.

<details>
<summary><b>Set up your own Google client ID (recommended)</b></summary>

<br>

By default rclone uses a Google client ID shared by all its users. Its per-minute quota fills up often (`RATE_LIMIT_EXCEEDED`), and it is being retired during 2026. Your own client ID is free and only needs to be set up once:

1. Create a new project in the [Google Cloud Console](https://console.cloud.google.com/). No billing is needed.
2. Under **APIs & Services › Library**, enable the **Google Drive API**.
3. Under **Google Auth Platform › Branding**, enter an app name and your email. Under **Audience**, choose **External** and click **Publish app**. In testing mode, your sign-in expires every 7 days.
4. Under **Clients › Create client**, create a **Desktop app** client and copy the Client ID and Client secret.
5. Run the command below with the placeholders replaced by your own values:

```powershell
rclone config update gdrive client_id="CLIENT_ID" client_secret="CLIENT_SECRET"
```

If Google warns that the app isn't verified, click **Advanced** and continue; the app is your own project.

</details>

## Tips

| Where | What it does |
|---|---|
| **Download** button on a video | Opens the naming popup. **Enter** starts the download right away; **Esc** closes it. |
| **Shift** + Download | Sends without asking. If there's a series number suggestion, that name is used. |
| Extension icon | Lists every stream captured on the page, so you can pick the one you want. |
| App window | Drag and drop a link, or paste it with **Ctrl + V**. If your clipboard holds a video link, the app offers to add it. |
| Closing the window | If a download is running, the app carries on in the notification area, then notifies you and quits when it's done. Click the icon to bring the window back; to quit completely, right-click it and choose **Quit**. |
| Status bar | Default target (PC / Drive), download folder, and "start downloads from the extension right away". |
| Settings | Language, default quality and format, download folder, Drive folder and yt-dlp updates. |
| Files view | Double-click a row to play it. Delete asks for confirmation; files go to the Recycle Bin and are never deleted permanently. |

## Privacy

- The app contains no analytics or tracking. It only connects to the site you are downloading from, to GitHub to check for yt-dlp updates, and to Google if you use Drive.
- Site cookies are kept in a temporary file only while a download runs, and are deleted when it ends. They are never written to history, logs or the command line.
- Google Drive access lives in rclone's config on your computer. The app never touches your Drive password or tokens.

## Limitations

- Downloads from DRM-protected platforms (Netflix, Disney+ and similar) are not possible.
- Some sites won't allow downloading videos that require sign-in. In that case, send the video from the extension while signed in; the needed cookies are passed to the app.
- When uploading to Drive, the data still goes through your internet connection. What you save is disk space, not bandwidth.

## Development

```powershell
python gdrive_gui.py                    # run the app in development mode
python -m unittest discover tests       # run the tests
```

| File | Role |
|---|---|
| `gdrive_gui.py` | Window, queue, and the core the UI talks to |
| `ui/` | The interface (HTML, CSS, JavaScript) |
| `jobs.py` | URL selection, yt-dlp options, cookies, Drive streaming |
| `library.py` | Files view: scanning, series grouping, moving |
| `bridge.py` | Local bridge between the extension and the app |
| `tray.py` | Notification area icon while the window is closed |
| `media_meta.py` | Cover art and the accent colour taken from the video |
| `ytdlp_loader.py`, `ytdlp_update.py` | yt-dlp self-updating |
| `browser_extension/` | Chrome/Edge extension |
| `install.ps1` | Packaging and fixed installation |
| `version.py` | Single source of the version number |

### Releasing a new version

Versions follow [Semantic Versioning](https://semver.org/): bug fixes bump the last number (0.5.2 → 0.5.3), new features bump the middle one (0.5.2 → 0.6.0).

1. Set `__version__` in `version.py` and `version` in `browser_extension/manifest.json` to the new number.
2. In `CHANGELOG.md`, move everything under "Yayımlanmadı" (Unreleased) into a section for the new version.
3. Run the tests (they also check that the version numbers match), commit, and add a tag such as `v0.5.3`.

All changes are listed in [CHANGELOG.md](CHANGELOG.md) (in Turkish).

## Credits

Built on [yt-dlp](https://github.com/yt-dlp/yt-dlp), [rclone](https://rclone.org), [pywebview](https://pywebview.flowrl.com) and [FFmpeg](https://ffmpeg.org). The covers in the screenshots belong to Blender Studio's open films ([CC BY](https://studio.blender.org/films/)).

## License

[MIT](LICENSE)
