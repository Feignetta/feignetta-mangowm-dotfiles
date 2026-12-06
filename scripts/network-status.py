#!/usr/bin/env python3
"""Waybar network indicator: Ethernet wins, otherwise Wi-Fi online/offline."""
import ipaddress
import json
from pathlib import Path
import shutil
import subprocess

ETHERNET_ICON = '\U000f0200'  # nf-md-ethernet
WIFI_ICON = '\U000f0928'      # nf-md-wifi
OFFLINE_ICON = '\U000f092d'   # nf-md-wifi_off


def _read(path):
    try:
        return path.read_text().strip()
    except OSError:
        return ''


def is_wireless(root, name):
    return (root / name / 'wireless').exists() or (root / name / 'phy80211').exists()


def is_ethernet(root, name):
    if is_wireless(root, name) or _read(root / name / 'type') != '1':
        return False
    device = root / name / 'device'
    if device.exists():
        try:
            resolved = str(device.resolve())
        except OSError:
            resolved = ''
        if '/virtual/' not in resolved:
            return True
    return name.startswith(('en', 'eth'))


def link_up(root, name):
    carrier = _read(root / name / 'carrier')
    state = _read(root / name / 'operstate')
    if carrier:
        return carrier == '1' and state != 'down'
    return state == 'up'


def usable_address(value):
    try:
        address = ipaddress.ip_interface(value).ip
    except ValueError:
        return False
    return not (address.is_loopback or address.is_link_local or
                address.is_multicast or address.is_unspecified)


def usable_addresses(values):
    if not values:
        return []
    if isinstance(values, str):
        values = [values]
    return [value for value in values if usable_address(value)]


def parse_addresses(data):
    result = {}
    if not isinstance(data, list):
        return result
    for entry in data:
        if not isinstance(entry, dict):
            continue
        name = entry.get('ifname')
        if not name:
            continue
        addresses = []
        for info in entry.get('addr_info') or []:
            if not isinstance(info, dict):
                continue
            local = info.get('local')
            if not local:
                continue
            prefix = info.get('prefixlen')
            addresses.append(f'{local}/{prefix}' if prefix is not None else str(local))
        if addresses:
            result[name] = addresses
    return result


def read_addresses():
    try:
        result = subprocess.run(['ip', '-j', 'addr', 'show'], capture_output=True,
                                text=True, timeout=2)
    except (OSError, subprocess.SubprocessError):
        return {}
    if result.returncode != 0:
        return {}
    try:
        return parse_addresses(json.loads(result.stdout))
    except json.JSONDecodeError:
        return {}


def _run(command):
    try:
        result = subprocess.run(command, capture_output=True, text=True, timeout=1)
    except (OSError, subprocess.SubprocessError):
        return ''
    return result.stdout.strip() if result.returncode == 0 else ''


def wifi_ssid(name):
    if shutil.which('iwgetid'):
        ssid = _run(['iwgetid', name, '--raw'])
        if ssid:
            return ssid
    if shutil.which('iw'):
        for line in _run(['iw', 'dev', name, 'link']).splitlines():
            label, separator, value = line.partition(':')
            if separator and label.strip() == 'SSID':
                return value.strip()
    if shutil.which('nmcli'):
        for line in _run(['nmcli', '-t', '-f', 'ACTIVE,SSID', 'device', 'wifi']).splitlines():
            active, separator, ssid = line.partition(':')
            if separator and active == 'yes' and ssid:
                return ssid.replace('\\:', ':')
    return ''


def network_status(root=Path('/sys/class/net'), addresses=None, ssid=None):
    root = Path(root)
    if addresses is None:
        addresses = read_addresses()
    names = sorted(path.name for path in root.iterdir() if path.is_dir()) if root.is_dir() else []
    ethernet = []
    wifi = []
    for name in names:
        if name == 'lo' or not link_up(root, name):
            continue
        if not usable_addresses(addresses.get(name, [])):
            continue
        if is_wireless(root, name):
            wifi.append(name)
        elif is_ethernet(root, name):
            ethernet.append(name)
    if ethernet:
        details = []
        for name in ethernet:
            address = usable_addresses(addresses.get(name, []))[0]
            details.append(f'{name} · {address}')
        return {'text': ETHERNET_ICON, 'tooltip': 'Ethernet · ' + ' | '.join(details),
                'class': 'ethernet'}
    if wifi:
        details = []
        for name in wifi:
            address = usable_addresses(addresses.get(name, []))[0]
            label = ssid if ssid is not None else wifi_ssid(name)
            details.append(f'{label} · {name} · {address}' if label else f'{name} · {address}')
        return {'text': WIFI_ICON, 'tooltip': 'Wi-Fi · ' + ' | '.join(details),
                'class': 'wifi'}
    wifi_names = [name for name in names if is_wireless(root, name)]
    suffix = ', '.join(wifi_names) if wifi_names else 'no adapter'
    return {'text': OFFLINE_ICON, 'tooltip': f'Wi-Fi offline · {suffix}',
            'class': 'offline'}


def main():
    try:
        status = network_status()
    except Exception:
        status = {'text': OFFLINE_ICON, 'tooltip': 'Wi-Fi offline · status unavailable',
                  'class': 'offline'}
    print(json.dumps(status, ensure_ascii=False))


if __name__ == '__main__':
    main()
