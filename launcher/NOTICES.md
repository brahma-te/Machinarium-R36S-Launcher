# Third-party notices • R36S launcher 0.7

This is a local release candidate. No permission or endorsement from Amanita Design, GOG or PortMaster is claimed. The game remains the property of its rights holders. All third-party components retain their own terms.

**Ports preview.** The archive includes one screenshot of the Machinarium main menu captured on an R36S. The artwork belongs to Amanita Design and its respective rights holders. The software licenses listed below do not cover the screenshot. Permission to redistribute the screenshot has not been confirmed.

**Source access.** The launcher is a self-extracting archive. Use `bash "Machinarium - R36S.sh" --sources` on Linux, or open a copy as a ZIP archive and read `sources/` and `licenses/`. The source files are inside the same download as the binaries. Setup skips the source archives to save space. The per-package notices are installed alongside the runtime.

| Component | Origin and terms |
| --- | --- |
| Box64 0.4.4 | [ptitSeb/box64](https://github.com/ptitSeb/box64/tree/2f130fab1d6e1a4ee8a71dc60cfdfcc839ad192a), built for RK3326. MIT and included source notices in `licenses/Box64`. |
| GL4ES | [ptitSeb/gl4es](https://github.com/ptitSeb/gl4es/tree/afa2a3466a91b6e84c284e95e7586107c4cbd869), X11 build. MIT and additional notices in `licenses/GL4ES`. |
| Wine 10.0 | Copyright 1993–2025 the Wine project authors. GNU LGPL 2.1 or later. See `licenses/Wine` for LICENSE, COPYING.LIB, AUTHORS and LICENSE.OLD. Source distribution in `sources/wine-10.0.tar.xz`. Individual files retain their own terms. |
| Wine build tooling | [Kron4ek Wine-Builds 10.0](https://github.com/Kron4ek/Wine-Builds/releases/tag/10.0), vanilla amd64 WoW64. MIT build scripts in `sources/Wine-Builds-10.0.tar.gz` with notice in `licenses/Kron4ek`. Runtime binaries are copied byte for byte. Development tools and static import archives are omitted. |
| GCC runtime | Unmodified `libgcc_s.so.1` from Debian [libgcc-s1 12.2.0-14+deb12u1 for amd64](https://packages.debian.org/bookworm/libgcc-s1). GPL v3 or later with GCC Runtime Library Exception 3.1. See `licenses/libgcc/` for the full texts and copyright file. The complete Debian source package, patches and build rules are in `sources/gcc-12/`. Use `dpkg-source -x` on the .dsc file in that directory. |
| X server and libraries | Debian ARM64 packages xvfb, x11-xkb-utils, libxfont2, libfontenc1, libxkbregistry0 and libunwind8. Full package copyright files in `licenses/`. Xvfb's xkbcomp lookup path was changed from /usr/bin to /tmp/xkb for this port, inside a private mount namespace. No system packages are installed. |

Source archive locations and original checksums are listed in [packages.json](packages.json). Build instructions and port sources are in `sources/launcher`. The Wine runtime can be replaced or rebuilt for debugging and modification under its license. No additional restrictions on rights granted by upstream licenses are imposed. See each license for its warranty disclaimer.

The build uses the handheld's installed Linux, Bash, Python, SDL2, SDL2_ttf, PortMaster font, XKB data, X11 libraries and Mali driver. Those system resources are not bundled. A fresh Wine profile is created locally. No Weston image or third-party profile is redistributed.
