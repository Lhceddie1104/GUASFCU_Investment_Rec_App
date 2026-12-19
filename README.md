# GUASFCU Investment Rec App

A web app that does the monthly investment reconciliation for the Georgetown University Alumni & Student
Federal Credit Union (GUASFCU). Final project for OPAN 3244.

Every month, the credit union's CIO gets a 110+ page Reportfolio PDF, types about 150 numbers from it into Excel,
works out the journal entries, and compares the results to the general ledger (GL) in Wisdom, the accounting
system. This app does all of that from the PDF.

![The results page, showing the fictional sample month](docs/images/results.png)

## What it does

1. **Reads the report.** Finds the five sections it needs using the PDF's bookmarks and pulls out the numbers.
2. **Checks itself.** Runs 43 checks against the report's own totals, so a misread number can't slip through.
3. **Writes the journal entries.** Debit, credit, amount, and where each amount is in the report. CDs get one entry
   per CD, because each has its own GL accounts.
4. **Compares to the GL.** Reads Wisdom's GL exports, compares every balance to the report, confirms each entry was
   posted, and lists postings that match no entry. Each CD's principal and interest accounts are checked too.
5. **Works out the settlement write-off** from finance's settlement figure.
6. **Exports to Excel.** The investment rec comes out in the credit union's own format, with the same Cover Page and
   Entries tabs, cells and formulas. A second workbook shows every check and where each amount came from.

**To see it without any private files, start the app and click "Try it with sample data."** The sample is made up
and has one posting mistake planted in it for the app to catch.

## Download the app (no Python needed)

For whoever does the rec each month. Download the file for your computer from the
[latest release](https://github.com/Lhceddie1104/GUASFCU_Investment_Rec_App/releases/latest):

| Computer | File |
| --- | --- |
| Mac with an Apple chip (M1 or newer) | `GUASFCU-Investment-Rec-Mac.zip` |
| Older Mac with an Intel chip | `GUASFCU-Investment-Rec-Mac-Intel.zip` |
| Windows | `GUASFCU-Investment-Rec-Windows.exe` |

On a Mac, the Apple menu > About This Mac shows which chip you have.

**The first time you open it,** your computer warns you, because the app is not registered with Apple or Microsoft.
Only continue if you downloaded it from the page above. On a computer the credit union manages, ask IT first.

- **Mac:** double-click the zip, then drag the app into Applications. Double-click the app and close the warning. Then
  go to System Settings > Privacy & Security, scroll down, and click **Open Anyway**.
- **Windows:** double-click the file, click **More info**, then **Run anyway**.

After that, double-clicking it opens the app in your browser. A small window stays open while it runs; click **Quit**
there when you are done.

**Add the GL account map once.** Get `gl_accounts.json` from the last CIO and add it on the first page. The app keeps its
own copy in a folder named `GUASFCU Investment Rec` in your home folder, so installing a newer version doesn't lose it.
When you hand the job over, send the next CIO the file from that folder, because it includes the CDs you added. Share
it privately, never on GitHub.

Reports and exports never leave your computer. Then follow [Each month](#each-month).

## Setup for developers

You need Python 3.10 or newer. These steps use [Anaconda](https://www.anaconda.com/download).

Get the code:

```sh
git clone https://github.com/Lhceddie1104/GUASFCU_Investment_Rec_App.git
cd GUASFCU_Investment_Rec_App
```

Create and activate a virtual environment (create it the first time only):

```sh
conda create -n investment-rec-env python=3.12
conda activate investment-rec-env
```

Install the packages:

```sh
pip install -r requirements.txt
```

### Environment variables (optional)

The app runs on your own computer with no settings. To change them, copy `.env.example` to a file named `.env`:

| Variable | What it does |
| --- | --- |
| `APP_PASSWORD` | Puts the whole app behind this password. Always set it on a server. |
| `SECRET_KEY` | Signs the login cookie. Required when `APP_PASSWORD` is set. |
| `GL_CONFIG_PATH` | Where the GL account map is, if not `config/gl_accounts.json`. |

### GL account map

The app needs to know which GL accounts each type of security posts to. That map describes the credit union's books,
so the real one is private and is not in this repo. Without it, the app uses the made-up numbers in
`config/gl_accounts.example.json`.

To use real accounts, copy the example to `config/gl_accounts.json` (git ignores it) and edit the numbers:

- `classes`: the accounts for each asset class, and the Reportfolio security groups that belong to it
- `cds`: one entry per CD, by CUSIP, with its principal and interest accounts. Use the **CD accounts** page in the app
  to add, change or remove these.

## Run the app

```sh
FLASK_APP=web_app flask run
```

On Windows: `set FLASK_APP=web_app` and then `flask run`.

Then open http://127.0.0.1:5000.

On a Mac, AirPlay may already be using port 5000. If so, run `FLASK_APP=web_app flask run -p 5001` and open
http://127.0.0.1:5001 instead.

### Each month

1. Upload the Reportfolio PDF and post the journal entries in Wisdom, dated the last day of the month.
2. In Wisdom, export the Detailed Trial Balance to Excel for each investment GL, each CD's two GLs, and the settlement
   GL, dated from January 1 through at least month-end.
3. Upload the PDF again with the exports, and finance's settlement figure if you have it.
4. Clear anything under "Needs attention," then download the rec.

### When you buy a CD, or one matures

- **Buying one:** create its principal and interest GLs in Wisdom, then add them on the **CD accounts** page. If you
  forget, the app finds the new CD in the report and links you to the form. The purchase entry is created for you.
- **One matures:** the app creates the entries for the principal and the last interest payment. From then on it expects
  both accounts to be zero, and tells you if either one isn't. Remove the CD from the **CD accounts** page once both are.
- **Reusing a GL:** remove the matured CD first. The app won't let two CDs share an account.

### When a payment is not in finance's settlement figure

The upload page has two boxes for this. Tick one if Agencies interest paid at month-end arrives the next month. Tick the
other if a CD bought or matured this month was already posted on the day it settled.

## Run the tests

```sh
pytest
```

The tests use the sample data, so they need no private files and no internet. GitHub Actions runs them, plus the
flake8 linter, on every push and pull request to `main`.

## Release a new version of the download

`desktop.py` is the double-click version, and `desktop.spec` is how PyInstaller packages it. GitHub Actions builds it for
Mac and Windows on every pull request and tries each one out.

To publish a new version, go to [Draft a new release](https://github.com/Lhceddie1104/GUASFCU_Investment_Rec_App/releases/new),
type a new tag such as `v1.0.1`, choose **Create new tag**, and click **Publish release**. GitHub adds the three
downloads to it in about five minutes.

## Deploy

The app runs on [Render](https://render.com) or any host that runs Python. On Render, create a Web Service from this
repo with:

- Build command: `pip install -r requirements.txt`
- Start command: `gunicorn "web_app:create_app()"`
- Environment variables: `APP_PASSWORD`, `SECRET_KEY`, and `PYTHON_VERSION` set to `3.12.8`

A deployed copy without the private map is fine for a demo. Changes made on the CD accounts page are lost when a
server like Render restarts, so keep the real map on your own computer. Before uploading real reports to any server, get the
credit union's approval. Otherwise, run the app on your own computer, where no data leaves it.

## Security

- The real GL map, `.env`, and all PDFs and Excel files outside `sample_data/` are git-ignored.
- Uploads are used for one run and are not kept. There is no database, and the finished workbook is sent inside the
  results page instead of being saved on the server.
- Pages are marked `no-store` so browsers don't cache them, and the app can require a password.
- The sample data, tests and screenshots are all made up.

## How the code is organized

| Where | What |
| --- | --- |
| `app/reportfolio.py` | Reads the Reportfolio PDF |
| `app/wisdom.py` | Reads Wisdom's GL exports |
| `app/gl_config.py` | Loads the GL account map |
| `app/journal_entries.py` | The rules that turn report numbers into entries |
| `app/reconcile.py` | Report checks, GL comparison, and the "Needs attention" list |
| `app/old_format.py` | Writes the rec in the credit union's format, using `app/rec_template.xlsx` |
| `app/formula_values.py` | Stores each formula's result in the rec, so previews show numbers |
| `app/workbook.py` | Writes the detail workbook |
| `web_app/` | The Flask pages |
| `desktop.py`, `desktop.spec` | The double-click version, and how it is packaged |
| `sample_data/` | The fictional report and exports, and the script that makes them |
| `test/` | Automated tests |
| `docs/` | Requirements document (edit the Word file, then save it as the PDF) and demo slides |

## License

[MIT](LICENSE), except the credit union's logo in `web_app/static`, which belongs to GUASFCU. The Public Sans font in `web_app/static` has its own
[open license](web_app/static/public-sans-LICENSE.txt).
