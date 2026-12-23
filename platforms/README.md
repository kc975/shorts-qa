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

## Fields

| Field | What to write |
|---|---|
| `name` | The app's name as people know it. It appears in the web page report. |
| `source` | Where the numbers came from: the phone, app version and date. If you guessed, say "Estimate". |
| `zones` | The areas the app covers. Use one or more of the three below, and leave out any the app doesn't have. |

| Zone | Colour | What it covers |
|---|---|---|
| `buttons` | Red | Like, comment and share buttons |
| `caption` | Orange | Title, caption and account name |
| `top` | Blue | Tabs and search |

Each zone is a box. All four numbers are shares of the picture from 0 to 1, so `0.25` means 25%:

- `x` is how far the box starts from the left edge, and `y` is how far it starts from the top.
- `width` and `height` are its size, at least `0.01` each. The box must stay inside the picture.

To add an app, follow the steps in [CONTRIBUTING.md](https://github.com/kc975/shorts-qa/blob/main/CONTRIBUTING.md#add-a-platform-preset).
