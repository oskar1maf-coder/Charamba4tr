# Charamba poster

Posts Charamba's approved reels and photos to Instagram on schedule.

## How it works
- `calendar.json` lists every post: date, file, caption, status.
- Every 15 minutes GitHub runs **Post scheduled reels**. Any post with status `approved` whose time has passed gets published, one per run.
- Videos and photos live in the **reels** release of this repo, which gives Instagram the public link it needs to fetch them.
- The access token is the `IG_ACCESS_TOKEN` secret. It is never written to a file or printed in logs.

## Status
| Status | Meaning |
|---|---|
| `draft` | Planned, not approved. Never posts. |
| `approved` | Will post at its time. |
| `publishing` | In progress. If it stays here, the run was interrupted: check Instagram before doing anything. It is never retried automatically. |
| `posted` | Done. `permalink` links to the post. |
| `failed` | Didn't post. `error` says why. Fix it and set back to `approved` to retry. |

## Checking the connection
Actions → **Check connection** → Run workflow. It shows the account name and publishing quota.

## Limits
- Reels posted through the API use the video's own audio. They can't attach the song from Instagram's music library, so there's no "Add to Spotify" button on these. The audio is named "The City – Charamba".
- TikTok is not automated yet.
