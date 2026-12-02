# Sanibel Fire and Rescue Station 172

Test project for the construction skills evals. Per the project summary on the drawings, the project is a new two-story fire station facility, built after demolition of an existing building.

The facts below are from the project manual cover and title pages.

| | |
|---|---|
| **Documents** | 100% Construction Documents, issued January 5, 2024 |
| **Commission No.** | 2023820 |
| **Owner** | Sanibel Fire and Rescue District |
| **Architect** | Schenkel Shultz Architecture |
| **Structural** | TRC Worldwide Engineering, Inc. |
| **Mechanical / Electrical / Plumbing / Fire Protection / Technology** | OCI Associates, Inc. |
| **Civil** | RESPEC |

## Folder Structure

```
01 - Drawings/          ← drawing PDFs (downloaded separately)
02 - Specifications/    ← project manual, two volumes (downloaded separately)
05 - RFIs/              ← blank RFI log
08 - Daily Reports/     ← blank daily report template
14 - Punch List/        ← blank punch list template
15 - Closeout/          ← empty
16 - Templates/         ← blank forms: bid form, bid tab, procurement log, daily report,
                          punch list, rough-in inspection checklist, safety plan
```

## Getting the Drawings and Specifications

The PDFs are not in the repository, and this set is optional: only the `real` eval cases need it. The six files are:

- `SFRD #172_BID SET - Architectural Set_2024.01.05.pdf`
- `SFRD #172_BID SET - Civil_2023.12.22.pdf`
- `SFRD #172_BID SET - Electrical_2024.01.05.pdf`
- `SFRD #172_BID SET - Mechanical_2024.01.05.pdf`
- `2024-01-05 - SANIBEL FS - CD SPECS - VOL-1.pdf`
- `2024-01-05 - SANIBEL FS - CD SPECS - VOL-2.pdf`

Download them from the owner's Google Drive folders, which anyone with the link can view: `01 - Plans` holds the four drawing sets (https://drive.google.com/drive/folders/1daHRgQ7AZW71MWdTbeO5TPXpVR47Ux9t) and `02 - Specifications` holds both volumes (https://drive.google.com/drive/folders/1rAUukoAtcYixLcrwOtbMtAKQ0Jx3RKHj). The original source is the Sanibel Fire and Rescue District, which posted them with its Invitation to Bid 24-001 (https://sfrd.specialdistrict.org/itb-24-001); that page may no longer list them. **The district's procurement page now lists Station 171's bid set (files named `SFRD #171_...`), a different building:** those files are not the test set. Place the four drawing PDFs from Drive's `01 - Plans` in this folder's `01 - Drawings/` and the two volumes in `02 - Specifications/`, with their names unchanged.

[`docs/RUNNING_EVALS.md`](../../../docs/RUNNING_EVALS.md#get-test-documents) lists each file with its page count and size. Git ignores everything inside those two folders.

The drawing set contains the architectural, civil, electrical and mechanical sheets. The cover sheet also indexes structural, plumbing, fire protection, technology and landscape sheets, which are not part of this set.
