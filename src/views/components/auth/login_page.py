"""Sign-in page: a centred column, 480 px wide (up to 560 px on wide screens).

The sign-up page has the same layout: heading, fields, main button, a divider and a second
button to change page. Errors from the controller are shown in a red box above the fields.
"""

from __future__ import annotations

from PySide6.QtCore import QRegularExpression, Qt, Signal, Slot
from PySide6.QtGui import QRegularExpressionValidator
from PySide6.QtWidgets import (
    QAbstractButton,
    QHBoxLayout,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from src.domain.email_address import EMAIL_PATTERN
from src.strings import Login
from src.views.components.auth.page_heading import PageHeading
from src.views.components.common.button import make_button
from src.views.components.common.callout import Callout
from src.views.components.common.form_field import FormField
from src.views.components.common.inputs import PasswordEdit, make_line_edit
from src.views.components.common.painting import Divider
from src.views.theme import Colors, Space, make_label

EMAIL_CHARACTERS = r"[^\s@]*@?[^\s@]*"
COLUMN = 480        # width of the form column
COLUMN_MAX = 560    # maximum width on wide screens


def labelled_divider(text: str) -> QHBoxLayout:
    """Line with a short text in the middle, between the two buttons."""
    divider = QHBoxLayout()
    divider.setSpacing(Space.S3)
    divider.addWidget(Divider(Colors.N200), 1, Qt.AlignmentFlag.AlignVCenter)
    divider.addWidget(make_label(text, "caption", "tertiary"))
    divider.addWidget(Divider(Colors.N200), 1, Qt.AlignmentFlag.AlignVCenter)
    return divider


class LoginPage(QWidget):
    """Sign-in form: e-mail, password and the buttons to sign in or create an account.

    Signals:
        submitted(str, str): E-mail and password (already validated).
        create_account_clicked: The user wants to sign up.
    """
    submitted = Signal(str, str)
    create_account_clicked = Signal()

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self._busy = False

        outer = QVBoxLayout(self)
        outer.setContentsMargins(Space.S8, Space.S8, Space.S8, Space.S8)
        outer.addStretch(2)
        row = QHBoxLayout()
        row.addStretch(1)
        column_widget = QWidget()
        column_widget.setFixedWidth(COLUMN)
        self._column_widget = column_widget        # its width changes in `resizeEvent`
        row.addWidget(column_widget)
        row.addStretch(1)
        outer.addLayout(row)
        outer.addStretch(3)

        column = QVBoxLayout(column_widget)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(0)
        self.heading = PageHeading("log-in", Login.TITLE, Login.SUBTITLE)
        column.addWidget(self.heading)
        column.addSpacing(Space.S8)

        self.error = Callout("", "danger")
        self._error_box = QWidget()             # error box and the space under it
        error_layout = QVBoxLayout(self._error_box)
        error_layout.setContentsMargins(0, 0, 0, Space.S5)
        error_layout.addWidget(self.error)
        column.addWidget(self._error_box)

        self.email = make_line_edit(Login.EMAIL_PLACEHOLDER, "mail")
        self.email.setValidator(QRegularExpressionValidator(QRegularExpression(EMAIL_CHARACTERS), self.email))
        self.email_field = FormField(Login.EMAIL, self.email)
        column.addWidget(self.email_field)
        column.addSpacing(Space.S5)

        self.password = PasswordEdit()
        self.password_field = FormField(Login.PASSWORD, self.password)
        column.addWidget(self.password_field)
        column.addSpacing(Space.S8)

        self.submit = make_button(Login.SUBMIT, "primary", "lg")
        self.submit.reserve_width(Login.SUBMIT, Login.SUBMITTING)
        self.submit.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        column.addWidget(self.submit)
        column.addSpacing(Space.S6)

        column.addLayout(labelled_divider(Login.NEW_HERE))
        column.addSpacing(Space.S6)

        self.create_link = make_button(Login.CREATE_ACCOUNT, "secondary", "lg")
        self.create_link.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        column.addWidget(self.create_link)

        self.submit.clicked.connect(self._submit)
        self.create_link.clicked.connect(self.create_account_clicked)
        self.email.textChanged.connect(self._clear_email_error)
        self.password.textChanged.connect(self._clear_password_error)

        self.setTabOrder(self.email, self.password)
        self.setTabOrder(self.password, self.submit)
        self.setTabOrder(self.submit, self.create_link)
        self._set_error_visible(False)

    # ------------------------------------------------------------------ API
    def focus_first(self) -> None:
        """Focuses the password if the e-mail is filled in, otherwise the e-mail."""
        target = self.password if self.email.text() and not self.password.text() else self.email
        target.setFocus(Qt.FocusReason.OtherFocusReason)

    def set_busy(self, busy: bool) -> None:
        """Locks the form while the controller signs in.

        Args:
            busy: True to lock it (and show the spinner), False to unlock it.
        """
        self._busy = busy
        self.email.setEnabled(not busy)
        self.password.setEnabled(not busy)
        self.create_link.setEnabled(not busy)
        self.submit.set_loading(busy, Login.SUBMITTING)

    def is_busy(self) -> bool:
        """True while the sign-in is being processed."""
        return self._busy

    def show_server_error(self, message: str) -> None:
        """Shows the error of the controller, unlocks the form and selects the password."""
        self.set_busy(False)
        self.error.set_message(message)
        self._set_error_visible(True)
        self.password_field.set_error("")
        self.password.setFocus(Qt.FocusReason.OtherFocusReason)
        self.password.selectAll()

    def reset(self) -> None:
        """Unlocks the form and clears the password and the errors (the e-mail is kept)."""
        self.set_busy(False)
        self.password.clear()
        self.password.set_revealed(False)
        self.email_field.set_error(None)
        self.password_field.set_error(None)
        self._set_error_visible(False)

    def _set_error_visible(self, visible: bool) -> None:
        self._error_box.setVisible(visible)

    # ------------------------------------------------------------------ behaviour
    def resizeEvent(self, event) -> None:
        """On wide screens the column is wider and the title bigger."""
        super().resizeEvent(event)
        width = self.width()
        self._column_widget.setFixedWidth(max(COLUMN, min(COLUMN_MAX, round(width * 0.52))))
        self.heading.fit_to(width)

    def keyPressEvent(self, event) -> None:
        """Enter goes from the e-mail to the password and then signs in. Esc does nothing."""
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            event.accept()
            if self._busy:
                return
            focused = self.focusWidget()
            if isinstance(focused, QAbstractButton) and focused is not self.submit:
                focused.click()
            elif focused is self.email:
                self.password.setFocus(Qt.FocusReason.TabFocusReason)
            else:
                self._submit()
            return
        if event.key() == Qt.Key.Key_Escape:
            event.accept()
            return
        super().keyPressEvent(event)

    @Slot()
    def _submit(self) -> None:
        if self._busy:
            return
        self._set_error_visible(False)
        email = self.email.text().strip()
        password = self.password.text()
        errors = []
        if not email:
            self.email_field.set_error(Login.EMAIL_REQUIRED)
            errors.append(self.email)
        elif not EMAIL_PATTERN.match(email):
            self.email_field.set_error(Login.EMAIL_INVALID)
            errors.append(self.email)
        if not password:
            self.password_field.set_error(Login.PASSWORD_REQUIRED)
            errors.append(self.password)
        if errors:
            errors[0].setFocus(Qt.FocusReason.OtherFocusReason)
            return
        self.set_busy(True)
        self.submitted.emit(email, password)

    @Slot()
    def _clear_email_error(self) -> None:
        if self.email_field.has_error():
            self.email_field.set_error(None)

    @Slot()
    def _clear_password_error(self) -> None:
        if self.password_field.has_error():
            self.password_field.set_error(None)
