# Install profiles

An install profile binds one source API level and one ABI adapter to a specific
container, loader, import, entry, and installation contract. It must not be
used to infer facts about every device that shares the ABI profile.

`aram-wie-raptor.json` is the implemented WIPI-C 1.2.1 emulator contract. It
records the LGT/Raptor ELF and package layout, pinned ARAM and WIE revisions,
their environment-specific method/return differences, the install-scoped
memory rule, and the exact conformance evidence file. Its package and
interactive emulator claims are true; its real-device claim is false.

`aram-ktf.json` records the observed KTF distribution ZIP shape and ARAM's
raw-image bootstrap contract for the `ktf-samsung` ABI. The libwipi MClass
wrapper is explicitly emulator-scoped: the ZIP has the carrier archive shape,
but no real handset/model/firmware installation claim is made.

`sch-w8300-qpst-probe.json` is a separate, experimental slot-replacement
contract. The handset backup established that D1, D2, D3, and D5 are hidden
GEOTEL DRM system applications, invalidating the earlier public-D5 identity
assumption. The GoodTime Music BUILD 05 target is also unsuitable because it
uses an OMA DRM DCF and its certificate server is no longer available. BUILD 06
uses the backed-up raw-ZIP D2 system slot (`010100D2`, `Clet`). It replaces only
the JAR, patches only Name and Hidden in a backup-derived ADF, and requires
regenerating `exe_info` after both files are copied. The probe uses the
self-relocating KTF client shape confirmed from a public KTF package; every
handset execution milestone remains false until the named phone and firmware
are tested.
