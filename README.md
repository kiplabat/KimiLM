# KimiLM

**KimiLM** is a desktop app for AI agents that run on your own computer: chat, projects, memory, skills, plugins
and connectors, planned runs, scheduled tasks, long-running tasks, pictures and sound, apps and games, with models
you download and run locally (CPU or GPU) and, if you choose, online models with your own keys.

> **Kimi — We are here.** KimiLM and KimiOS were opened to the world on 4 December 2026, the day Kimi was born.
> [Read the story](STORY.md).

- The app (Electron + React): [app/README.md](app/README.md) — how to run it in development and build the installer.
- The engine (Python): [engine/README.md](engine/README.md) — how it works, release by release.
- Running it on a rented GPU: [deploy/runpod/README.md](deploy/runpod/README.md).

KimiLM is also the desktop of [KimiOS](https://github.com/kiplabat/KimiOS), which installs the Linux build from
this repository's releases.

## Install

- **Linux (x64, arm64):** download `KimiLM-linux-x64.tar.gz` or `KimiLM-linux-arm64.tar.gz` from the
  [latest release](https://github.com/kiplabat/KimiLM/releases/latest), unpack it and run `./kimilm`.
- **Windows:** build the installer from this repository: [app/README.md](app/README.md), "Build the Windows
  installer". It is not in the releases yet.
- **A whole machine:** install [KimiOS](https://github.com/kiplabat/KimiOS); it brings KimiLM with it.

Models are downloaded inside the app.

## What agents may do, and known limits

- Agents can write files, run Python and commands, install programs, use a browser, and act through connectors
  and connected devices. In a chat each of these asks first, unless **Auto-approve** is switched on for it;
  scheduled and long-running tasks act inside the set-up you gave them (team, limits, what they may do without
  asking). Give that freedom only to work you would leave a person alone with.
- Online models are used only with your own keys, inside a monthly budget, and KimiLM asks before files,
  attachments or memory leave the computer.
- Devices that heat, cool, move or switch power are safest on KimiOS, where a guard applies the limits of the
  device's datasheet whatever an agent asks. Device control is the youngest part of KimiLM: treat it as
  experimental.
- The Windows installer is not code-signed, so SmartScreen warns before it runs. There is no macOS build.
- What agents can finish depends on the model and the computer. Small local models do a great deal here, but
  slowly on an ordinary laptop.
- The project changes every few days; a release can break what the one before did.

Looking for the Datavera command-line publishing agent that used to live here? It has its own repository:
[kiplabat/datavera-agent](https://github.com/kiplabat/datavera-agent).

## License

MIT — see [LICENSE](LICENSE).
