# Mechrevo Control Center English Patch

A Python patcher that translates the menus, settings, and dialogs in Mechrevo's Dragon Performance Control Center (蛟龙游戏控制中心) into English. It supports the specific build of version 0.3.14 identified below. It runs on Windows with Python 3.8 or later and uses only the standard library.

Also check out the [Control Center Extended English Patch](https://github.com/rdavydov/mechrevo-control-center-extended-english).

![English-patched Dragon Performance Control Center showing CPU, GPU, lighting, fan, and performance settings](screenshot.png)

## Windows executable

Close Control Center, extract the release ZIP, and run `MechrevoControlCenterEnglish.exe`. Keep the `_internal` folder beside the executable. Windows will ask for administrator consent or credentials so the patcher can update the DLL in Program Files. Reopen Control Center after patching.

The patcher looks for a nearby copy of 蛟龙游戏控制中心 first, then checks the standard Program Files locations, including Program Files (x86). To select another folder or see the result in a persistent console, use an administrator PowerShell window:

```powershell
.\MechrevoControlCenterEnglish.exe --folder "C:\Program Files (x86)\蛟龙游戏控制中心"
```

## Run from Python

1. Close Control Center.
2. Open PowerShell in this repository and run the command with the path to your Control Center folder. If you're targeting an installation under Program Files, run PowerShell as administrator.

   ```powershell
   python .\patch_control_center.py --folder "C:\path\to\蛟龙游戏控制中心"
   ```

   You can omit `--folder` to use automatic folder detection. Add `--dry-run` to check the DLL and report its patch status without writing files.

3. Reopen Control Center.

## Files and compatibility

The patcher replaces one application file, `蛟龙游戏控制中心.dll`, and saves the original next to it as `蛟龙游戏控制中心.dll.original`. The patched DLL is unsigned.

The supported original DLL has SHA-256 `9cf8aa88492862c55a2918b59c95c26a7a675cc547bac3c43b1fb6878e347a79`. The patcher also recognizes the English-patched DLL by its own SHA-256 and reports **Already applied**, even if the backup is absent. It rejects other DLL builds.

## Restore Chinese

Close Control Center and copy `蛟龙游戏控制中心.dll.original` over `蛟龙游戏控制中心.dll`. Reopen Control Center.

## Build the executable

Run from the repository on Windows with 64-bit Python:

```powershell
python -m pip install pyinstaller==6.22.3
python -m PyInstaller --onedir --uac-admin --noupx --name MechrevoControlCenterEnglish patch_control_center.py
```

Zip the entire `dist\MechrevoControlCenterEnglish` folder for distribution. The executable bundles Python.
