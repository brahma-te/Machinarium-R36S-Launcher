# Machinarium on R36S

**[Download the 0.7 launcher](https://github.com/brahma-te/Machinarium-R36S-Launcher/releases/download/v0.7/Machinarium-R36S.sh)** · [SHA-256](https://github.com/brahma-te/Machinarium-R36S-Launcher/releases/download/v0.7/Machinarium-R36S.sh.sha256) · [Gameplay on r/R36S](https://www.reddit.com/r/R36S/comments/1ytxmk2/i_got_machinarium_running_on_my_r36s/)

Play Machinarium on an R36S with both sticks and the built-in buttons. This unofficial launcher runs the Windows game offline through Box64 and Wine. I tested it on **dArkOSen with PortMaster**.

**You need your own copy of [Machinarium Collector’s Edition from GOG](https://www.gog.com/en/game/machinarium_collectors_edition).** The launcher checks for Windows build **6070-B (96036)**. No game files, GOG installer or saves are included.

> A little disclaimer before we start — the idea was mine, the implementation was done by ChatGPT Astra 6.3. 😉

## Install

1. Install the GOG game on your PC. On the R36S, allow **2 GiB free on the first SD card’s ROMS partition** and **640 MiB on the system partition** before copying.
2. Download **[Machinarium-R36S.sh](https://github.com/brahma-te/Machinarium-R36S-Launcher/releases/download/v0.7/Machinarium-R36S.sh)** (184 MiB) and copy it into `ports`. Copy the whole installed game folder beside it and name that folder `Machinarium`. Keep the files inside it together.

```text
ports/
├── Machinarium-R36S.sh
└── Machinarium/
    ├── Machinarium.exe
    ├── arch_win/
    └── …remaining installed files
```

3. Safely eject the card, put it back in the R36S and open **Ports → Machinarium-R36S**. The first launch takes several minutes. Leave the handheld powered on while it sets up Wine. Press **A** at the title screen.

The single `.sh` file includes the runtime. Copy it unchanged. GitHub’s **Code → Download ZIP** contains the source code. After setup, the menu entry may appear as **Machinarium**. Refresh the game list if the preview is missing.

## Controls

| Button | Action |
| --- | --- |
| Left stick | Move the cursor quickly |
| Right stick | Fine positioning |
| D-pad | Move at a steady speed |
| A or R1 | Click, or hold to drag |
| B | Right-click |
| X | Show the inventory |
| Y | Open the hint |
| START or L1 | Open the game menu |
| SELECT + X | Cycle **60 FPS → uncapped → 30 FPS**. The setting is saved. |
| SELECT + START | Hold for about a second to exit. Save first. |

Hold **SELECT** first for either shortcut. In the scrapyard, put the robot back together before trying to walk. Then click a reachable spot to move.

## Screenshots from the R36S

| Main menu | Opening sequence |
| :---: | :---: |
| ![The city and the main menu](launcher/menu.png) | ![An airship drops scrap on the outskirts of the city](screenshots/arrival.png) |
| **The scrapyard** | **Inventory open** |
| ![The robot in the scrapyard with the white cursor](screenshots/scrapyard.png) | ![The inventory and hint controls along the top of the screen](screenshots/inventory.png) |

## Saves and support

Saves live in `/home/ark/.local/share/machinarium-r36s-07/`. Back up the whole profile before making changes. Older ports use separate profiles. If you already have 0.7, keep your original launcher filename when replacing the script so you only have one entry in Ports.

[Setup details and troubleshooting](launcher/README.md) · [Build instructions](launcher/BUILD.md) · [Third-party notices](launcher/NOTICES.md) · [Report a problem](https://github.com/brahma-te/Machinarium-R36S-Launcher/issues)

This is a community project. Machinarium and the artwork shown in the screenshots belong to Amanita Design and their respective rights holders. No affiliation with Amanita Design, GOG or PortMaster is implied.

Greetings from Ukraine! 🇺🇦
