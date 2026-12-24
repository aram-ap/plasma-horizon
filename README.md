# Horizon wallpaper for KDE Plasma

The dithered, animated black hole from [apra.dev](https://apra.dev), plus the other backgrounds made while designing the site, drawn on the GPU by a fragment shader. It comes with a live terminal editor, 23 styles and 33 colour themes.

![The black hole from apra.dev](images/website.jpg)

## Gallery

| | |
| --- | --- |
| ![Gargantua](images/gargantua.jpg)<br>**Gargantua**: Black hole, bayer4 dither | ![Dune Sea](images/dune-sea.jpg)<br>**Dune Sea**: Dunes |
| ![Sunrise](images/sunrise.jpg)<br>**Sunrise**: Horizon | ![Ice World](images/ice-world.jpg)<br>**Ice World**: Planet, halftone |
| ![Neon Traces](images/neon-traces.jpg)<br>**Neon Traces**: Circuit with trace lights, no dither | ![Data Bus](images/data-bus.jpg)<br>**Data Bus**: Circuit with trace lights |
| ![Colour Drift](images/colour-drift.jpg)<br>**Colour Drift**: Nebula, cycling colours | ![Terminal](images/terminal.jpg)<br>**Terminal**: Black hole in ASCII |
| ![Comic](images/comic.jpg)<br>**Comic**: Black hole, halftone | ![Engraving](images/engraving.jpg)<br>**Engraving**: Black hole, lines on paper |

<details>
<summary>Every built-in style</summary>

![Every built-in style, labelled](images/all-styles.jpg)

</details>

## Install

Needs KDE Plasma 6, and Python 3.9 or newer for the editor. Made and tested on Plasma 6.8 with Wayland.

```sh
git clone https://github.com/aram-ap/plasma-horizon.git
cd plasma-horizon
./install.sh --set
```

The wallpaper reads its settings from this folder, so keep it somewhere permanent. The editor is linked as `horizon-config` in `~/.local/bin`; if your shell can't find it, run `./configure.py` instead.

```sh
./install.sh --set      # build, install and use it on every screen
./install.sh            # build and install only
./install.sh --restart  # install, then restart the Plasma shell to load changed code
./install.sh --preview  # try it in a window
./install.sh --remove   # uninstall; pick another wallpaper first
```

## Pick a style

Right click the desktop, open **Desktop and Wallpaper** and choose **Horizon**. The page shows every style and colour theme with a preview, including the ones you save. Click one to see it on your desktop, then press **Apply** or **OK** to keep it; **Cancel** goes back. You can also give your current setup a name to save it. **Put back what I had** returns to the settings from when you opened the page.

## Adjust it live

```sh
horizon-config        # or ./configure.py
```

Keep the terminal small enough to see the desktop: every change shows as you make it. Move through **Styles** and **Themes** to try them, and press enter to keep one. The other tabs change single settings.

**Mouse:** click tabs, rows, options and the key hints at the bottom, drag the bars and colour sliders, and use the wheel over a value to nudge it. Right click puts a default back. In most terminals, shift + drag still selects text.

**Keys:** `space` switches dithering, `x` randomises, `u` undoes, `s` saves, and `?` lists the rest.

### Your own styles

Press `s`, or pick the first row of the **Styles** tab, to save everything you have now under a name: scene, position, colours, dither, effects and speed. On the **Themes** tab the same saves only the colours. Yours are listed first. Keep one, change it and press `s` then enter to update it; `n` renames and `delete` deletes.

It also works from scripts and keyboard shortcuts:

```sh
horizon-config --style "Dune Sea"
horizon-config --theme Nord
horizon-config --set dither/style=halftone --set dither/pixel_size=6
horizon-config --random
horizon-config --save-style "My Style"
horizon-config --save-theme "My Colours"
horizon-config --list
horizon-config --reset
```

## What there is

| | |
| --- | --- |
| Scenes | hole, planet, horizon, nebula, dunes, circuit (three of my boards), stars, none |
| Dithers | bayer2, bayer4, bayer8, weave, noise, halftone, lines, hatch, ascii (any characters), smooth, or off |
| Circuit | lights that run along the traces, with their own speed, trail and glow, and waves over the whole board |
| Effects | mouse glow, click to add stars, scanlines, film grain, vignette, hue shift and hue cycling |

## Files

| Path | What |
| --- | --- |
| `horizon.conf` | Your settings, with comments. Made on first install from [`horizon.default.conf`](horizon.default.conf). You can edit it by hand; saving applies it. |
| `themes/colors.conf`, `themes/looks.conf` | The built-in themes and styles. |
| `themes/my-looks.conf`, `themes/my-themes.conf` | The ones you save. Git ignores these and `horizon.conf`, so back them up yourself. |
| `configure.py` | The editor. Its table of settings must match `Horizon.qml`. |
| `package/contents/shaders/horizon.frag` | The picture. The compiled copy next to it is updated by `./install.sh --preview`, which needs `qsb` (Arch: `qt6-shadertools`). |
| `package/contents/ui/Horizon.qml` | Clock, mouse and settings. |
| `tools/make-boards.py` | Rebuilds the circuit textures from the website's boards. Only needed when a board changes. |
| `package/contents/ui/config.qml` | The page in Plasma's wallpaper settings. `Requests.qml` carries out what it applies. |
| `package/contents/ui/Coverage.qml` | Detects windows that hide the desktop. |

The installed wallpaper links to `horizon.conf` here, so run `./install.sh` again if you move this folder.

## License

[MIT](LICENSE)
