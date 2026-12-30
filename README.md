# Vigía · Fall risk assessment and detection

**Vigía** is a desktop application that watches a person with a camera and raises an alert when it
detects a fall. MediaPipe gets the 3D pose of the person in each frame and a GRU neural network
classifies the last second of movement as a normal activity or a fall. When there is a fall, the
application saves it and sends an e-mail to the caregiver with a capture of the fall.

Developed as a **Bachelor's Thesis (Trabajo de Fin de Grado, TFG)**.

---

## Features

* **Live monitoring** with a webcam, with the skeleton of the person and a box around them drawn on
  the video.
* **Three detection modes**, chosen from the risk level of the patient. The level is calculated with
  a short health questionnaire when the patient is added (see [Risk levels](#risk-levels)).
* **Privacy:** the face is blurred before the image is shown, saved or sent.
* **Fall alerts:** the fall is saved in the database and an e-mail with a capture is sent with Gmail
  (SMTP). The capture is only kept in memory, it is never written to disk. On screen, the alert stays
  until the caregiver presses "Marcar como atendida" (Esc).
* **User accounts** (sign-in and sign-up) and **patient management**: each caregiver adds, lists and
  deletes their patients ("Pacientes" tab) and chooses which one to monitor ("En directo" tab).
* **Administrator (tester) mode**: administrators have no patients, and falls are shown and logged
  but never saved or e-mailed. The tester chooses a test profile (the camera settings and model of a
  risk level), can analyse video files and sees a skeleton panel with live telemetry (inference
  time, pose confidence, hip height). Administrators are created from the command line (see
  [Creating an administrator](#creating-an-administrator)).

---

## How it works

Besides the interface, the work is done in three threads (`src/threads/`), so none of them has to
wait for another. The monitoring controller creates and stops them when the user presses "Iniciar"
or "Detener" (administrators do not use the alert thread). The log shows the name of the thread that
wrote each line.

1. **Video thread** (`VideoThread`): reads a camera or a video file and, for each frame:
   * **Pose:** `MediaPipeExtractor` gets the 33 body points in 3D (meters), already centred on the hips by MediaPipe, so
     the position of the person in the room does not matter.
   * **Privacy:** the face is blurred.
   * **Fall detection:** the pose (33 × 3 = 99 values) is sent to the fall detection thread.
   * **Drawing:** the skeleton and the box (red during a fall) are drawn and the frame is sent to
     the interface.
2. **Fall detection thread** (`FallDetectionThread`): loads the GRU while MediaPipe loads in the
   video thread. It takes the poses at the frame rate of the model, so the window is always one
   second of real time, and runs the GRU on the newest window. If the camera is slower than the
   model (a webcam that cannot reach 30 FPS at 1280 × 720), the missing poses are interpolated. If
   the model falls behind, only the newest window is analysed. A fall starts when the probability
   reaches 0.6 and ends when it goes below 0.4 (hysteresis), so a probability that moves around 0.5
   counts as one fall and not many.
3. **Alert thread** (`AlertThread`): saves the fall (`FallEvent`) and sends the e-mail to the
   caregiver with the capture. All falls are saved, but only one e-mail is sent per minute. After
   each fall the "Pacientes" tab updates its fall count.

### Risk levels

Each patient has a risk level that is calculated when the caregiver adds them. The caregiver answers
a health questionnaire about the patient (`src/domain/questionnaire.py`: age, mobility, pain,
diseases, medication...) and a Random Forest (`src/ai/risk_assessor.py`) turns the answers into LOW,
MEDIUM or HIGH. The patient must be 65 or older, the ages used to train the model. If the model
cannot be used, the patient is saved as HIGH, the strictest level (an unknown level is also
monitored as HIGH). The level decides the camera settings and the model
(`src/domain/monitoring_profiles.py`):

| Risk   | Camera | Model window | Model file |
|--------|--------|--------------|------------|
| LOW    | 640 × 480, 15 FPS  | 15 frames (1 s) | `models/fall_detection/fall_gru_low_risk_15fps.keras` |
| MEDIUM | 1280 × 720, 15 FPS | 15 frames (1 s) | `models/fall_detection/fall_gru_low_risk_15fps.keras` |
| HIGH   | 1280 × 720, 30 FPS | 30 frames (1 s) | `models/fall_detection/fall_gru_high_risk_30fps.keras` |

For a video file, the model is chosen from the frame rate of the file (20 FPS or less → 15-frame
model, otherwise the 30-frame model), because the model must match the speed of the frames it
receives.

### Model

Both models have the same architecture, trained with Keras (`training/fall_detection/train_fall_model.py`):

```text
Input (window, 99) → GRU(64) → Dropout(0.3) → Dense(32, ReLU) → Dense(1, sigmoid)
```

They are evaluated **by subject**: the people are split into 5 groups and each group is predicted by
a model trained without their videos, so the results show how the models work with people they have
never seen. Each test video is also passed pose by pose with the hysteresis of the application, to
measure how many falls raise an alarm and how many normal activities raise a false one. The training
script logs these results, and the confusion matrices are in `docs/high_risk_30fps/` and
`docs/low_risk_15fps/`.

Results by subject (29 subjects, 2,003 videos: the 2,014 of the dataset except 11 normal-activity
videos that give no window, see `data/README.md`). Each value is the mean of the 5 groups ± their
standard deviation. The window rows use a threshold of 0.5, and the video rows use the 0.6 / 0.4
hysteresis of the application:

| | 30 FPS model | 15 FPS model |
|---|---|---|
| Window accuracy | 0.959 ± 0.009 | 0.955 ± 0.009 |
| Window precision | 0.960 ± 0.011 | 0.958 ± 0.007 |
| Window recall | 0.958 ± 0.017 | 0.952 ± 0.018 |
| Window F1 | 0.959 ± 0.010 | 0.955 ± 0.009 |
| Window ROC AUC | 0.988 ± 0.005 | 0.987 ± 0.003 |
| Fall videos that raise an alarm | 99.4 ± 0.4 % | 99.5 ± 0.5 % |
| Normal-activity videos that raise a false alarm | 7.4 ± 1.3 % | 7.6 ± 2.1 % |

The clips are short (about 1.9 s) and some normal activities look like a fall, so the false alarm
rate is per clip, not per hour of real monitoring. The confusion matrices in `docs/` add up the 5
groups instead of averaging them, so their values are a bit different from the table (at 30 FPS, 75
of the 1,006 normal-activity videos raise a false alarm: 7.5 %, against the 7.4 % mean of the table).

---

## Architecture

The application follows the **Model-View-Controller** pattern with PySide6 (Qt):

* **Views** (`src/views/`): the sign-in / sign-up screen (`AuthView`) and two dashboards
  (`dashboard_view.py`). The caregiver dashboard (`CaregiverDashboardView`) has a monitoring page
  ("En directo", `MonitorView`) and a patients page ("Pacientes", `PatientsPage`). The "Pacientes"
  tab is locked while monitoring is running. The administrator dashboard (`AdminDashboardView`) only
  has its monitoring page (`AdminView`). The new patient form is created from the questionnaire
  (`src/domain/questionnaire.py`). The colours are in `src/palette.py`, and the sizes, spacing and
  animation times in `src/views/theme.py`.
* **Navigation** (`src/navigation/`, Coordinator pattern): `AppCoordinator` decides the flow
  (sign-in → dashboard of the user's role → sign-out) and creates each screen with its controllers.
  Views and controllers never open screens themselves. `Navigator` shows one screen at a time and,
  when a screen is left, stops its controllers (releasing the camera) and destroys it.
* **Controllers** (`src/controllers/`): `AuthController` handles sign-in and sign-up.
  `PatientsController` lists, adds (calculating the risk level) and deletes patients.
  `BaseMonitorController` creates and stops the threads of each monitoring and sends each fall to the
  alert thread. `MonitorController` (caregivers) and `AdminController` (administrators, test mode
  without the alert thread) extend it.
* **Threads** (`src/threads/`): `VideoThread`, `FallDetectionThread` and `AlertThread` (see
  [How it works](#how-it-works)). The monitoring strategies (Strategy pattern,
  `src/domain/monitoring_profiles.py`) have the camera settings and the model of each risk level.
* **Persistence** (`src/database/`, `src/repositories/`): SQLite with the Peewee ORM and the `User`,
  `Patient` and `FallEvent` models. Only the repositories access the database. All accounts,
  administrators included, are `User` rows with a role (`src/domain/roles.py`), and the role decides
  the screen and the permissions. Administrators have no patients.
* **Notifications** (`src/notifications/`): `EmailNotifier` and the template create and send the
  alert e-mail.
* **Shared files**: `src/strings.py` (all the texts of the application), `src/palette.py` (the
  colours) and `src/paths.py` (the file paths). The layers below the views use these files and never
  import from `src/views/`.

---

## Repository structure

```text
fall-detection-system/
├── data/                   # Datasets, one folder per model (ignored by Git, see data/README.md)
│   ├── fall_detection/     # Videos (raw/) and pose sequences (processed/) of the GRU models
│   └── risk_assessment/    # ESdE 2025 microdata (raw/) and the risk dataset (processed/)
├── models/                 # Trained and downloaded models, one folder per model
│   ├── fall_detection/     # GRU fall models (.keras)
│   ├── pose/               # MediaPipe pose models (.task)
│   └── risk_model/         # Risk level model (Random Forest, .joblib)
├── docs/                   # Evaluation plots of both models
├── src/
│   ├── main.py             # Starts the application: log, theme, database and main window
│   ├── create_admin.py     # Command to create administrator (tester) accounts
│   ├── paths.py            # Paths of the models, datasets and database (project or executable)
│   ├── strings.py          # All the texts of the application (Spanish)
│   ├── palette.py          # Colours, without Qt (interface, video thread and alert e-mail)
│   ├── ai/                 # MediaPipe pose extractor, GRU fall model and risk assessor
│   ├── controllers/        # Sign-in / sign-up, patients and monitoring (caregiver and administrator)
│   ├── database/           # SQLite connection and Peewee models
│   ├── domain/             # Rules: roles, password and e-mail, questionnaire, monitoring strategies
│   ├── dtos/               # Data sent between layers (immutable dataclasses)
│   ├── notifications/      # Alert e-mail (sender and template)
│   ├── repositories/       # Database access for users, patients and falls
│   ├── navigation/         # Screen flow (AppCoordinator) and screen changes (Navigator)
│   ├── threads/            # VideoThread (camera / file), FallDetectionThread, AlertThread
│   └── views/              # Screens, components, theme and stylesheet
├── training/
│   ├── fall_detection/
│   │   ├── build_fall_dataset.py       # Videos → pose sequences (.npy)
│   │   └── train_fall_model.py         # Trains and evaluates both GRU models
│   └── risk_assessment/
│       ├── build_risk_dataset_esde.py  # ESdE 2025 microdata → risk dataset (.csv)
│       └── train_risk_model.py         # Trains and evaluates the Random Forest
├── tests/
│   ├── unit/               # Logic: domain rules and fall hysteresis
│   ├── integration/        # Repositories with an in-memory SQLite database
│   ├── models/             # Saved GRU and Random Forest models (pytest -m models)
│   ├── notifications/      # Alert e-mail, with a mock of the SMTP server
│   └── manual/             # Manual tests: camera, screens and real e-mail (README.md)
├── .github/workflows/ci.yml  # CI: linter and tests on every push and pull request to main
├── pyproject.toml          # Configuration of Ruff, pytest and coverage
├── Vigia.spec              # PyInstaller build of the Windows executable
└── requirements.txt        # Dependencies of the application, training, tests and build
```

Created when the application runs and ignored by Git: `app.db` (database, with the `app.db-wal` and
`app.db-shm` files of SQLite) and `app.log` (log), and the `build/` and `dist/` folders of PyInstaller.

---

## Getting started

### Prerequisites

* **Python 3.11** (TensorFlow 2.18 supports up to 3.12, and scikit-learn 1.9 and Keras 3.15 need 3.11
  or later)
* A webcam
* A Gmail account with 2-step verification and an
  [app password](https://myaccount.google.com/apppasswords) to send the alert e-mails. It is
  optional: without it the application works, but the e-mails are not sent. A separate account is
  recommended, because the sent alerts stay in its "Sent" folder.

### Installation

1. **Clone the repository:**
   ```bash
   git clone https://github.com/jalonf/fall-detection-system.git
   cd fall-detection-system
   ```

2. **Create and activate a virtual environment:**
   * Windows (PowerShell):
     ```powershell
     python -m venv venv
     venv\Scripts\Activate.ps1
     ```
     If PowerShell does not allow running the script, run
     `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` once.
   * Windows (Git Bash):
     ```bash
     python -m venv venv
     source venv/Scripts/activate
     ```
   * Linux / macOS:
     ```bash
     python3 -m venv venv
     source venv/bin/activate
     ```

3. **Install the dependencies:**
   ```bash
   pip install --upgrade pip
   pip install -r requirements.txt
   ```

4. **Create a `.env` file** in the project root with the Gmail account:
   ```dotenv
   GMAIL_USER=your-account@gmail.com
   GMAIL_APP_PASSWORD=your-16-character-app-password
   ```

### Running the application

From the project root:

```bash
python -m src.main
```

The database is created the first time. Create an account (sign-up), add a patient in the
**Pacientes** tab answering the health questionnaire (it decides the risk level), choose the patient
in the **En directo** tab and press **Iniciar**. The **En directo** tab is locked until there is at
least one patient. The role decides the screen (the interface is in Spanish, and the role is saved in
the database with the name in brackets):

| Role | How the account is created | Screen |
|------|----------------------------|--------|
| Familiar / Cuidador (`Family / Caregiver`) | Sign-up form | "En directo" and "Pacientes" tabs (any number of patients) |
| Personal sanitario (`Medical Staff`) | Sign-up form | "En directo" and "Pacientes" tabs (any number of patients) |
| Administrador (`Administrator`) | `python -m src.create_admin` | Test mode: test profiles, video files, skeleton panel and telemetry |

#### Creating an administrator

Administrators are the testers of the application. They cannot be created from the sign-up form, so
nobody can give themselves the administrator screen. Create the account from the project root:

```bash
python -m src.create_admin
```

It asks for the name, the e-mail and the password (twice, hidden, with the same rules as the sign-up
form) and creates the account without patients. Then sign in with it in the application.

### Building the executable

The application can be packaged with [PyInstaller](https://pyinstaller.org) (included in
`requirements.txt`) as a Windows program that does not need Python. `Vigia.spec` has the build
configuration: it includes the fall and risk models, the full pose model, the stylesheet and its
images. From the project root, with the virtual environment active:

```bash
pyinstaller --noconfirm Vigia.spec
```

It takes a few minutes and creates `dist/Vigia/`, with `Vigia.exe` and the `_internal/` folder
(Python, the libraries and the models, about 2 GB). Share the whole folder, for example as a `.zip`.
Each build replaces this folder, so keep a copy of any file you add to it.

Next to `Vigia.exe` go the files of each installation (the same ones that are in the project root
when the application runs from source):

* `.env`, with the Gmail account (see step 4 of the installation). Copy it there.
* `app.db` and `app.log`, created the first time. To use the accounts of a source installation (for
  example an administrator created with `python -m src.create_admin`), copy its `app.db` there
  before the first run.

The executable has no console, so the errors are written to `app.log`. To see them in a terminal
while testing a build, set `console=True` in `Vigia.spec`. If Windows says that `MSVCP140.dll` or
`VCRUNTIME140_1.dll` is missing, install the
[Microsoft Visual C++ Redistributable](https://learn.microsoft.com/cpp/windows/latest-supported-vc-redist)
(x64), which TensorFlow needs.

---

## Training the models

The trained models are already in `models/fall_detection/`. To train them again:

1. Download `VideoDataset.zip` from the [Video-Based Fall Detection Dataset](https://doi.org/10.6084/m9.figshare.28596332)
   (see [Datasets](#datasets)) and put its videos (`.mp4`) in `data/fall_detection/raw/VideoDataset/ADL/`
   (normal activities) and `data/fall_detection/raw/VideoDataset/Fall/` (falls). Subfolders are allowed.
2. Extract the pose sequences (they are saved in `data/fall_detection/processed/` for both models,
   with the subject and video of each window):
   ```bash
   python -m training.fall_detection.build_fall_dataset
   ```
3. Evaluate both models by subject and train them (the models are saved in `models/fall_detection/`
   and the plots in `docs/`). With `--evaluate-only` it only evaluates and keeps the saved models:
   ```bash
   python -m training.fall_detection.train_fall_model
   ```

`data/` is ignored by Git, except `data/README.md`, which explains its folders.

### Risk-assessment dataset

The risk level comes from a Random Forest trained with the ESdE 2025 health survey (INE, see
[Datasets](#datasets)). Put the microdata zip in `data/risk_assessment/raw/ESdEadulto_2025.zip` and
run from the project root:

```bash
python -m training.risk_assessment.build_risk_dataset_esde
```

This creates `data/risk_assessment/processed/risk_dataset_esde2025.csv` (people aged 65 or more, the
28 questions the application asks, the targets and the survey weight) and a `..._dictionary.csv` that
explains each column. The survey has no question about falls, so the model learns the closest target
it has: an accident at home in the last 12 months.

Then train the Random Forest. It shows the AUC of the cross-validation and the rate of accidents of
each risk level, saves the confusion matrices in `docs/risk_assessment/` and saves the model, its
questions and the limits of each level in `models/risk_model/risk_random_forest.joblib`:

```bash
python -m training.risk_assessment.train_risk_model
```

The levels are percentiles of the cross-validation probabilities: the lowest 50 % of the people are
LOW, the next 30 % MEDIUM and the highest 20 % HIGH. Current results (5-fold cross-validation, 6,396
people, 442 with an accident at home):

| | |
|---|---|
| AUC | 0.779 |
| People with an accident at home: LOW / MEDIUM / HIGH | 2.1 % / 6.9 % / 19.0 % |
| Accidents caught by flagging MEDIUM or HIGH | 85 % (specificity 53 %) |
| Accidents caught by flagging HIGH only | 55 % (specificity 83 %) |

The 28 questions were chosen with three criteria:

* **Known fall risk factor** in older people (mobility and strength, medication, diseases, senses,
  cognition...). The reason for each one is its `fall_relation` in `build_risk_dataset_esde.py`,
  which is also in the dataset dictionary.
* **The caregiver can answer it** with what they know about the patient, without medical tests or
  measurements.
* **It is not a consequence of the accident** (emergency care, a permanent injury), so the model
  cannot learn the result from the answers.

The survey asks about the answers and the accidents at the same time, so the model finds the profile
of older people who have had an accident at home. It is used to decide how closely to monitor them,
not to predict future falls.

The application only needs the `.joblib` file. The questions are defined in
`src/domain/questionnaire.py`, and each one is a feature of the model.

---

## Datasets

Neither dataset is redistributed in this repository (`data/` is ignored by Git): download them from
their sources. The trained models in `models/fall_detection/` and `models/risk_model/` were made
from them. The pose models in `models/pose/` are from Google and are redistributed unchanged (see
[Pose estimation](#pose-estimation-mediapipe-pose-landmarker)).

### Fall detection: Video-Based Fall Detection Dataset

> Ursul, Ivan (2025). *Video-Based Fall Detection Dataset with 2017 Activities from 29 Subjects*.
> figshare. Dataset. https://doi.org/10.6084/m9.figshare.28596332.v2

* **Content:** 2,014 videos of 29 subjects (the title says 2,017): 997 falls (to the left, right,
  front and back, while trying to sit down, from a height...) and 1,017 activities of daily living
  (walking, running, getting up from the floor...).
* **Licence:** [Creative Commons Attribution 4.0 International (CC BY 4.0)](https://creativecommons.org/licenses/by/4.0/).
* **Changes made:** the videos were not modified or redistributed. They were reduced to 15 and 30 FPS
  and turned into one-second windows of MediaPipe 3D poses, taken from the end of each video, to
  train the GRU fall models (`training/fall_detection/build_fall_dataset.py`).

### Fall-risk assessment: ESdE 2025 (INE)

> Ministerio de Sanidad and Instituto Nacional de Estadística (INE). *Encuesta de Salud de España
> (ESdE) 2025*, adult questionnaire microdata (`ESdEadulto_2025.zip`).
> https://www.sanidad.gob.es/estadEstudios/estadisticas/encuestaSaludEspana/home_2025.htm

* **Content:** 21,641 respondents, 6,456 of them aged 65 or more.
* **Use:** the respondents aged 65 or more and 28 of their answers are used to train the risk model.
  The survey has no question about falls, so the target is an accident at home in the last 12 months
  (see `data/README.md`).
* **Terms:** any publication obtained from the microdata must cite the Ministerio de Sanidad and the
  INE as the source of the primary data.

### Pose estimation: MediaPipe Pose Landmarker

> Google. *MediaPipe Pose Landmarker* models, full and heavy (model card: *BlazePose GHUM 3D*).
> https://developers.google.com/edge/mediapipe/solutions/vision/pose_landmarker

* **Files:** `models/pose/pose_landmarker_full.task` (used by default) and
  `models/pose/pose_landmarker_heavy.task` (more accurate but slower; to use it, change `POSE_MODEL`
  in `src/paths.py`), downloaded from the MediaPipe models bucket
  (`storage.googleapis.com/mediapipe-models/pose_landmarker/`) and redistributed unchanged.
* **Licence:** [Apache License 2.0](https://www.apache.org/licenses/LICENSE-2.0), as stated in their
  model card.

---

## Code quality

```bash
pip install ruff==0.17.1      # the version used by the CI
ruff check src/ training/ tests/
pytest --cov
```

GitHub Actions installs the dependencies, runs the linter and then the tests with their coverage
report on every push and pull request to `main` (`.github/workflows/ci.yml`). What cannot be easily
automated (camera, screens, real e-mail) is checked by hand with the cases in
[tests/manual/README.md](tests/manual/README.md).

### Docstrings and comments

All modules, classes and public functions have a docstring in
[Google style](https://google.github.io/styleguide/pyguide.html#38-comments-and-docstrings): a one-line
summary and, when they are useful, `Args`, `Returns`, `Raises`, `Attributes` and `Signals` (Qt
signals) sections. Types are not repeated because they are in the annotations. In the final version
the docstrings and comments (`#`) were simplified: they are short and in plain words, so the code is
easier to understand, and the comments explain *why* something is done. Ruff checks the docstrings
(`pyproject.toml`: rules `D` with the Google convention), so the linter fails if one is missing or has
a wrong format.
