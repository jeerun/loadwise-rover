"""Offline input binding and recovery checks. No hypervisor commands are issued."""
from pathlib import Path
from tempfile import TemporaryDirectory
import threading
import time
import unittest
from unittest.mock import Mock, patch
from runtime import freeze_fixture as fixture


class FreezeChecks(unittest.TestCase):
    def test_requires_address_and_mac_on_same_interface(self):
        interfaces = "lo0: flags=8049\n\tinet 127.0.0.1\nem0: flags=8843\n\tether 01:23:45:67:89:ab\n\tinet 192.0.2.8 netmask 0xffffff00\n"
        self.assertEqual("0123456789AB", fixture.adapter_mac(interfaces, "192.0.2.8"))
        with self.assertRaises(ValueError):
            fixture.adapter_mac(interfaces, "127.0.0.1")

    def test_refuses_wrong_vm_or_adapter(self):
        info = 'UUID="abc"\r\nVMState="running"\r\nmacaddress1="FACE"\r\n'
        self.assertEqual("running", fixture.vm_fields(info, "abc", "FACE"))
        for identity, mac in [("def", "FACE"), ("abc", "FADE")]:
            with self.assertRaises(ValueError):
                fixture.vm_fields(info, identity, mac)

    def test_uncertain_pause_result_still_requests_restore(self):
        vm = Mock()
        vm.state.return_value = "running"
        vm.change.side_effect = TimeoutError("command may already have reached VM")
        trigger, attempted, resumed = (threading.Event() for _ in range(3))
        trigger.set()
        with TemporaryDirectory() as temp, patch("signal.signal"):
            with self.assertRaises(TimeoutError):
                fixture.pause_window(vm, trigger, attempted, resumed, Path(temp) / "state.json", time.monotonic())
        self.assertTrue(attempted.is_set() and resumed.is_set())
        vm.restore.assert_called_once()

    def test_preexisting_pause_remains_owner_controlled(self):
        vm = Mock()
        vm.state.return_value = "paused"
        trigger, attempted, resumed = (threading.Event() for _ in range(3))
        trigger.set()
        with TemporaryDirectory() as temp, patch("signal.signal"):
            with self.assertRaises(ValueError):
                fixture.pause_window(vm, trigger, attempted, resumed, Path(temp) / "state.json", time.monotonic())
        self.assertFalse(attempted.is_set() or resumed.is_set())
        vm.change.assert_not_called()
        vm.restore.assert_not_called()
