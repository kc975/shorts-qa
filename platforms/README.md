# Platform presets

Each JSON file here is one app. The file name is what people type after `--platform`, so `shorts.json` becomes `--platform shorts`. The checker finds new files by itself, so it never needs to change.

## Example

```json
{
  "name": "Example App",
  "source": "Measured on a Pixel 9 screenshot, app version 1.2, December 2026.",
  "zones": {
    "buttons": {"x": 0.84, "y": 0.4, "width": 0.16, "height": 0.4},
    "caption": {"x": 0, "y": 0.8, "width": 1, "height": 0.2},
    "top": {"x": 0, "y": 0, "width": 1, "height": 0.07}
  }
}
```

The video shape is 1080x1920 unless you add your own. This one is for wide videos:

```json
{
  "name": "Example Wide App",
  "source": "Estimate. Not measured in the app.",
  "size": {"width": 1920, "height": 1080},
  "larger_ok": true,
  "limits": {"max_duration": 3600, "max_shot": 15},
  "zones": {
    "controls": {"x": 0, "y": 0.86, "width": 1, "height": 0.14}
  }
}
```

## Fields

| Field | What to write |
|---|---|
| `name` | The app's name as people know it. It appears in the web page report. |
| `source` | Where the numbers came from: the phone, app version and date. If you guessed, say "Estimate". |
| `zones` | The areas the app covers. Use one or more of the four below, and leave out any the app doesn't have. |
| `size` | Optional. The best size in pixels, which also sets the shape. Normally 1080x1920. |
| `larger_ok` | Optional. Write `true` if the app shows bigger videos, such as 4K, in full quality. Normally `false`. |
| `limits` | Optional. Only the limits that differ from the normal ones below. |
| `long_video` | Optional. For a length the app allows but doesn't like. `over` is a number of seconds and `note` is what to tell people, such as `{"over": 180, "note": "This app shows longer videos to fewer people"}`. |

| Zone | Colour | What it covers |
|---|---|---|
| `buttons` | Red | Like, comment and share buttons |
| `caption` | Orange | Title, caption and account name |
| `top` | Blue | Tabs and search |
| `controls` | Purple | Player buttons and the play bar |

| Limit, in seconds | Normally | What it does |
|---|---|---|
| `min_duration` | 3 | A shorter video fails |
| `max_duration` | 180 | A longer video fails |
| `max_silence` | 0.8 | Warns about silent gaps this long |
| `max_static` | 4 | Warns when nothing moves for this long |
| `max_black` | 1 | Warns when the picture is completely black for this long. An ending may be twice as long, an opening only half as long |
| `max_shot` | 3 | Adds a note when shots are longer than this on average |

Each zone is a box. All four numbers are shares of the picture from 0 to 1, so `0.25` means 25%:

- `x` is how far the box starts from the left edge, and `y` is how far it starts from the top.
- `width` and `height` are its size, at least `0.01` each. The box must stay inside the picture.

To add an app, follow the steps in [CONTRIBUTING.md](https://github.com/kc975/shorts-qa/blob/main/CONTRIBUTING.md#add-a-platform-preset).
