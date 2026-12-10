# easy-shuttle

Move files between your computer and a server from any browser: phone, laptop, whatever. One Python file, standard library only, no install.

![Uploading a photo, previewing photos and videos, and browsing a folder](docs/demo.gif)

<sub>[Watch as MP4](docs/demo.mp4)</sub>

- **Upload:** paste, drag and drop, or pick files. The server path is copied to your clipboard.
- **Preview:** photos and videos open in the browser (← → to step through, Esc to close). Videos stream with seeking, including on iOS Safari.
- **Browse folders:** open subfolders, go back up with the path bar or the browser's Back button. Uploads go into the folder you have open.
- **Download, copy path, delete.**

## Screenshots

| Files | Preview |
|---|---|
| ![File list with photo and video thumbnails](docs/list.png) | ![A photo open in the preview](docs/preview.png) |
| **Folders** | **Phone** |
| ![Inside a folder, with the path bar](docs/folder.png) | <img src="docs/mobile.png" alt="File list on a phone" width="300"> |

## Run

```sh
./start.sh            # background, on localhost and your Tailscale IP if Tailscale is up
# or
python3 server.py 127.0.0.1 [more-ips...]
```

Open `http://<ip>:8765`. Uploads go to `./files`.

## Share more folders

Create `dirs.json` next to `server.py` (it is gitignored):

```json
{"videos": "~/projects/videos/out"}
```

Those folders are listed and downloadable, but read-only: uploads and deletes only touch `./files`.

## Security

There is no login. Anyone who can reach the port can read, upload and delete. Bind it only to localhost or a private network such as Tailscale, never a public IP.

What it does protect against:
- Other websites in your browser cannot write to it (a custom header forces a CORS preflight) or read from it through DNS rebinding (the Host header is checked).
- Paths cannot escape the shared folders, including through `..`, encoded slashes or symlinks; hidden files are not served.
