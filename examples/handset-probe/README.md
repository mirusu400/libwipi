# SCH-W8300 QPST handset probe

This is the first physical-device experiment for the owner-reported Samsung
SCH-W8300. It is intentionally small and uses only static storage plus eleven
graphics/timer calls. Its KTF adapter follows the dynamic provider path observed
in a loaded SPH-W8300 KTF client: init parameter 4 supplies the named-interface
lookup, `WIPIC_knlInterface` resolves the kernel table, and kernel slot `+0x84`
returns the master vector. It does not use the SKT SCH-W830 fixed import root.

The ABI path has live sibling-device evidence. The owner-reported model string,
firmware, install-container acceptance, and lifecycle behavior remain candidates
until this exact handset is tested.

## BUILD 06 target

BUILD 05's GoodTime Music target is unsuitable: its installed JAR is an OMA DRM
DCF and the handset owner reports that launching it requires a certificate flow
whose server has shut down. BUILD 06 therefore uses the backed-up D2 system slot
identified by the QPST guide:

```text
PID:010100D2
AID:010100D2
Name:DRM UI App
MClass:Clet
Type:2
MaxThread:5
Hidden:1
exe_info:205Clet:/W/apps/010100D2/010100D2.jar
```

The backed-up ADF, 63-byte class record, and global `exe_info` agree. The
installed 35809-byte `010100D2.jar` is a raw ZIP containing only the 63896-byte
`client.bin2652`; there is no manifest. BUILD 06 matches that client-only JAR
shape. The generated client suffix uses BUILD 06's actual BSS size and therefore
does not need to remain `2652`.

Because the original D2 ADF says `Hidden:1`, replacing only its JAR cannot make
an entry appear in the download list. The handset payload also needs a copy of
the backed-up D2 ADF with only these two values changed:

```text
Name:libwipi SCH-W8300 probe BUILD 06
Hidden:0
```

PID, AID, MClass, and every other ADF byte remain unchanged. The global
`exe_info` must be removed only after the patched ADF and replacement JAR are on
the phone so that the reboot rebuilds the visible registration from them.

Build and inspect the candidate ZIP:

```powershell
make package inspect
```

The package is written to:

```text
build/wipi-1.2.1/ktf-samsung/
  sch-w8300-qpst-probe/010100D2-BUILD06.zip
```

The transfer ZIP contains only `010100D2.jar`. Its JAR contains only one
`client.bin{BSS}` entry, just like the original D2 JAR. Its native image provides
the registered class `Clet`, the evidence-backed `WIPI_exe` and `ExeInterface`
names, and the self-relocating KTF client framing first introduced in BUILD 03.
The blue probe screen identifies itself as `QPST BUILD 06`.

Create the versioned ADF next to the built package from the owner's backup:

```powershell
python tools/patch_ktf_adf.py `
  --input C:\Users\OWNER\Desktop\backup\010100D2\__adf__ `
  --output examples\handset-probe\build\wipi-1.2.1\ktf-samsung\sch-w8300-qpst-probe\BUILD06-payload\__adf__ `
  --name "libwipi SCH-W8300 probe BUILD 06" `
  --visible
```

## Handset procedure

Confirm the complete original directory and global registry remain backed up:

```text
C:\Users\OWNER\Desktop\backup\010100D2
C:\Users\OWNER\Desktop\backup\0102D353\exe_info
```

Then:

1. Extract `010100D2.jar` from `010100D2-BUILD06.zip` on the PC.
2. Confirm the generated `BUILD06-payload/__adf__` still has `PID/AID
   010100D2`, `MClass Clet`, the BUILD 06 Name, and `Hidden:0`.
3. Overwrite `/brew/mod/wipiplayer/W/apps/010100D2/010100D2.jar` on the phone.
4. Overwrite `/brew/mod/wipiplayer/W/apps/010100D2/__adf__` with the generated
   BUILD 06 ADF.
5. Do not change `__class__`, `__env__`, or any D2 icon.
6. Delete only `/brew/mod/wipiplayer/W/exe_info` after both copies complete.
7. Reboot the handset and check the download list for the exact BUILD 06 name.

WIPI Manager is not needed because the JAR already has the target AID filename.
The cache deletion is required for this visibility probe; deleting it before
both D2 replacements are complete risks rebuilding the old hidden record.

Expected milestones, in order:

1. The download list shows `libwipi SCH-W8300 probe BUILD 06` after reboot.
2. Launch does not report that the program is unregistered.
3. The D2 loader accepts the client-only raw ZIP replacement.
4. A blue screen shows `SCH-W8300 PROBE`, `SCREEN OK`, and `QPST BUILD 06`.
5. `TICK` advances once per second.

Stop at the first failed milestone and retain the exact error photo. If the list
entry disappears, the phone behaves abnormally, or launch affects DRM handling,
restore the complete backed-up `010100D2` directory and the original global
`exe_info`, then reboot.

A successful build or QPST copy is not a load, entry, first-frame, timer, or
real-device compatibility result. Record the firmware version and tested ZIP
SHA-256 before promoting any milestone.
