#!/usr/bin/env python3
"""Exercise the installed network helper without touching a real access point."""

import contextlib
import io
import json
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
from unittest.mock import patch

from check_spiderfarmer_network import ROOT, load_network_module, sample_config


def check_boot():
    network = load_network_module()
    config = sample_config(network)
    events = []
    rules = {}
    ready = False

    def fake_nft(script=None, *args, **kwargs):
        if script is not None:
            events.append("redirect")
            assert 'iifname "wlan0" tcp dport 8883 reject with tcp reset' in script
            assert 'iifname "eth0"' not in script
            rules["nat"] = 'iifname "wlan0" tcp dport 8883 redirect to :18883'
        elif args[0] == "delete":
            rules.clear()
        return subprocess.CompletedProcess(args, 0, stdout=rules.get("nat", ""))

    def fake_nmcli(*args, **kwargs):
        if "up" in args:
            events.append("up")
            assert network._firewall_active(config)
            if not ready:
                raise network.NetworkError("AP not ready")
        elif "down" in args:
            events.append("down")

    def invoke(action):
        with patch.object(sys, "argv", ["network", action, "--config", str(config_path),
                                        "--state", str(state_path), "--project-dir", str(ROOT)]):
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                try:
                    network.main()
                except SystemExit as exc:
                    assert config["password"] not in output.getvalue()
                    return exc.code, json.loads(output.getvalue())
        raise AssertionError("Helper returned without exit status")

    network._require_root = lambda: None
    network._require_binary = lambda name: name
    network._provisioning_guard = lambda *args: {"provisioning_ssid": "Home"}
    network._device_connection = lambda device: config["connection_name"]
    network._device_addresses = lambda device: [config["address"]] if device == "wlan0" else ["192.168.1.2/24"]
    network._device_state = lambda device: "100 (connected)"
    network._default_route_device = lambda: "eth0"
    network._ap_capable = lambda device: True
    network._ensure_profile = lambda cfg: events.append("profile")
    network._nmcli = fake_nmcli
    network._nft = fake_nft
    with tempfile.TemporaryDirectory() as td:
        config_path = Path(td, "config.json")
        config_path.write_text(json.dumps(config))
        state_path = Path(td, "state.json")
        with patch.object(socket, "getaddrinfo", side_effect=socket.gaierror("DNS not ready")):
            assert invoke("start")[0] == 75
            assert invoke("preflight")[0] == 1
        network._upstream_route_device = lambda host, port: "eth0"
        with patch.object(network, "_device_state", return_value="30 (disconnected)"):
            assert invoke("start")[0] == 75
        with patch.object(network, "_default_route_device", return_value="wlan0"):
            assert invoke("start")[0] == 75
        with patch.object(network, "_provisioning_guard", side_effect=network.NetworkError("Missing secret")):
            assert invoke("start")[0] == 1
        with patch.object(network, "_run") as verify:
            assert invoke("preflight")[0] == 0
            verify.assert_called_once_with(["nft", "--check", "-f", "-"], input_text=network.nft_rules(config))
        assert not events and not state_path.exists()
        print("✅ DNS, Ethernet und Route erlauben Wiederholung. Fehlende Zugangsdaten stoppen den Start.")

        assert invoke("start")[0] == 75
        assert events == ["profile", "redirect", "up", "down"]
        assert not rules and not json.loads(state_path.read_text())["active"]
        ready = True
        assert invoke("start")[1]["active"]
        assert events[-3:] == ["profile", "redirect", "up"]
        assert invoke("status")[1]["active"]
        rules["nat"] = 'iifname "wlan0" tcp dport 8883 redirect to :18884'
        assert not invoke("status")[1]["active"]
        rules.clear()
        assert not invoke("status")[1]["active"]
        print("✅ AP-Fehlstart mit Rollback und erfolgreichem Folgestart. Falsche oder fehlende Umleitung erkannt.")


def check_dependencies():
    network = (ROOT / "install/growstar-spiderfarmer-network.service.in").read_text()
    bridge = (ROOT / "install/growstar-spiderfarmer.service.in").read_text()
    installer = (ROOT / "install/install_spiderfarmer_network.sh").read_text()
    assert "Restart=on-failure" in network and "RestartSec=20s" in network
    assert "RestartPreventExitStatus=1 2" in network
    assert "WantedBy=multi-user.target growstar-spiderfarmer-network.service" in bridge
    assert "Requires=growstar-spiderfarmer-network.service" in bridge
    assert "After=network-online.target growstar-spiderfarmer-network.service" in bridge
    assert 'systemctl is-enabled growstar-spiderfarmer.service' in installer
    assert 'systemctl add-wants "${SERVICE_NAME}" growstar-spiderfarmer.service' in installer
    print("✅ Systemd-Vorlagen und Upgrade der bestehenden Bridge-Verknüpfung geprüft.")


if __name__ == "__main__":
    check_boot()
    check_dependencies()
