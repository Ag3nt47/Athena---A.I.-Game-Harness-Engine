"""Fail-closed orchestration for focus, stop, takeover, and stale input."""

from __future__ import annotations

import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from enum import StrEnum
from math import isfinite

from athena.core.game_state import GameState

from .input import InputBackend, InputCommand


class SafetyRuntimeError(RuntimeError):
    """The caller attempted an unsafe runtime transition or command."""


class RuntimeMode(StrEnum):
    RELEASED = "released"
    ARMED = "armed"
    STOPPED = "stopped"
    CLOSED = "closed"


class HaltReason(StrEnum):
    NOT_ARMED = "not_armed"
    FOCUS_LOST = "focus_lost"
    GLOBAL_STOP = "global_stop"
    HUMAN_TAKEOVER = "human_takeover"
    GAME_STATE = "game_state"
    STALE_COMMAND = "stale_command"
    WATCHDOG = "watchdog"
    SENSOR_FAILURE = "sensor_failure"
    OUTPUT_FAILURE = "output_failure"
    SHUTDOWN = "shutdown"


@dataclass(frozen=True, slots=True)
class RuntimeSnapshot:
    mode: RuntimeMode
    reason: HaltReason | None
    last_sequence: int
    held_keys: frozenset[int]
    release_error: str | None = None


class SafetyRuntime:
    """Own the sole input backend and require explicit re-arming after any halt."""

    def __init__(
        self,
        output: InputBackend,
        *,
        focus_probe: Callable[[], bool],
        stop_probe: Callable[[], bool],
        human_probe: Callable[[], bool],
        game_state_probe: Callable[[], GameState],
        clock: Callable[[], float] = time.monotonic,
        watchdog_seconds: float = 0.5,
        maximum_command_age: float = 0.25,
        maximum_command_lifetime: float = 1.0,
        maximum_future_skew: float = 0.05,
    ) -> None:
        if not callable(getattr(output, "set_held", None)) or not callable(
            getattr(output, "release_all", None)
        ):
            raise TypeError("output must provide set_held(keys) and release_all()")
        probes = (focus_probe, stop_probe, human_probe, game_state_probe, clock)
        if any(not callable(probe) for probe in probes):
            raise TypeError("runtime probes and clock must be callable")
        if not isfinite(watchdog_seconds) or watchdog_seconds <= 0:
            raise ValueError("watchdog interval must be positive and finite")
        if not isfinite(maximum_command_age) or maximum_command_age < 0:
            raise ValueError("maximum command age must be nonnegative and finite")
        if not isfinite(maximum_command_lifetime) or maximum_command_lifetime <= 0:
            raise ValueError("maximum command lifetime must be positive and finite")
        if not isfinite(maximum_future_skew) or maximum_future_skew < 0:
            raise ValueError("future skew must be nonnegative and finite")
        self._output = output
        self._focus_probe = focus_probe
        self._stop_probe = stop_probe
        self._human_probe = human_probe
        self._game_state_probe = game_state_probe
        self._clock = clock
        self.watchdog_seconds = watchdog_seconds
        self.maximum_command_age = maximum_command_age
        self.maximum_command_lifetime = maximum_command_lifetime
        self.maximum_future_skew = maximum_future_skew
        self._lock = threading.RLock()
        self._mode = RuntimeMode.RELEASED
        self._reason: HaltReason | None = HaltReason.NOT_ARMED
        self._last_sequence = 0
        self._last_heartbeat: float | None = None
        self._active_expires_at: float | None = None
        self._held_keys: frozenset[int] = frozenset()
        self._release_error: str | None = None

    @property
    def snapshot(self) -> RuntimeSnapshot:
        with self._lock:
            return self._snapshot()

    def arm(self) -> RuntimeSnapshot:
        """Arm only after all live gates are safe; never resume implicitly."""

        with self._lock:
            if self._mode is RuntimeMode.CLOSED:
                raise SafetyRuntimeError("closed runtime cannot be armed")
            reason = self._unsafe_reason()
            if reason is not None:
                self._release(reason)
                raise SafetyRuntimeError(f"runtime cannot arm while {reason.value}")
            if not self._release_backend():
                self._mode = RuntimeMode.RELEASED
                self._reason = HaltReason.OUTPUT_FAILURE
                raise SafetyRuntimeError("input release failed; runtime remains disarmed")
            try:
                now = self._now()
            except SafetyRuntimeError as exc:
                self._release(HaltReason.SENSOR_FAILURE)
                raise SafetyRuntimeError("runtime clock failed closed") from exc
            self._mode = RuntimeMode.ARMED
            self._reason = None
            self._last_heartbeat = now
            self._active_expires_at = None
            self._release_error = None
            return self._snapshot()

    def submit(self, command: InputCommand) -> RuntimeSnapshot:
        if not isinstance(command, InputCommand):
            raise TypeError("command must be an InputCommand")
        with self._lock:
            if self._mode is not RuntimeMode.ARMED:
                raise SafetyRuntimeError("runtime is not armed")
            reason = self._unsafe_reason()
            if reason is not None:
                self._release(reason)
                raise SafetyRuntimeError(f"input rejected because {reason.value}")
            try:
                now = self._now()
            except SafetyRuntimeError as exc:
                self._release(HaltReason.SENSOR_FAILURE)
                raise SafetyRuntimeError("runtime clock failed closed") from exc
            if (
                command.sequence <= self._last_sequence
                or command.issued_at < now - self.maximum_command_age
                or command.issued_at > now + self.maximum_future_skew
                or command.expires_at - command.issued_at
                > self.maximum_command_lifetime
                or command.expires_at <= now
            ):
                self._release(HaltReason.STALE_COMMAND)
                raise SafetyRuntimeError("stale, repeated, or future input command rejected")
            try:
                self._output.set_held(command.held_keys)
            except Exception as exc:
                self._release(HaltReason.OUTPUT_FAILURE)
                raise SafetyRuntimeError("input output failed closed") from exc
            self._held_keys = command.held_keys
            self._last_sequence = command.sequence
            self._last_heartbeat = now
            self._active_expires_at = command.expires_at
            return self._snapshot()

    def poll(self) -> RuntimeSnapshot:
        """Check every safety gate and the command heartbeat once."""

        with self._lock:
            if self._mode is RuntimeMode.CLOSED:
                return self._snapshot()
            if self._release_error is not None:
                self._release_backend()
            reason = self._unsafe_reason()
            if reason is None and self._mode is RuntimeMode.ARMED:
                try:
                    now = self._now()
                except SafetyRuntimeError:
                    reason = HaltReason.SENSOR_FAILURE
                    now = 0.0
                if (
                    reason is None
                    and self._active_expires_at is not None
                    and now >= self._active_expires_at
                ):
                    reason = HaltReason.STALE_COMMAND
                if (
                    reason is None
                    and (
                    self._last_heartbeat is None
                    or now - self._last_heartbeat > self.watchdog_seconds
                    )
                ):
                    reason = HaltReason.WATCHDOG
            if reason is not None:
                self._release(reason)
            return self._snapshot()

    def fail_closed(
        self,
        reason: HaltReason = HaltReason.SENSOR_FAILURE,
    ) -> RuntimeSnapshot:
        """Release input after an unexpected runtime or watchdog failure."""

        if not isinstance(reason, HaltReason):
            raise TypeError("fail-closed reason must be a HaltReason")
        with self._lock:
            if self._mode is not RuntimeMode.CLOSED:
                self._release(reason)
            return self._snapshot()

    def shutdown(self) -> RuntimeSnapshot:
        with self._lock:
            self._release(HaltReason.SHUTDOWN)
            if self._release_error is not None:
                raise SafetyRuntimeError(
                    "input release failed; watchdog remains active for retry"
                )
            self._mode = RuntimeMode.CLOSED
            return self._snapshot()

    def _unsafe_reason(self) -> HaltReason | None:
        try:
            if self._stop_probe() is not False:
                return HaltReason.GLOBAL_STOP
            if self._focus_probe() is not True:
                return HaltReason.FOCUS_LOST
            if self._human_probe() is not False:
                return HaltReason.HUMAN_TAKEOVER
            state = self._game_state_probe()
            if not isinstance(state, GameState) or not state.input_allowed:
                return HaltReason.GAME_STATE
        except Exception:
            return HaltReason.SENSOR_FAILURE
        return None

    def _release(self, reason: HaltReason) -> None:
        self._release_backend()
        self._last_heartbeat = None
        self._active_expires_at = None
        if self._mode is not RuntimeMode.CLOSED:
            self._mode = (
                RuntimeMode.STOPPED
                if reason is HaltReason.GLOBAL_STOP
                else RuntimeMode.RELEASED
            )
        self._reason = reason

    def _release_backend(self) -> bool:
        try:
            self._output.release_all()
            self._held_keys = frozenset()
            self._release_error = None
            return True
        except Exception as exc:
            self._release_error = f"{type(exc).__name__}: {exc}"
            return False

    def _now(self) -> float:
        try:
            value = float(self._clock())
        except Exception as exc:
            raise SafetyRuntimeError("runtime clock failed") from exc
        if not isfinite(value):
            raise SafetyRuntimeError("runtime clock must remain finite")
        return value

    def _snapshot(self) -> RuntimeSnapshot:
        return RuntimeSnapshot(
            self._mode,
            self._reason,
            self._last_sequence,
            self._held_keys,
            self._release_error,
        )


class SafetyWatchdog:
    """Poll a SafetyRuntime on a dedicated daemon thread."""

    def __init__(self, runtime: SafetyRuntime, *, poll_seconds: float = 0.025) -> None:
        if not isinstance(runtime, SafetyRuntime):
            raise TypeError("watchdog requires a SafetyRuntime")
        if not isfinite(poll_seconds) or poll_seconds <= 0:
            raise ValueError("poll interval must be positive and finite")
        self.runtime = runtime
        self.poll_seconds = poll_seconds
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    @property
    def running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def start(self) -> None:
        if self.running:
            raise RuntimeError("watchdog is already running")
        if self.runtime.snapshot.mode is RuntimeMode.CLOSED:
            raise RuntimeError("watchdog cannot restart a closed runtime")
        self._stop.clear()
        self._thread = threading.Thread(
            target=self._run,
            name="athena-input-watchdog",
            daemon=True,
        )
        self._thread.start()

    def stop(self, *, timeout: float = 1.0) -> RuntimeSnapshot:
        snapshot = self.runtime.shutdown()
        self._stop.set()
        thread = self._thread
        if thread is not None:
            thread.join(timeout)
            if thread.is_alive():
                raise RuntimeError("watchdog thread did not stop")
        self._thread = None
        return snapshot

    def _run(self) -> None:
        while not self._stop.wait(self.poll_seconds):
            try:
                self.runtime.poll()
            except Exception:
                # A watchdog must never die while input may still be held.
                self.runtime.fail_closed(HaltReason.SENSOR_FAILURE)
