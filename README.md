# GLITCHD — Audio Reactive Desktop

**Turn your desktop into a living music visualizer.**

GLITCHD is a real-time audio-reactive desktop application that transforms music into dynamic visual effects across your screen. Unlike traditional audio visualizers, GLITCHD brings the visualization directly to your desktop.

Originally developed for Linux and Hyprland, GLITCHD is now also available as an experimental Windows application.

## Features

- **Melodic Glitches** — Up to 16 independent horizontal distortions triggered by melodic changes.
- **Digital Rain** — Falling digital characters reacting to percussion, cymbals and hi-hats.
- **Bass Glow** — Smooth ambient edge lighting responding to sustained low frequencies.
- **Kick Response** — Independent bass pulses synchronized with low-frequency transients.
- **Custom Color Palette** — Two independently configurable colors.
- **Real-Time Audio Analysis** — Separate detection mechanisms for melody, bass and percussion.
- **Desktop Distortion** — Experimental real-time screen deformation using DXGI.
- **System Audio Capture** — Works with music from Spotify, YouTube, games and other applications through WASAPI loopback.

## Installation

1. Open the **Actions** tab of this repository.
2. Select the latest successful Windows build.
3. Download the Windows x64 artifact.
4. Extract the archive and run `GLITCHD-Setup.exe`.
5. Launch GLITCHD from the Start menu.
6. Select your colors, press **START**, and play some music.

Python and the required libraries are bundled with the application.

**Note:** Current builds are unsigned development previews. Windows security mechanisms may block the installer. A trusted, digitally signed distribution is planned.

## System Requirements

| Component | Requirement |
|---|---|
| Operating system | Windows 10 (2004 or newer) / Windows 11 |
| Architecture | x64 |
| Audio | WASAPI-compatible output device |
| Graphics | DXGI support for experimental screen distortion |
| Administrator privileges | Not required for standard installation |

## How It Works

GLITCHD analyzes system audio and separates different musical characteristics into independent visual channels.

| Audio component | Visual response |
|---|---|
| Melody | Horizontal glitch distortions |
| Sustained bass | Ambient edge lighting |
| Kick drums | Smooth bass pulses |
| Percussion | Digital rain |
| Musical intensity | Dynamic effect strength |

The objective is to create a visual experience that follows the structure of the music rather than simply reacting to its volume.

## Privacy

GLITCHD processes audio and screen data locally.

- No microphone recording required.
- No audio or screen recordings stored.
- No transmission of captured audio or screen content.
- No DLL injection.
- No background service or automatic startup.

## Building From Source

The Windows installer can be built automatically using GitHub Actions.

Navigate to **Actions → Build GLITCHD for Windows → Run workflow**.

The resulting artifact contains:

- `GLITCHD-Setup.exe`
- `SHA256.txt`

For local development, Python 3.12 x64 and Inno Setup are required. Run `./Build-Windows.ps1` from PowerShell.

## Technology Stack

- Python
- NumPy
- PySide6 / Qt
- WASAPI / PyAudioWPatch
- DXGI / DXcam
- PyInstaller
- Inno Setup
- GitHub Actions

## Development Roadmap

- [x] Linux / Hyprland prototype
- [x] Windows desktop application
- [x] Graphical control panel
- [x] Custom dual-color palette
- [x] Automated Windows installer builds
- [x] Independent musical effect channels
- [ ] Improved instrument separation
- [ ] Improved melody tracking
- [ ] Advanced effect customization
- [ ] Multi-monitor support
- [ ] Full HDR compatibility
- [ ] Digitally signed releases
- [ ] Performance optimization

## Development Status

GLITCHD is an experimental project under active development. Windows installation and basic functionality have been tested, but audio detection, visual accuracy and compatibility are still being improved.

Experimental desktop distortion may not work correctly with HDR, exclusive fullscreen applications, protected content or games using anti-cheat software.

---

**GLITCHD — Don't just hear the music. See it.**
