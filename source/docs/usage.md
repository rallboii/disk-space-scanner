# User guide

## Find large items

1. Select a drive with the arrow in **Drive or folder**, paste a folder path or select **Choose folder**.
2. Set **Find items larger than** in KB, MB, GB or TB. The default is 10 GB. Exact matches are excluded.
3. Choose **Start scan**. Results appear as files are found and folders finish. **Stop scan** keeps partial results. A slow or offline drive can take time to respond to a stop request.
4. Switch between **Folders** and **Files** without rescanning. Type a name or part of a path in the filter. Click a heading to sort.
5. Double-click a folder to open it in Explorer. Double-click a file to select it in Explorer. The app does not open the file. **Copy path** copies the full path, even if it is shortened on screen.
6. **Export CSV** saves the current filtered list, including every page, in the chosen sort order. Wait for the scan to finish for complete results. The CSV includes exact byte counts and full paths.

### Why does a large folder sometimes disappear?

Say your Videos folder takes up 30 GB, including 22 GB in a subfolder called Trips. With a 10 GB limit, both qualify. **Hide parent folders** shows Trips so you can go straight to the files taking up space.

Uncheck **Hide parent folders** to see both sizes without scanning again. The 30 GB already includes Trips, so adding the two rows would count those files twice.

To change the size limit or scan a different location, select **Start scan** again. Very low limits on large drives can produce many results and use more memory.

## Quick access and filtering

Select **Downloads**, **Desktop**, **Documents** or **Videos** to fill in the scan location. Check the size and select **Start scan** when ready. Changing the location or size leaves previous results visible until you start a new scan.

Type a name or path before, during or after a scan. The filter stays active across scans until you clear it. Click the **×** at the end of the field to see all matches again. Hover over a result to see its complete path. Select a result to enable **Copy path** and **Open folder** or **Show in Explorer**.

## Quick settings

Select the gear or press **Ctrl+,**. Changes take effect immediately. Press **Tab** to move between controls and **Space** to change the selected option. Select **Done** or press **Esc** to close the panel.

![Quick settings with dark mode active](quick-settings.png)

| Setting | Default | What it does |
| --- | --- | --- |
| Dark mode | On | Switches the app between dark and light colors. Windows controls its own file dialogs and menus. |
| Larger result text | Off | Enlarges filenames, paths and sizes and adds space between rows. |
| Remember size limit | Off | Reuses your chosen number and unit the next time you open the app. |
| Hover tips | On | Explains controls and displays full result paths when you pause the pointer over them. |

**Restore defaults** resets these preferences. Changes are saved for your Windows account in `%LOCALAPPDATA%\Disk Space Scanner\settings.json`. The app keeps scan paths, search terms and results out of that file.

## How to read the totals

- Sizes are logical file lengths, using 1,024 MB per GB as in the original tool. Compression, sparse files, cloud storage and hard links can make physical disk usage different. Each hard-linked name counts separately.
- A scan uses your current permissions. Unreadable items are excluded from totals. Links and junctions below the selected root are skipped to avoid loops. Select the skipped count to see the breakdown and up to 40 read errors.
- The status bar totals include all readable files, including those below the limit. The tab counts include qualifying items before the text filter. The bottom result count reflects the filter.
- A scan measures files as it encounters them. Files added or changed during a scan may affect the totals.

## Shortcuts

| Shortcut | Action |
| --- | --- |
| Ctrl+O | Browse for a folder |
| Ctrl+F | Focus the filter |
| Ctrl+C | Copy the selected result path when the table has focus |
| Enter | Scan from the location or size field, or show a selected result in Explorer |
| Ctrl+, | Open or close Quick settings |
| Esc | Close settings, clear a focused filter or stop a running scan |

## Terminal use

These optional commands use Python 3.11 or later. Run them in the `source` folder. Passing a path prints results as the scan progresses. A summary and any read errors go to standard error. Use Ctrl+C to stop.

```powershell
py -3 find_large_folders.py C:\
py -3 find_large_folders.py "$env:USERPROFILE\Downloads" --size 250 --unit MB --show files
py -3 find_large_folders.py D:\ --size 2.5 --unit GB --show folders
```

The `--show` choices are `deepest` (default), `folders` (includes parents) and `files`.
