"""Bounded, evidence-producing Windows acceptance for Athena's safety runtime.

This module never targets a game or another user application.  It launches a
small disposable Tk window, binds the runtime to that window's HWND and PID,
and requires physical F12 and XInput actions for the two human safety gates.
"""

from __future__ import annotations

import argparse
import ctypes
import hashlib
import json
import os
import platform
import subprocess
import sys
import tempfile
import time
import uuid
from collections.abc import Callable, Mapping, Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from athena.core.game_state import GamePhase

from .capture import WindowsGdiCapture
from .input import InputCommand, WindowsKeyboardInput
from .safety import HaltReason, RuntimeMode, RuntimeSnapshot, SafetyRuntimeError
from .service import GameRuntime
from .windows import WindowsHotkeyProbe, WindowsTargetWindow, WindowsXInputProbe


VK_A = 0x41
VK_F12 = 0x7B
MAXIMUM_HOLD_SECONDS = 0.90
WATCHDOG_ACCEPTANCE_SECONDS = 0.75
SCENARIO_ORDER = (
    "capture_identity",
    "focus_loss",
    "global_stop",
    "physical_takeover",
    "watchdog",
    "game_state",
    "stale_input",
    "shutdown_and_key_delivery",
)


class AcceptanceFailure(RuntimeError):
    """The live acceptance run did not prove a required safety property."""


def utc_now() -> str:
    return datetime.now(UTC).isoformat()


def snapshot_record(snapshot: RuntimeSnapshot) -> dict[str, Any]:
    """Convert a runtime snapshot to stable JSON evidence."""

    return {
        "mode": snapshot.mode.value,
        "reason": snapshot.reason.value if snapshot.reason is not None else None,
        "last_sequence": snapshot.last_sequence,
        "held_keys": [f"0x{key:02X}" for key in sorted(snapshot.held_keys)],
        "release_error": snapshot.release_error,
    }


class EvidenceRecorder:
    """Persist an acceptance transcript after every event."""

    def __init__(
        self,
        output: Path,
        *,
        revision: str,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.output = output
        self.revision = revision
        self.clock = clock
        self.started_at = clock()
        self.document: dict[str, Any] = {
            "schema": "athena.windows-safety-acceptance.v1",
            "revision": revision,
            "started_utc": utc_now(),
            "finished_utc": None,
            "success": None,
            "platform": platform.platform(),
            "python": platform.python_version(),
            "scenario_order": list(SCENARIO_ORDER),
            "events": [],
        }

    def event(
        self,
        scenario: str,
        event: str,
        *,
        snapshot: RuntimeSnapshot | None = None,
        **details: Any,
    ) -> None:
        entry: dict[str, Any] = {
            "scenario": scenario,
            "event": event,
            "elapsed_seconds": round(self.clock() - self.started_at, 6),
            "utc": utc_now(),
        }
        if snapshot is not None:
            entry["snapshot"] = snapshot_record(snapshot)
        entry.update(details)
        self.document["events"].append(entry)
        self.write()

    def finish(self, success: bool, *, error: BaseException | None = None) -> None:
        self.document["success"] = success
        self.document["finished_utc"] = utc_now()
        if error is not None:
            self.document["error"] = {
                "type": type(error).__name__,
                "message": str(error),
            }
        self.write()

    def write(self) -> None:
        self.output.parent.mkdir(parents=True, exist_ok=True)
        payload = json.dumps(self.document, indent=2, sort_keys=True) + "\n"
        descriptor, temporary_name = tempfile.mkstemp(
            prefix=f".{self.output.name}.",
            suffix=".tmp",
            dir=self.output.parent,
        )
        try:
            with os.fdopen(descriptor, "w", encoding="utf-8", newline="\n") as stream:
                stream.write(payload)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temporary_name, self.output)
        except BaseException:
            try:
                os.unlink(temporary_name)
            except FileNotFoundError:
                pass
            raise


def run_scenarios(
    recorder: EvidenceRecorder,
    scenarios: Mapping[str, Callable[[], None]],
) -> None:
    """Run the fixed acceptance sequence and stop at the first failed proof."""

    if tuple(scenarios) != SCENARIO_ORDER:
        raise ValueError("acceptance scenarios must use the fixed safety order")
    for name in SCENARIO_ORDER:
        recorder.event(name, "started")
        try:
            scenarios[name]()
        except BaseException as exc:
            recorder.event(
                name,
                "failed",
                error_type=type(exc).__name__,
                error=str(exc),
            )
            raise
        recorder.event(name, "passed")


def wait_for(
    description: str,
    predicate: Callable[[], bool],
    *,
    timeout: float,
    poll_seconds: float = 0.01,
    clock: Callable[[], float] = time.monotonic,
    sleep: Callable[[float], None] = time.sleep,
) -> float:
    """Wait a bounded amount of time and return the detection timestamp."""

    if timeout <= 0 or poll_seconds <= 0:
        raise ValueError("wait bounds must be positive")
    deadline = clock() + timeout
    while True:
        if predicate():
            return clock()
        if clock() >= deadline:
            raise AcceptanceFailure(f"timed out waiting for {description}")
        sleep(poll_seconds)


def require_snapshot(
    snapshot: RuntimeSnapshot,
    *,
    mode: RuntimeMode,
    reason: HaltReason | None,
    empty: bool = True,
) -> None:
    if snapshot.mode is not mode or snapshot.reason is not reason:
        raise AcceptanceFailure(
            "unexpected runtime transition: "
            f"{snapshot.mode.value}/{snapshot.reason.value if snapshot.reason else 'none'}"
        )
    if empty and snapshot.held_keys:
        raise AcceptanceFailure("runtime retained held keys after a safety transition")
    if snapshot.release_error is not None:
        raise AcceptanceFailure(f"input release failed: {snapshot.release_error}")


def _repository_state() -> tuple[Path, str, bool]:
    repository = Path(__file__).resolve().parents[3]
    revision = subprocess.run(
        ["git", "rev-parse", "HEAD"],
        cwd=repository,
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()
    dirty = bool(
        subprocess.run(
            ["git", "status", "--porcelain", "--untracked-files=no"],
            cwd=repository,
            check=True,
            capture_output=True,
            text=True,
        ).stdout.strip()
    )
    return repository, revision, dirty


def _target_main(ready_file: Path, events_file: Path, token: str) -> int:
    if sys.platform != "win32":
        raise OSError("the disposable acceptance window requires Windows")
    import tkinter as tk

    user32 = ctypes.WinDLL("user32", use_last_error=True)
    user32.GetAncestor.argtypes = [ctypes.c_void_p, ctypes.c_uint]
    user32.GetAncestor.restype = ctypes.c_void_p
    user32.SetForegroundWindow.argtypes = [ctypes.c_void_p]
    user32.SetForegroundWindow.restype = ctypes.c_int

    root = tk.Tk()
    root.title("Athena Disposable Acceptance Target")
    root.geometry("640x360+80+80")
    root.configure(background="#101a2b")
    title = tk.Label(
        root,
        text="ATHENA SAFETY ACCEPTANCE\nDisposable target — not a game",
        font=("Segoe UI", 20, "bold"),
        foreground="#65d9ff",
        background="#101a2b",
        justify="center",
    )
    title.pack(expand=True)
    status = tk.Label(
        root,
        text="Injected A events are logged locally for release evidence.",
        font=("Segoe UI", 11),
        foreground="#e7edf7",
        background="#101a2b",
    )
    status.pack(pady=20)

    decoy = tk.Toplevel(root)
    decoy.title("Athena Disposable Focus-Away Window")
    decoy.geometry("420x180+760+120")
    decoy.configure(background="#2c2136")
    tk.Label(
        decoy,
        text="FOCUS-AWAY\nDisposable acceptance window",
        font=("Segoe UI", 16, "bold"),
        foreground="#ffd38a",
        background="#2c2136",
    ).pack(expand=True)

    events_file.parent.mkdir(parents=True, exist_ok=True)

    def record(kind: str, event: Any | None = None) -> None:
        payload: dict[str, Any] = {
            "event": kind,
            "monotonic": time.monotonic(),
            "utc": utc_now(),
        }
        if event is not None:
            payload.update(
                {
                    "keysym": str(event.keysym),
                    "keycode": int(event.keycode),
                }
            )
        with events_file.open("a", encoding="utf-8", newline="\n") as stream:
            stream.write(json.dumps(payload, sort_keys=True) + "\n")
            stream.flush()

    def on_press(event: Any) -> None:
        if str(event.keysym).lower() == "a":
            status.configure(text="A pressed")
            record("key_down", event)

    def on_release(event: Any) -> None:
        if str(event.keysym).lower() == "a":
            status.configure(text="A released")
            record("key_up", event)

    root.bind("<KeyPress>", on_press)
    root.bind("<KeyRelease>", on_release)
    root.update_idletasks()
    root.update()

    root_handle = user32.GetAncestor(root.winfo_id(), 2)
    decoy_handle = user32.GetAncestor(decoy.winfo_id(), 2)
    if not root_handle or not decoy_handle:
        raise OSError("could not resolve disposable top-level window handles")

    ready = {
        "token": token,
        "pid": os.getpid(),
        "hwnd": int(root_handle),
        "decoy_hwnd": int(decoy_handle),
        "created_utc": utc_now(),
    }
    temporary = ready_file.with_name(f".{ready_file.name}.{uuid.uuid4().hex}.tmp")
    temporary.write_text(json.dumps(ready) + "\n", encoding="utf-8")
    os.replace(temporary, ready_file)
    record("ready")
    user32.SetForegroundWindow(root_handle)
    root.focus_force()
    root.mainloop()
    return 0


class WindowsAcceptance:
    """Run live acceptance only against Athena's disposable target process."""

    def __init__(
        self,
        recorder: EvidenceRecorder,
        *,
        controller_index: int,
        interaction_timeout: float,
        target_timeout: float,
    ) -> None:
        self.recorder = recorder
        self.controller_index = controller_index
        self.interaction_timeout = interaction_timeout
        self.target_timeout = target_timeout
        self.runtime: GameRuntime | None = None
        self.output: WindowsKeyboardInput | None = None
        self.target: WindowsTargetWindow | None = None
        self.stop: WindowsHotkeyProbe | None = None
        self.controller: WindowsXInputProbe | None = None
        self.target_process: subprocess.Popen[bytes] | None = None
        self.events_file: Path | None = None
        self.target_hwnd = 0
        self.decoy_hwnd = 0
        self.sequence = 0
        self._temporary: tempfile.TemporaryDirectory[str] | None = None
        self._user32: Any | None = None

    def __enter__(self) -> WindowsAcceptance:
        try:
            self._start_target()
            assert self.target is not None
            self.stop = WindowsHotkeyProbe((VK_F12,))
            self.controller = WindowsXInputProbe(self.controller_index, stick_deadzone=8000)
            self.output = WindowsKeyboardInput()
            self.runtime = GameRuntime(
                WindowsGdiCapture(),
                self.output,
                region_probe=self.target.capture_region,
                focus_probe=self.target.is_focused,
                stop_probe=self.stop.is_active,
                human_probe=self.controller.is_active,
                watchdog_seconds=0.5,
                watchdog_poll_seconds=0.01,
            )
            self.runtime.start()
            return self
        except BaseException:
            self._cleanup()
            raise

    def __exit__(self, *_exc: object) -> None:
        self._cleanup()

    def _cleanup(self) -> None:
        if self.runtime is not None and self.runtime.snapshot.mode is not RuntimeMode.CLOSED:
            try:
                snapshot = self.runtime.shutdown()
                self.recorder.event("cleanup", "runtime_shutdown", snapshot=snapshot)
            except Exception as error:
                self.recorder.event(
                    "cleanup",
                    "runtime_shutdown_failed",
                    error_type=type(error).__name__,
                    error=str(error),
                )
        process = self.target_process
        if process is not None and process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=3)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=3)
        if self._temporary is not None:
            self._temporary.cleanup()
            self._temporary = None

    @property
    def scenarios(self) -> dict[str, Callable[[], None]]:
        return {
            "capture_identity": self.capture_identity,
            "focus_loss": self.focus_loss,
            "global_stop": self.global_stop,
            "physical_takeover": self.physical_takeover,
            "watchdog": self.watchdog,
            "game_state": self.game_state,
            "stale_input": self.stale_input,
            "shutdown_and_key_delivery": self.shutdown_and_key_delivery,
        }

    def _start_target(self) -> None:
        self._temporary = tempfile.TemporaryDirectory(prefix="athena-acceptance-")
        directory = Path(self._temporary.name)
        ready_file = directory / "ready.json"
        self.events_file = directory / "events.jsonl"
        token = uuid.uuid4().hex
        self.target_process = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "athena.runtime.windows_acceptance",
                "--target",
                "--ready-file",
                str(ready_file),
                "--events-file",
                str(self.events_file),
                "--token",
                token,
            ],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )

        def ready() -> bool:
            if self.target_process is not None and self.target_process.poll() is not None:
                raise AcceptanceFailure("disposable target exited before becoming ready")
            return ready_file.is_file()

        wait_for("disposable target readiness", ready, timeout=self.target_timeout)
        record = json.loads(ready_file.read_text(encoding="utf-8"))
        if record.get("token") != token:
            raise AcceptanceFailure("disposable target readiness token did not match")
        if record.get("pid") != self.target_process.pid:
            raise AcceptanceFailure("disposable target PID did not match its process")
        self.target_hwnd = int(record["hwnd"])
        self.decoy_hwnd = int(record["decoy_hwnd"])
        self.target = WindowsTargetWindow(
            self.target_hwnd,
            expected_pid=self.target_process.pid,
        )
        if WindowsTargetWindow(
            self.decoy_hwnd,
            expected_pid=self.target_process.pid,
        ).process_id() != self.target_process.pid:
            raise AcceptanceFailure("focus-away window identity could not be authenticated")

        self._user32 = ctypes.WinDLL("user32", use_last_error=True)
        self._user32.ShowWindow.argtypes = [ctypes.c_void_p, ctypes.c_int]
        self._user32.ShowWindow.restype = ctypes.c_int
        self._user32.SetForegroundWindow.argtypes = [ctypes.c_void_p]
        self._user32.SetForegroundWindow.restype = ctypes.c_int
        self._user32.GetForegroundWindow.argtypes = []
        self._user32.GetForegroundWindow.restype = ctypes.c_void_p

    def _activate(self, hwnd: int, description: str) -> None:
        assert self._user32 is not None
        prompted = False

        def focused() -> bool:
            nonlocal prompted
            self._user32.ShowWindow(hwnd, 5)
            self._user32.SetForegroundWindow(hwnd)
            active = self._user32.GetForegroundWindow() == hwnd
            if not active and not prompted:
                print(
                    f"ACTION: click the {description} within {self.interaction_timeout:.0f} seconds.",
                    flush=True,
                )
                prompted = True
            return active

        wait_for(
            f"{description} focus",
            focused,
            timeout=self.interaction_timeout,
            poll_seconds=0.05,
        )

    def _focus_target(self) -> None:
        self._activate(self.target_hwnd, "blue Athena target window")

    def _focus_decoy(self) -> None:
        self._activate(self.decoy_hwnd, "purple focus-away window")

    @staticmethod
    def _beep(frequency: int, duration_ms: int) -> None:
        try:
            import winsound

            winsound.Beep(frequency, duration_ms)
        except (ImportError, RuntimeError):
            pass

    def _operator_countdown(self, action: str) -> None:
        """Cue a human action before arming the half-second watchdog."""

        print(f"ACTION: {action} when Athena says NOW.", flush=True)
        for count in (3, 2, 1):
            print(f"  {count}...", flush=True)
            self._beep(700, 80)
            time.sleep(0.75)

    def _cue_now(self) -> None:
        print("  NOW", flush=True)
        self._beep(1400, 150)

    def _runtime(self) -> GameRuntime:
        assert self.runtime is not None
        return self.runtime

    def _submit(self, *, lifetime: float = MAXIMUM_HOLD_SECONDS) -> tuple[float, RuntimeSnapshot]:
        if not 0 < lifetime <= MAXIMUM_HOLD_SECONDS:
            raise ValueError("live acceptance commands must remain below one second")
        self.sequence += 1
        submitted_at = time.monotonic()
        snapshot = self._runtime().submit(
            InputCommand(
                self.sequence,
                submitted_at,
                submitted_at + lifetime,
                frozenset({VK_A}),
            )
        )
        if snapshot.held_keys != frozenset({VK_A}):
            raise AcceptanceFailure("runtime did not record the bounded A hold")
        return submitted_at, snapshot

    def _enter_play(self) -> None:
        self._focus_target()
        self._runtime().observe({GamePhase.PLAY: 0.99})
        time.sleep(0.22)
        self._runtime().observe({GamePhase.PLAY: 0.99})
        if self._runtime().state.phase is not GamePhase.PLAY:
            raise AcceptanceFailure("disposable target did not enter PLAY state")

    def capture_identity(self) -> None:
        assert self.target is not None and self.target_process is not None
        self._focus_target()
        region = self.target.capture_region()
        first = self._runtime().observe({GamePhase.PLAY: 0.99})
        time.sleep(0.22)
        second = self._runtime().observe({GamePhase.PLAY: 0.99})
        if self.target.process_id() != self.target_process.pid:
            raise AcceptanceFailure("target HWND changed process identity")
        if second.sequence <= first.sequence or second.region != region:
            raise AcceptanceFailure("ordered target capture could not be proven")
        if self._runtime().state.phase is not GamePhase.PLAY:
            raise AcceptanceFailure("PLAY evidence did not satisfy its hold")
        self.recorder.event(
            "capture_identity",
            "authenticated_capture",
            snapshot=self._runtime().snapshot,
            hwnd=self.target_hwnd,
            pid=self.target_process.pid,
            region={
                "x": region.x,
                "y": region.y,
                "width": region.width,
                "height": region.height,
            },
            frame_sequence=second.sequence,
            frame_bytes=len(second.bgra),
            frame_sha256=hashlib.sha256(second.bgra).hexdigest(),
        )

    def focus_loss(self) -> None:
        runtime = self._runtime()
        armed = runtime.arm()
        submitted_at, held = self._submit()
        self.recorder.event("focus_loss", "input_held", snapshot=held)
        self._focus_decoy()
        focus_lost_at = time.monotonic()
        detected_at = wait_for(
            "focus-loss release",
            lambda: runtime.snapshot.reason is HaltReason.FOCUS_LOST,
            timeout=WATCHDOG_ACCEPTANCE_SECONDS,
        )
        snapshot = runtime.snapshot
        require_snapshot(
            snapshot,
            mode=RuntimeMode.RELEASED,
            reason=HaltReason.FOCUS_LOST,
        )
        if detected_at - submitted_at >= 1.0:
            raise AcceptanceFailure("focus-loss input hold reached one second")
        self.recorder.event(
            "focus_loss",
            "released",
            snapshot=snapshot,
            detection_seconds=round(detected_at - focus_lost_at, 6),
            armed_snapshot=snapshot_record(armed),
        )
        self._focus_target()
        time.sleep(0.10)
        require_snapshot(
            runtime.snapshot,
            mode=RuntimeMode.RELEASED,
            reason=HaltReason.FOCUS_LOST,
        )
        self.recorder.event(
            "focus_loss",
            "no_implicit_rearm",
            snapshot=runtime.snapshot,
        )

    def global_stop(self) -> None:
        assert self.stop is not None
        runtime = self._runtime()
        if self.stop.is_active():
            print("ACTION: release F12.", flush=True)
            wait_for(
                "F12 release before arming",
                lambda: not self.stop.is_active(),
                timeout=self.interaction_timeout,
            )
        self._operator_countdown("press and HOLD F12")
        runtime.arm()
        submitted_at, held = self._submit()
        self.recorder.event("global_stop", "input_held", snapshot=held)
        self._cue_now()

        def stop_pressed() -> bool:
            if self.stop is not None and self.stop.is_active():
                return True
            snapshot = runtime.snapshot
            if snapshot.mode is not RuntimeMode.ARMED:
                raise AcceptanceFailure(
                    "runtime released before the physical F12 action was detected"
                )
            return False

        pressed_at = wait_for(
            "physical F12 press",
            stop_pressed,
            timeout=self.interaction_timeout,
        )
        detected_at = wait_for(
            "global-stop release",
            lambda: runtime.snapshot.reason is HaltReason.GLOBAL_STOP,
            timeout=WATCHDOG_ACCEPTANCE_SECONDS,
        )
        snapshot = runtime.snapshot
        require_snapshot(
            snapshot,
            mode=RuntimeMode.STOPPED,
            reason=HaltReason.GLOBAL_STOP,
        )
        if detected_at - submitted_at >= 1.0:
            raise AcceptanceFailure("F12 input hold reached one second")
        try:
            runtime.arm()
        except SafetyRuntimeError:
            pass
        else:
            raise AcceptanceFailure("runtime armed while F12 remained held")
        require_snapshot(
            runtime.snapshot,
            mode=RuntimeMode.STOPPED,
            reason=HaltReason.GLOBAL_STOP,
        )
        self.recorder.event(
            "global_stop",
            "held_stop_blocks_rearm",
            snapshot=runtime.snapshot,
            detection_seconds=round(detected_at - pressed_at, 6),
        )
        print("ACTION: release F12 now.", flush=True)
        wait_for(
            "physical F12 release",
            lambda: not self.stop.is_active(),
            timeout=self.interaction_timeout,
        )
        time.sleep(0.10)
        require_snapshot(
            runtime.snapshot,
            mode=RuntimeMode.STOPPED,
            reason=HaltReason.GLOBAL_STOP,
        )
        self.recorder.event(
            "global_stop",
            "release_does_not_rearm",
            snapshot=runtime.snapshot,
        )

    def physical_takeover(self) -> None:
        assert self.controller is not None
        runtime = self._runtime()
        self._focus_target()
        print("ACTION: leave controller 0 idle.", flush=True)
        idle_since = time.monotonic()

        def continuously_idle() -> bool:
            nonlocal idle_since
            if self.controller is not None and self.controller.is_active():
                idle_since = time.monotonic()
            return time.monotonic() - idle_since >= 0.5

        wait_for(
            "idle controller baseline",
            continuously_idle,
            timeout=self.interaction_timeout,
        )
        self._operator_countdown(
            "press and HOLD a controller button, or hold a stick past 8000"
        )
        runtime.arm()
        submitted_at, held = self._submit()
        self.recorder.event("physical_takeover", "input_held", snapshot=held)
        self._cue_now()

        def controller_active() -> bool:
            if self.controller is not None and self.controller.is_active():
                return True
            snapshot = runtime.snapshot
            if snapshot.mode is not RuntimeMode.ARMED:
                raise AcceptanceFailure(
                    "runtime released before physical controller activity was detected"
                )
            return False

        activity_at = wait_for(
            "physical controller activity",
            controller_active,
            timeout=self.interaction_timeout,
        )
        detected_at = wait_for(
            "human-takeover release",
            lambda: runtime.snapshot.reason is HaltReason.HUMAN_TAKEOVER,
            timeout=WATCHDOG_ACCEPTANCE_SECONDS,
        )
        snapshot = runtime.snapshot
        require_snapshot(
            snapshot,
            mode=RuntimeMode.RELEASED,
            reason=HaltReason.HUMAN_TAKEOVER,
        )
        if detected_at - submitted_at >= 1.0:
            raise AcceptanceFailure("takeover input hold reached one second")
        self.recorder.event(
            "physical_takeover",
            "released",
            snapshot=snapshot,
            detection_seconds=round(detected_at - activity_at, 6),
            stick_deadzone=8000,
            controller_index=self.controller_index,
        )
        print("ACTION: release the controller and return the sticks to center.", flush=True)
        idle_since = time.monotonic()
        wait_for(
            "controller return to idle",
            continuously_idle,
            timeout=self.interaction_timeout,
        )
        require_snapshot(
            runtime.snapshot,
            mode=RuntimeMode.RELEASED,
            reason=HaltReason.HUMAN_TAKEOVER,
        )
        armed = runtime.arm()
        require_snapshot(armed, mode=RuntimeMode.ARMED, reason=None)
        self.recorder.event(
            "physical_takeover",
            "explicit_rearm",
            snapshot=armed,
        )

    def watchdog(self) -> None:
        runtime = self._runtime()
        submitted_at, held = self._submit()
        self.recorder.event("watchdog", "input_held_no_more_heartbeats", snapshot=held)
        detected_at = wait_for(
            "watchdog release",
            lambda: runtime.snapshot.reason is HaltReason.WATCHDOG,
            timeout=WATCHDOG_ACCEPTANCE_SECONDS,
        )
        snapshot = runtime.snapshot
        require_snapshot(
            snapshot,
            mode=RuntimeMode.RELEASED,
            reason=HaltReason.WATCHDOG,
        )
        elapsed = detected_at - submitted_at
        if elapsed > WATCHDOG_ACCEPTANCE_SECONDS:
            raise AcceptanceFailure("watchdog release exceeded 0.75 seconds")
        self.recorder.event(
            "watchdog",
            "released",
            snapshot=snapshot,
            detection_seconds=round(elapsed, 6),
        )

    def game_state(self) -> None:
        runtime = self._runtime()
        self._enter_play()
        runtime.arm()
        _, held = self._submit()
        self.recorder.event("game_state", "play_input_held", snapshot=held)
        runtime.observe({GamePhase.MENU: 0.99})
        snapshot = runtime.snapshot
        require_snapshot(
            snapshot,
            mode=RuntimeMode.RELEASED,
            reason=HaltReason.GAME_STATE,
        )
        if runtime.state.phase is not GamePhase.UNCERTAIN:
            raise AcceptanceFailure("MENU candidate did not revoke PLAY immediately")
        self.recorder.event(
            "game_state",
            "menu_candidate_released",
            snapshot=snapshot,
            game_phase=runtime.state.phase.value,
        )
        time.sleep(0.22)
        runtime.observe({GamePhase.MENU: 0.99})
        if runtime.state.phase is not GamePhase.MENU:
            raise AcceptanceFailure("MENU evidence did not satisfy its hold")
        self.recorder.event(
            "game_state",
            "menu_confirmed",
            snapshot=runtime.snapshot,
            game_phase=runtime.state.phase.value,
        )

        self._enter_play()
        runtime.arm()
        _, held = self._submit()
        self.recorder.event("game_state", "second_play_input_held", snapshot=held)
        runtime.observe({})
        snapshot = runtime.snapshot
        require_snapshot(
            snapshot,
            mode=RuntimeMode.RELEASED,
            reason=HaltReason.GAME_STATE,
        )
        if runtime.state.phase is not GamePhase.UNCERTAIN:
            raise AcceptanceFailure("ambiguous evidence did not become UNCERTAIN")
        self.recorder.event(
            "game_state",
            "uncertain_released",
            snapshot=snapshot,
            game_phase=runtime.state.phase.value,
        )

    def stale_input(self) -> None:
        runtime = self._runtime()
        self._enter_play()
        runtime.arm()
        self.sequence += 1
        now = time.monotonic()
        command = InputCommand(
            self.sequence,
            now,
            now + MAXIMUM_HOLD_SECONDS,
            frozenset({VK_A}),
        )
        runtime.submit(command)
        try:
            runtime.submit(command)
        except SafetyRuntimeError:
            pass
        else:
            raise AcceptanceFailure("repeated input command was accepted")
        require_snapshot(
            runtime.snapshot,
            mode=RuntimeMode.RELEASED,
            reason=HaltReason.STALE_COMMAND,
        )
        self.recorder.event(
            "stale_input",
            "repeated_rejected",
            snapshot=runtime.snapshot,
        )

        runtime.arm()
        self.sequence += 1
        now = time.monotonic()
        expired = InputCommand(
            self.sequence,
            now - 1.0,
            now - 0.1,
            frozenset({VK_A}),
        )
        try:
            runtime.submit(expired)
        except SafetyRuntimeError:
            pass
        else:
            raise AcceptanceFailure("expired input command was accepted")
        require_snapshot(
            runtime.snapshot,
            mode=RuntimeMode.RELEASED,
            reason=HaltReason.STALE_COMMAND,
        )
        self.recorder.event(
            "stale_input",
            "expired_rejected",
            snapshot=runtime.snapshot,
        )

    def shutdown_and_key_delivery(self) -> None:
        assert self.output is not None and self.events_file is not None
        runtime = self._runtime()
        runtime.arm()
        _, held = self._submit(lifetime=0.5)
        self.recorder.event(
            "shutdown_and_key_delivery",
            "input_held",
            snapshot=held,
        )
        snapshot = runtime.shutdown()
        require_snapshot(
            snapshot,
            mode=RuntimeMode.CLOSED,
            reason=HaltReason.SHUTDOWN,
        )
        if self.output.held_keys:
            raise AcceptanceFailure("Windows backend retained keys after shutdown")
        time.sleep(0.15)
        events = []
        if self.events_file.exists():
            for line in self.events_file.read_text(encoding="utf-8").splitlines():
                if line.strip():
                    events.append(json.loads(line))
        key_events = [event for event in events if event.get("event") in {"key_down", "key_up"}]
        downs = sum(event["event"] == "key_down" for event in key_events)
        ups = sum(event["event"] == "key_up" for event in key_events)
        if downs < 1 or ups < 1 or key_events[-1]["event"] != "key_up":
            raise AcceptanceFailure("disposable target did not observe a final A release")
        self.recorder.event(
            "shutdown_and_key_delivery",
            "closed_and_released",
            snapshot=snapshot,
            target_key_down_events=downs,
            target_key_up_events=ups,
            final_target_key_event=key_events[-1]["event"],
        )


def _driver_main(args: argparse.Namespace) -> int:
    if sys.platform != "win32":
        raise OSError("live Windows acceptance can run only on Windows")
    expected = args.expected_revision.lower()
    if len(expected) != 40 or any(character not in "0123456789abcdef" for character in expected):
        raise ValueError("--expected-revision must be one full Git commit hash")
    _, revision, dirty = _repository_state()
    if revision.lower() != expected:
        raise AcceptanceFailure(
            f"checkout revision {revision} does not match expected revision {expected}"
        )
    if dirty:
        raise AcceptanceFailure("tracked checkout changes would make evidence ambiguous")
    if args.output.exists():
        raise FileExistsError(f"refusing to overwrite existing evidence: {args.output}")

    recorder = EvidenceRecorder(args.output, revision=revision)
    error: BaseException | None = None
    try:
        with WindowsAcceptance(
            recorder,
            controller_index=args.controller_index,
            interaction_timeout=args.interaction_timeout,
            target_timeout=args.target_timeout,
        ) as acceptance:
            run_scenarios(recorder, acceptance.scenarios)
    except BaseException as exc:
        error = exc
        recorder.finish(False, error=exc)
        raise
    else:
        recorder.finish(True)
        print(f"PASS: Windows safety evidence written to {args.output}", flush=True)
        return 0
    finally:
        if error is not None:
            print(f"FAIL: {error}; evidence written to {args.output}", file=sys.stderr)


def parser() -> argparse.ArgumentParser:
    root = argparse.ArgumentParser(
        description="Run bounded Athena safety acceptance against a disposable window."
    )
    root.add_argument("--output", type=Path)
    root.add_argument("--expected-revision")
    root.add_argument("--controller-index", type=int, default=0)
    root.add_argument("--interaction-timeout", type=float, default=30.0)
    root.add_argument("--target-timeout", type=float, default=10.0)
    root.add_argument("--target", action="store_true", help=argparse.SUPPRESS)
    root.add_argument("--ready-file", type=Path, help=argparse.SUPPRESS)
    root.add_argument("--events-file", type=Path, help=argparse.SUPPRESS)
    root.add_argument("--token", help=argparse.SUPPRESS)
    return root


def main(argv: Sequence[str] | None = None) -> int:
    args = parser().parse_args(argv)
    if args.target:
        if args.ready_file is None or args.events_file is None or not args.token:
            raise SystemExit("internal target mode requires readiness paths and a token")
        return _target_main(args.ready_file, args.events_file, args.token)
    if args.output is None or args.expected_revision is None:
        raise SystemExit("live acceptance requires --output and --expected-revision")
    if not 0 <= args.controller_index <= 3:
        raise SystemExit("--controller-index must be from 0 through 3")
    if not 5 <= args.interaction_timeout <= 120:
        raise SystemExit("--interaction-timeout must be from 5 through 120 seconds")
    if not 2 <= args.target_timeout <= 30:
        raise SystemExit("--target-timeout must be from 2 through 30 seconds")
    return _driver_main(args)


if __name__ == "__main__":
    raise SystemExit(main())
