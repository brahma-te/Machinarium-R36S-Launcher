# Machinarium on R36S · 0.7

An unofficial offline launcher for the R36S running dArkOSen with PortMaster. It requires your own installed Windows copy of **Machinarium Collector's Edition, GOG 6070-B (96036)**. No game files, soundtrack, installer or save data are supplied.

## Install on the first SD card

1. Leave at least 2 GiB free on the ROMS partition before copying. Allow 640 MiB free on the system partition for the new Wine profile.
2. Copy **Machinarium - R36S.sh** to `ports`. The script contains an archive. Copy it as a binary file and avoid saving it in a text editor.
3. Copy the installed game folder next to the script. Name the folder `Machinarium`. Keep its contents intact.

```text
ports/
  Machinarium - R36S.sh
  Machinarium/
    Machinarium.exe
    Machinarium_old_legacy_32bit_DX9.exe
    Galaxy.dll
    Galaxy64.dll
    d3dx9_27.dll
    arch_win/
      ... 31 files ...
```

4. Safely eject the card, insert it in the R36S and select **Ports → Machinarium - R36S**. Refresh the game list or restart the handheld if needed.
5. Keep the handheld powered on during setup. Allow several minutes for the first launch. The timer at 94% shows elapsed time while Wine creates the profile. A black screen may appear briefly while the game loads.

No internet connection, SSH login, PC installer for the port or separate runtime download is required. Setup checks file names, sizes and SHA-256 hashes. It copies only 36 verified files. The original folder is left intact. Never share the installed folder, game data or profile.

## Ports preview

On first launch, the script installs the included 640 x 480 main menu screenshot in `ports/images` and adds image and thumbnail links to the launcher's entry in `ports/gamelist.xml`. Refresh the game list or restart EmulationStation if your theme still shows a blank panel. The exact layout depends on your theme.

The script preserves existing custom images. Before changing a game list it saves a verified copy named `ports-before-preview-*.xml` in the 0.7 profile. To undo the change, close EmulationStation and restore the relevant entry from that copy. The game can still run if the preview cannot be installed.

## Playing

The white crosshair appears as the main menu fades in. The launcher stops drawing it when the game's cursor takes over. It does not skip the opening animation or change when buttons become active.

To update a previous 0.7 build, close the game and back up your launcher and profile. Replace only `Machinarium - R36S.sh` and launch it. Setup verifies the original graphics adapter and saves it as `mg07-before-cursor.so.bak` in the profile before updating it. Keep the installed game and the existing profile in place.

| Input | Action |
| --- | --- |
| Left stick / right stick | Fast / fine cursor movement |
| D-pad | Steady cursor movement |
| A or R1 | Click. Hold to drag |
| B | Right click |
| X / Y | Inventory / hint |
| START or L1 | In-game menu |
| SELECT + X | 60 FPS → unlimited → 30 FPS |
| SELECT + START | Hold for about a second to exit. Save first |

Press SELECT first for combinations. Click a reachable spot to walk. Assemble the robot first in the opening scene. The FPS setting is a cap and actual frame rates vary by scene.

## Storage and troubleshooting

The script uses `ports/machinarium_07` and a dedicated profile at `/home/ark/.local/share/machinarium-r36s-07/`. Back up the entire profile, including `wine`, before removing or changing it. Existing versions 0.5 and 0.6 have separate profiles. Saves are not imported automatically.

The temporary Wine profile needs space for its own system libraries. Setup compares the DLLs byte for byte, then replaces identical copies with links to `machinarium_07`. Keep that directory in place. Preserve symbolic links when backing up the profile.

- For a missing or mismatched file, recopy that file from the supported installation. A GOG setup EXE does not contain an installed directory layout.
- If setup fails, review `setup.log`, `launch.log`, `prefix.log` and `game.log` in the profile. Check free space and try again.
- To rebuild a damaged runtime, close the game, back up the profile and rename only the generated `machinarium_07` folder. Preserve the original game folder and the launcher.
- This build targets the direct Mali display path on dArkOSen. It does not provide the old Weston or software display modes. Other firmware, game builds and secondary ROM partitions are untested.

## Sources and notices

Read [NOTICES.md](NOTICES.md). To export the bundled source files and licenses on Linux, run `bash "Machinarium - R36S.sh" --sources` in a writable directory. This works without game data. The separate `--check` option verifies your installed game and the archive. There is no affiliation with Amanita Design, GOG or the PortMaster team.
