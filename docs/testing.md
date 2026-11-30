# Testing

The system is checked at two levels:

* an **automated test suite** (`tests/`, pytest) for the logic that runs without a camera or a
  screen. It runs locally and in GitHub Actions on every push and pull request to `main`;
* a **manual system test plan** (below) for the end-to-end flows that need a webcam, a screen and
  a person in front of the camera.

---

## Automated tests

### Running them

```bash
pip install -r requirements.txt          # pytest and pytest-cov are included
pytest                                   # the whole suite (the saved-model tests import TensorFlow: the slowest part)
pytest -m "not models"                   # without the saved-model tests (no TensorFlow import, ~1 s)
pytest --cov --cov-report=html           # with the coverage report in htmlcov/index.html
```

The tests never touch `app.db`: `tests/conftest.py` points the application's database at an
in-memory SQLite database before any test runs, and each database test gets fresh, empty tables.
No test sends an e-mail: `smtplib.SMTP_SSL` is replaced by a mock in every notifier test.

### What they cover

| Folder | Kind | Tests | What is checked |
|---|---|---:|---|
| `tests/unit/` | Unit (pure logic, no Qt, camera or database) | 57 | Password rules and the 72-byte bcrypt limit; e-mail address format; monitoring strategy per risk level (and the HIGH fallback); required questions per questionnaire section; roles and `is_admin()`; fall hysteresis (`is_fall`); e-mail normalisation |
| `tests/integration/` | Integration (in-memory SQLite) | 26 | `UserRepository`: bcrypt hash and salt, sign-in with right and wrong passwords, e-mails compared without case, duplicate e-mails and unknown roles rejected. `PatientRepository`: several patients per caregiver, fall counts, a caregiver cannot read or delete another caregiver's patient, deleting removes the falls. `FallRepository`: store a fall, mark it as notified, database failures |
| `tests/models/` | Saved models (`-m models`) | 15 | Both GRU models load and return a probability in [0, 1] for windows of their length; a model for another window length or with two outputs is rejected. The Random Forest returns a valid level for a complete questionnaire, a frail profile scores higher than a healthy one, the questionnaire asks exactly the model's features, missing answers are rejected |
| `tests/notifications/` | Notifications (SMTP mocked) | 12 | The alert e-mail is built (recipient, sender, subject, plain-text and HTML bodies), the capture is attached as JPEG, no attachment without a capture, `send()` returns `False` on SMTP and network errors and without credentials; the HTML template escapes user text |
| **Total** | | **110** | All pass (Python 3.11, Windows 11 and Ubuntu in CI) |

### Coverage

Measured with `pytest --cov` (statement and branch coverage). The presentation layer
(`src/views/`, `src/navigation/`, `src/main.py`) is left out of the measurement: Qt screens are
checked by the manual system tests below.

| Layer | Coverage |
|---|---:|
| Domain rules (`src/domain/`) | 100 % |
| Repositories (`src/repositories/`) | 100 % |
| Notifications (`src/notifications/`) | 100 % |
| Fall and risk models (`src/ai/fall_model.py`, `src/ai/risk_assessor.py`) | 97 % |
| Database models and connection (`src/database/`) | 87 % |
| **Layers in the scope of the automated tests** | **97 %** |
| Controllers (`src/controllers/`) | 0 % (manual tests) |
| Video, fall-detection and alert threads, pose extractor (`src/threads/`, `src/ai/extractor.py`) | 0 % (manual tests) |
| Others: DTOs, texts, colours, paths and `create_admin` (`src/dtos/`, `src/strings.py`, `src/palette.py`, `src/paths.py`, `src/create_admin.py`) | 73 % |
| **All measured code** | **43 %** |

The CI uploads the full report (`coverage.xml` and the HTML pages) as the `coverage-report`
artifact of each run.

---

## Manual system test plan

These cases need the real application, a webcam and, for the e-mail cases, Gmail credentials in
`.env`. Run them on the build to be delivered and fill in the **Actual result** column (✅ pass /
❌ fail, with a note when it fails).

**Set-up.** Start from an empty database (with the application closed, delete `app.db`, `app.db-wal`
and `app.db-shm`), run `python -m src.main`, and create
one administrator with `python -m src.create_admin`. Have two test videos at hand: one with a fall
and one without (for example from `data/fall_detection/raw/VideoDataset`).

### Sign-in and sign-up

| ID | Steps | Expected result | Actual result |
|---|---|---|---|
| AUTH-01 | Sign up as "Familiar / Cuidador" with valid data and a strong password. | Toast "Cuenta creada"; the dashboard opens on the Patients page; the "En directo" tab is locked ("Añade antes un paciente"). | |
| AUTH-02 | Sign up again with the same e-mail written in upper case. | The e-mail field says "Este correo ya está registrado."; no second account is created. | |
| AUTH-03 | On sign-up, type a password without a number or a symbol. | The checklist shows the missing rules and the form says "La contraseña no cumple todos los requisitos."; it is not sent. | |
| AUTH-04 | On sign-up, type two different passwords. | "Las contraseñas no coinciden."; the form is not sent. | |
| AUTH-05 | Sign in with the account of AUTH-01, e-mail in mixed case. | Toast "Sesión iniciada"; the caregiver's dashboard opens. | |
| AUTH-06 | Sign in with a wrong password. | "Correo o contraseña incorrectos. Inténtalo de nuevo."; the sign-in screen stays. | |
| AUTH-07 | Sign in with the administrator account. | The "Pruebas de detección" page opens with the "MODO PRUEBA" badge and the test-profile selector; there is no Patients page. | |
| AUTH-08 | While the camera is running, sign out (Ctrl+Shift+Q). | Confirmation "¿Detener y cerrar sesión?"; after accepting, the camera stops and the sign-in screen shows "Sesión cerrada". | |

### Patient management

| ID | Steps | Expected result | Actual result |
|---|---|---|---|
| PAT-01 | As a caregiver, add a patient answering every question. | Toast "Paciente añadido" with the risk level; the patient is listed with that level and "Sin caídas". | |
| PAT-02 | Try to add a patient leaving some required questions empty. | The form shows "Faltan N respuestas" and marks the sections; nothing is saved. | |
| PAT-03 | Type an age of 50 in the questionnaire. | "Introduce un número entero entre 65 y 110."; the patient cannot be added. | |
| PAT-04 | Add two more patients with a healthy and a frail profile. | Three patients listed in the order they were added, each with its own level; the monitoring selector lists all three and the camera line shows each level's settings (LOW 640 × 480 · 15 fps, MEDIUM 1280 × 720 · 15 fps, HIGH 1280 × 720 · 30 fps). | |
| PAT-05 | Sign up a second caregiver and open their Patients page. | The list is empty: the first caregiver's patients are not shown. | |
| PAT-06 | Start monitoring and open the Patients tab. | The tab is locked ("Detén la monitorización para gestionar pacientes"). | |
| PAT-07 | Delete a patient that has stored falls. | The confirmation says how many falls will be deleted; after accepting, toast "Paciente eliminado" and the patient is gone. | |
| PAT-08 | Sign out and in again (the risk model stays in memory once a patient has been added in a session), rename `models/risk_model/risk_random_forest.joblib`, add a patient, then restore the file. | The patient is still added, with level HIGH (the strictest monitoring). | |

### Live camera

| ID | Steps | Expected result | Actual result |
|---|---|---|---|
| CAM-01 | Choose a patient and "Cámara 0", press "Iniciar". | Log "Iniciando la cámara 0..." then "Vídeo conectado"; live video with the skeleton drawn and the face blurred; status "En directo". | |
| CAM-02 | Press "Detener". | Log "Vídeo desconectado"; status "Detenido"; the video area is cleared. | |
| CAM-03 | Choose a camera index with no camera ("Cámara 2") and start. | Log "No se pudo abrir la cámara 2"; status "Error de la fuente"; the interface stays responsive. | |
| CAM-04 | Unplug the webcam while monitoring. | The camera-lost message is shown and the monitoring stops cleanly. | |
| CAM-05 | Walk, sit down and stand up in front of the camera for two minutes. | No fall alert (no false positives). | |
| CAM-06 | Simulate a fall onto a mattress in front of the camera. | Red alert "Caída detectada (NN%)" in under two seconds; status "Alerta de caída"; "Enterado" (Esc) acknowledges it. | |
| CAM-07 | Stay on the floor after CAM-06 for a few seconds. | A single alert for the fall (hysteresis), not one per second. | |

### Video file (administrator)

| ID | Steps | Expected result | Actual result |
|---|---|---|---|
| VID-01 | As the administrator, "Analizar vídeo…" (Ctrl+O) and choose the video with a fall. | Log "Procesando el vídeo: <name>"; the fall is shown and logged; at the end "Análisis finalizado". Nothing is stored and no e-mail is sent. | |
| VID-02 | Analyse the video without a fall. | No alert; "Análisis finalizado". | |
| VID-03 | Choose a file that is not a valid video (rename a `.txt` to `.mp4`). | Log "No se pudo abrir el vídeo <name>"; the application keeps working. | |
| VID-04 | Change the test profile to "Riesgo bajo" and start the camera. | The camera line shows 640 × 480 · 15 fps and the change applies from that start. | |
| VID-05 | During VID-01, look at the pose analysis panel. | Skeleton, pose and model times, confidence and hip height are updated while the video plays. | |

### Fall alert e-mail

| ID | Steps | Expected result | Actual result |
|---|---|---|---|
| MAIL-01 | With `GMAIL_USER` / `GMAIL_APP_PASSWORD` set, monitor a patient and simulate a fall. | Log "Enviando el correo de aviso..." then "Correo de aviso enviado"; the caregiver receives "Vigía: alerta de caída - <patient>" with the time, confidence, notes and `caida.jpg` attached, the face blurred. | |
| MAIL-02 | Simulate a second fall less than a minute later. | Log "Caída guardada; sin correo (ya se envió uno hace menos de un minuto)"; no second e-mail. | |
| MAIL-03 | Stop and open the Patients page (without signing out). | The patient shows 2 falls and the time of the latest. | |
| MAIL-04 | Set a wrong `GMAIL_APP_PASSWORD`, restart and simulate a fall. | Log "No se pudo enviar el correo de aviso"; the fall is still stored; the next fall tries to send again. | |
| MAIL-05 | As the administrator, simulate a fall with the camera. | The alert is shown, but no e-mail is sent and nothing is stored (test mode). | |
