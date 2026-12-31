# Project guide

The details behind the [README](../README.md). Read it when you need to know how one part works.

## How the assistant stays trustworthy

- It answers only from the person's own plan and approved documents, a manager's own team, or figures HR may see, and shows its sources.
- For support messages, rules choose the action and AI only words it. The manager edits and sends it; nothing is sent automatically.
- For common questions, rules work out the full answer from the records first. The AI must say all of it, so an answer that leaves someone out is not shown.
- Answers with an unknown source, an invented link, number or date, the wrong person named as the blocker, or a sentence cut off are thrown away.
- Known names and email addresses are removed before a question is sent to an AI service.
- If Groq fails, or its answer does not pass the checks, Gemini is tried. If Gemini fails too, built-in rules answer the same question, and the screen says so. When no rule fits a question, the answer says that first.
- Free AI plans have small limits. Groq's may be as low as 100 requests a day, after which Gemini answers.

## New joiners and sign-up links

When HR adds a candidate, a welcome email goes out through [Brevo](https://www.brevo.com) with a sign-up link that works once, for 48 hours. Passwords are never emailed, and only a hash of the link is stored.

Email needs these settings, explained in [.env.example](../.env.example): `BREVO_API_KEY`, `BREVO_BASE_URL`, `EMAIL_FROM`, `EMAIL_FROM_NAME` and `WEBSITE_URL`. Without them, candidates are still added. The invite shows "Email failed" and HR can copy the link.

While `DEMO_SIGN_IN` is on, anyone can open the sample HR account, so it emails only `EMAIL_ALLOWED_RECIPIENTS`. HR signed in with a password can email anyone.

### Many joiners from a sheet

Under **Candidates**, **Add from a sheet** takes an Excel (.xlsx) or CSV file with the columns name, email, role, department and status. HR ticks what means "selected", checks the list and adds everyone together. The file is not saved. Up to 30 welcome emails can be sent in an hour for each HR person; the rest wait on the Candidates page. It needs no extra settings.

## Files and links from the manager

On a joiner's page a manager can share several files and links at once, for one step or for the whole plan. The joiner finds them on Home, on the step and under **Resources**. Only that joiner, their manager and HR can open them; a buddy cannot.

Files (PDF, Word, PowerPoint, Excel, PNG and JPG, up to 10 MB) stay in a private S3-style bucket such as Backblaze B2 and are handed out only by the API. Set `STORAGE_ENDPOINT`, `STORAGE_BUCKET`, `STORAGE_KEY_ID` and `STORAGE_SECRET_KEY`, explained in [.env.example](../.env.example). Without them, links still work and the file button is hidden.

## Documents for every role

HR adds a policy or guide once, under **Templates > Company documents**, as a file or a link. Every joiner in every role has it under **Resources** straight away, including those who have already started. If HR chose a step for it, people who join later also find it on that step. Replacing it changes it for everyone at once. Anyone who is signed in can open these, so they are not for personal papers. The platform comes with none, because the company must supply its own policies.

## Documents from the joiner

Some steps ask the joiner for papers. *Joining Documentation* asks for identity proof, address proof and education certificates, and HR or a manager can name documents on any step that is checked. The joiner uploads them on the step and sends them. Only the joiner and whoever checks the step can open them, so joining papers go to HR and never to the manager or buddy. Each time HR opens one, that is recorded. Files use the same private storage as above; without it, the joiner sends a note instead.

Sample accounts are shared, so do not upload real documents with them.

Files are locked before they are stored. The key is `DOCUMENT_KEY`; Render makes one by itself. Keep a safe copy: if it is lost or changed, the files saved with it cannot be opened.

## Demo settings

- `DEMO_SIGN_IN=true` lets anyone open a sample joiner, manager, HR or buddy account without a password. Keep it off where real people's data is stored.
- `DEMO_CONTROLS=true` gives HR a **Demo controls** button that changes sample data live, such as a missed POSH training. Restart the API after changing it, and keep it off where real people are being onboarded.
- Seeding is safe to repeat. Sample joining dates are set relative to the day you first seed.
- In production, run `python -m app.seed --catalog-only` from `backend`. It adds templates, resources and task guides without demo people.

## Accounts with a password

`npm run account` adds an HR or manager account. It asks for the details and a password, which stays hidden and is saved only as a hash. New joiners are added by HR in the app and choose their own password from a sign-up link.

## Deploying

The website and the API run on Render, and the database on Neon. The website passes `/api` on to the API, so both share one address, which sign-in needs. [render.yaml](../render.yaml) holds the settings for both.

1. In Render, choose **New > Blueprint** and pick this repository. Render asks for `DATABASE_URL`, `CORS_ORIGINS`, the two AI keys and the email settings. The database tables are updated each time the API starts.
2. Set `CORS_ORIGINS` on the API to the website's address.
3. If your API's address differs from the one under `routes` in `render.yaml`, change it there. Set `WEBSITE_URL` to your website's address.

New commits on `main` go live by themselves. On Render's free plan the API sleeps after 15 minutes without visitors, so the next visit can take about a minute.

The live site has `DEMO_SIGN_IN` on in [render.yaml](../render.yaml), so visitors can try every role. Set it to `false` there before adding real people.

Demo people cannot be seeded when `APP_ENV=production`. For a public demo, run `npm run seed` on your own computer with `DATABASE_URL` set to the Neon database. Choose a `DEMO_PASSWORD` you are happy to share.

## Where things are

| Path | What it holds |
| :--- | :--- |
| `backend/app/core/access.py` | Who can see and do what |
| `backend/app/services/tasks.py` | Task changes, with locking and audit entries |
| `backend/app/services/risk.py` | Readiness rules, and the reduced view for HR |
| `backend/app/services/team.py` | What a manager sees about their own team |
| `backend/app/services/coaching.py` | Feedback, support, buddies and alerts |
| `backend/app/services/organisation.py` | What HR sees across everyone |
| `backend/app/services/hr_messages.py` | HR's To do page: one message for each person, and what was sent |
| `backend/app/services/people_ops.py` | New joiners, sign-up links and HR notes |
| `backend/app/services/survey_insights.py` | Group averages that protect small teams |
| `backend/app/ai/` | AI services, grounding checks and rule-based answers |
| `frontend/src/features/joiner/` | New Joiner and buddy screens |
| `frontend/src/features/manager/` | Hiring Manager screens |
| `frontend/src/features/hr/` | HR screens |
| `frontend/src/features/staff/` | Parts shared by the manager and HR screens |
| `backend/tests/test_full_journey.py` | The whole brief, end to end, across all three roles |
| `backend/app/data/` | Onboarding templates, resources and demo people |

Policy and resource text in `backend/app/data/` is sample wording. Replace it with approved AceVector content before real use.
