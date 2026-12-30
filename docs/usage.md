# User guide

## Find large items

1. Select a drive with the arrow in **Scan location**, paste a folder path or choose **Browse**.
2. Set **Larger than** in KB, MB, GB or TB. The default is 10 GB. Exact matches are excluded.
3. Choose **Start scan**. Results appear as files are found and folders finish. **Stop scan** keeps partial results. A slow or offline drive can take time to respond to a stop request.
4. Switch between **Folders** and **Files** without rescanning. Type a name or part of a path in the filter. Click a heading to sort.
5. Double-click a folder to open it in Explorer. Double-click a file to select it in Explorer. The app does not open the file. **Copy path** copies the full path, even if it is shortened on screen.
6. **Export CSV** saves the current filtered list, including every page, in the chosen sort order. Wait for the scan to finish for complete results. The CSV includes exact byte counts and full paths.

**Deepest folders only** hides parent folders when a subfolder also qualifies. If both a 30 GB Videos folder and its 22 GB Trips subfolder exceed the limit, only Trips appears. Clear the checkbox to see both. Parent sizes include child sizes, so adding every row together can double-count data.

The filter searches the current scan. Change the size or location and start another scan to search a different set of items. Very low limits on large drives can produce many results and use more memory.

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
| Esc | Stop a running scan |

## Terminal use

Run from the extracted source directory. Passing a path prints results as the scan progresses. A summary and any read errors go to standard error. Use Ctrl+C to stop.

```powershell
py -3 find_large_folders.py C:\
py -3 find_large_folders.py "$env:USERPROFILE\Downloads" --size 250 --unit MB --show files
py -3 find_large_folders.py D:\ --size 2.5 --unit GB --show folders
```

The `--show` choices are `deepest` (default), `folders` (includes parents) and `files`.
