"""Signals other apps can listen to without the appointments app importing them.

``booking_changed`` is sent after a booking, a reschedule or a reminder has been
committed. The ``predictions`` app listens to it and scores the appointment
(FR-11.01); scoring again after a reminder keeps the "reminder sent" input up to date.
It is sent with ``send_robust``, so a failing receiver is logged and the
booking still succeeds (FR-11.04, NFR-05).
"""
from django.dispatch import Signal

booking_changed = Signal()  # kwargs: appointment
