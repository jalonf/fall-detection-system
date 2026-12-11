# Manual tests

Manual tests are the checks a person carries out by hand on the running application, following the
steps of each case and comparing what happens with the expected result. They cover what cannot be
automated in a simple way:

* **A real camera and a person in front of it.** Walking, sitting down, falling onto a mattress or
  unplugging the webcam cannot be reproduced by a test without simulating the camera, the pose
  model and the timing of the frames.
* **The screens.** Whether a toast, a locked tab, a confirmation or an alert appears, and what it
  says, has to be seen on the Qt interface.
* **External services.** Whether the alert e-mail actually reaches the inbox, with its capture,
  depends on a real Gmail account.


Run the cases on the build to be delivered and fill in the **Actual result** column with **Pass**
or **Fail**; when a case fails, add a short note of what happened.

## Sign-in and sign-up

| ID | Steps | Expected result | Actual result |
|---|---|---|---|
| AUTH-01 | Sign up as "Familiar / Cuidador" with valid data and a strong password. | Toast "Cuenta creada"; the dashboard opens on the Patients page; the "En directo" tab is locked ("Añade antes un paciente"). |**Pass**|
| AUTH-02 | Sign up again with the same e-mail written in upper case. | The e-mail field says "Este correo ya está registrado."; no second account is created. |**Pass**|
| AUTH-03 | On sign-up, type a password without a number or a symbol. | The checklist shows the missing rules and the form says "La contraseña no cumple todos los requisitos."; it is not sent. |**Pass**|
| AUTH-04 | On sign-up, type two different passwords. | "Las contraseñas no coinciden."; the form is not sent. |**Pass**|
| AUTH-05 | Sign in with the account of AUTH-01, e-mail in mixed case. | Toast "Sesión iniciada"; the caregiver's dashboard opens. |**Pass**|
| AUTH-06 | Sign in with a wrong password. | "Correo o contraseña incorrectos. Inténtalo de nuevo."; the sign-in screen stays. |**Pass**|
| AUTH-07 | Sign in with the administrator account. | The "Pruebas de detección" page opens with the "MODO PRUEBA" badge and the test-profile selector; there is no Patients page. |**Pass**|
| AUTH-08 | While the camera is running, sign out (Ctrl+Shift+Q). | Confirmation "¿Detener y cerrar sesión?"; after accepting, the camera stops and the sign-in screen shows "Sesión cerrada". |**Pass**|

## Patient management

| ID | Steps | Expected result | Actual result |
|---|---|---|---|
| PAT-01 | As a caregiver, add a patient answering every question. | Toast "Paciente añadido" with the risk level; the patient is listed with that level and "Sin caídas". |**Pass**|
| PAT-02 | Try to add a patient leaving some required questions empty. | The form shows "Faltan N respuestas" and marks the sections; nothing is saved. |**Pass**|
| PAT-03 | Type an age of 50 in the questionnaire. | "Introduce un número entero entre 65 y 110."; the patient cannot be added. |**Pass**|
| PAT-04 | Add two more patients with a healthy and a frail profile. | Three patients listed in the order they were added, each with its own level; the monitoring selector lists all three and the camera line shows each level's settings (LOW 640 × 480 · 15 fps, MEDIUM 1280 × 720 · 15 fps, HIGH 1280 × 720 · 30 fps). |**Pass**|
| PAT-05 | Sign up a second caregiver and open their Patients page. | The list is empty: the first caregiver's patients are not shown. |**Pass**|
| PAT-06 | Start monitoring and open the Patients tab. | The tab is locked. |**Pass**|
| PAT-07 | Delete a patient that has stored falls. | The confirmation says how many falls will be deleted; after accepting, toast "Paciente eliminado" and the patient is gone. |**Pass**|
| PAT-08 | Sign out and in again (the risk model stays in memory once a patient has been added in a session), rename `models/risk_model/risk_random_forest.joblib`, add a patient, then restore the file. | The patient is still added, with level HIGH (the strictest monitoring). |**Pass**|

## Live camera

| ID | Steps | Expected result | Actual result |
|---|---|---|---|
| CAM-01 | Choose a patient and "Cámara 0", press "Iniciar". | Log "Iniciando la cámara 0..." then "Vídeo conectado"; live video with the skeleton drawn and the face blurred; status "En directo". |**Pass**|
| CAM-02 | Press "Detener". | Log "Vídeo desconectado"; status "Detenido"; the video area is cleared. |**Pass**|
| CAM-03 | Choose a camera index with no camera ("Cámara 2") and start. | Log "No se pudo abrir la cámara 2"; status "Error de la fuente"; the interface stays responsive. |**Pass**|
| CAM-04 | Unplug the webcam while monitoring. | The camera-lost message is shown and the monitoring stops cleanly. |**Pass**|
| CAM-05 | Walk, sit down and stand up in front of the camera for two minutes. | No fall alert (no false positives). |**Pass**|
| CAM-06 | Simulate a fall onto a mattress in front of the camera. | Red alert "Caída detectada (NN%)" in under two seconds; status "Alerta de caída"; "Marcar como atendida" (Esc) acknowledges it. |**Pass**|
| CAM-07 | Stay on the floor after CAM-06 for a few seconds. | A single alert for the fall (hysteresis), not one per second. |**Pass**|

## Video file (administrator)

| ID | Steps | Expected result | Actual result |
|---|---|---|---|
| VID-01 | As the administrator, "Analizar vídeo…" (Ctrl+O) and choose the video with a fall. | Log "Procesando el vídeo: <name>"; the fall is shown and logged; at the end "Análisis finalizado". Nothing is stored and no e-mail is sent. |**Pass**|
| VID-02 | Analyse the video without a fall. | No alert; "Análisis finalizado". |**Pass**|
| VID-03 | Choose a file that is not a valid video (rename a `.txt` to `.mp4`). | Log "No se pudo abrir el vídeo <name>"; the application keeps working. |**Pass**|
| VID-04 | Change the test profile to "Riesgo bajo" and start the camera. | The camera line shows 640 × 480 · 15 fps and the change applies from that start. |**Pass**|
| VID-05 | During VID-01, look at the pose analysis panel. | Skeleton, pose and model times, confidence and hip height are updated while the video plays. |**Pass**|

## Fall alert e-mail

| ID | Steps | Expected result | Actual result |
|---|---|---|---|
| MAIL-01 | With `GMAIL_USER` / `GMAIL_APP_PASSWORD` set, monitor a patient and simulate a fall. | Log "Enviando el correo de aviso..." then "Correo de aviso enviado"; the caregiver receives "Vigía: alerta de caída - <patient>" with the time, confidence, notes and `caida.jpg` attached, the face blurred. |**Pass**|
| MAIL-02 | Simulate a second fall less than a minute later. | Log "Caída guardada; sin correo (ya se envió uno hace menos de un minuto)"; no second e-mail. |**Pass**|
| MAIL-03 | Stop and open the Patients page (without signing out). | The patient shows 2 falls and the time of the latest. |**Pass**|
| MAIL-04 | Set a wrong `GMAIL_APP_PASSWORD`, restart and simulate a fall. | Log "No se pudo enviar el correo de aviso"; the fall is still stored; the next fall tries to send again. |**Pass**|
| MAIL-05 | As the administrator, simulate a fall with the camera. | The alert is shown, but no e-mail is sent and nothing is stored (test mode). |**Pass**|
