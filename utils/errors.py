"""Errors whose message is safe and useful to show to the user."""


class UserError(Exception):
    """An expected problem; its text is displayed as is."""


ENCRYPTED = "This PDF is password-protected. Use Unlock first."
BAD_PDF = "This file is damaged or is not a real PDF. Try Repair PDF first."
